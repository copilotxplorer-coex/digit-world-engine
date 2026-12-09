import json

import pytest

import digit_world.core as core_module
from digit_world.core import World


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


def insert_destination_map(world, map_id="87654321"):
    world.db.execute(
        "INSERT INTO maps("
        "map_id,world_x,world_y,template_id,map_seed,visual_seed,"
        "generation_version,asset_set_id,width,height,status,"
        "spawn_enabled,created_at"
        ") VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            map_id,
            1,
            0,
            "starter_field_v1",
            "rearm-map-seed",
            "rearm-visual-seed",
            1,
            "starter_field_v1",
            512,
            512,
            "READY",
            1,
            world.clock(),
        ),
    )
    warps = (
        ("north", 0.0, 248.0, 0.0, 232.0),
        ("east", 248.0, 0.0, 232.0, 0.0),
        ("south", 0.0, -248.0, 0.0, -232.0),
        ("west", -248.0, 0.0, -232.0, 0.0),
    )
    for direction, local_x, local_y, arrival_x, arrival_y in warps:
        world.db.execute(
            "INSERT INTO map_warps("
            "map_id,direction,local_x,local_y,arrival_x,arrival_y,"
            "activation_radius,enabled"
            ") VALUES(?,?,?,?,?,?,?,1)",
            (
                map_id,
                direction,
                local_x,
                local_y,
                arrival_x,
                arrival_y,
                3.0,
            ),
        )
    world.db.commit()
    return map_id


def prepare_and_commit(world, name="WarpRearmPlayer", operation_id="rearm-001"):
    confirmed = confirmed_player(world, name)
    destination_map_id = insert_destination_map(world)
    world.db.execute(
        "UPDATE players SET x=248,y=0 WHERE id=?",
        (confirmed["player_id"],),
    )
    world.db.commit()
    world.execute(
        confirmed["token"],
        "use_warp",
        {"operation_id": operation_id, "direction": "east"},
        request_id=operation_id,
    )
    committed = world.execute(
        confirmed["token"],
        "commit_warp_handoff",
        {"operation_id": operation_id},
        request_id="commit:" + operation_id,
    )
    return confirmed, destination_map_id, committed


def rearm_metadata(world, player_id):
    row = world.db.execute(
        "SELECT value FROM metadata WHERE key=?",
        ("warp_rearm:" + player_id,),
    ).fetchone()
    return json.loads(row["value"]) if row else None


def move(world, token, dx, dy, request_id):
    core_module.USE_REGION_RUNTIME = False
    return world.execute(
        token,
        "move",
        {"dx": dx, "dy": dy},
        request_id=request_id,
    )


def test_committed_handoff_marks_player_warp_disarmed():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, committed = prepare_and_commit(world)
        state = rearm_metadata(world, confirmed["player_id"])
        assert state["armed"] is False
        assert state["map_id"] == destination_map_id
        assert state["operation_id"] == "rearm-001"
        assert state["arrival_x"] == 232.0
        assert state["arrival_y"] == 0.0
        assert state["activation_radius"] == 3.0
    finally:
        world.close()


def test_immediate_reverse_warp_is_rejected_while_disarmed():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, committed = prepare_and_commit(
            world,
            name="WarpRearmBlocked",
        )
        with pytest.raises(ValueError, match="Warp is disarmed until exit"):
            world.execute(
                confirmed["token"],
                "use_warp",
                {"operation_id": "reverse-001", "direction": "west"},
                request_id="reverse-001",
            )
        assert world._p(confirmed["player_id"])["map_id"] == destination_map_id
    finally:
        world.close()


def test_move_within_arrival_radius_does_not_rearm():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, committed = prepare_and_commit(
            world,
            name="WarpRearmInside",
        )
        move(world, confirmed["token"], 1.0, 0.0, "inside-move")
        assert rearm_metadata(world, confirmed["player_id"])["armed"] is False
        with pytest.raises(ValueError, match="Warp is disarmed until exit"):
            world.execute(
                confirmed["token"],
                "use_warp",
                {"operation_id": "reverse-inside", "direction": "west"},
                request_id="reverse-inside",
            )
    finally:
        world.close()


def test_leaving_arrival_radius_rearms_warp_use():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, committed = prepare_and_commit(
            world,
            name="WarpRearmExit",
        )
        move(world, confirmed["token"], 4.0, 0.0, "exit-move")
        state = rearm_metadata(world, confirmed["player_id"])
        assert state["armed"] is True
        world.db.execute(
            "UPDATE players SET x=-248,y=0 WHERE id=?",
            (confirmed["player_id"],),
        )
        world.db.execute(
            "UPDATE actors SET move_after=0,state='idle',until_at=0 WHERE owner=?",
            (confirmed["player_id"],),
        )
        world.db.commit()
        reverse = world.execute(
            confirmed["token"],
            "use_warp",
            {"operation_id": "reverse-after-exit", "direction": "west"},
            request_id="reverse-after-exit",
        )
        assert reverse["status"] == "PREPARED"
        assert reverse["destination_map_id"] == committed["source_map_id"]
    finally:
        world.close()


def test_rejected_movement_does_not_rearm():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, committed = prepare_and_commit(
            world,
            name="WarpRearmRejectedMove",
        )
        before = rearm_metadata(world, confirmed["player_id"])
        with pytest.raises(ValueError, match="Finite move"):
            move(world, confirmed["token"], 6.0, 0.0, "rejected-move")
        assert rearm_metadata(world, confirmed["player_id"]) == before
    finally:
        world.close()


def test_committed_handoff_retry_does_not_rearm():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, committed = prepare_and_commit(
            world,
            name="WarpRearmRetry",
        )
        retried = world.execute(
            confirmed["token"],
            "commit_warp_handoff",
            {"operation_id": "rearm-001"},
            request_id="commit:rearm-001",
        )
        assert retried == committed
        assert rearm_metadata(world, confirmed["player_id"])["armed"] is False
    finally:
        world.close()


def test_rearm_state_is_isolated_per_player():
    world = World(":memory:")
    try:
        first, destination_map_id, committed = prepare_and_commit(
            world,
            name="WarpRearmFirst",
            operation_id="rearm-first",
        )
        second = confirmed_player(world, "WarpRearmSecond")
        assert rearm_metadata(world, first["player_id"])["armed"] is False
        assert rearm_metadata(world, second["player_id"]) is None
    finally:
        world.close()
