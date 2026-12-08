"""Persistent Starter Field resource nodes and timed harvesting."""

import hashlib
import json
import math
import secrets

RESOURCE_SPECS = (
    # Stone, north/west side of the starting area.
    ("starter-stone-01", "Stone Node", "stone", -8.0, -6.0, 1, 2, 3.0, 60.0),
    ("starter-stone-02", "Stone Node", "stone", -3.0, -9.0, 1, 2, 3.0, 60.0),
    ("starter-stone-03", "Stone Node", "stone", 3.0, -9.0, 1, 2, 3.0, 60.0),
    ("starter-stone-04", "Stone Node", "stone", 8.0, -6.0, 1, 2, 3.0, 60.0),
    ("starter-stone-05", "Stone Node", "stone", -11.0, 0.0, 1, 2, 3.0, 60.0),
    ("starter-stone-06", "Stone Node", "stone", 11.0, 0.0, 1, 2, 3.0, 60.0),
    # Wood, south/east arc.
    ("starter-wood-01", "Wood Node", "wood", -8.0, 6.0, 1, 2, 3.0, 60.0),
    ("starter-wood-02", "Wood Node", "wood", -3.0, 9.0, 1, 2, 3.0, 60.0),
    ("starter-wood-03", "Wood Node", "wood", 3.0, 9.0, 1, 2, 3.0, 60.0),
    ("starter-wood-04", "Wood Node", "wood", 8.0, 6.0, 1, 2, 3.0, 60.0),
    ("starter-wood-05", "Wood Node", "wood", -12.0, 5.0, 1, 2, 3.0, 60.0),
    ("starter-wood-06", "Wood Node", "wood", 12.0, 5.0, 1, 2, 3.0, 60.0),
    # Fiber, close to the starting point.
    ("starter-fiber-01", "Fiber Node", "fiber", -5.0, 1.0, 1, 3, 2.0, 45.0),
    ("starter-fiber-02", "Fiber Node", "fiber", 5.0, 1.0, 1, 3, 2.0, 45.0),
    ("starter-fiber-03", "Fiber Node", "fiber", -5.0, 4.0, 1, 3, 2.0, 45.0),
    ("starter-fiber-04", "Fiber Node", "fiber", 5.0, 4.0, 1, 3, 2.0, 45.0),
)


class ResourceMixin:
    def _resource_tables(self):
        self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS resource_nodes(
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                item TEXT NOT NULL,
                x REAL NOT NULL,
                y REAL NOT NULL,
                yield_min INTEGER NOT NULL,
                yield_max INTEGER NOT NULL,
                harvest_seconds REAL NOT NULL,
                respawn_seconds REAL NOT NULL,
                depleted_until REAL NOT NULL DEFAULT 0,
                reserved_by TEXT,
                reserved_until REAL,
                map_id TEXT
            )
            """
        )
        existing={row[1] for row in self.db.execute("PRAGMA table_info(resource_nodes)")}
        if "map_id" not in existing:
            self.db.execute("ALTER TABLE resource_nodes ADD COLUMN map_id TEXT")
        self.db.execute(
            "DROP INDEX IF EXISTS resource_nodes_position_idx"
        )
        self.db.execute(
            "CREATE INDEX IF NOT EXISTS resource_nodes_position_idx ON resource_nodes(map_id,x,y)"
        )

    def _seed_starter_field(self, map_id):
        for spec in RESOURCE_SPECS:
            self.db.execute(
                """
                INSERT OR IGNORE INTO resource_nodes(
                    id,name,item,x,y,yield_min,yield_max,
                    harvest_seconds,respawn_seconds,map_id
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                spec+(map_id,),
            )

    def _resource_objects(self, player, radius=30.0):
        now=self.clock()
        result=[]
        for row in self.db.execute("SELECT id,name,item,x,y,yield_min,yield_max,harvest_seconds,respawn_seconds,depleted_until,reserved_by,reserved_until,map_id FROM resource_nodes WHERE map_id=? ORDER BY id",(player["map_id"],)):
            distance=math.hypot(float(player["x"])-row["x"],float(player["y"])-row["y"])
            if distance>radius:
                continue
            depleted_until=max(0.0,float(row["depleted_until"] or 0))
            reserved=bool(row["reserved_by"] and float(row["reserved_until"] or 0)>now)
            available=(depleted_until<=now and not reserved)
            result.append({
                "id":row["id"],
                "kind":"resource_node",
                "name":row["name"],
                "item":row["item"],
                "x":row["x"],
                "y":row["y"],
                "progress":0 if available else 1,
                "available":available,
                "reserved":reserved,
                "available_in":round(max(0.0,depleted_until-now),2),
                "harvest_seconds":row["harvest_seconds"],
            })
        return result

    def _resource_inspect(self, player, node_id):
        row=self.db.execute("SELECT id,name,item,x,y,yield_min,yield_max,harvest_seconds,respawn_seconds,depleted_until,reserved_by,reserved_until,map_id FROM resource_nodes WHERE id=? AND map_id=?",(node_id,player["map_id"])).fetchone()
        if not row:
            raise ValueError("Resource node not found")
        distance=math.hypot(float(player["x"])-row["x"],float(player["y"])-row["y"])
        now=self.clock()
        return {
            "id":row["id"],"name":row["name"],"item":row["item"],
            "x":row["x"],"y":row["y"],"distance":round(distance,2),
            "available":float(row["depleted_until"] or 0)<=now and not (row["reserved_by"] and float(row["reserved_until"] or 0)>now),
            "available_in":round(max(0.0,float(row["depleted_until"] or 0)-now),2),
            "harvest_seconds":row["harvest_seconds"],
            "yield_min":row["yield_min"],"yield_max":row["yield_max"],
        }

    def _start_harvest(self, player, node_id):
        pid=player["id"]; now=self.clock()
        if self._combat(pid):
            raise ValueError("Harvest is disabled during Combat")
        session=self.db.execute("SELECT * FROM sessions WHERE owner=?",(pid,)).fetchone()
        if not session or not session["online"] or session["logout_requested"]:
            raise ValueError("Login required")
        if self.db.execute("SELECT 1 FROM jobs WHERE owner=? AND kind='harvest' AND done=0",(pid,)).fetchone():
            raise ValueError("One active Harvest allowed")
        node=self.db.execute("SELECT id,name,item,x,y,yield_min,yield_max,harvest_seconds,respawn_seconds,depleted_until,reserved_by,reserved_until,map_id FROM resource_nodes WHERE id=? AND map_id=?",(node_id,player["map_id"])).fetchone()
        if not node:
            raise ValueError("Resource node not found")
        if math.hypot(float(player["x"])-node["x"],float(player["y"])-node["y"])>3.0:
            raise ValueError("Resource node is outside interaction range")
        ready=now+float(node["harvest_seconds"])
        reserved_until=ready+5.0
        updated=self.db.execute(
            """
            UPDATE resource_nodes
            SET reserved_by=?,reserved_until=?
            WHERE id=? AND depleted_until<=?
              AND (reserved_by IS NULL OR reserved_until<=?)
            """,
            (pid,reserved_until,node_id,now,now),
        ).rowcount
        if updated!=1:
            raise ValueError("Resource node is depleted or already reserved")
        job_id=secrets.token_hex(8)
        payload={"node_id":node_id,"item":node["item"]}
        self.db.execute(
            "INSERT INTO jobs(id,owner,kind,payload,ready,done) VALUES(?,?,?,?,?,0)",
            (job_id,pid,"harvest",json.dumps(payload,separators=(",",":")),ready),
        )
        self._event(pid,f"Harvesting {node['name']} ({node['harvest_seconds']:.0f}s)")
        return {"job_id":job_id,"node_id":node_id,"item":node["item"],"seconds":node["harvest_seconds"]}

    def _cancel_harvest(self, job, reason):
        payload=json.loads(job["payload"])
        self.db.execute("UPDATE jobs SET done=1 WHERE id=? AND done=0",(job["id"],))
        self.db.execute(
            "UPDATE resource_nodes SET reserved_by=NULL,reserved_until=NULL WHERE id=? AND reserved_by=?",
            (payload["node_id"],job["owner"]),
        )
        self._event(job["owner"],"Harvest cancelled: "+reason)

    def _tick_resources(self, now):
        # Release abandoned reservations first.
        self.db.execute(
            "UPDATE resource_nodes SET reserved_by=NULL,reserved_until=NULL WHERE reserved_until IS NOT NULL AND reserved_until<=?",
            (now,),
        )
        jobs=self.db.execute(
            "SELECT * FROM jobs WHERE kind='harvest' AND done=0 ORDER BY ready,id"
        ).fetchall()
        for job in jobs:
            pid=job["owner"]
            session=self.db.execute("SELECT * FROM sessions WHERE owner=?",(pid,)).fetchone()
            if not session or not session["online"] or session["logout_requested"]:
                self._cancel_harvest(job,"player offline or logging out")
                continue
            if self._combat(pid):
                self._cancel_harvest(job,"Combat started")
                continue
            if now<float(job["ready"]):
                continue
            payload=json.loads(job["payload"])
            player=self._p(pid)
            node=self.db.execute("SELECT id,name,item,x,y,yield_min,yield_max,harvest_seconds,respawn_seconds,depleted_until,reserved_by,reserved_until,map_id FROM resource_nodes WHERE id=? AND map_id=?",(payload["node_id"],player["map_id"])).fetchone()
            if not node or node["reserved_by"]!=pid:
                self._cancel_harvest(job,"reservation lost")
                continue
            if math.hypot(float(player["x"])-node["x"],float(player["y"])-node["y"])>3.0:
                self._cancel_harvest(job,"moved outside interaction range")
                continue
            span=int(node["yield_max"])-int(node["yield_min"])+1
            digest=hashlib.sha256(job["id"].encode("ascii")).digest()
            qty=int(node["yield_min"])+(int.from_bytes(digest[:4],"big")%span)
            bag=json.loads(player["bag"])
            if self._weight(bag)+qty>20:
                self.db.execute(
                    "INSERT INTO drops(id,item,qty,x,y,map_id) VALUES(?,?,?,?,?,?)",
                    (secrets.token_hex(8),node["item"],qty,node["x"],node["y"],player["map_id"]),
                )
                destination="ground"
            else:
                bag[node["item"]]=bag.get(node["item"],0)+qty
                self._bag(pid,bag)
                destination="inventory"
            self.db.execute("UPDATE jobs SET done=1 WHERE id=? AND done=0",(job["id"],))
            self.db.execute(
                """
                UPDATE resource_nodes
                SET depleted_until=?,reserved_by=NULL,reserved_until=NULL
                WHERE id=? AND reserved_by=?
                """,
                (now+float(node["respawn_seconds"]),node["id"],pid),
            )
            self._event(pid,f"Harvest complete: {node['item']} x{qty} -> {destination}")
