import json

import pytest

from digit_world.core import World
from gameplay_worker.bridge import capture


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


def create_second_map(world):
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
            "second-map-seed",
            "second-visual-seed",
            1,
            "starter_field_v1",
            512,
            512,
            "READY",
            1,
            world.clock(),
        ),
    )
    return "87654321"


def setup_two_maps():
    world = World(":memory:")
    first = confirmed_player(world, "MapIsolationA")
    second = confirmed_player(world, "MapIsolationB")
    first_player = world._p(first["player_id"])
    second_map = create_second_map(world)
    world.db.execute(
        "UPDATE players SET map_id=?,x=?,y=? WHERE id=?",
        (second_map, first_player["x"], first_player["y"], second["player_id"]),
    )
    world.db.commit()
    return world, first, second, first_player["map_id"], second_map


def test_central_look_excludes_players_objects_drops_and_resources_from_other_maps():
    world, first, second, first_map, second_map = setup_two_maps()
    try:
        observer = world._p(first["player_id"])
        world.db.execute(
            "INSERT INTO objects(id,kind,x,y,progress,map_id) VALUES(?,?,?,?,?,?)",
            ("other-object", "wall", observer["x"], observer["y"], 0, second_map),
        )
        world.db.execute(
            "INSERT INTO drops(id,item,qty,x,y,map_id) VALUES(?,?,?,?,?,?)",
            ("other-drop", "stone", 1, observer["x"], observer["y"], second_map),
        )
        world.db.execute(
            "INSERT INTO resource_nodes("
            "id,name,item,x,y,yield_min,yield_max,harvest_seconds,"
            "respawn_seconds,map_id"
            ") VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                "other-resource",
                "Other Resource",
                "wood",
                observer["x"],
                observer["y"],
                1,
                1,
                1.0,
                30.0,
                second_map,
            ),
        )
        world.db.commit()

        result = world._act(observer, "look", {})
        assert second["player_id"] not in {row["id"] for row in result["players"]}
        assert "other-object" not in {row["id"] for row in result["objects"]}
        assert "other-resource" not in {row["id"] for row in result["objects"]}
        assert "other-drop" not in {row["id"] for row in result["drops"]}
    finally:
        world.close()


def test_resource_inspect_rejects_node_from_other_map():
    world, first, second, first_map, second_map = setup_two_maps()
    try:
        observer = world._p(first["player_id"])
        world.db.execute(
            "INSERT INTO resource_nodes("
            "id,name,item,x,y,yield_min,yield_max,harvest_seconds,"
            "respawn_seconds,map_id"
            ") VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                "inspect-other-resource",
                "Inspect Other Resource",
                "wood",
                observer["x"],
                observer["y"],
                1,
                1,
                1.0,
                30.0,
                second_map,
            ),
        )
        world.db.commit()
        with pytest.raises(ValueError, match="Resource node not found"):
            world._resource_inspect(observer, "inspect-other-resource")
    finally:
        world.close()


def test_harvest_rejects_node_from_other_map():
    world, first, second, first_map, second_map = setup_two_maps()
    try:
        observer = world._p(first["player_id"])
        world.db.execute(
            "INSERT INTO resource_nodes("
            "id,name,item,x,y,yield_min,yield_max,harvest_seconds,"
            "respawn_seconds,map_id"
            ") VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                "harvest-other-resource",
                "Harvest Other Resource",
                "wood",
                observer["x"],
                observer["y"],
                1,
                1,
                1.0,
                30.0,
                second_map,
            ),
        )
        world.db.commit()
        with pytest.raises(ValueError, match="Resource node not found"):
            world._start_harvest(observer, "harvest-other-resource")
    finally:
        world.close()


def test_pickup_rejects_drop_from_other_map():
    world, first, second, first_map, second_map = setup_two_maps()
    try:
        observer = world._p(first["player_id"])
        world.db.execute(
            "INSERT INTO drops(id,item,qty,x,y,map_id) VALUES(?,?,?,?,?,?)",
            ("pickup-other-drop", "stone", 1, observer["x"], observer["y"], second_map),
        )
        world.db.commit()
        with pytest.raises(ValueError, match="Drop not found"):
            world._act(observer, "pickup", {"drop_id": "pickup-other-drop"})
    finally:
        world.close()


def test_build_rejects_object_from_other_map():
    world, first, second, first_map, second_map = setup_two_maps()
    try:
        observer = world._p(first["player_id"])
        bag = json.loads(observer["bag"])
        bag["brick"] = 1
        world._bag(observer["id"], bag)
        observer = world._p(observer["id"])
        world.db.execute(
            "INSERT INTO objects(id,kind,x,y,progress,map_id) VALUES(?,?,?,?,?,?)",
            ("build-other-object", "wall", observer["x"], observer["y"], 0, second_map),
        )
        world.db.commit()
        with pytest.raises(ValueError, match="Missing object or outside interaction range"):
            world._act(observer, "build", {"object_id": "build-other-object"})
    finally:
        world.close()


def test_read_worker_capture_contains_only_observer_map_entities():
    world, first, second, first_map, second_map = setup_two_maps()
    try:
        observer = world._p(first["player_id"])
        world.db.execute(
            "INSERT INTO objects(id,kind,x,y,progress,map_id) VALUES(?,?,?,?,?,?)",
            ("capture-other-object", "wall", observer["x"], observer["y"], 0, second_map),
        )
        world.db.execute(
            "INSERT INTO drops(id,item,qty,x,y,map_id) VALUES(?,?,?,?,?,?)",
            ("capture-other-drop", "stone", 1, observer["x"], observer["y"], second_map),
        )
        world.db.commit()
        result = capture(world, first["player_id"])
        entity_ids = {row["id"] for row in result["entities"]}
        assert second["player_id"] not in entity_ids
        assert "capture-other-object" not in entity_ids
        assert "capture-other-drop" not in entity_ids
        assert result["observer"]["map_id"] == first_map
    finally:
        world.close()
