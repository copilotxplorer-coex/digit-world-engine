import json

import pytest

from digit_world.core import World


def insert_map(
    world,
    map_id="87654321",
    status="READY",
    spawn_enabled=1,
    world_x=1,
    world_y=0,
):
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
            "lifecycle-map-seed",
            "lifecycle-visual-seed",
            1,
            "starter_field_v1",
            512,
            512,
            status,
            spawn_enabled,
            world.clock(),
        ),
    )
    world.db.commit()
    return map_id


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


def transition(world, map_id, target, authority="central"):
    return world._transition_map_lifecycle(
        map_id,
        target,
        authority=authority,
    )


def test_ready_map_without_activity_can_become_dormant():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        before_maps = world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0]

        result = transition(world, map_id, "DORMANT")

        assert result == {
            "map_id": map_id,
            "previous_status": "READY",
            "status": "DORMANT",
            "authority": "central",
        }
        row = world.db.execute(
            "SELECT status,spawn_enabled FROM maps WHERE map_id=?",
            (map_id,),
        ).fetchone()
        assert row["status"] == "DORMANT"
        assert row["spawn_enabled"] == 1
        assert world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == before_maps
    finally:
        world.close()


def test_dormant_map_can_be_reactivated_by_central_authority():
    world = World(":memory:")
    try:
        map_id = insert_map(world, status="DORMANT")
        result = transition(world, map_id, "READY")
        assert result["previous_status"] == "DORMANT"
        assert result["status"] == "READY"
        assert world.db.execute(
            "SELECT status FROM maps WHERE map_id=?",
            (map_id,),
        ).fetchone()["status"] == "READY"
    finally:
        world.close()


def test_identical_lifecycle_retry_is_idempotent():
    world = World(":memory:")
    try:
        map_id = insert_map(world, status="DORMANT")
        first = transition(world, map_id, "READY")
        second = transition(world, map_id, "READY")
        assert second == {
            "map_id": map_id,
            "previous_status": "READY",
            "status": "READY",
            "authority": "central",
        }
        assert first["status"] == second["status"]
    finally:
        world.close()


def test_non_authoritative_caller_cannot_change_map_lifecycle():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        with pytest.raises(ValueError, match="Central authority required"):
            transition(world, map_id, "DORMANT", authority="node")
        assert world.db.execute(
            "SELECT status FROM maps WHERE map_id=?",
            (map_id,),
        ).fetchone()["status"] == "READY"
    finally:
        world.close()


def test_ready_map_with_online_player_cannot_become_dormant():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        confirmed = confirmed_player(world, "LifecycleOnline")
        world.db.execute(
            "UPDATE players SET map_id=? WHERE id=?",
            (map_id, confirmed["player_id"]),
        )
        world.db.execute(
            "UPDATE sessions SET online=1 WHERE owner=?",
            (confirmed["player_id"],),
        )
        world.db.commit()

        with pytest.raises(ValueError, match="Map has online players"):
            transition(world, map_id, "DORMANT")

        assert world.db.execute(
            "SELECT status FROM maps WHERE map_id=?",
            (map_id,),
        ).fetchone()["status"] == "READY"
    finally:
        world.close()


def test_map_with_pending_expansion_operation_cannot_become_dormant():
    world = World(":memory:")
    try:
        source_map_id = world.db.execute(
            "SELECT map_id FROM maps WHERE world_x=0 AND world_y=0"
        ).fetchone()["map_id"]
        confirmed = confirmed_player(world, "LifecycleExpansion")
        operation = world._create_map_expansion_operation(
            confirmed["player_id"],
            {
                "operation_id": "lifecycle-expansion",
                "direction": "east",
                "target_world_x": 1,
                "target_world_y": 0,
                "quoted_cost": 100,
                "ruleset_version": "map_expansion_v1",
            },
        )
        world._transition_map_expansion_operation(operation["operation_id"], "PENDING")
        world.db.execute(
            "UPDATE sessions SET online=0 WHERE owner=?",
            (confirmed["player_id"],),
        )
        world.db.commit()

        with pytest.raises(ValueError, match="Map has pending expansion operations"):
            transition(world, source_map_id, "DORMANT")
    finally:
        world.close()


def test_map_with_prepared_handoff_cannot_become_dormant():
    world = World(":memory:")
    try:
        source_map_id = world.db.execute(
            "SELECT map_id FROM maps WHERE world_x=0 AND world_y=0"
        ).fetchone()["map_id"]
        world.db.execute(
            "INSERT INTO metadata(key,value) VALUES(?,?)",
            (
                "handoff:lifecycle-handoff",
                json.dumps(
                    {
                        "operation_id": "lifecycle-handoff",
                        "status": "PREPARED",
                        "source_map_id": source_map_id,
                        "destination_map_id": "87654321",
                        "direction": "east",
                        "arrival_x": 232.0,
                        "arrival_y": 0.0,
                    }
                ),
            ),
        )
        world.db.commit()

        with pytest.raises(ValueError, match="Map has prepared handoffs"):
            transition(world, source_map_id, "DORMANT")
    finally:
        world.close()


def test_suspended_map_cannot_be_automatically_reactivated():
    world = World(":memory:")
    try:
        map_id = insert_map(world, status="SUSPENDED")
        with pytest.raises(ValueError, match="Suspended Map requires manual recovery"):
            transition(world, map_id, "READY")
        assert world.db.execute(
            "SELECT status FROM maps WHERE map_id=?",
            (map_id,),
        ).fetchone()["status"] == "SUSPENDED"
    finally:
        world.close()


def test_ready_or_dormant_map_can_be_suspended_by_central_authority():
    world = World(":memory:")
    try:
        ready_id = insert_map(world, map_id="87654321", status="READY")
        dormant_id = insert_map(
            world,
            map_id="76543210",
            status="DORMANT",
            world_x=2,
            world_y=0,
        )
        assert transition(world, ready_id, "SUSPENDED")["status"] == "SUSPENDED"
        assert transition(world, dormant_id, "SUSPENDED")["status"] == "SUSPENDED"
    finally:
        world.close()


@pytest.mark.parametrize(
    "current,target",
    [
        ("DORMANT", "DORMANT"),
        ("SUSPENDED", "DORMANT"),
        ("SUSPENDED", "SUSPENDED"),
    ],
)
def test_invalid_or_terminal_lifecycle_transitions_are_rejected(current, target):
    world = World(":memory:")
    try:
        map_id = insert_map(world, status=current)
        if current == target == "DORMANT":
            result = transition(world, map_id, target)
            assert result["status"] == "DORMANT"
        elif current == target == "SUSPENDED":
            result = transition(world, map_id, target)
            assert result["status"] == "SUSPENDED"
        else:
            with pytest.raises(ValueError, match="Invalid Map lifecycle transition"):
                transition(world, map_id, target)
    finally:
        world.close()


def test_lifecycle_transition_never_creates_a_map():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        before = world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0]
        transition(world, map_id, "DORMANT")
        transition(world, map_id, "READY")
        assert world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == before
    finally:
        world.close()
