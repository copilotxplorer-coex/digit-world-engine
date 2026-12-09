import re
import sqlite3

import pytest

from digit_world.core import World
from digit_world.upgrade import copy_database


DIRECTIONS = ("north", "east", "south", "west")
EXPECTED_WARPS = {
    "north": (0.0, 248.0, 0.0, 232.0),
    "east": (248.0, 0.0, 232.0, 0.0),
    "south": (0.0, -248.0, 0.0, -232.0),
    "west": (-248.0, 0.0, -232.0, 0.0),
}


def table_names(world):
    return {
        row[0]
        for row in world.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }


def column_names(world, table):
    return {
        row[1]
        for row in world.db.execute("PRAGMA table_info(" + table + ")")
    }


def initial_map(world):
    return world.db.execute(
        "SELECT map_id,world_x,world_y,template_id,map_seed,visual_seed,"
        "generation_version,asset_set_id,width,height,status,spawn_enabled "
        "FROM maps WHERE world_x=0 AND world_y=0"
    ).fetchone()


def create_v6_database(path):
    db = sqlite3.connect(path)
    try:
        db.execute(
            "CREATE TABLE players("
            "id TEXT PRIMARY KEY,"
            "name TEXT UNIQUE,"
            "token TEXT UNIQUE,"
            "x REAL DEFAULT 0,"
            "y REAL DEFAULT 0,"
            "soul INTEGER DEFAULT 0,"
            "bag TEXT DEFAULT '{}',"
            "appearance_id TEXT NOT NULL DEFAULT 'default_humanoid'"
            ")"
        )
        db.execute(
            "CREATE TABLE objects("
            "id TEXT PRIMARY KEY,kind TEXT,x REAL,y REAL,"
            "progress INTEGER DEFAULT 0"
            ")"
        )
        db.execute(
            "CREATE TABLE drops("
            "id TEXT PRIMARY KEY,item TEXT,qty INTEGER,x REAL,y REAL"
            ")"
        )
        db.execute(
            "CREATE TABLE jobs("
            "id TEXT PRIMARY KEY,owner TEXT,kind TEXT,payload TEXT,"
            "ready REAL,done INTEGER DEFAULT 0"
            ")"
        )
        db.execute(
            "CREATE TABLE receipts("
            "owner TEXT,key TEXT,response TEXT,PRIMARY KEY(owner,key)"
            ")"
        )
        db.execute(
            "CREATE TABLE login_keys("
            "owner TEXT PRIMARY KEY,digest TEXT UNIQUE NOT NULL"
            ")"
        )
        db.execute(
            "CREATE TABLE resource_nodes("
            "id TEXT PRIMARY KEY,"
            "name TEXT NOT NULL,"
            "item TEXT NOT NULL,"
            "x REAL NOT NULL,"
            "y REAL NOT NULL,"
            "yield_min INTEGER NOT NULL,"
            "yield_max INTEGER NOT NULL,"
            "harvest_seconds REAL NOT NULL,"
            "respawn_seconds REAL NOT NULL,"
            "depleted_until REAL NOT NULL DEFAULT 0,"
            "reserved_by TEXT,"
            "reserved_until REAL"
            ")"
        )
        db.execute(
            "INSERT INTO players(id,name,token,x,y) VALUES(?,?,?,?,?)",
            ("legacy-map-player", "LegacyMap", "legacy-map-token", 4.0, -3.0),
        )
        db.execute(
            "INSERT INTO login_keys(owner,digest) VALUES(?,?)",
            ("legacy-map-player", "legacy-map-digest"),
        )
        db.execute(
            "INSERT INTO objects(id,kind,x,y,progress) VALUES(?,?,?,?,?)",
            ("legacy-object", "wall", 7.0, 8.0, 0),
        )
        db.execute(
            "INSERT INTO drops(id,item,qty,x,y) VALUES(?,?,?,?,?)",
            ("legacy-drop", "stone", 1, 2.0, 3.0),
        )
        db.execute(
            "INSERT INTO resource_nodes("
            "id,name,item,x,y,yield_min,yield_max,harvest_seconds,respawn_seconds"
            ") VALUES(?,?,?,?,?,?,?,?,?)",
            ("legacy-node", "Legacy Node", "wood", -4.0, 6.0, 1, 2, 2.0, 30.0),
        )
        db.execute("PRAGMA user_version=6")
        db.commit()
    finally:
        db.close()


def test_new_database_has_map_schema_v7():
    world = World(":memory:")
    try:
        assert world.db.execute("PRAGMA user_version").fetchone()[0] == 8
        names = table_names(world)
        assert "maps" in names
        assert "map_warps" in names
    finally:
        world.close()


def test_initial_map_contract():
    world = World(":memory:")
    try:
        row = initial_map(world)
        assert row is not None
        assert re.fullmatch("[0-9]{8}", row["map_id"])
        assert 10000000 <= int(row["map_id"]) <= 99999999
        assert (row["world_x"], row["world_y"]) == (0, 0)
        assert row["template_id"] == "starter_field_v1"
        assert row["asset_set_id"] == "starter_field_v1"
        assert row["generation_version"] == 1
        assert (row["width"], row["height"]) == (512, 512)
        assert row["status"] == "READY"
        assert row["spawn_enabled"] == 1
        assert row["map_seed"]
        assert row["visual_seed"]
    finally:
        world.close()


def test_initial_map_has_four_directional_warps():
    world = World(":memory:")
    try:
        map_id = initial_map(world)["map_id"]
        rows = world.db.execute(
            "SELECT direction,local_x,local_y,arrival_x,arrival_y,"
            "activation_radius,enabled "
            "FROM map_warps WHERE map_id=? ORDER BY direction",
            (map_id,),
        ).fetchall()
        assert {row["direction"] for row in rows} == set(DIRECTIONS)
        assert len(rows) == 4
        for row in rows:
            assert (
                row["local_x"],
                row["local_y"],
                row["arrival_x"],
                row["arrival_y"],
            ) == EXPECTED_WARPS[row["direction"]]
            assert row["activation_radius"] == 3.0
            assert row["enabled"] == 1
    finally:
        world.close()


def test_initial_map_identity_persists_after_restart(tmp_path):
    path = tmp_path / "map-persistence.sqlite3"
    first = World(path)
    try:
        before = tuple(initial_map(first))
    finally:
        first.close()

    second = World(path)
    try:
        after = tuple(initial_map(second))
        assert after == before
        assert second.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == 1
        assert second.db.execute("SELECT COUNT(map_id) FROM map_warps").fetchone()[0] == 4
    finally:
        second.close()


def test_map_coordinates_are_unique():
    world = World(":memory:")
    try:
        row = initial_map(world)
        with pytest.raises(sqlite3.IntegrityError):
            world.db.execute(
                "INSERT INTO maps("
                "map_id,world_x,world_y,template_id,map_seed,visual_seed,"
                "generation_version,asset_set_id,width,height,status,"
                "spawn_enabled,created_at"
                ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "87654321",
                    0,
                    0,
                    "starter_field_v1",
                    "other-map-seed",
                    "other-visual-seed",
                    1,
                    "starter_field_v1",
                    512,
                    512,
                    "READY",
                    1,
                    world.clock(),
                ),
            )
    finally:
        world.close()


def test_map_warp_direction_is_unique_per_map():
    world = World(":memory:")
    try:
        map_id = initial_map(world)["map_id"]
        with pytest.raises(sqlite3.IntegrityError):
            world.db.execute(
                "INSERT INTO map_warps("
                "map_id,direction,local_x,local_y,arrival_x,arrival_y,"
                "activation_radius,enabled"
                ") VALUES(?,?,?,?,?,?,?,?)",
                (map_id, "north", 1.0, 1.0, 2.0, 2.0, 3.0, 1),
            )
    finally:
        world.close()


def test_new_entities_are_assigned_to_initial_map():
    world = World(":memory:")
    try:
        map_id = initial_map(world)["map_id"]
        pending = world.execute(
            "",
            "key_register",
            {"name": "MapOwner", "ack_key_loss": True},
        )
        player = world.db.execute(
            "SELECT map_id FROM players WHERE id=?",
            (pending["player_id"],),
        ).fetchone()
        assert player["map_id"] == map_id

        assert "map_id" in column_names(world, "objects")
        assert "map_id" in column_names(world, "drops")
        assert "map_id" in column_names(world, "resource_nodes")
        assert world.db.execute(
            "SELECT COUNT(id) FROM resource_nodes WHERE map_id=?",
            (map_id,),
        ).fetchone()[0] > 0
    finally:
        world.close()


def test_v6_database_migrates_all_entities_to_initial_map(tmp_path):
    path = tmp_path / "world-v6.sqlite3"
    create_v6_database(path)

    world = World(path)
    try:
        assert world.db.execute("PRAGMA user_version").fetchone()[0] == 8
        map_id = initial_map(world)["map_id"]
        assert world.db.execute(
            "SELECT map_id FROM players WHERE id='legacy-map-player'"
        ).fetchone()["map_id"] == map_id
        assert world.db.execute(
            "SELECT map_id FROM objects WHERE id='legacy-object'"
        ).fetchone()["map_id"] == map_id
        assert world.db.execute(
            "SELECT map_id FROM drops WHERE id='legacy-drop'"
        ).fetchone()["map_id"] == map_id
        assert world.db.execute(
            "SELECT map_id FROM resource_nodes WHERE id='legacy-node'"
        ).fetchone()["map_id"] == map_id
        assert world.backup_path is not None
    finally:
        world.close()


@pytest.mark.parametrize("version", [6, 7])
def test_copy_database_accepts_map_schema_versions(tmp_path, version):
    source = tmp_path / ("source-v" + str(version) + ".sqlite3")
    destination = tmp_path / ("copy-v" + str(version) + ".sqlite3")
    db = sqlite3.connect(source)
    try:
        db.execute("CREATE TABLE marker(value TEXT)")
        db.execute("INSERT INTO marker(value) VALUES('kept')")
        db.execute("PRAGMA user_version=" + str(version))
        db.commit()
    finally:
        db.close()

    result = copy_database(source, destination)
    assert result == destination.resolve()
    copied = sqlite3.connect(destination)
    try:
        assert copied.execute("SELECT value FROM marker").fetchone()[0] == "kept"
        assert copied.execute("PRAGMA user_version").fetchone()[0] == version
    finally:
        copied.close()


def test_schema_v8_is_rejected(tmp_path):
    path = tmp_path / "world-v9.sqlite3"
    db = sqlite3.connect(path)
    try:
        db.execute(
            "CREATE TABLE players("
            "id TEXT PRIMARY KEY,name TEXT UNIQUE,token TEXT UNIQUE,"
            "x REAL DEFAULT 0,y REAL DEFAULT 0,soul INTEGER DEFAULT 0,"
            "bag TEXT DEFAULT '{}',"
            "appearance_id TEXT NOT NULL DEFAULT 'default_humanoid'"
            ")"
        )
        db.execute("PRAGMA user_version=9")
        db.commit()
    finally:
        db.close()

    with pytest.raises(RuntimeError, match="newer than this server"):
        World(path)


def confirmed_player(world, name):
    pending = world.execute(
        "",
        "key_register",
        {"name": name, "ack_key_loss": True},
    )
    return world.execute(
        pending["token"],
        "key_confirm",
        {"key": pending["login_key"], "ack_saved": True},
    )


def test_me_exposes_current_map_read_contract():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "MapReadContract")
        result = world.execute(confirmed["token"], "me", {})
        player_map_id = world.db.execute(
            "SELECT map_id FROM players WHERE id=?",
            (confirmed["player_id"],),
        ).fetchone()["map_id"]

        assert result["map_id"] == player_map_id
        assert result["map"] == {
            "world_x": 0,
            "world_y": 0,
            "template_id": "starter_field_v1",
            "asset_set_id": "starter_field_v1",
            "width": 512,
            "height": 512,
            "status": "READY",
            "spawn_enabled": True,
            "generation_version": 1,
            "asset_manifest": {
                "manifest_version": 1,
                "asset_set_id": "starter_field_v1",
                "template_id": "starter_field_v1",
                "generation_version": 1,
                "visual_variant": world.db.execute(
                    "SELECT visual_seed FROM maps WHERE map_id=?",
                    (player_map_id,),
                ).fetchone()["visual_seed"],
                "terrain_profile": "temperate_field_v1",
                "lighting_profile": "daylight_clear_v1",
                "ambient_profile": "field_ambient_v1",
                "material_profile": "natural_ground_v1",
            },
            "warps": [
                {
                    "direction": "north",
                    "local_x": 0.0,
                    "local_y": 248.0,
                    "arrival_x": 0.0,
                    "arrival_y": 232.0,
                    "activation_radius": 3.0,
                    "enabled": True,
                },
                {
                    "direction": "east",
                    "local_x": 248.0,
                    "local_y": 0.0,
                    "arrival_x": 232.0,
                    "arrival_y": 0.0,
                    "activation_radius": 3.0,
                    "enabled": True,
                },
                {
                    "direction": "south",
                    "local_x": 0.0,
                    "local_y": -248.0,
                    "arrival_x": 0.0,
                    "arrival_y": -232.0,
                    "activation_radius": 3.0,
                    "enabled": True,
                },
                {
                    "direction": "west",
                    "local_x": -248.0,
                    "local_y": 0.0,
                    "arrival_x": -232.0,
                    "arrival_y": 0.0,
                    "activation_radius": 3.0,
                    "enabled": True,
                },
            ],
        }
    finally:
        world.close()


def test_me_map_read_contract_does_not_expose_generation_seeds():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "MapSeedPrivacy")
        result = world.execute(confirmed["token"], "me", {})
        assert "map_seed" not in result["map"]
        assert "visual_seed" not in result["map"]
    finally:
        world.close()


def test_me_map_warps_are_returned_in_directional_order():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "MapWarpOrder")
        result = world.execute(confirmed["token"], "me", {})
        assert [warp["direction"] for warp in result["map"]["warps"]] == [
            "north",
            "east",
            "south",
            "west",
        ]
    finally:
        world.close()


def set_player_position(world, player_id, x, y):
    world.db.execute(
        "UPDATE players SET x=?,y=? WHERE id=?",
        (x, y, player_id),
    )
    world.db.commit()


def test_me_exposes_warp_proximity_read_contract():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpProximityNorth")
        set_player_position(world, confirmed["player_id"], 0.0, 248.0)
        result = world.execute(confirmed["token"], "me", {})
        proximity = result["warp_proximity"]
        assert proximity["in_range"] is True
        assert proximity["warp"]["direction"] == "north"
        assert proximity["warp"]["distance"] == 0.0
        assert proximity["warp"]["activation_radius"] == 3.0
        assert proximity["warp"]["enabled"] is True
        destination = proximity["warp"]["destination"]
        assert destination["state"] == "undiscovered"
        assert destination["world_x"] == 0
        assert destination["world_y"] == 1
        assert destination["map_id"] is None
        assert destination["expansion_quote"] == {
            "cost": 100,
            "currency": "digitsoul",
            "ruleset_version": "map_expansion_v1",
            "world_x": 0,
            "world_y": 1,
            "balance": 0,
            "affordable": False,
        }
    finally:
        world.close()


def test_me_warp_proximity_uses_euclidean_radius_boundary():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpProximityBoundary")
        set_player_position(world, confirmed["player_id"], 3.0, 248.0)
        result = world.execute(confirmed["token"], "me", {})
        assert result["warp_proximity"]["in_range"] is True
        assert result["warp_proximity"]["warp"]["direction"] == "north"
        assert result["warp_proximity"]["warp"]["distance"] == 3.0
    finally:
        world.close()


def test_me_warp_proximity_is_false_just_outside_radius():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpProximityOutside")
        set_player_position(world, confirmed["player_id"], 3.01, 248.0)
        result = world.execute(confirmed["token"], "me", {})
        assert result["warp_proximity"] == {
            "in_range": False,
            "warp": None,
        }
    finally:
        world.close()


def test_me_warp_proximity_ignores_disabled_warp():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpProximityDisabled")
        player = world._p(confirmed["player_id"])
        world.db.execute(
            "UPDATE map_warps SET enabled=0 WHERE map_id=? AND direction='north'",
            (player["map_id"],),
        )
        set_player_position(world, confirmed["player_id"], 0.0, 248.0)
        result = world.execute(confirmed["token"], "me", {})
        assert result["warp_proximity"] == {
            "in_range": False,
            "warp": None,
        }
    finally:
        world.close()


def test_me_warp_proximity_only_uses_current_map():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpProximityMapIsolation")
        world.db.execute(
            "INSERT INTO maps("
            "map_id,world_x,world_y,template_id,map_seed,visual_seed,"
            "generation_version,asset_set_id,width,height,status,"
            "spawn_enabled,created_at"
            ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "87654321",
                1,
                0,
                "starter_field_v1",
                "warp-map-seed",
                "warp-visual-seed",
                1,
                "starter_field_v1",
                512,
                512,
                "READY",
                1,
                world.clock(),
            ),
        )
        world.db.execute(
            "INSERT INTO map_warps("
            "map_id,direction,local_x,local_y,arrival_x,arrival_y,"
            "activation_radius,enabled"
            ") VALUES(?,?,?,?,?,?,?,?)",
            ("87654321", "north", 0.0, 0.0, 0.0, 10.0, 3.0, 1),
        )
        set_player_position(world, confirmed["player_id"], 0.0, 0.0)
        result = world.execute(confirmed["token"], "me", {})
        assert result["warp_proximity"] == {
            "in_range": False,
            "warp": None,
        }
    finally:
        world.close()


def test_me_warp_proximity_selects_nearest_enabled_warp():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpProximityNearest")
        player = world._p(confirmed["player_id"])
        world.db.execute(
            "UPDATE map_warps SET local_x=0,local_y=0,activation_radius=5 "
            "WHERE map_id=? AND direction='north'",
            (player["map_id"],),
        )
        world.db.execute(
            "UPDATE map_warps SET local_x=1,local_y=0,activation_radius=5 "
            "WHERE map_id=? AND direction='east'",
            (player["map_id"],),
        )
        set_player_position(world, confirmed["player_id"], 0.75, 0.0)
        result = world.execute(confirmed["token"], "me", {})
        assert result["warp_proximity"]["warp"]["direction"] == "east"
        assert result["warp_proximity"]["warp"]["distance"] == 0.25
    finally:
        world.close()


def insert_destination_map(world, map_id, world_x, world_y, status="READY"):
    world.db.execute(
        "INSERT INTO maps("
        "map_id,world_x,world_y,template_id,map_seed,visual_seed,"
        "generation_version,asset_set_id,width,height,status,"
        "spawn_enabled,created_at"
        ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            map_id,
            world_x,
            world_y,
            "starter_field_v1",
            "destination-map-seed-" + map_id,
            "destination-visual-seed-" + map_id,
            1,
            "starter_field_v1",
            512,
            512,
            status,
            1,
            world.clock(),
        ),
    )
    world.db.commit()


def test_me_resolves_existing_warp_destination_read_only():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpDestinationExisting")
        insert_destination_map(world, "87654321", 0, 1)
        set_player_position(world, confirmed["player_id"], 0.0, 248.0)
        result = world.execute(confirmed["token"], "me", {})
        assert result["warp_proximity"]["warp"]["destination"] == {
            "state": "existing",
            "world_x": 0,
            "world_y": 1,
            "map_id": "87654321",
            "template_id": "starter_field_v1",
            "asset_set_id": "starter_field_v1",
            "status": "READY",
        }
        assert world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == 2
    finally:
        world.close()


def test_me_reports_undiscovered_warp_destination_without_creating_map():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpDestinationUndiscovered")
        before = world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0]
        set_player_position(world, confirmed["player_id"], 248.0, 0.0)
        result = world.execute(confirmed["token"], "me", {})
        destination = result["warp_proximity"]["warp"]["destination"]
        assert destination["state"] == "undiscovered"
        assert destination["world_x"] == 1
        assert destination["world_y"] == 0
        assert destination["map_id"] is None
        assert destination["expansion_quote"] == {
            "cost": 100,
            "currency": "digitsoul",
            "ruleset_version": "map_expansion_v1",
            "world_x": 1,
            "world_y": 0,
            "balance": 0,
            "affordable": False,
        }
        assert world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == before
    finally:
        world.close()


@pytest.mark.parametrize(
    "direction,position,target",
    [
        ("north", (0.0, 248.0), (0, 1)),
        ("east", (248.0, 0.0), (1, 0)),
        ("south", (0.0, -248.0), (0, -1)),
        ("west", (-248.0, 0.0), (-1, 0)),
    ],
)
def test_me_resolves_direction_to_adjacent_world_coordinate(
    direction,
    position,
    target,
):
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpDirection" + direction.title())
        set_player_position(world, confirmed["player_id"], position[0], position[1])
        result = world.execute(confirmed["token"], "me", {})
        warp = result["warp_proximity"]["warp"]
        assert warp["direction"] == direction
        assert (
            warp["destination"]["world_x"],
            warp["destination"]["world_y"],
        ) == target
    finally:
        world.close()


def test_me_has_no_destination_resolution_outside_warp_radius():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpDestinationOutside")
        result = world.execute(confirmed["token"], "me", {})
        assert result["warp_proximity"] == {
            "in_range": False,
            "warp": None,
        }
    finally:
        world.close()


def test_destination_resolution_does_not_expose_generation_seeds():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpDestinationPrivacy")
        insert_destination_map(world, "76543210", 1, 0)
        set_player_position(world, confirmed["player_id"], 248.0, 0.0)
        result = world.execute(confirmed["token"], "me", {})
        destination = result["warp_proximity"]["warp"]["destination"]
        assert "map_seed" not in destination
        assert "visual_seed" not in destination
    finally:
        world.close()
