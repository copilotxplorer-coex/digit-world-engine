"""Trusted local development world. Server owns all state transitions."""
import hashlib
import os
import hmac
import base64
import json
import logging

import math
from .runtime_bridge import RuntimeBridge

USE_REGION_RUNTIME = True

from pathlib import Path
import secrets
import sqlite3
import threading
import time
from .config import WorldConfig
from .accounts import AccountMixin, ACTIONS
from .login_keys import authenticated
from .key_database import require_ready
from .energy import EnergyMixin
from .combat import CombatMixin
from .social import SocialMixin, clean_text
from .resources import ResourceMixin

log = logging.getLogger('digit.world')
SCHEMA = 8
RECIPES = {
    'brick': {'cost': 2, 'seconds': 2, 'weight': 1},
    'training_blade': {'cost': 4, 'seconds': 2, 'weight': 3},
}
CAPACITY = 20
TICK = .1
HEARTBEAT_TIMEOUT = 30
LOGOUT_DELAY = 5
PEACE_DELAY = 5
LOCK_RANGE = 10
INTERACT_RANGE = 3
ATTACK_RANGE = 2
DAMAGE = 10
WEAPON_DURABILITY = 60
ESCAPE_RANGE = 12
ESCAPE_SECONDS = 3
PROTECTION_SECONDS = 5

def compute(job):
    value = job['challenge'].encode()
    for _ in range(job['iterations']):
        value = hashlib.sha256(value).digest()
    return value.hex()

class World(ResourceMixin, EnergyMixin, CombatMixin, SocialMixin, AccountMixin):
    def __init__(self, path='world.sqlite3', clock=time.time, config=None):
        require_ready(path)
        self.clock = clock
        self.config = config or WorldConfig()
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=10)
        self.db.row_factory = sqlite3.Row

        self.runtime = RuntimeBridge()
        version = self.db.execute('PRAGMA user_version').fetchone()[0]
        tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if version > SCHEMA:
            self.db.close()
            raise RuntimeError('Database is newer than this server; refusing downgrade')
        self.backup_path = None
        if tables and version < SCHEMA:
            if not {'players','objects','drops','jobs','receipts'}.issubset(tables):
                self.db.close()
                raise RuntimeError('Unrecognized legacy database; refusing migration')
            if path != ':memory:':
                backup = str(path) + '.pre-v033.' + time.strftime('%Y%m%d-%H%M%S') + '.' + secrets.token_hex(3) + '.bak'
                dest = sqlite3.connect(backup)
                try: self.db.backup(dest)
                finally: dest.close()
                self.backup_path = backup
                log.info('database_backup path=%s schema=%s', backup, version)
        self.db.execute('PRAGMA journal_mode=WAL')
        try:
            self.db.execute('BEGIN IMMEDIATE')
            statements = [
                "CREATE TABLE IF NOT EXISTS players(id TEXT PRIMARY KEY,name TEXT UNIQUE,token TEXT UNIQUE,x REAL DEFAULT 0,y REAL DEFAULT 0,soul INTEGER DEFAULT 0,bag TEXT DEFAULT '{}',appearance_id TEXT NOT NULL DEFAULT 'default_humanoid',map_id TEXT)",
                "CREATE TABLE IF NOT EXISTS objects(id TEXT PRIMARY KEY,kind TEXT,x REAL,y REAL,progress INTEGER DEFAULT 0,map_id TEXT)",
                "CREATE TABLE IF NOT EXISTS drops(id TEXT PRIMARY KEY,item TEXT,qty INTEGER,x REAL,y REAL,map_id TEXT)",
                "CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,owner TEXT,kind TEXT,payload TEXT,ready REAL,done INTEGER DEFAULT 0)",
                "CREATE TABLE IF NOT EXISTS receipts(owner TEXT,key TEXT,response TEXT,PRIMARY KEY(owner,key))",
                "CREATE TABLE IF NOT EXISTS sessions(owner TEXT PRIMARY KEY,online INTEGER DEFAULT 0,last_seen REAL DEFAULT 0,logout_at REAL,logout_requested INTEGER DEFAULT 0,last_hit REAL DEFAULT 0)",
                "CREATE TABLE IF NOT EXISTS actors(owner TEXT PRIMARY KEY,hp REAL DEFAULT 100,stamina REAL DEFAULT 100,facing REAL DEFAULT 0,state TEXT DEFAULT 'idle',until_at REAL DEFAULT 0,active_at REAL DEFAULT 0,resolved INTEGER DEFAULT 0,equipped TEXT,flee INTEGER DEFAULT 0,protect_until REAL DEFAULT 0,move_after REAL DEFAULT 0)",
                "CREATE TABLE IF NOT EXISTS character_stats(owner TEXT PRIMARY KEY,intelligence INTEGER NOT NULL DEFAULT 10 CHECK(intelligence BETWEEN 1 AND 1000),constitution INTEGER NOT NULL DEFAULT 10 CHECK(constitution BETWEEN 1 AND 1000),agility INTEGER NOT NULL DEFAULT 10 CHECK(agility BETWEEN 1 AND 1000),precision INTEGER NOT NULL DEFAULT 10 CHECK(precision BETWEEN 1 AND 1000))",
                "CREATE TABLE IF NOT EXISTS character_stat_awards(owner TEXT NOT NULL,condition_id TEXT NOT NULL,stat_key TEXT NOT NULL CHECK(stat_key IN ('intelligence','constitution','agility','precision')),amount INTEGER NOT NULL CHECK(amount > 0),awarded_at REAL NOT NULL,evidence TEXT NOT NULL DEFAULT '{}',PRIMARY KEY(owner,condition_id))",
                "CREATE TABLE IF NOT EXISTS weapons(id TEXT PRIMARY KEY,owner TEXT,kind TEXT,durability INTEGER,seq INTEGER)",
                "CREATE TABLE IF NOT EXISTS combats(id TEXT PRIMARY KEY,a TEXT,b TEXT,started REAL,escape_since REAL,done INTEGER DEFAULT 0,outcome TEXT,winner TEXT,loser TEXT)",
                "CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,owner TEXT,message TEXT,created REAL)",
                "CREATE TABLE IF NOT EXISTS receipt_v2(owner TEXT,key TEXT,fingerprint TEXT,response TEXT,PRIMARY KEY(owner,key))",
                "CREATE TABLE IF NOT EXISTS worker_reward_receipts(work_id TEXT PRIMARY KEY,player_id TEXT NOT NULL,amount INTEGER NOT NULL,applied_at REAL NOT NULL)",
                "CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT)",
                "CREATE TABLE IF NOT EXISTS maps(map_id TEXT PRIMARY KEY CHECK(length(map_id)=8 AND CAST(map_id AS INTEGER) BETWEEN 10000000 AND 99999999 AND printf('%08d',CAST(map_id AS INTEGER))=map_id),world_x INTEGER NOT NULL,world_y INTEGER NOT NULL,template_id TEXT NOT NULL,map_seed TEXT NOT NULL,visual_seed TEXT NOT NULL,generation_version INTEGER NOT NULL,asset_set_id TEXT NOT NULL,width INTEGER NOT NULL CHECK(width=512),height INTEGER NOT NULL CHECK(height=512),status TEXT NOT NULL CHECK(status IN ('READY','DORMANT','SUSPENDED')),spawn_enabled INTEGER NOT NULL CHECK(spawn_enabled IN (0,1)),created_by TEXT,created_at REAL NOT NULL,UNIQUE(world_x,world_y))",
                "CREATE TABLE IF NOT EXISTS map_warps(map_id TEXT NOT NULL,direction TEXT NOT NULL CHECK(direction IN ('north','east','south','west')),local_x REAL NOT NULL,local_y REAL NOT NULL,arrival_x REAL NOT NULL,arrival_y REAL NOT NULL,activation_radius REAL NOT NULL CHECK(activation_radius>0),enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),PRIMARY KEY(map_id,direction))",
                "CREATE TABLE IF NOT EXISTS map_expansion_operations(operation_id TEXT PRIMARY KEY,owner TEXT NOT NULL,source_map_id TEXT NOT NULL,direction TEXT NOT NULL CHECK(direction IN ('north','east','south','west')),target_world_x INTEGER NOT NULL,target_world_y INTEGER NOT NULL,quoted_cost INTEGER NOT NULL CHECK(quoted_cost>=0),ruleset_version TEXT NOT NULL,request_fingerprint TEXT NOT NULL,status TEXT NOT NULL CHECK(status IN ('RECEIVED','PENDING','COMMITTED','CANCELLED','CONFLICT','REJECTED')),resulting_map_id TEXT,created_at REAL NOT NULL,updated_at REAL NOT NULL)",
            ]
            for sql in statements: self.db.execute(sql)
            self.db.execute("CREATE TABLE IF NOT EXISTS vitals(owner TEXT PRIMARY KEY,energy REAL,form TEXT DEFAULT 'normal',updated_at REAL,charge_ready REAL DEFAULT 0,auto_enabled INTEGER DEFAULT 0,auto_threshold REAL DEFAULT 25,auto_amount INTEGER DEFAULT 1,auto_reserve INTEGER DEFAULT 0)")
            for table, additions in {
                'players': [('appearance_id',"TEXT NOT NULL DEFAULT 'default_humanoid'"),('map_id','TEXT')],
                'objects': [('map_id','TEXT')],
                'drops': [('map_id','TEXT')],
                'actors': [('retreat_reason','TEXT'),('decision_seq','INTEGER DEFAULT 0')],
                'events': [('kind',"TEXT DEFAULT 'message'"),('data',"TEXT DEFAULT '{}'" )],
                'combats': [('detail',"TEXT DEFAULT '{}'" )],
            }.items():
                existing={r[1] for r in self.db.execute('PRAGMA table_info('+table+')')}
                for name, definition in additions:
                    if name not in existing: self.db.execute('ALTER TABLE '+table+' ADD COLUMN '+name+' '+definition)
            self._account_tables()
            self._resource_tables()
            initial_map_id=self._ensure_initial_map()
            for table in ('players','objects','drops','resource_nodes'):
                self.db.execute('UPDATE '+table+' SET map_id=? WHERE map_id IS NULL',(initial_map_id,))
            for p in self.db.execute('SELECT id FROM players').fetchall(): self._ensure_actor(p['id'])
            self.db.execute("DELETE FROM metadata WHERE key LIKE 'handoff:%'")
            self.db.execute('UPDATE sessions SET online=0,logout_at=NULL,logout_requested=0')
            self.db.execute("UPDATE jobs SET done=1 WHERE kind='craft' AND done=0")
            self.db.execute("UPDATE actors SET state=CASE WHEN owner IN (SELECT owner FROM vitals WHERE form='fireball') THEN 'fireball' ELSE 'idle' END,until_at=0,active_at=0,resolved=0,flee=0,retreat_reason=NULL")
            # No offline combat simulation after a server restart.
            self.db.execute("UPDATE combats SET done=1,outcome='server_restart' WHERE done=0")
            self._seed_starter_field(initial_map_id)
            self.db.execute('PRAGMA user_version=8')
            self.db.commit()
        except Exception:
            self.db.rollback(); self.db.close(); raise
        self.last_tick = self.clock()
        log.info('world_ready schema=8 migrated_from=%s', version)

    def _map_expansion_operation_dict(self, row):
        return {
            'operation_id':row['operation_id'],
            'owner':row['owner'],
            'source_map_id':row['source_map_id'],
            'direction':row['direction'],
            'target_world_x':row['target_world_x'],
            'target_world_y':row['target_world_y'],
            'quoted_cost':row['quoted_cost'],
            'ruleset_version':row['ruleset_version'],
            'request_fingerprint':row['request_fingerprint'],
            'status':row['status'],
            'resulting_map_id':row['resulting_map_id'],
            'created_at':row['created_at'],
            'updated_at':row['updated_at'],
        }

    def _create_map_expansion_operation(self, owner, args):
        required={
            'operation_id','direction','target_world_x','target_world_y',
            'quoted_cost','ruleset_version',
        }
        if set(args)!=required:
            raise ValueError('Invalid expansion operation payload')
        player=self._p(owner)
        operation_id=args['operation_id']
        direction=args['direction']
        if not isinstance(operation_id,str) or not operation_id or len(operation_id)>128:
            raise ValueError('Invalid operation ID')
        if direction not in ('north','east','south','west'):
            raise ValueError('Invalid expansion direction')
        target_world_x=args['target_world_x']
        target_world_y=args['target_world_y']
        quoted_cost=args['quoted_cost']
        ruleset_version=args['ruleset_version']
        if not isinstance(target_world_x,int) or not isinstance(target_world_y,int):
            raise ValueError('Invalid expansion target')
        if not isinstance(quoted_cost,int) or quoted_cost<0:
            raise ValueError('Invalid expansion quote')
        if not isinstance(ruleset_version,str) or not ruleset_version:
            raise ValueError('Invalid expansion ruleset')
        fingerprint_payload={
            'owner':owner,
            'source_map_id':player['map_id'],
            'direction':direction,
            'target_world_x':target_world_x,
            'target_world_y':target_world_y,
            'quoted_cost':quoted_cost,
            'ruleset_version':ruleset_version,
        }
        fingerprint=hashlib.sha256(
            json.dumps(
                fingerprint_payload,
                sort_keys=True,
                separators=(',',':'),
            ).encode('utf-8')
        ).hexdigest()
        existing=self.db.execute(
            'SELECT operation_id,owner,source_map_id,direction,target_world_x,target_world_y,quoted_cost,ruleset_version,request_fingerprint,status,resulting_map_id,created_at,updated_at FROM map_expansion_operations WHERE operation_id=?',
            (operation_id,),
        ).fetchone()
        if existing:
            if existing['request_fingerprint']==fingerprint:
                return self._map_expansion_operation_dict(existing)
            if existing['status'] not in ('COMMITTED','CANCELLED','REJECTED','CONFLICT'):
                now=self.clock()
                self.db.execute(
                    "UPDATE map_expansion_operations SET status='CONFLICT',updated_at=? WHERE operation_id=?",
                    (now,operation_id),
                )
                self.db.commit()
            row=self.db.execute(
                'SELECT operation_id,owner,source_map_id,direction,target_world_x,target_world_y,quoted_cost,ruleset_version,request_fingerprint,status,resulting_map_id,created_at,updated_at FROM map_expansion_operations WHERE operation_id=?',
                (operation_id,),
            ).fetchone()
            return self._map_expansion_operation_dict(row)
        now=self.clock()
        self.db.execute(
            'INSERT INTO map_expansion_operations(operation_id,owner,source_map_id,direction,target_world_x,target_world_y,quoted_cost,ruleset_version,request_fingerprint,status,resulting_map_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (
                operation_id,owner,player['map_id'],direction,target_world_x,
                target_world_y,quoted_cost,ruleset_version,fingerprint,
                'RECEIVED',None,now,now,
            ),
        )
        self.db.commit()
        row=self.db.execute(
            'SELECT operation_id,owner,source_map_id,direction,target_world_x,target_world_y,quoted_cost,ruleset_version,request_fingerprint,status,resulting_map_id,created_at,updated_at FROM map_expansion_operations WHERE operation_id=?',
            (operation_id,),
        ).fetchone()
        return self._map_expansion_operation_dict(row)

    def _transition_map_expansion_operation(self, operation_id, target_status, resulting_map_id=None):
        row=self.db.execute(
            'SELECT operation_id,owner,source_map_id,direction,target_world_x,target_world_y,quoted_cost,ruleset_version,request_fingerprint,status,resulting_map_id,created_at,updated_at FROM map_expansion_operations WHERE operation_id=?',
            (operation_id,),
        ).fetchone()
        if not row:
            raise ValueError('Expansion operation not found')
        terminal={'COMMITTED','CANCELLED','REJECTED','CONFLICT'}
        if row['status'] in terminal:
            raise ValueError('Expansion operation is terminal')
        allowed={
            'RECEIVED':{'PENDING','REJECTED','CANCELLED'},
            'PENDING':{'COMMITTED','REJECTED','CANCELLED'},
        }
        if target_status not in allowed.get(row['status'],set()):
            raise ValueError('Invalid expansion operation transition')
        if target_status=='COMMITTED' and not resulting_map_id:
            raise ValueError('Committed operation requires resulting Map ID')
        if target_status!='COMMITTED' and resulting_map_id is not None:
            raise ValueError('Resulting Map ID is only valid for committed operations')
        now=self.clock()
        self.db.execute(
            'UPDATE map_expansion_operations SET status=?,resulting_map_id=?,updated_at=? WHERE operation_id=?',
            (target_status,resulting_map_id,now,operation_id),
        )
        self.db.commit()
        updated=self.db.execute(
            'SELECT operation_id,owner,source_map_id,direction,target_world_x,target_world_y,quoted_cost,ruleset_version,request_fingerprint,status,resulting_map_id,created_at,updated_at FROM map_expansion_operations WHERE operation_id=?',
            (operation_id,),
        ).fetchone()
        return self._map_expansion_operation_dict(updated)

    def _commit_map_expansion_operation(self, operation_id):
        operation=self.db.execute(
            'SELECT operation_id,owner,source_map_id,direction,target_world_x,target_world_y,quoted_cost,ruleset_version,request_fingerprint,status,resulting_map_id,created_at,updated_at FROM map_expansion_operations WHERE operation_id=?',
            (operation_id,),
        ).fetchone()
        if not operation:
            raise ValueError('Expansion operation not found')
        if operation['status']=='COMMITTED':
            return self._map_expansion_operation_dict(operation)
        if operation['status']!='PENDING':
            raise ValueError('Expansion operation must be PENDING')
        if operation['quoted_cost']!=100:
            raise ValueError('Expansion quote mismatch')
        if operation['ruleset_version']!='map_expansion_v1':
            raise ValueError('Expansion ruleset mismatch')
        player=self._p(operation['owner'])
        if not player:
            raise ValueError('Expansion owner not found')
        if player['map_id']!=operation['source_map_id']:
            raise ValueError('Expansion source Map mismatch')
        source=self.db.execute(
            'SELECT world_x,world_y FROM maps WHERE map_id=?',
            (operation['source_map_id'],),
        ).fetchone()
        if not source:
            raise ValueError('Expansion source Map not found')
        offsets={'north':(0,1),'east':(1,0),'south':(0,-1),'west':(-1,0)}
        offset_x,offset_y=offsets[operation['direction']]
        expected_x=source['world_x']+offset_x
        expected_y=source['world_y']+offset_y
        if (
            operation['target_world_x']!=expected_x
            or operation['target_world_y']!=expected_y
        ):
            raise ValueError('Expansion target mismatch')
        if self.db.execute(
            'SELECT 1 FROM maps WHERE world_x=? AND world_y=?',
            (expected_x,expected_y),
        ).fetchone():
            raise ValueError('Destination Map already exists')
        if player['soul']<operation['quoted_cost']:
            raise ValueError('Insufficient Digit Soul')
        while True:
            map_id=str(secrets.randbelow(90000000)+10000000)
            if not self.db.execute(
                'SELECT 1 FROM maps WHERE map_id=?',
                (map_id,),
            ).fetchone():
                break
        self.db.execute('SAVEPOINT map_expansion_commit')
        try:
            now=self.clock()
            self.db.execute(
                'INSERT INTO maps(map_id,world_x,world_y,template_id,map_seed,visual_seed,generation_version,asset_set_id,width,height,status,spawn_enabled,created_by,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (
                    map_id,expected_x,expected_y,'starter_field_v1',
                    secrets.token_hex(16),secrets.token_hex(16),1,
                    'starter_field_v1',512,512,'READY',1,
                    operation['owner'],now,
                ),
            )
            warps=(
                ('north',0.0,248.0,0.0,232.0),
                ('east',248.0,0.0,232.0,0.0),
                ('south',0.0,-248.0,0.0,-232.0),
                ('west',-248.0,0.0,-232.0,0.0),
            )
            for direction,local_x,local_y,arrival_x,arrival_y in warps:
                self.db.execute(
                    'INSERT INTO map_warps(map_id,direction,local_x,local_y,arrival_x,arrival_y,activation_radius,enabled) VALUES(?,?,?,?,?,?,?,?)',
                    (
                        map_id,direction,local_x,local_y,
                        arrival_x,arrival_y,3.0,1,
                    ),
                )
            charged=self.db.execute(
                'UPDATE players SET soul=soul-? WHERE id=? AND soul>=?',
                (
                    operation['quoted_cost'],operation['owner'],
                    operation['quoted_cost'],
                ),
            )
            if charged.rowcount!=1:
                raise ValueError('Insufficient Digit Soul')
            committed=self.db.execute(
                "UPDATE map_expansion_operations SET status='COMMITTED',resulting_map_id=?,updated_at=? WHERE operation_id=? AND status='PENDING'",
                (map_id,now,operation_id),
            )
            if committed.rowcount!=1:
                raise ValueError('Expansion operation changed before commit')
            self.db.execute('RELEASE SAVEPOINT map_expansion_commit')
        except Exception:
            self.db.execute('ROLLBACK TO SAVEPOINT map_expansion_commit')
            self.db.execute('RELEASE SAVEPOINT map_expansion_commit')
            raise
        result=self.db.execute(
            'SELECT operation_id,owner,source_map_id,direction,target_world_x,target_world_y,quoted_cost,ruleset_version,request_fingerprint,status,resulting_map_id,created_at,updated_at FROM map_expansion_operations WHERE operation_id=?',
            (operation_id,),
        ).fetchone()
        return self._map_expansion_operation_dict(result)

    def _ensure_initial_map(self):
        existing=self.db.execute('SELECT map_id FROM maps WHERE world_x=0 AND world_y=0').fetchone()
        if existing:return existing['map_id']
        while True:
            map_id=str(secrets.randbelow(90000000)+10000000)
            try:
                self.db.execute("INSERT INTO maps(map_id,world_x,world_y,template_id,map_seed,visual_seed,generation_version,asset_set_id,width,height,status,spawn_enabled,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(map_id,0,0,'starter_field_v1',secrets.token_hex(16),secrets.token_hex(16),1,'starter_field_v1',512,512,'READY',1,self.clock()))
                break
            except sqlite3.IntegrityError:
                if self.db.execute('SELECT 1 FROM maps WHERE world_x=0 AND world_y=0').fetchone():
                    return self.db.execute('SELECT map_id FROM maps WHERE world_x=0 AND world_y=0').fetchone()['map_id']
        warps=(('north',0.0,248.0,0.0,232.0),('east',248.0,0.0,232.0,0.0),('south',0.0,-248.0,0.0,-232.0),('west',-248.0,0.0,-232.0,0.0))
        for direction,local_x,local_y,arrival_x,arrival_y in warps:
            self.db.execute('INSERT INTO map_warps(map_id,direction,local_x,local_y,arrival_x,arrival_y,activation_radius,enabled) VALUES(?,?,?,?,?,?,?,?)',(map_id,direction,local_x,local_y,arrival_x,arrival_y,3.0,1))
        return map_id

    def _resolve_map_asset_manifest(self, map_id):
        row=self.db.execute(
            'SELECT template_id,asset_set_id,visual_seed,generation_version FROM maps WHERE map_id=?',
            (map_id,),
        ).fetchone()
        if not row:
            raise ValueError('Map not found')
        if row['template_id']!='starter_field_v1':
            raise ValueError('Unsupported Map template')
        if row['asset_set_id']!='starter_field_v1':
            raise ValueError('Unsupported asset set')
        if row['generation_version']!=1:
            raise ValueError('Unsupported generation version')
        return {
            'manifest_version':1,
            'asset_set_id':row['asset_set_id'],
            'template_id':row['template_id'],
            'generation_version':row['generation_version'],
            'visual_variant':row['visual_seed'],
            'terrain_profile':'temperate_field_v1',
            'lighting_profile':'daylight_clear_v1',
            'ambient_profile':'field_ambient_v1',
            'material_profile':'natural_ground_v1',
        }

    def _commit_map_resource_layout(self, map_id):
        map_row=self.db.execute(
            'SELECT map_seed,template_id,generation_version,width,height FROM maps WHERE map_id=?',
            (map_id,),
        ).fetchone()
        if not map_row:
            raise ValueError('Map not found')
        candidate=self._generate_map_candidate(
            map_seed=map_row['map_seed'],
            template_id=map_row['template_id'],
            generation_version=map_row['generation_version'],
            width=map_row['width'],
            height=map_row['height'],
        )
        expected=[]
        for item in candidate['resources']:
            resource_id=map_id+':'+item['candidate_id']
            expected.append({
                'id':resource_id,
                'name':item['item'].title()+' '+item['candidate_id'],
                'item':item['item'],
                'x':item['x'],
                'y':item['y'],
                'yield_min':item['yield_min'],
                'yield_max':item['yield_max'],
                'harvest_seconds':item['harvest_seconds'],
                'respawn_seconds':item['respawn_seconds'],
                'map_id':map_id,
            })
        existing=self.db.execute(
            'SELECT id,name,item,x,y,yield_min,yield_max,harvest_seconds,respawn_seconds,map_id FROM resource_nodes WHERE map_id=? ORDER BY id',
            (map_id,),
        ).fetchall()
        expected_by_id={item['id']:item for item in expected}
        if existing:
            existing_ids={row['id'] for row in existing}
            expected_ids=set(expected_by_id)
            if not existing_ids.issubset(expected_ids):
                raise ValueError('Map already has a different resource layout')
            for row in existing:
                expected_row=expected_by_id[row['id']]
                for field in (
                    'name','item','x','y','yield_min','yield_max',
                    'harvest_seconds','respawn_seconds','map_id',
                ):
                    if row[field]!=expected_row[field]:
                        raise ValueError('Resource layout conflict')
            if existing_ids!=expected_ids:
                raise ValueError('Map already has a different resource layout')
            return {
                'map_id':map_id,
                'status':'COMMITTED',
                'resource_count':len(expected),
                'resource_ids':sorted(expected_ids),
                'generator_id':candidate['generator_id'],
                'layout_version':candidate['layout_version'],
            }
        self.db.execute('SAVEPOINT map_resource_layout')
        try:
            for item in expected:
                self.db.execute(
                    'INSERT INTO resource_nodes(id,name,item,x,y,yield_min,yield_max,harvest_seconds,respawn_seconds,map_id) VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (
                        item['id'],item['name'],item['item'],item['x'],item['y'],
                        item['yield_min'],item['yield_max'],item['harvest_seconds'],
                        item['respawn_seconds'],item['map_id'],
                    ),
                )
            self.db.execute('RELEASE SAVEPOINT map_resource_layout')
        except Exception:
            self.db.execute('ROLLBACK TO SAVEPOINT map_resource_layout')
            self.db.execute('RELEASE SAVEPOINT map_resource_layout')
            raise
        return {
            'map_id':map_id,
            'status':'COMMITTED',
            'resource_count':len(expected),
            'resource_ids':sorted(item['id'] for item in expected),
            'generator_id':candidate['generator_id'],
            'layout_version':candidate['layout_version'],
        }

    def _generate_decorative_candidates(
        self, map_seed, template_id, generation_version,
        decorative_variant='default',
    ):
        if template_id!='starter_field_v1':
            raise ValueError('Unsupported Map template')
        if generation_version!=1:
            raise ValueError('Unsupported generation version')
        if not isinstance(map_seed,str) or not map_seed:
            raise ValueError('Invalid Map seed')
        if not isinstance(decorative_variant,str) or not decorative_variant:
            raise ValueError('Invalid decorative variant')
        result=[]
        used=set()
        attempt=0
        while len(result)<8:
            digest=hashlib.sha256(
                (map_seed+'|'+template_id+'|decor-v1|'+decorative_variant+'|'+str(attempt)).encode('utf-8')
            ).digest()
            attempt+=1
            x=float(int.from_bytes(digest[0:4],'big')%441-220)
            y=float(int.from_bytes(digest[4:8],'big')%441-220)
            if (x,y) in used or math.hypot(x,y)<=18:
                continue
            if abs(x)<=10 or abs(y)<=10:
                continue
            used.add((x,y))
            result.append({
                'candidate_id':'decor-'+str(len(result)).zfill(2),
                'classification':'decorative',
                'semantic_kind':('grass_patch_v1','small_rock_v1','wildflowers_v1')[digest[8]%3],
                'x':x,
                'y':y,
                'collision':False,
                'harvestable':False,
                'ownable':False,
            })
        return result

    def _validate_map_content_classification(self, candidate):
        if not isinstance(candidate,dict) or candidate.get('content_contract_version')!=1:
            raise ValueError('Unsupported content classification contract')
        decorative=candidate.get('decorative')
        resources=candidate.get('resources')
        gameplay=candidate.get('gameplay')
        if not isinstance(decorative,list) or not isinstance(resources,list):
            raise ValueError('Invalid content classification')
        if not isinstance(gameplay,dict) or gameplay.get('resource_candidate_ids')!=[
            item.get('candidate_id') for item in resources if isinstance(item,dict)
        ]:
            raise ValueError('Invalid gameplay content index')
        decorative_ids=set()
        for item in decorative:
            if not isinstance(item,dict):
                raise ValueError('Decorative content cannot affect gameplay')
            identifier=item.get('candidate_id')
            if (
                item.get('classification')!='decorative'
                or not isinstance(identifier,str)
                or not identifier.startswith('decor-')
                or identifier in decorative_ids
                or item.get('collision') is not False
                or item.get('harvestable') is not False
                or item.get('ownable') is not False
                or any(key in item for key in (
                    'owner','resource_id','yield_min','yield_max',
                    'harvest_seconds','respawn_seconds','progress',
                ))
            ):
                raise ValueError('Decorative content cannot affect gameplay')
            decorative_ids.add(identifier)
        resource_ids=set()
        for item in resources:
            if not isinstance(item,dict) or item.get('classification')!='gameplay_authoritative':
                raise ValueError('Gameplay resource must be authoritative')
            identifier=item.get('candidate_id')
            if (
                not isinstance(identifier,str)
                or not identifier.startswith('resource-')
                or identifier in resource_ids
                or identifier in decorative_ids
            ):
                raise ValueError('Invalid gameplay resource identifier')
            resource_ids.add(identifier)
        return True

    def _generate_map_candidate(
        self,
        map_seed,
        template_id,
        generation_version,
        width,
        height,
    ):
        if template_id!='starter_field_v1':
            raise ValueError('Unsupported Map template')
        if generation_version!=1:
            raise ValueError('Unsupported generation version')
        if width!=512 or height!=512:
            raise ValueError('Unsupported Map dimensions')
        if not isinstance(map_seed,str) or not map_seed:
            raise ValueError('Invalid Map seed')
        warp_points=[
            {'direction':'north','x':0.0,'y':248.0,'radius':3.0},
            {'direction':'east','x':248.0,'y':0.0,'radius':3.0},
            {'direction':'south','x':0.0,'y':-248.0,'radius':3.0},
            {'direction':'west','x':-248.0,'y':0.0,'radius':3.0},
        ]
        arrival_points=[
            {'direction':'north','x':0.0,'y':232.0,'radius':3.0},
            {'direction':'east','x':232.0,'y':0.0,'radius':3.0},
            {'direction':'south','x':0.0,'y':-232.0,'radius':3.0},
            {'direction':'west','x':-232.0,'y':0.0,'radius':3.0},
        ]
        routes=[
            {'direction':'north','axis':'y','start':16.0,'end':248.0,'half_width':6.0},
            {'direction':'east','axis':'x','start':16.0,'end':248.0,'half_width':6.0},
            {'direction':'south','axis':'y','start':-16.0,'end':-248.0,'half_width':6.0},
            {'direction':'west','axis':'x','start':-16.0,'end':-248.0,'half_width':6.0},
        ]
        def route_distance(x,y,route):
            if route['axis']=='x':
                low=min(route['start'],route['end'])
                high=max(route['start'],route['end'])
                nearest=min(max(x,low),high)
                return math.hypot(x-nearest,y)
            low=min(route['start'],route['end'])
            high=max(route['start'],route['end'])
            nearest=min(max(y,low),high)
            return math.hypot(x,y-nearest)
        def safe_position(x,y):
            if not -256<x<256 or not -256<y<256:
                return False
            if math.hypot(x,y)<=16.0:
                return False
            for point in warp_points+arrival_points:
                if math.hypot(x-point['x'],y-point['y'])<=point['radius']+2.0:
                    return False
            for route in routes:
                if route_distance(x,y,route)<=route['half_width']+2.0:
                    return False
            return True
        resource_specs=(
            ('stone',1,2,4.0,90.0),
            ('wood',1,2,3.0,60.0),
            ('fiber',1,3,2.0,45.0),
        )
        resources=[]
        used=set()
        index=0
        attempt=0
        while index<12:
            digest=hashlib.sha256(
                (map_seed+'|'+template_id+'|1|'+str(attempt)).encode('utf-8')
            ).digest()
            x=float(int.from_bytes(digest[0:4],'big')%481-240)
            y=float(int.from_bytes(digest[4:8],'big')%481-240)
            attempt+=1
            if (x,y) in used or not safe_position(x,y):
                continue
            item,yield_min,yield_max,harvest_seconds,respawn_seconds=resource_specs[
                digest[8]%len(resource_specs)
            ]
            resources.append({
                'candidate_id':'resource-'+str(index).zfill(2),
                'classification':'gameplay_authoritative',
                'item':item,
                'x':x,
                'y':y,
                'yield_min':yield_min,
                'yield_max':yield_max,
                'harvest_seconds':harvest_seconds,
                'respawn_seconds':respawn_seconds,
            })
            used.add((x,y))
            index+=1
        return {
            'generator_id':'starter_field_generator_v1',
            'layout_version':1,
            'template_id':template_id,
            'generation_version':generation_version,
            'width':width,
            'height':height,
            'reserved':{
                'warp_points':warp_points,
                'arrival_points':arrival_points,
                'spawn_zone':{'x':0.0,'y':0.0,'radius':16.0},
                'primary_routes':routes,
            },
            'resources':resources,
            'content_contract_version':1,
            'gameplay':{'resource_candidate_ids':[item['candidate_id'] for item in resources]},
            'decorative':self._generate_decorative_candidates(
                map_seed,template_id,generation_version,
            ),
        }

    def _movement_enforcement_enabled(self):
        """NODE-003B.3B readiness phase: movement enforcement is never active."""
        return False

    def _load_authoritative_movement_ruleset(self, map_id):
        """Load committed Map-scoped movement rules; never supply defaults."""
        if not isinstance(map_id,str) or not map_id:
            raise ValueError('Authoritative movement rules unavailable')
        key='movement:ruleset:map:'+map_id
        record=self.db.execute('SELECT value FROM metadata WHERE key=?',(key,)).fetchone()
        if record is None:
            raise ValueError('Authoritative movement rules unavailable')
        try:
            payload=json.loads(record['value'])
            self._validate_authoritative_movement_ruleset_payload(payload)
        except (TypeError,ValueError,KeyError) as exc:
            raise ValueError('Invalid committed movement ruleset') from exc
        if payload['map_id']!=map_id:
            raise ValueError('Invalid committed movement ruleset')
        return payload

    def _validate_authoritative_movement_ruleset_payload(self, payload):
        """Validate version 1 without inventing gameplay slope/sampling values."""
        import math
        if not isinstance(payload,dict) or set(payload)!={
            'ruleset_version','map_id','max_slope','sample_step'
        }:
            raise ValueError('Invalid movement ruleset fields')
        if type(payload['ruleset_version']) is not int or payload['ruleset_version']!=1:
            raise ValueError('Unsupported movement ruleset version')
        if not isinstance(payload['map_id'],str) or not payload['map_id']:
            raise ValueError('Invalid movement ruleset Map ID')
        for name in ('max_slope','sample_step'):
            value=payload[name]
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):
                raise ValueError('Invalid movement rule: '+name)
            if value<0 or (name=='sample_step' and value==0):
                raise ValueError('Invalid movement rule: '+name)
        return True

    def _commit_authoritative_movement_ruleset(self, payload, authority='central'):
        """Central-only, idempotent Map ruleset commit; no activation side effects."""
        if authority!='central':
            raise ValueError('Central authority required')
        self._validate_authoritative_movement_ruleset_payload(payload)
        map_id=payload['map_id']
        if not self.db.execute('SELECT 1 FROM maps WHERE map_id=?',(map_id,)).fetchone():
            raise ValueError('Map not found')
        canonical=json.dumps(payload,sort_keys=True,separators=(',',':'),allow_nan=False)
        key='movement:ruleset:map:'+map_id
        self.db.execute('SAVEPOINT movement_ruleset_commit')
        try:
            record=self.db.execute('SELECT value FROM metadata WHERE key=?',(key,)).fetchone()
            if record is not None:
                try:
                    previous=json.loads(record['value'])
                except (TypeError,ValueError) as exc:
                    raise ValueError('Movement ruleset conflict') from exc
                if previous!=json.loads(canonical):
                    raise ValueError('Movement ruleset conflict')
            else:
                self.db.execute('INSERT INTO metadata(key,value) VALUES(?,?)',(key,canonical))
            self.db.execute('RELEASE SAVEPOINT movement_ruleset_commit')
        except Exception:
            self.db.execute('ROLLBACK TO SAVEPOINT movement_ruleset_commit')
            self.db.execute('RELEASE SAVEPOINT movement_ruleset_commit')
            raise
        self.db.commit()
        return {'map_id':map_id,'ruleset_version':1,'status':'COMMITTED'}

    def _movement_activation_attestation_readiness(self, map_id, attestation):
        """Validate attestation shape, never attest unimplemented authority.

        NODE-001 trusted leases and NODE-002 epoch fencing are not connected.
        A syntactically valid self-assertion cannot grant gameplay authority.
        This method is read-only and never activates movement enforcement.
        """
        import re
        if not isinstance(map_id,str) or not map_id:
            raise ValueError('Movement activation attestation rejected')
        if not isinstance(attestation,dict) or set(attestation)!={
            'attestation_version','map_id','region_epoch','authority_version',
            'node_id','ruleset_version','terrain_version','dependency_digest',
            'runtime_path_ready','local_path_ready',
        }:
            raise ValueError('Movement activation attestation rejected')
        if (type(attestation['attestation_version']) is not int
                or attestation['attestation_version']!=1
                or attestation['map_id']!=map_id
                or type(attestation['region_epoch']) is not int
                or attestation['region_epoch']<=0
                or type(attestation['authority_version']) is not int
                or attestation['authority_version']<=0
                or not isinstance(attestation['node_id'],str)
                or not attestation['node_id'].strip()
                or type(attestation['ruleset_version']) is not int
                or attestation['ruleset_version']!=1
                or type(attestation['terrain_version']) is not int
                or attestation['terrain_version']!=1
                or not isinstance(attestation['dependency_digest'],str)
                or re.fullmatch('[0-9a-fA-F]{64}',attestation['dependency_digest']) is None
                or attestation['runtime_path_ready'] is not True
                or attestation['local_path_ready'] is not True):
            raise ValueError('Movement activation attestation rejected')
        if not self.db.execute('SELECT 1 FROM maps WHERE map_id=?',(map_id,)).fetchone():
            raise ValueError('Movement activation attestation rejected')
        return {
            'map_id':map_id,
            'ready':False,
            'missing':['map_authority','epoch_fencing',
                       'trusted_attestation','atomic_activation'],
            'enforcement_enabled':False,
        }

    def _activate_map_movement_enforcement(self, map_id, authority='central', attestation=None):
        """Fail closed: epoch fencing and atomic Map-wide activation are pending."""
        if authority!='central':
            raise ValueError('Central authority required')
        raise ValueError('Movement enforcement not ready')

    def _map_wide_movement_readiness(self, map_id):
        """Read-only inventory of Map-wide movement prerequisites.

        This is not an activation attestation. No authoritative movement
        ruleset, complete entity-snapshot fencing, or dual-path activation
        contract exists yet. Consequently this helper never reports READY.
        """
        if not isinstance(map_id,str) or not map_id:
            raise ValueError('Map not found')
        if not self.db.execute('SELECT 1 FROM maps WHERE map_id=?',(map_id,)).fetchone():
            raise ValueError('Map not found')
        missing=[]
        missing_definitions=[]
        try:
            self._load_authoritative_map_terrain(map_id)
        except ValueError as exc:
            if str(exc)!='Authoritative terrain unavailable':
                raise
            missing.append('terrain')
        players=self.db.execute(
            'SELECT p.id FROM players p JOIN sessions s ON s.owner=p.id '
            'WHERE p.map_id=? AND s.online=1 ORDER BY p.id',(map_id,),
        ).fetchall()
        objects=self.db.execute(
            'SELECT id FROM objects WHERE map_id=? ORDER BY id',(map_id,),
        ).fetchall()
        resources=self.db.execute(
            'SELECT id FROM resource_nodes WHERE map_id=? ORDER BY id',(map_id,),
        ).fetchall()
        for kind,records in (
            ('player',players),('object',objects),('resource',resources),
        ):
            for record in records:
                entity_id=record['id']
                try:
                    self._load_authoritative_collision_definition(
                        map_id,kind,entity_id,
                    )
                except ValueError as exc:
                    if str(exc)!='Authoritative collision unavailable':
                        raise
                    missing_definitions.append(kind+':'+entity_id)
        missing.extend(('movement_rules','movement_paths','map_authority_attestation'))
        if missing_definitions:
            missing.append('map_wide_collision')
        return {
            'map_id':map_id,
            'ready':False,
            'missing':missing,
            'missing_definitions':missing_definitions,
            'enforcement_enabled':False,
        }

    def _movement_enforcement_readiness(self, map_id, player_id):
        """Read-only readiness report, not permission to enable enforcement.

        This checks individual prerequisites only. Full Map-wide entity and
        Runtime/Local authority readiness must be designed and tested before
        activation. Existing movement behavior is intentionally unchanged.
        """
        if not isinstance(map_id,str) or not map_id:
            raise ValueError('Map ID required')
        if not isinstance(player_id,str) or not player_id:
            raise ValueError('Player ID required')
        if not self.db.execute('SELECT 1 FROM maps WHERE map_id=?',(map_id,)).fetchone():
            raise ValueError('Map not found')
        missing=[]
        try:
            self._load_authoritative_map_terrain(map_id)
        except ValueError as exc:
            if str(exc)!='Authoritative terrain unavailable':
                raise
            missing.append('terrain')
        try:
            self._load_authoritative_collision_definition(map_id,'player',player_id)
        except ValueError as exc:
            if str(exc)!='Authoritative collision unavailable':
                raise
            missing.append('player_collision')
        # A movement ruleset cannot be inferred from test fixtures or
        # existing cooldown/distance limits. A versioned authoritative
        # ruleset contract is required before this prerequisite is cleared.
        missing.append('movement_rules')
        # Checking one player is not proof that every blocker, Map and
        # Runtime/Local movement path is ready for enforcement.
        missing.extend(('map_wide_collision','movement_paths'))
        return {'map_id':map_id,'player_id':player_id,
                'ready':False,'missing':missing,'enforcement_enabled':False}

    def _enable_movement_enforcement(self, map_id, player_id, authority='central'):
        """Explicitly refuse activation until full readiness is implemented."""
        if authority!='central':
            raise ValueError('Central authority required')
        self._movement_enforcement_readiness(map_id,player_id)
        raise ValueError('Movement enforcement not ready')

    def _validate_authoritative_move(self, map_id, player_id, start, end, rules, blockers):
        """Read-only 2.5D movement gate; not wired into production move yet."""
        from .terrain_collision import validate_movement_path
        if not isinstance(map_id,str) or not map_id:
            raise ValueError('Map ID required')
        if not isinstance(player_id,str) or not player_id:
            raise ValueError('Player ID required')
        if not isinstance(rules,dict) or set(rules)!={'max_slope','sample_step'}:
            raise ValueError('Explicit authoritative movement rules required')
        if not isinstance(blockers,(list,tuple)):
            raise ValueError('Explicit blocker collection required')
        terrain=self._load_authoritative_map_terrain(map_id)
        player_shape=self._load_authoritative_collision_definition(
            map_id,'player',player_id,
        )['geometry']
        resolved=[]
        for blocker in blockers:
            if not isinstance(blocker,dict):
                raise ValueError('Invalid movement blocker')
            if blocker.get('map_id')!=map_id:
                continue
            entity_type=blocker.get('entity_type')
            entity_id=blocker.get('id')
            if entity_type not in ('player','object','resource'):
                raise ValueError('Unsupported collision entity type')
            if not isinstance(entity_id,str) or not entity_id:
                raise ValueError('Invalid collision entity ID')
            if entity_type=='player' and entity_id==player_id:
                continue
            geometry=self._load_authoritative_collision_definition(
                map_id,entity_type,entity_id,
            )['geometry']
            resolved.append({
                'map_id':map_id,
                'id':entity_id,
                'x':blocker.get('x'),
                'y':blocker.get('y'),
                'collision':geometry,
            })
        return validate_movement_path(
            map_id=map_id,
            start=start,
            end=end,
            terrain=terrain,
            moving_shape=player_shape,
            blockers=resolved,
            rules=rules,
        )

    def _load_authoritative_collision_definition(self, map_id, entity_type, entity_id):
        if (not isinstance(map_id,str) or not map_id
                or entity_type not in ('player','object','resource')
                or not isinstance(entity_id,str) or not entity_id):
            raise ValueError('Authoritative collision unavailable')
        key='collision:entity:'+json.dumps(
            [map_id,entity_type,entity_id],separators=(',',':'),ensure_ascii=True,
        )
        row=self.db.execute('SELECT value FROM metadata WHERE key=?',(key,)).fetchone()
        if row is None:
            raise ValueError('Authoritative collision unavailable')
        try:
            payload=json.loads(row['value'])
            if (not isinstance(payload,dict)
                    or payload.get('map_id')!=map_id
                    or payload.get('entity_type')!=entity_type
                    or payload.get('entity_id')!=entity_id
                    or payload.get('collision_version')!=1
                    or set(payload)!={'collision_version','map_id','entity_type','entity_id','geometry'}):
                raise ValueError('Invalid committed collision definition')
            from .terrain_collision import validate_collision_shape
            validate_collision_shape(payload['geometry'])
        except (TypeError,ValueError,KeyError) as exc:
            raise ValueError('Invalid committed collision definition') from exc
        return payload

    def _commit_authoritative_collision_definition(self, payload, authority='central'):
        if authority!='central':
            raise ValueError('Central authority required')
        if not isinstance(payload,dict) or set(payload)!={
            'collision_version','map_id','entity_type','entity_id','geometry'
        }:
            raise ValueError('Invalid collision definition fields')
        map_id=payload['map_id']
        entity_type=payload['entity_type']
        entity_id=payload['entity_id']
        if not isinstance(map_id,str) or not map_id:
            raise ValueError('Map not found')
        if not self.db.execute('SELECT 1 FROM maps WHERE map_id=?',(map_id,)).fetchone():
            raise ValueError('Map not found')
        if entity_type not in ('player','object','resource'):
            raise ValueError('Unsupported collision entity type')
        if not isinstance(entity_id,str) or not entity_id:
            raise ValueError('Invalid collision entity ID')
        if type(payload['collision_version']) is not int or payload['collision_version']!=1:
            raise ValueError('Unsupported collision version')
        from .terrain_collision import validate_collision_shape
        validate_collision_shape(payload['geometry'])
        canonical=json.dumps(payload,sort_keys=True,separators=(',',':'),allow_nan=False)
        key='collision:entity:'+json.dumps(
            [map_id,entity_type,entity_id],separators=(',',':'),ensure_ascii=True,
        )
        result={
            'map_id':map_id,
            'entity_type':entity_type,
            'entity_id':entity_id,
            'collision_version':1,
            'status':'COMMITTED',
        }
        savepoint='collision_definition_commit'
        self.db.execute('SAVEPOINT '+savepoint)
        try:
            existing=self.db.execute('SELECT value FROM metadata WHERE key=?',(key,)).fetchone()
            if existing is not None:
                try:
                    previous=json.loads(existing['value'])
                except (TypeError,ValueError) as exc:
                    raise ValueError('Collision definition conflict') from exc
                if previous!=json.loads(canonical):
                    raise ValueError('Collision definition conflict')
            else:
                self.db.execute('INSERT INTO metadata(key,value) VALUES(?,?)',(key,canonical))
            self.db.execute('RELEASE SAVEPOINT '+savepoint)
        except Exception:
            self.db.execute('ROLLBACK TO SAVEPOINT '+savepoint)
            self.db.execute('RELEASE SAVEPOINT '+savepoint)
            raise
        self.db.commit()
        return result

    def _validate_map_authority_lease_payload(self, payload):
        """Validate an explicit Central lease record, not current authority."""
        import math
        if not isinstance(payload, dict) or set(payload) != {
            'lease_version', 'map_id', 'node_id', 'lease_id',
            'issued_at', 'expires_at',
        }:
            raise ValueError('Invalid Map authority lease fields')
        if type(payload['lease_version']) is not int or payload['lease_version'] != 1:
            raise ValueError('Unsupported Map authority lease version')
        for name in ('map_id', 'node_id', 'lease_id'):
            if not isinstance(payload[name], str) or not payload[name].strip():
                raise ValueError('Invalid Map authority lease ' + name)
        for name in ('issued_at', 'expires_at'):
            value = payload[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError('Invalid Map authority lease ' + name)
        if payload['expires_at'] <= payload['issued_at']:
            raise ValueError('Invalid Map authority lease lifetime')
        return True

    def _load_map_authority_lease(self, map_id):
        """Read the stored lease; never treat storage as a trusted grant."""
        if not isinstance(map_id, str) or not map_id:
            raise ValueError('Map authority lease unavailable')
        record = self.db.execute(
            'SELECT value FROM metadata WHERE key=?',
            ('authority:lease:map:' + map_id,),
        ).fetchone()
        if record is None:
            raise ValueError('Map authority lease unavailable')
        try:
            payload = json.loads(record['value'])
            self._validate_map_authority_lease_payload(payload)
            if payload['map_id'] != map_id:
                raise ValueError('Map mismatch')
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError('Invalid stored Map authority lease') from exc
        return payload

    def _commit_map_authority_lease(self, payload, authority='central'):
        """Store one immutable Map lease with idempotent Central-only commit."""
        if authority != 'central':
            raise ValueError('Central authority required')
        self._validate_map_authority_lease_payload(payload)
        map_id = payload['map_id']
        if not self.db.execute('SELECT 1 FROM maps WHERE map_id=?', (map_id,)).fetchone():
            raise ValueError('Map not found')
        canonical = json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False)
        key = 'authority:lease:map:' + map_id
        self.db.execute('SAVEPOINT node001a_lease_commit')
        try:
            existing = self.db.execute('SELECT value FROM metadata WHERE key=?', (key,)).fetchone()
            if existing is not None:
                try:
                    previous = json.loads(existing['value'])
                except (TypeError, ValueError) as exc:
                    raise ValueError('Map authority lease conflict') from exc
                if previous != json.loads(canonical):
                    raise ValueError('Map authority lease conflict')
            else:
                self.db.execute('INSERT INTO metadata(key,value) VALUES(?,?)', (key, canonical))
            self.db.execute('RELEASE SAVEPOINT node001a_lease_commit')
        except Exception:
            self.db.execute('ROLLBACK TO SAVEPOINT node001a_lease_commit')
            self.db.execute('RELEASE SAVEPOINT node001a_lease_commit')
            raise
        self.db.commit()
        return {'map_id': map_id, 'lease_id': payload['lease_id'], 'status': 'COMMITTED'}

    def _validate_map_authority_epoch_payload(self, payload):
        """Validate an immutable epoch record; this is not an authority grant."""
        if not isinstance(payload, dict) or set(payload) != {
            'record_version', 'map_id', 'region_epoch',
            'authority_version', 'node_id', 'lease_id',
        }:
            raise ValueError('Invalid Map authority epoch fields')
        for field in ('record_version', 'region_epoch', 'authority_version'):
            value = payload[field]
            if type(value) is not int or value <= 0:
                raise ValueError('Invalid Map authority epoch ' + field)
        if payload['record_version'] != 1:
            raise ValueError('Unsupported Map authority epoch record version')
        for field in ('map_id', 'node_id', 'lease_id'):
            if not isinstance(payload[field], str) or not payload[field].strip():
                raise ValueError('Invalid Map authority epoch ' + field)
        return True

    def _load_map_authority_epoch(self, map_id):
        """Load the persisted record without granting Node gameplay rights."""
        if not isinstance(map_id, str) or not map_id:
            raise ValueError('Map authority epoch unavailable')
        record = self.db.execute(
            'SELECT value FROM metadata WHERE key=?',
            ('authority:epoch:map:' + map_id,),
        ).fetchone()
        if record is None:
            raise ValueError('Map authority epoch unavailable')
        try:
            payload = json.loads(record['value'])
            self._validate_map_authority_epoch_payload(payload)
            if payload['map_id'] != map_id:
                raise ValueError('Map ID mismatch')
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError('Invalid stored Map authority epoch') from exc
        return payload

    def _commit_map_authority_epoch(self, payload, authority='central'):
        """Central-only immutable v1 record, idempotent and conflict-safe.

        NODE-002A does not advance epochs or promote Nodes. Such transitions
        require separate fencing and conditional current-head semantics.
        """
        if authority != 'central':
            raise ValueError('Central authority required')
        self._validate_map_authority_epoch_payload(payload)
        map_id = payload['map_id']
        if not self.db.execute('SELECT 1 FROM maps WHERE map_id=?', (map_id,)).fetchone():
            raise ValueError('Map not found')
        canonical = json.dumps(payload, sort_keys=True, separators=(',', ':'), allow_nan=False)
        key = 'authority:epoch:map:' + map_id
        self.db.execute('SAVEPOINT node002a_epoch_commit')
        try:
            previous_row = self.db.execute(
                'SELECT value FROM metadata WHERE key=?', (key,),
            ).fetchone()
            if previous_row is not None:
                try:
                    previous = json.loads(previous_row['value'])
                except (ValueError, TypeError) as exc:
                    raise ValueError('Map authority epoch conflict') from exc
                if previous != json.loads(canonical):
                    raise ValueError('Map authority epoch conflict')
            else:
                self.db.execute('INSERT INTO metadata(key,value) VALUES(?,?)', (key, canonical))
            self.db.execute('RELEASE SAVEPOINT node002a_epoch_commit')
        except Exception:
            self.db.execute('ROLLBACK TO SAVEPOINT node002a_epoch_commit')
            self.db.execute('RELEASE SAVEPOINT node002a_epoch_commit')
            raise
        self.db.commit()
        return {'map_id': map_id, 'region_epoch': payload['region_epoch'],
                'authority_version': payload['authority_version'], 'status': 'COMMITTED'}

    def _gameplay_authority_commit_readiness(self, map_id, node_id, lease_id,
                                             region_epoch, authority_version, now):
        """Read-only NODE-002C prerequisite check, never a gameplay commit grant.

        Immutable NODE-001/002 records do not constitute a trusted current
        head. No epoch transition, Node promotion or atomic commit is wired.
        """
        result = self._validate_map_authority_fencing(
            map_id=map_id, node_id=node_id, lease_id=lease_id,
            region_epoch=region_epoch, authority_version=authority_version,
            now=now,
        )
        return {
            'map_id': result['map_id'],
            'node_id': result['node_id'],
            'lease_id': result['lease_id'],
            'region_epoch': result['region_epoch'],
            'authority_version': result['authority_version'],
            'authorized': False,
            'missing': ['trusted_current_head', 'atomic_commit_fencing'],
        }

    def _validate_map_authority_fencing(self, map_id, node_id, lease_id,
                                        region_epoch, authority_version, now):
        """Read-only equality/time fencing, never a gameplay authority grant.

        Immutable NODE-002A records do not prove a trusted current head.
        NODE-002C must add conditional current-head checks at gameplay commit.
        """
        import math
        if (not isinstance(map_id, str) or not map_id
                or not isinstance(node_id, str) or not node_id
                or not isinstance(lease_id, str) or not lease_id
                or type(region_epoch) is not int or region_epoch <= 0
                or type(authority_version) is not int or authority_version <= 0
                or isinstance(now, bool) or not isinstance(now, (int, float))
                or not math.isfinite(now)):
            raise ValueError('Map authority fencing rejected')
        # Missing authoritative records must fail closed, never fall back to
        # request-provided identity or version values.
        lease = self._load_map_authority_lease(map_id)
        epoch = self._load_map_authority_epoch(map_id)
        if (lease['map_id'] != map_id or epoch['map_id'] != map_id
                or lease['node_id'] != epoch['node_id']
                or lease['lease_id'] != epoch['lease_id']
                or node_id != lease['node_id']
                or lease_id != lease['lease_id']
                or region_epoch != epoch['region_epoch']
                or authority_version != epoch['authority_version']
                or not (lease['issued_at'] <= now < lease['expires_at'])):
            raise ValueError('Map authority fencing rejected')
        return {
            'map_id': map_id,
            'node_id': node_id,
            'lease_id': lease_id,
            'region_epoch': region_epoch,
            'authority_version': authority_version,
            'authorized': False,
            'missing': ['trusted_current_authority', 'gameplay_commit_fencing'],
        }

    def _validate_current_map_authority_lease(self, map_id, node_id, lease_id, now):
        """Read-only lease identity/time validation, not a gameplay grant.

        A matching, unexpired stored lease is necessary but insufficient:
        trusted NODE-002 epoch fencing and current authority are not wired.
        """
        import math
        if isinstance(now,bool) or not isinstance(now,(int,float)) or not math.isfinite(now):
            raise ValueError('Map authority lease rejected')
        if (not isinstance(node_id,str) or not node_id
                or not isinstance(lease_id,str) or not lease_id):
            raise ValueError('Map authority lease rejected')
        payload=self._load_map_authority_lease(map_id)
        if (payload['node_id']!=node_id
                or payload['lease_id']!=lease_id
                or not payload['issued_at']<=now<payload['expires_at']):
            raise ValueError('Map authority lease rejected')
        return {
            'map_id':map_id,
            'node_id':node_id,
            'lease_id':lease_id,
            'authorized':False,
            'missing':['epoch_fencing','trusted_central_authority'],
        }

    def _map_authority_lease_readiness(self, map_id, now):
        """Fail closed: time validity alone cannot establish trusted authority."""
        import math
        if isinstance(now, bool) or not isinstance(now, (int, float)) or not math.isfinite(now):
            raise ValueError('Invalid lease evaluation time')
        payload = self._load_map_authority_lease(map_id)
        return {
            'map_id': map_id,
            'lease_id': payload['lease_id'],
            'ready': False,
            'expired': now >= payload['expires_at'],
            'missing': ['trusted_central_authority', 'epoch_fencing'],
        }

    def _load_authoritative_map_terrain(self, map_id):
        row=self.db.execute(
            'SELECT value FROM metadata WHERE key=?',
            ('terrain:map:'+map_id,),
        ).fetchone()
        if row is None:
            raise ValueError('Authoritative terrain unavailable')
        try:
            payload=json.loads(row['value'])
        except (TypeError,ValueError) as exc:
            raise ValueError('Invalid committed terrain contract') from exc
        if not isinstance(payload,dict) or payload.get('map_id')!=map_id:
            raise ValueError('Invalid committed terrain contract')
        from .terrain_collision import _terrain
        try:
            _terrain(payload)
        except (TypeError,ValueError) as exc:
            raise ValueError('Invalid committed terrain contract') from exc
        return payload

    def _commit_authoritative_map_terrain(self, map_id, payload, authority='central'):
        if authority!='central':
            raise ValueError('Central authority required')
        if not isinstance(map_id,str) or not map_id:
            raise ValueError('Map not found')
        if not self.db.execute('SELECT 1 FROM maps WHERE map_id=?',(map_id,)).fetchone():
            raise ValueError('Map not found')
        if not isinstance(payload,dict) or payload.get('map_id')!=map_id:
            raise ValueError('Terrain Map mismatch')
        from .terrain_collision import _terrain
        _terrain(payload)
        if set(payload)!={'terrain_version','map_id','bounds','heightfield','walkable'}:
            raise ValueError('Invalid terrain contract fields')
        bounds=payload['bounds']
        if tuple(bounds)!=(-256.0,-256.0,256.0,256.0):
            raise ValueError('Unsupported Map terrain bounds')
        canonical=json.dumps(payload,sort_keys=True,separators=(',',':'),allow_nan=False)
        key='terrain:map:'+map_id
        receipt={
            'map_id':map_id,
            'terrain_version':1,
            'status':'COMMITTED',
        }
        self.db.execute('SAVEPOINT terrain_contract_commit')
        try:
            existing=self.db.execute(
                'SELECT value FROM metadata WHERE key=?',(key,),
            ).fetchone()
            if existing is not None:
                if json.loads(existing['value'])!=json.loads(canonical):
                    raise ValueError('Terrain contract conflict')
            else:
                self.db.execute(
                    'INSERT INTO metadata(key,value) VALUES(?,?)',(key,canonical),
                )
            self.db.execute('RELEASE SAVEPOINT terrain_contract_commit')
        except Exception:
            self.db.execute('ROLLBACK TO SAVEPOINT terrain_contract_commit')
            self.db.execute('RELEASE SAVEPOINT terrain_contract_commit')
            raise
        self.db.commit()
        return receipt

    def _transition_map_lifecycle(self, map_id, target_status, authority='central'):
        if authority!='central':
            raise ValueError('Central authority required')
        if target_status not in ('READY','DORMANT','SUSPENDED'):
            raise ValueError('Invalid Map lifecycle transition')
        row=self.db.execute(
            'SELECT status FROM maps WHERE map_id=?',
            (map_id,),
        ).fetchone()
        if not row:
            raise ValueError('Map not found')
        current=row['status']
        if current==target_status:
            return {
                'map_id':map_id,
                'previous_status':current,
                'status':current,
                'authority':'central',
            }
        if current=='SUSPENDED':
            if target_status=='READY':
                raise ValueError('Suspended Map requires manual recovery')
            raise ValueError('Invalid Map lifecycle transition')
        allowed={
            'READY':{'DORMANT','SUSPENDED'},
            'DORMANT':{'READY','SUSPENDED'},
        }
        if target_status not in allowed.get(current,set()):
            raise ValueError('Invalid Map lifecycle transition')
        if current=='READY' and target_status=='DORMANT':
            if self.db.execute(
                'SELECT 1 FROM players p JOIN sessions s ON s.owner=p.id WHERE p.map_id=? AND s.online=1 LIMIT 1',
                (map_id,),
            ).fetchone():
                raise ValueError('Map has online players')
            if self.db.execute(
                "SELECT 1 FROM map_expansion_operations WHERE source_map_id=? AND status IN ('RECEIVED','PENDING') LIMIT 1",
                (map_id,),
            ).fetchone():
                raise ValueError('Map has pending expansion operations')
            prepared=False
            for metadata in self.db.execute(
                "SELECT value FROM metadata WHERE key LIKE 'handoff:%'"
            ).fetchall():
                try:
                    contract=json.loads(metadata['value'])
                except Exception:
                    continue
                if (
                    contract.get('status')=='PREPARED'
                    and (
                        contract.get('source_map_id')==map_id
                        or contract.get('destination_map_id')==map_id
                    )
                ):
                    prepared=True
                    break
            if prepared:
                raise ValueError('Map has prepared handoffs')
        self.db.execute(
            'UPDATE maps SET status=? WHERE map_id=?',
            (target_status,map_id),
        )
        self.db.commit()
        return {
            'map_id':map_id,
            'previous_status':current,
            'status':target_status,
            'authority':'central',
        }

    def _select_new_player_spawn_map(self):
        active=self.db.execute(
            "SELECT DISTINCT m.world_x,m.world_y FROM players p JOIN sessions s ON s.owner=p.id JOIN maps m ON m.map_id=p.map_id WHERE s.online=1 AND m.status='READY'"
        ).fetchall()
        if not active:
            bootstrap=self.db.execute(
                "SELECT world_x,world_y FROM maps WHERE world_x=0 AND world_y=0 AND status='READY'"
            ).fetchone()
            if bootstrap:
                active=[bootstrap]
        if not active:
            raise ValueError('No eligible spawn Map')
        candidates=self.db.execute(
            "SELECT m.map_id,m.world_x,m.world_y,COUNT(p.id) AS population FROM maps m LEFT JOIN players p ON p.map_id=m.map_id WHERE m.status='READY' AND m.spawn_enabled=1 GROUP BY m.map_id,m.world_x,m.world_y ORDER BY population,m.world_x,m.world_y,m.map_id"
        ).fetchall()
        for candidate in candidates:
            if any(
                abs(candidate['world_x']-anchor['world_x'])
                +abs(candidate['world_y']-anchor['world_y'])<=10
                for anchor in active
            ):
                return candidate['map_id']
        raise ValueError('No eligible spawn Map')

    def _ensure_actor(self, pid):
        self.db.execute('INSERT OR IGNORE INTO sessions(owner) VALUES(?)', (pid,))
        self.db.execute('INSERT OR IGNORE INTO actors(owner) VALUES(?)', (pid,))
        initial=self.db.execute('SELECT map_id FROM maps WHERE world_x=0 AND world_y=0').fetchone()
        if initial:self.db.execute('UPDATE players SET map_id=? WHERE id=? AND map_id IS NULL',(initial['map_id'],pid))
        self.db.execute('INSERT OR IGNORE INTO character_stats(owner) VALUES(?)', (pid,))
        self._ensure_energy(pid)

    def close(self):
        with self.lock: self.db.close()

    def _event(self, pid, message):
        self.db.execute('INSERT INTO events(owner,message,created) VALUES(?,?,?)', (pid,message,self.clock()))

    def _p(self, pid): return self.db.execute('SELECT * FROM players WHERE id=?',(pid,)).fetchone()
    def _actor(self, pid): return self.db.execute('SELECT * FROM actors WHERE owner=?',(pid,)).fetchone()
    def _combat(self, pid):
        return self.db.execute('SELECT * FROM combats WHERE done=0 AND (a=? OR b=?)',(pid,pid)).fetchone()
    def _weight(self, bag): return sum(RECIPES.get(k, {'weight':1})['weight'] * v for k,v in bag.items())
    def _bag(self, pid, bag): self.db.execute('UPDATE players SET bag=? WHERE id=?',(json.dumps(bag),pid))
    def _distance(self, a, b): return math.hypot(a['x']-b['x'],a['y']-b['y'])
    def _rearm_warp_after_move(self, player_id, map_id, x, y):
        key='warp_rearm:'+player_id
        row=self.db.execute(
            'SELECT value FROM metadata WHERE key=?',
            (key,),
        ).fetchone()
        if not row:
            return
        state=json.loads(row['value'])
        if state.get('armed') is not False or state.get('map_id')!=map_id:
            return
        arrival_x=state.get('arrival_x')
        arrival_y=state.get('arrival_y')
        radius=state.get('activation_radius')
        if (
            not isinstance(arrival_x,(int,float))
            or not isinstance(arrival_y,(int,float))
            or not isinstance(radius,(int,float))
        ):
            return
        if math.hypot(x-arrival_x,y-arrival_y)>radius:
            state['armed']=True
            self.db.execute(
                'UPDATE metadata SET value=? WHERE key=?',
                (
                    json.dumps(state,sort_keys=True,separators=(',',':')),
                    key,
                ),
            )

    def _validate_move_position(self, player, x, y):
        if not math.isfinite(x) or not math.isfinite(y):
            raise ValueError('Runtime returned invalid move position')
        dimensions=self.db.execute(
            'SELECT width,height FROM maps WHERE map_id=?',
            (player['map_id'],),
        ).fetchone()
        if not dimensions:
            raise ValueError('Current Map not found')
        half_width=dimensions['width']/2
        half_height=dimensions['height']/2
        if not (-half_width < x < half_width and -half_height < y < half_height):
            raise ValueError('Movement outside Map bounds')
        return x,y

    def _near(self, p, obj):
        if not obj or self._distance(p,obj)>INTERACT_RANGE: raise ValueError('Missing object or outside interaction range')
    def _cancel_craft(self, pid):
        n=self.db.execute("UPDATE jobs SET done=1 WHERE owner=? AND kind='craft' AND done=0",(pid,)).rowcount
        if n: self._event(pid,'Craft cancelled; no cost charged')
    def execute(self, token, action, args=None, request_id=None):
        if not isinstance(action,str) or (args is not None and not isinstance(args,dict)): raise ValueError('Invalid command')
        args=args or {}
        if request_id is not None and (not isinstance(request_id,str) or not 1<=len(request_id)<=128): raise ValueError('Invalid request ID')
        with self.lock:
            try:
                self._auth_limit(action,args,token)
                self.db.execute('BEGIN IMMEDIATE')
                if action in ACTIONS:
                    self._tick_energy(self.clock())
                    result=self._account_action(token,action,args)
                elif action in ('register','login','account_login','account_register','account_claim','account_status','password_forgot','password_reset','password_change','email_set','email_verify','key_prepare','handoff','handoff_claim','handoff_cancel'):
                    raise ValueError('Legacy authentication removed; use Login Key')
                else:
                    p=authenticated(self,token)
                    fingerprint=hashlib.sha256(json.dumps([action,args],sort_keys=True,allow_nan=False).encode()).hexdigest()
                    if request_id:
                        old=self.db.execute('SELECT * FROM receipt_v2 WHERE owner=? AND key=?',(p['id'],request_id)).fetchone()
                        if old:
                            if old['fingerprint']!=fingerprint: raise ValueError('Request ID reused with different payload')
                            self.db.commit(); return json.loads(old['response'])
                    self._tick_energy(self.clock())
                    p=self._p(p['id'])
                    result=self._act(p,action,args)
                    if request_id and action not in ('heartbeat','events','look','me','jobs','nearby','inspect','handoff','handoff_cancel'):
                        self.db.execute('INSERT INTO receipt_v2 VALUES(?,?,?,?)',(p['id'],request_id,fingerprint,json.dumps(result)))
                self.db.commit(); return result
            except sqlite3.IntegrityError:
                self.db.rollback(); raise ValueError('Name or request already exists') from None
            except Exception:
                self.db.rollback(); raise

    def _act(self, p, action, a):
        pid=p['id']; now=self.clock(); actor=self._actor(pid)
        if action=='worker_reward_claim':
            voucher=str(a.get('voucher',''))
            parts=voucher.split('.')
            if len(parts)!=2: raise ValueError('Invalid Worker reward voucher')
            part,signature=parts
            secret=os.environ.get('DIGIT_WORLD_WORKER_TICKET_SECRET','').encode('utf-8')
            if len(secret)<32: raise ValueError('Worker reward claim unavailable')
            expected=hmac.new(secret,part.encode('ascii'),hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected,signature): raise ValueError('Invalid Worker reward voucher')
            raw=base64.urlsafe_b64decode(part.encode('ascii')+b'='*((-len(part))%4))
            payload=json.loads(raw.decode('utf-8'))
            if payload.get('v')!=1 or payload.get('purpose')!='worker-reward-claim': raise ValueError('Invalid Worker reward voucher')
            if payload.get('player_id')!=pid: raise ValueError('Worker reward identity mismatch')
            if int(payload.get('exp',0))<=int(now): raise ValueError('Worker reward voucher expired')
            items=payload.get('items')
            if not isinstance(items,list) or len(items)>10000: raise ValueError('Invalid Worker reward items')
            claimed=0; work_ids=[]
            for item in items:
                work_id=str(item.get('work_id','')); amount=item.get('amount')
                if not work_id or len(work_id)>256 or type(amount) is not int or amount<=0: raise ValueError('Invalid Worker reward item')
                inserted=self.db.execute(
                    'INSERT OR IGNORE INTO worker_reward_receipts(work_id,player_id,amount,applied_at) VALUES(?,?,?,?)',
                    (work_id,pid,amount,now),
                )
                if inserted.rowcount==1:
                    self.db.execute('UPDATE players SET soul=soul+? WHERE id=?',(amount,pid)); claimed+=amount
                work_ids.append(work_id)
            balance=self.db.execute('SELECT soul FROM players WHERE id=?',(pid,)).fetchone()[0]
            ack_payload={
                'v':1,
                'purpose':'worker-reward-settlement',
                'player_id':pid,
                'items':items,
                'iat':int(now),
                'exp':int(now)+120,
            }
            ack_raw=json.dumps(ack_payload,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
            ack_part=base64.urlsafe_b64encode(ack_raw).rstrip(b'=').decode('ascii')
            ack_sig=hmac.new(secret,ack_part.encode('ascii'),hashlib.sha256).hexdigest()
            return {'claimed':claimed,'balance':balance,'work_ids':work_ids,'settlement_ack':ack_part+'.'+ack_sig}
        if action=='events':
            cursor=int(a.get('after',0))
            rows=self.db.execute('SELECT seq,message,created,kind,data FROM events WHERE owner=? AND seq>? ORDER BY seq LIMIT 100',(pid,cursor)).fetchall()
            return {'events':[dict(r, data=json.loads(r['data'] or '{}')) for r in rows]}
        if action=='me':
            bag=json.loads(p['bag']); s=self.db.execute('SELECT * FROM sessions WHERE owner=?',(pid,)).fetchone()
            stats=self.db.execute('SELECT intelligence,constitution,agility,precision FROM character_stats WHERE owner=?',(pid,)).fetchone()
            current_map=self.db.execute(
                'SELECT world_x,world_y,template_id,asset_set_id,width,height,status,spawn_enabled,generation_version FROM maps WHERE map_id=?',
                (p['map_id'],),
            ).fetchone()
            warps=self.db.execute(
                "SELECT direction,local_x,local_y,arrival_x,arrival_y,activation_radius,enabled FROM map_warps WHERE map_id=? ORDER BY CASE direction WHEN 'north' THEN 1 WHEN 'east' THEN 2 WHEN 'south' THEN 3 WHEN 'west' THEN 4 END",
                (p['map_id'],),
            ).fetchall()
            proximity_candidates=[]
            for row in warps:
                if not row['enabled']:
                    continue
                distance=math.hypot(p['x']-row['local_x'],p['y']-row['local_y'])
                if distance<=row['activation_radius']:
                    proximity_candidates.append((distance,row))
            if proximity_candidates:
                distance,nearest_warp=min(
                    proximity_candidates,
                    key=lambda candidate: candidate[0],
                )
                offsets={'north':(0,1),'east':(1,0),'south':(0,-1),'west':(-1,0)}
                offset_x,offset_y=offsets[nearest_warp['direction']]
                destination_x=current_map['world_x']+offset_x
                destination_y=current_map['world_y']+offset_y
                destination_row=self.db.execute(
                    'SELECT map_id,template_id,asset_set_id,status FROM maps WHERE world_x=? AND world_y=?',
                    (destination_x,destination_y),
                ).fetchone()
                if destination_row:
                    destination={
                        'state':'existing',
                        'world_x':destination_x,
                        'world_y':destination_y,
                        'map_id':destination_row['map_id'],
                        'template_id':destination_row['template_id'],
                        'asset_set_id':destination_row['asset_set_id'],
                        'status':destination_row['status'],
                    }
                else:
                    destination={
                        'state':'undiscovered',
                        'world_x':destination_x,
                        'world_y':destination_y,
                        'map_id':None,
                        'expansion_quote':{
                            'cost':100,
                            'currency':'digitsoul',
                            'ruleset_version':'map_expansion_v1',
                            'world_x':destination_x,
                            'world_y':destination_y,
                            'balance':p['soul'],
                            'affordable':p['soul']>=100,
                        },
                    }
                warp_proximity={
                    'in_range':True,
                    'warp':{
                        'direction':nearest_warp['direction'],
                        'distance':round(distance,6),
                        'activation_radius':nearest_warp['activation_radius'],
                        'enabled':True,
                        'destination':destination,
                    },
                }
            else:
                warp_proximity={'in_range':False,'warp':None}
            map_data={
                'world_x':current_map['world_x'],
                'world_y':current_map['world_y'],
                'template_id':current_map['template_id'],
                'asset_set_id':current_map['asset_set_id'],
                'width':current_map['width'],
                'height':current_map['height'],
                'status':current_map['status'],
                'spawn_enabled':bool(current_map['spawn_enabled']),
                'generation_version':current_map['generation_version'],
                'asset_manifest':self._resolve_map_asset_manifest(p['map_id']),
                'warps':[{
                    'direction':row['direction'],
                    'local_x':row['local_x'],
                    'local_y':row['local_y'],
                    'arrival_x':row['arrival_x'],
                    'arrival_y':row['arrival_y'],
                    'activation_radius':row['activation_radius'],
                    'enabled':bool(row['enabled']),
                } for row in warps],
            }
            return {k:p[k] for k in ('id','name','x','y','soul','appearance_id','map_id')} | {'bag':bag,'base_stats':dict(stats),'map':map_data,'warp_proximity':warp_proximity,'weight':self._weight(bag),'capacity':CAPACITY,'online':bool(s['online']),'logout_at':s['logout_at'],'hp':actor['hp'],'stamina':round(actor['stamina'],2),'state':actor['state'],'equipped':actor['equipped'],'weapons':[dict(r) for r in self.db.execute('SELECT id,kind,durability,seq FROM weapons WHERE owner=? ORDER BY seq,id',(pid,))],'combat':dict(self._combat(pid)) if self._combat(pid) else None,**self._energy_status(pid),'last_combat':self._last_combat(pid)}
        if action in ('say','nearby','inspect'):return self._social_command(p,action,a)
        if action=='look':
            rows=self.db.execute(
                'SELECT p.id,p.name,p.x,p.y,p.appearance_id,a.state AS actor_state,a.facing AS actor_facing '
                'FROM players p '
                'JOIN sessions s ON p.id=s.owner '
                'LEFT JOIN actors a ON p.id=a.owner '
                    'WHERE s.online=1 AND p.map_id=?'
                ,(p['map_id'],),
            )
            players=[
                {
                    'id':r['id'],
                    'name':r['name'],
                    'x':r['x'],
                    'y':r['y'],
                    'appearance_id':r['appearance_id'],
                    'form':self._vital(r['id'])['form'],
                    'state':r['actor_state'] or 'idle',
                    'facing':float(r['actor_facing'] or 0.0),
                }
                for r in rows
                if self._distance(p,r)<=30
            ]
            return {'players':players,'objects':[dict(r) for r in self.db.execute('SELECT id,kind,x,y,progress,map_id FROM objects WHERE map_id=?',(p['map_id'],)) if self._distance(p,r)<=30]+self._resource_objects(p,30),'drops':[dict(r) for r in self.db.execute('SELECT id,item,qty,x,y,map_id FROM drops WHERE map_id=?',(p['map_id'],)) if self._distance(p,r)<=30]}
        s=self.db.execute('SELECT * FROM sessions WHERE owner=?',(pid,)).fetchone()
        if not s['online']: raise ValueError('Login required')
        if action=='heartbeat':
            self.db.execute('UPDATE sessions SET last_seen=? WHERE owner=?',(now,pid)); return {'online':True}
        if action=='logout':
            self._cancel_craft(pid)
            self.db.execute('UPDATE sessions SET logout_requested=1,logout_at=? WHERE owner=?',(now+LOGOUT_DELAY,pid))
            self._event(pid,'Logout countdown started (5 seconds)')
            return {'logout_at':now+LOGOUT_DELAY}
        if action=='resume':
            self.db.execute('UPDATE sessions SET logout_requested=0,logout_at=NULL,last_seen=? WHERE owner=?',(now,pid)); return {'logout_cancelled':True}
        if s['logout_requested']: raise ValueError('Logout pending; use resume to cancel')
        combat=self._combat(pid)
        if action=='commit_warp_handoff':
            if set(a)!={'operation_id'}:
                raise ValueError('commit_warp_handoff requires operation_id')
            operation_id=a['operation_id']
            if (
                not isinstance(operation_id,str)
                or not 1<=len(operation_id)<=128
            ):
                raise ValueError('Invalid Warp operation ID')
            metadata_key='handoff:'+operation_id
            row=self.db.execute(
                'SELECT value FROM metadata WHERE key=?',
                (metadata_key,),
            ).fetchone()
            if not row:
                raise ValueError('Prepared handoff not found')
            contract=json.loads(row['value'])
            if contract.get('status')=='COMMITTED':
                return contract
            if contract.get('status')!='PREPARED':
                raise ValueError('Prepared handoff not found')
            if p['map_id']!=contract.get('source_map_id'):
                raise ValueError('Handoff source Map mismatch')
            if combat:
                raise ValueError('Handoff is disabled during Combat')
            if actor['resolved']:
                raise ValueError('Handoff is disabled during post-defeat resolution')
            destination=self.db.execute(
                'SELECT status FROM maps WHERE map_id=?',
                (contract.get('destination_map_id'),),
            ).fetchone()
            if not destination or destination['status']!='READY':
                raise ValueError('Destination Map is not READY')
            arrival_x=contract.get('arrival_x')
            arrival_y=contract.get('arrival_y')
            if (
                not isinstance(arrival_x,(int,float))
                or not isinstance(arrival_y,(int,float))
                or not math.isfinite(arrival_x)
                or not math.isfinite(arrival_y)
            ):
                raise ValueError('Invalid handoff arrival position')
            committed={
                'operation_id':operation_id,
                'status':'COMMITTED',
                'source_map_id':contract['source_map_id'],
                'destination_map_id':contract['destination_map_id'],
                'direction':contract['direction'],
                'arrival_x':float(arrival_x),
                'arrival_y':float(arrival_y),
            }
            self.db.execute(
                'UPDATE players SET map_id=?,x=?,y=? WHERE id=? AND map_id=?',
                (
                    contract['destination_map_id'],arrival_x,arrival_y,
                    pid,contract['source_map_id'],
                ),
            )
            if self.db.execute('SELECT changes()').fetchone()[0]!=1:
                raise ValueError('Handoff source Map mismatch')
            self.db.execute(
                "UPDATE actors SET state='idle',until_at=0,move_after=0 WHERE owner=?",
                (pid,),
            )
            try:
                self.db.execute(
                    'UPDATE metadata SET value=? WHERE key=?',
                    (
                        json.dumps(committed,sort_keys=True,separators=(',',':')),
                        metadata_key,
                    ),
                )
                rearm_state={
                    'armed':False,
                    'map_id':contract['destination_map_id'],
                    'operation_id':operation_id,
                    'arrival_x':float(arrival_x),
                    'arrival_y':float(arrival_y),
                    'activation_radius':3.0,
                }
                self.db.execute(
                    'INSERT INTO metadata(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                    (
                        'warp_rearm:'+pid,
                        json.dumps(rearm_state,sort_keys=True,separators=(',',':')),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise RuntimeError(str(exc)) from exc
            return committed
        if action=='use_warp':
            rearm_row=self.db.execute(
                'SELECT value FROM metadata WHERE key=?',
                ('warp_rearm:'+pid,),
            ).fetchone()
            if rearm_row:
                rearm_state=json.loads(rearm_row['value'])
                if (
                    rearm_state.get('armed') is False
                    and rearm_state.get('map_id')==p['map_id']
                ):
                    raise ValueError('Warp is disarmed until exit')
            if set(a)!={'operation_id','direction'}:
                raise ValueError('use_warp requires operation_id and direction')
            operation_id=a['operation_id']
            direction=a['direction']
            if (
                not isinstance(operation_id,str)
                or not 1<=len(operation_id)<=128
            ):
                raise ValueError('Invalid Warp operation ID')
            if direction not in ('north','east','south','west'):
                raise ValueError('Invalid Warp direction')
            if combat:
                raise ValueError('Warp is disabled during Combat')
            if actor['resolved']:
                raise ValueError('Warp is disabled during post-defeat resolution')
            warp=self.db.execute(
                'SELECT direction,local_x,local_y,arrival_x,arrival_y,activation_radius,enabled FROM map_warps WHERE map_id=? AND direction=?',
                (p['map_id'],direction),
            ).fetchone()
            if not warp or not warp['enabled']:
                raise ValueError('Warp is unavailable')
            distance=math.hypot(p['x']-warp['local_x'],p['y']-warp['local_y'])
            if distance>warp['activation_radius']:
                active=self.db.execute(
                    'SELECT direction,local_x,local_y,activation_radius FROM map_warps WHERE map_id=? AND enabled=1',
                    (p['map_id'],),
                ).fetchall()
                if any(
                    math.hypot(p['x']-row['local_x'],p['y']-row['local_y'])
                    <=row['activation_radius']
                    for row in active
                ):
                    raise ValueError('Requested Warp is not in range')
                raise ValueError('Warp is outside activation radius')
            source=self.db.execute(
                'SELECT world_x,world_y FROM maps WHERE map_id=?',
                (p['map_id'],),
            ).fetchone()
            if not source:
                raise ValueError('Current Map not found')
            offsets={'north':(0,1),'east':(1,0),'south':(0,-1),'west':(-1,0)}
            offset_x,offset_y=offsets[direction]
            destination=self.db.execute(
                'SELECT map_id,status FROM maps WHERE world_x=? AND world_y=?',
                (source['world_x']+offset_x,source['world_y']+offset_y),
            ).fetchone()
            if not destination:
                raise ValueError('Destination Map is undiscovered')
            if destination['status']!='READY':
                raise ValueError('Destination Map is not READY')
            result={
                'operation_id':operation_id,
                'status':'PREPARED',
                'source_map_id':p['map_id'],
                'destination_map_id':destination['map_id'],
                'direction':direction,
                'arrival_x':warp['arrival_x'],
                'arrival_y':warp['arrival_y'],
            }
            self.db.execute(
                'INSERT INTO metadata(key,value) VALUES(?,?)',
                ('handoff:'+operation_id,json.dumps(result,sort_keys=True,separators=(',',':'))),
            )
            return result
        if action in ('charge','aid','autocharge'): return self._energy_command(p,action,a)
        if self._vital(pid)['form']=='fireball' and action not in ('jobs','claim','cancel','node_job','node_submit'):
            raise ValueError('Fireball cannot move, fight, work or pick up items; use charge or receive aid')
        if action=='flee':
            if not combat: raise ValueError('Not in combat')
            self.db.execute("UPDATE actors SET flee=1,retreat_reason='player_requested' WHERE owner=?",(pid,))
            self._telemetry([pid],'retreat_requested',{'player':pid,'reason':'player_requested'},combat['id'])
            return {'flee':True}
        if action=='surrender':
            if not combat: raise ValueError('Not in combat')
            other=combat['b'] if combat['a']==pid else combat['a']
            self._finish(combat,'surrender',other,pid); return {'outcome':'surrender'}
        if action=='lock':
            target=self._p(str(a['player_id']))
            if not target or target['id']==pid: raise ValueError('Invalid target')
            if self._vital(target['id'])['form']=='fireball': raise ValueError('Fireball cannot be targeted')
            ts=self.db.execute('SELECT * FROM sessions WHERE owner=?',(target['id'],)).fetchone()
            if not ts['online'] or ts['logout_requested']: raise ValueError('Target is offline or logging out')
            if combat or self._combat(target['id']): raise ValueError('One participant is already in combat')
            if self._actor(target['id'])['protect_until']>now: raise ValueError('Target has temporary protection')
            if self._distance(p,target)>LOCK_RANGE: raise ValueError('Outside lock range')
            cid=secrets.token_hex(8)
            self.db.execute('INSERT INTO combats(id,a,b,started) VALUES(?,?,?,?)',(cid,pid,target['id'],now))
            for who in (pid,target['id']):
                self._cancel_craft(who)
                self.db.execute("UPDATE actors SET state='idle',until_at=0,flee=0,retreat_reason=NULL,decision_seq=0,protect_until=0 WHERE owner=?",(who,))
            self._telemetry([pid,target['id']],'combat_start',{'initiator':pid,'defender':target['id'],'mode':'auto'},cid)
            log.info('combat_start combat=%s initiator=%s defender=%s',cid,pid,target['id'])
            return {'combat_id':cid,'initiator':pid,'defender':target['id']}
        if action=='equip':
            if actor['state']!='idle': raise ValueError('Wait for current action to finish')
            w=self.db.execute('SELECT * FROM weapons WHERE id=? AND owner=? AND durability>0',(a['weapon_id'],pid)).fetchone()
            if not w: raise ValueError('Usable carried weapon required')
            self.db.execute('UPDATE actors SET equipped=? WHERE owner=?',(w['id'],pid))
            self._telemetry([pid],'equipment_changed',{'player':pid,'previous':actor['equipped'],'equipped':w['id'],'reason':'player_requested','durability':w['durability']})
            return {'equipped':w['id']}
        if action=='move':
            if combat: raise ValueError('CLI combat movement is automatic; use flee or surrender')
            if now<actor['move_after']: raise ValueError('Movement cooldown (0.2 seconds)')
            dx,dy=float(a['dx']),float(a['dy'])
            if not math.isfinite(dx) or not math.isfinite(dy) or math.hypot(dx,dy)>5: raise ValueError('Finite move <=5 units required')
            if USE_REGION_RUNTIME:

                result = self.runtime.move(
                    player_id=pid,
                    x=p['x'],
                    y=p['y'],
                    dx=dx,
                    dy=dy,
                )

                if not result['approved']:
                    raise ValueError(
                        'Runtime rejected move'
                    )

                nx = result['new_x']
                ny = result['new_y']
                nx,ny = self._validate_move_position(p,nx,ny)

                self.db.execute(
                    'UPDATE players SET x=?,y=? WHERE id=?',
                    (
                        nx,
                        ny,
                        pid,
                    )
                )

                self.db.execute(
                    "UPDATE actors SET move_after=?,state='moving',until_at=? WHERE owner=?",
                    (
                        now+.2,
                        now+.2,
                        pid,
                    )
                )
                self._rearm_warp_after_move(pid,p['map_id'],nx,ny)

                return {
                    'x': nx,
                    'y': ny,
                }

            nx,ny = self._validate_move_position(p,p['x']+dx,p['y']+dy)
            self.db.execute('UPDATE players SET x=?,y=? WHERE id=?',(nx,ny,pid))
            self.db.execute("UPDATE actors SET move_after=?,state='moving',until_at=? WHERE owner=?",(now+.2,now+.2,pid))
            self._rearm_warp_after_move(pid,p['map_id'],nx,ny)
            return {'x':nx,'y':ny}
        if action=='resource_inspect':
            if set(a)!={'object_id'}:
                raise ValueError('resource_inspect requires object_id')
            return self._resource_inspect(
                p,
                str(a['object_id']),
            )
        if action=='harvest':
            if set(a)!={'object_id'}:
                raise ValueError('harvest requires object_id')
            return self._start_harvest(
                p,
                str(a['object_id']),
            )
        if action=='jobs':
            return {'jobs':[dict(r) for r in self.db.execute('SELECT id,kind,payload,ready FROM jobs WHERE owner=? AND done=0',(pid,))]}
        if action=='claim':
            j=self.db.execute("SELECT * FROM jobs WHERE id=? AND owner=? AND kind='craft'",(a['job_id'],pid)).fetchone()
            if not j: raise ValueError('Craft not found')
            return {'automatic':True,'completed_or_cancelled':bool(j['done']),'message':'No claim needed; server completes crafting automatically'}
        if action=='cancel':
            n=self.db.execute("UPDATE jobs SET done=1 WHERE id=? AND owner=? AND kind='craft' AND done=0",(a['job_id'],pid)).rowcount
            if not n: raise ValueError('Active craft not found')
            return {'cancelled':a['job_id']}
        if action in ('craft','place','build','dismantle','node_job','node_submit') and combat:
            raise ValueError('Work is disabled during Combat')
        bag=json.loads(p['bag'])
        if action=='node_job':
            if self.db.execute("SELECT 1 FROM jobs WHERE owner=? AND kind='compute' AND done=0",(pid,)).fetchone(): raise ValueError('Finish outstanding compute job first')
            jid=secrets.token_hex(8); payload={'challenge':secrets.token_hex(24),'iterations':10000}
            self.db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,0)',(jid,pid,'compute',json.dumps(payload),now)); return {'job_id':jid,**payload}
        if action=='node_submit':
            j=self.db.execute("SELECT * FROM jobs WHERE id=? AND owner=? AND kind='compute' AND done=0",(a['job_id'],pid)).fetchone()
            if not j: raise ValueError('Job missing or already claimed')
            if not secrets.compare_digest(compute(json.loads(j['payload'])),str(a['result'])): raise ValueError('Invalid compute result')
            self.db.execute('UPDATE jobs SET done=1 WHERE id=?',(j['id'],))
            self.db.execute('UPDATE players SET soul=soul+10 WHERE id=?',(pid,))
            log.info('demo_reward player=%s job=%s amount=10',pid,j['id']); return {'reward':10,'job_id':j['id']}
        if action=='craft':
            item=str(a.get('item','brick'))
            if item not in RECIPES: raise ValueError('Unknown recipe')
            if self.db.execute("SELECT 1 FROM jobs WHERE owner=? AND kind='craft' AND done=0",(pid,)).fetchone(): raise ValueError('One active craft allowed')
            recipe=RECIPES[item]
            if p['soul']<recipe['cost']: raise ValueError('Insufficient Soul Digit')
            jid=secrets.token_hex(8)
            self.db.execute('INSERT INTO jobs VALUES(?,?,?,?,?,0)',(jid,pid,'craft',json.dumps({'item':item}),now+recipe['seconds']))
            log.info('craft_start player=%s job=%s item=%s',pid,jid,item)
            return {'job_id':jid,'seconds':recipe['seconds'],'automatic':True}
        if action=='place':
            if a.get('kind','wall')!='wall': raise ValueError('Only wall supported')
            if self.db.execute('SELECT COUNT(*) FROM objects').fetchone()[0]>=1000: raise ValueError('Prototype object limit')
            oid=secrets.token_hex(8); self.db.execute("INSERT INTO objects(id,kind,x,y,progress,map_id) VALUES(?,'wall',?,?,0,?)",(oid,p['x'],p['y'],p['map_id']))
            return {'object_id':oid,'required_bricks':4}
        if action in ('build','dismantle'):
            o=self.db.execute('SELECT id,kind,x,y,progress,map_id FROM objects WHERE id=? AND map_id=?',(a['object_id'],p['map_id'])).fetchone(); self._near(p,o)
            marker='work:'+pid; last=self.db.execute('SELECT ready FROM jobs WHERE id=?',(marker,)).fetchone()
            if last and now<last['ready']: raise ValueError('Work step cooldown')
            if action=='build':
                if o['progress']>=4: raise ValueError('Already complete')
                if bag.get('brick',0)<1: raise ValueError('One brick required')
                bag['brick']-=1; self._bag(pid,bag); progress=o['progress']+1
            else:
                if o['progress']<=0: raise ValueError('No material to dismantle')
                progress=o['progress']-1
                if o['progress']%2==0: self.db.execute('INSERT INTO drops(id,item,qty,x,y,map_id) VALUES(?,?,?,?,?,?)',(secrets.token_hex(8),'brick',1,o['x'],o['y'],p['map_id']))
            self.db.execute("INSERT OR REPLACE INTO jobs VALUES(?,?,'work','{}',?,1)",(marker,pid,now+1))
            if action=='dismantle' and progress==0: self.db.execute('DELETE FROM objects WHERE id=?',(o['id'],))
            else: self.db.execute('UPDATE objects SET progress=? WHERE id=?',(progress,o['id']))
            return {'progress':progress,'usable':progress==4}
        if action in ('drop','pickup'):
            if combat: raise ValueError('Inventory ground transfers disabled during prototype Combat')
            if action=='drop':
                item=str(a['item']); qty=a.get('qty',1)
                if type(qty) is not int or qty<=0 or bag.get(item,0)<qty: raise ValueError('Invalid quantity')
                if item=='training_blade': raise ValueError('Weapon ground transfers are not implemented yet')
                bag[item]-=qty; self._bag(pid,bag); did=secrets.token_hex(8)
                self.db.execute('INSERT INTO drops(id,item,qty,x,y,map_id) VALUES(?,?,?,?,?,?)',(did,item,qty,p['x'],p['y'],p['map_id'])); return {'drop_id':did}
            d=self.db.execute('SELECT id,item,qty,x,y,map_id FROM drops WHERE id=? AND map_id=?',(a['drop_id'],p['map_id'])).fetchone()
            if not d: raise ValueError('Drop not found')
            self._near(p,d)
            if self._weight(bag)+RECIPES.get(d['item'],{'weight':1})['weight']*d['qty']>CAPACITY: raise ValueError('Weight limit exceeded')
            bag[d['item']]=bag.get(d['item'],0)+d['qty']; self._bag(pid,bag)
            if d['item']=='training_blade': self._add_weapon(pid)
            self.db.execute('DELETE FROM drops WHERE id=?',(d['id'],)); return {'item':d['item'],'qty':d['qty']}
        raise ValueError('Unknown action')

    def _last_combat(self,pid):
        c=self.db.execute('SELECT id,outcome,detail FROM combats WHERE done=1 AND (a=? OR b=?) ORDER BY started DESC,rowid DESC LIMIT 1',(pid,pid)).fetchone()
        if not c: return None
        detail=json.loads(c['detail'] or '{}')
        if not detail: detail={'outcome':c['outcome'],'legacy_record':True,'details_unavailable':True}
        return dict(c,detail=detail)

    def _add_weapon(self, pid):
        seq=self.db.execute('SELECT COALESCE(MAX(seq),0)+1 FROM weapons WHERE owner=?',(pid,)).fetchone()[0]
        wid=secrets.token_hex(8)
        self.db.execute('INSERT INTO weapons VALUES(?,?,?,?,?)',(wid,pid,'training_blade',WEAPON_DURABILITY,seq))
        self._weapon(pid)

    def tick(self):
        with self.lock:
            now=self.clock(); dt=max(0,min(now-self.last_tick,.25)); self.last_tick=now
            try:
                self.db.execute('BEGIN IMMEDIATE')
                self._tick_energy(now)
                self._tick_resources(now)
                # Session loss starts a server-owned countdown, not instant disappearance.
                for s in self.db.execute('SELECT * FROM sessions WHERE online=1').fetchall():
                    pid=s['owner']
                    if now-s['last_seen']>HEARTBEAT_TIMEOUT and not s['logout_requested']:
                        self._cancel_craft(pid)
                        self.db.execute('UPDATE sessions SET logout_requested=1,logout_at=? WHERE owner=?',(now+LOGOUT_DELAY,pid))
                        self._event(pid,'Heartbeat lost; logout countdown started')
                        log.info('heartbeat_timeout player=%s',pid)
                    elif s['logout_requested'] and s['logout_at'] is None and now-s['last_hit']>=PEACE_DELAY:
                        self.db.execute('UPDATE sessions SET logout_at=? WHERE owner=?',(now+LOGOUT_DELAY,pid))
                        self._event(pid,'Peace interval reached; logout countdown restarted')
                    elif s['logout_requested'] and s['logout_at'] is not None and now>=s['logout_at']:
                        c=self._combat(pid)
                        if c: self._finish(c,'logout',c['b'] if c['a']==pid else c['a'],pid)
                        self.db.execute('UPDATE sessions SET online=0,logout_at=NULL WHERE owner=?',(pid,))
                        self._cancel_craft(pid)
                        log.info('player_offline player=%s',pid)
                # Due individual jobs finish once in the same transaction as charging and delivery.
                for j in self.db.execute("SELECT * FROM jobs WHERE kind='craft' AND done=0 AND ready<=?",(now,)).fetchall():
                    pid=j['owner']; p=self._p(pid); s=self.db.execute('SELECT * FROM sessions WHERE owner=?',(pid,)).fetchone()
                    if not s['online'] or s['logout_requested'] or self._combat(pid):
                        self._cancel_craft(pid); continue
                    item=json.loads(j['payload'])['item']; recipe=RECIPES.get(item)
                    if not recipe or p['soul']<recipe['cost']:
                        self.db.execute('UPDATE jobs SET done=1 WHERE id=?',(j['id'],)); self._event(pid,'Craft cancelled: insufficient cost'); continue
                    bag=json.loads(p['bag']); destination='inventory'
                    self.db.execute('UPDATE players SET soul=soul-? WHERE id=?',(recipe['cost'],pid))
                    if self._weight(bag)+recipe['weight']>CAPACITY:
                        destination='ground'
                        self.db.execute('INSERT INTO drops(id,item,qty,x,y,map_id) VALUES(?,?,?,?,?,?)',(secrets.token_hex(8),item,1,p['x'],p['y'],p['map_id']))
                    else:
                        bag[item]=bag.get(item,0)+1; self._bag(pid,bag)
                        if item=='training_blade': self._add_weapon(pid)
                    self.db.execute('UPDATE jobs SET done=1 WHERE id=?',(j['id'],))
                    self._event(pid,'Craft completed: '+item+' -> '+destination)
                    log.info('craft_complete player=%s job=%s item=%s destination=%s',pid,j['id'],item,destination)
                self.db.execute("UPDATE actors SET state='idle' WHERE state='moving' AND until_at<=? AND owner NOT IN (SELECT a FROM combats WHERE done=0 UNION SELECT b FROM combats WHERE done=0)",(now,))
                self._tick_combats(now,dt)
                # Idle and stationary blocking regenerate; attacking/moving/dodging do not.
                self.db.execute("UPDATE actors SET stamina=MIN(100,stamina+?) WHERE state IN ('idle','block') AND owner IN (SELECT owner FROM sessions WHERE online=1)",(10*dt,))
                self.db.commit()
            except Exception:
                self.db.rollback(); raise

