"""Actual World read integration; disabled by default; original mutation paths intact."""
import math
from digit_world.core import World
from .bridge import capture

class ReadWorld(World):
    def __init__(self,*args,enable_read_worker=False,**kwargs):
        if type(enable_read_worker) is not bool:raise ValueError('Feature flag must be boolean')
        self.read_service=None;self.read_worker_enabled=enable_read_worker
        super().__init__(*args,**kwargs)
        if enable_read_worker:
            from .read_service import ReadService
            try:self.read_service=ReadService()
            except Exception:self.read_service=None  # Central remains available.

    def close(self):
        try:
            if self.read_service:self.read_service.close()
        finally:super().close()

    def _candidates(self,p):
        if not self.read_worker_enabled or self.read_service is None:return None
        try:
            # Called only after World.execute has authenticated and locked the World.
            snapshot=capture(self,p['id'])
            ids=self.read_service.candidates(snapshot)
            if ids is None:return None
            # Preserve legacy hypot boundary semantics, even for floating-point edges.
            o=snapshot['observer']
            expected={(e['kind'],e['id']) for e in snapshot['entities'] if not (e['kind']=='player' and e['id']==o['id']) and math.hypot(e['x']-o['x'],e['y']-o['y'])<=30}
            return ids if ids==expected else None
        except Exception:return None

    def _act(self,p,action,a):
        if action=='look':
            ids=self._candidates(p)
            if ids is not None:
                players=[]
                rows=self.db.execute(
                    'SELECT p.id,p.name,p.x,p.y,p.appearance_id,a.state AS actor_state,a.facing AS actor_facing '
                    'FROM players p '
                    'JOIN sessions s ON p.id=s.owner '
                    'LEFT JOIN actors a ON p.id=a.owner '
                    'WHERE s.online=1 AND p.map_id=?'
                    ,(p['map_id'],),
                )
                for r in rows:
                    if (r['id']==p['id'] or ('player',r['id']) in ids) and self._distance(p,r)<=30:
                        players.append({
                            'id':r['id'],
                            'name':r['name'],
                            'x':r['x'],
                            'y':r['y'],
                            'appearance_id':r['appearance_id'],
                            'form':self._vital(r['id'])['form'],
                            'state':r['actor_state'] or 'idle',
                            'facing':float(r['actor_facing'] or 0.0),
                        })
                return {'players':players,
                        'objects':[dict(r) for r in self.db.execute('SELECT id,kind,x,y,progress,map_id FROM objects WHERE map_id=?',(p['map_id'],)) if ('object',r['id']) in ids and self._distance(p,r)<=30]+self._resource_objects(p,30),
                        'drops':[dict(r) for r in self.db.execute('SELECT id,item,qty,x,y,map_id FROM drops WHERE map_id=?',(p['map_id'],)) if ('drop',r['id']) in ids and self._distance(p,r)<=30]}
        return super()._act(p,action,a)

    def _social_command(self,p,action,a):
        if action=='nearby':
            session=self.db.execute('SELECT * FROM sessions WHERE owner=?',(p['id'],)).fetchone()
            if not session['online']:raise ValueError('Login required')
            ids=self._candidates(p)
            if ids is not None:
                result={'origin':{'x':p['x'],'y':p['y']},'radius':30}
                players=self.db.execute('SELECT p.id,p.name,p.x,p.y,p.map_id FROM players p JOIN sessions s ON s.owner=p.id WHERE s.online=1 AND p.map_id=?',(p['map_id'],)).fetchall()
                for key,rows,kind in [('players',players,'player'),('objects',self.db.execute('SELECT id,kind,x,y,progress,map_id FROM objects WHERE map_id=?',(p['map_id'],)).fetchall(),'object'),('drops',self.db.execute('SELECT id,item,qty,x,y,map_id FROM drops WHERE map_id=?',(p['map_id'],)).fetchall(),'drop')]:
                    # Existing nearby includes self: preserve that behavior.
                    result[key]=sorted([self._public_entity(p,r,kind) for r in rows if ((kind=='player' and r['id']==p['id']) or (kind,r['id']) in ids) and self._distance(p,r)<=30],key=lambda e:(e['distance'],e['id']))
                return result
        # inspect, say and all authorization/mutations keep the original implementation.
        return super()._social_command(p,action,a)
