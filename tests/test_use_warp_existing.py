import json

import pytest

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


def insert_destination_map(world, map_id="87654321", status="READY"):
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
            "existing-map-seed",
            "existing-visual-seed",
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
    return map_id


def set_east_warp_position(world, player_id):
    world.db.execute(
        "UPDATE players SET x=248,y=0 WHERE id=?",
        (player_id,),
    )
    world.db.commit()


def use_warp(world, token, operation_id="warp-existing-001", direction="east"):
    return world.execute(
        token,
        "use_warp",
        {
            "operation_id": operation_id,
            "direction": direction,
        },
        request_id=operation_id,
    )


def handoff_metadata(world, operation_id):
    row = world.db.execute(
        "SELECT value FROM metadata WHERE key=?",
        ("handoff:" + operation_id,),
    ).fetchone()
    return json.loads(row["value"]) if row else None


def test_use_warp_prepares_existing_destination_handoff_without_moving_player():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpExistingReady")
        destination_map_id = insert_destination_map(world)
        set_east_warp_position(world, confirmed["player_id"])
        before = world.db.execute(
            "SELECT map_id,x,y,soul FROM players WHERE id=?",
            (confirmed["player_id"],),
        ).fetchone()

        result = use_warp(world, confirmed["token"])

        assert result == {
            "operation_id": "warp-existing-001",
            "status": "PREPARED",
            "source_map_id": before["map_id"],
            "destination_map_id": destination_map_id,
            "direction": "east",
            "arrival_x": 232.0,
            "arrival_y": 0.0,
        }
        after = world.db.execute(
            "SELECT map_id,x,y,soul FROM players WHERE id=?",
            (confirmed["player_id"],),
        ).fetchone()
        assert tuple(after) == tuple(before)
        assert handoff_metadata(world, "warp-existing-001") == result
    finally:
        world.close()


def test_use_warp_retries_return_same_prepared_contract():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpExistingRetry")
        insert_destination_map(world)
        set_east_warp_position(world, confirmed["player_id"])
        first = use_warp(world, confirmed["token"])
        second = use_warp(world, confirmed["token"])
        assert second == first
        assert world.db.execute(
            "SELECT COUNT(key) FROM metadata WHERE key=?",
            ("handoff:warp-existing-001",),
        ).fetchone()[0] == 1
    finally:
        world.close()


def test_request_id_reused_with_different_direction_is_rejected():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpExistingConflict")
        insert_destination_map(world)
        set_east_warp_position(world, confirmed["player_id"])
        use_warp(world, confirmed["token"])
        with pytest.raises(ValueError, match="Request ID reused with different payload"):
            use_warp(
                world,
                confirmed["token"],
                operation_id="warp-existing-001",
                direction="north",
            )
    finally:
        world.close()


def test_use_warp_requires_authoritative_proximity():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpExistingOutside")
        insert_destination_map(world)
        with pytest.raises(ValueError, match="Warp is outside activation radius"):
            use_warp(world, confirmed["token"])
        assert handoff_metadata(world, "warp-existing-001") is None
    finally:
        world.close()


def test_use_warp_rejects_disabled_warp():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpExistingDisabled")
        insert_destination_map(world)
        player = world._p(confirmed["player_id"])
        world.db.execute(
            "UPDATE map_warps SET enabled=0 WHERE map_id=? AND direction='east'",
            (player["map_id"],),
        )
        set_east_warp_position(world, confirmed["player_id"])
        with pytest.raises(ValueError, match="Warp is unavailable"):
            use_warp(world, confirmed["token"])
        assert handoff_metadata(world, "warp-existing-001") is None
    finally:
        world.close()


def test_use_warp_rejects_undiscovered_destination_without_charge_or_creation():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpExistingMissing")
        world.db.execute(
            "UPDATE players SET x=248,y=0,soul=150 WHERE id=?",
            (confirmed["player_id"],),
        )
        world.db.commit()
        before_maps = world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0]
        with pytest.raises(ValueError, match="Destination Map is undiscovered"):
            use_warp(world, confirmed["token"])
        assert world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == before_maps
        assert world._p(confirmed["player_id"])["soul"] == 150
        assert handoff_metadata(world, "warp-existing-001") is None
    finally:
        world.close()


@pytest.mark.parametrize("status", ["DORMANT", "SUSPENDED"])
def test_use_warp_requires_ready_destination(status):
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpDest" + status.title())
        insert_destination_map(world, status=status)
        set_east_warp_position(world, confirmed["player_id"])
        with pytest.raises(ValueError, match="Destination Map is not READY"):
            use_warp(world, confirmed["token"])
        assert handoff_metadata(world, "warp-existing-001") is None
    finally:
        world.close()


def test_use_warp_is_blocked_during_combat():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpExistingCombat")
        insert_destination_map(world)
        set_east_warp_position(world, confirmed["player_id"])
        world.db.execute(
            "INSERT INTO combats(id,a,b,started,done) VALUES(?,?,?,?,0)",
            ("warp-combat", confirmed["player_id"], "enemy", world.clock()),
        )
        world.db.commit()
        with pytest.raises(ValueError, match="Warp is disabled during Combat"):
            use_warp(world, confirmed["token"])
        assert handoff_metadata(world, "warp-existing-001") is None
    finally:
        world.close()


def test_use_warp_rejects_post_defeat_resolution_state():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpExistingDefeat")
        insert_destination_map(world)
        set_east_warp_position(world, confirmed["player_id"])
        world.db.execute(
            "UPDATE actors SET resolved=1 WHERE owner=?",
            (confirmed["player_id"],),
        )
        world.db.commit()
        with pytest.raises(ValueError, match="Warp is disabled during post-defeat resolution"):
            use_warp(world, confirmed["token"])
        assert handoff_metadata(world, "warp-existing-001") is None
    finally:
        world.close()


def test_use_warp_rejects_direction_that_is_not_the_active_warp():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "WarpExistingDirection")
        insert_destination_map(world)
        set_east_warp_position(world, confirmed["player_id"])
        with pytest.raises(ValueError, match="Requested Warp is not in range"):
            use_warp(
                world,
                confirmed["token"],
                operation_id="warp-existing-north",
                direction="north",
            )
        assert handoff_metadata(world, "warp-existing-north") is None
    finally:
        world.close()
