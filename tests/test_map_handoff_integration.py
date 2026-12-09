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
            "handoff-map-seed",
            "handoff-visual-seed",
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


def prepare_handoff(world, name="HandoffReady", operation_id="handoff-001"):
    confirmed = confirmed_player(world, name)
    destination_map_id = insert_destination_map(world)
    world.db.execute(
        "UPDATE players SET x=248,y=0 WHERE id=?",
        (confirmed["player_id"],),
    )
    world.db.commit()
    prepared = world.execute(
        confirmed["token"],
        "use_warp",
        {"operation_id": operation_id, "direction": "east"},
        request_id=operation_id,
    )
    return confirmed, destination_map_id, prepared


def commit_handoff(world, token, operation_id="handoff-001"):
    return world.execute(
        token,
        "commit_warp_handoff",
        {"operation_id": operation_id},
        request_id="commit:" + operation_id,
    )


def handoff_metadata(world, operation_id):
    row = world.db.execute(
        "SELECT value FROM metadata WHERE key=?",
        ("handoff:" + operation_id,),
    ).fetchone()
    return json.loads(row["value"]) if row else None


def test_commit_handoff_moves_player_to_destination_exactly_once():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, prepared = prepare_handoff(world)

        result = commit_handoff(world, confirmed["token"])

        assert result == {
            "operation_id": "handoff-001",
            "status": "COMMITTED",
            "source_map_id": prepared["source_map_id"],
            "destination_map_id": destination_map_id,
            "direction": "east",
            "arrival_x": 232.0,
            "arrival_y": 0.0,
        }
        player = world._p(confirmed["player_id"])
        assert player["map_id"] == destination_map_id
        assert player["x"] == 232.0
        assert player["y"] == 0.0
        assert handoff_metadata(world, "handoff-001") == result
    finally:
        world.close()


def test_committed_handoff_retry_returns_same_result_without_second_move():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, prepared = prepare_handoff(
            world,
            name="HandoffRetry",
        )
        first = commit_handoff(world, confirmed["token"])
        world.db.execute(
            "UPDATE players SET x=240,y=5 WHERE id=?",
            (confirmed["player_id"],),
        )
        world.db.commit()

        second = commit_handoff(world, confirmed["token"])

        assert second == first
        player = world._p(confirmed["player_id"])
        assert player["map_id"] == destination_map_id
        assert player["x"] == 240
        assert player["y"] == 5
    finally:
        world.close()


def test_handoff_requires_prepared_contract():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "HandoffMissing")
        with pytest.raises(ValueError, match="Prepared handoff not found"):
            commit_handoff(world, confirmed["token"], "missing-handoff")
    finally:
        world.close()


def test_handoff_rejects_source_map_change_before_commit():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, prepared = prepare_handoff(
            world,
            name="HandoffSourceChanged",
        )
        world.db.execute(
            "UPDATE players SET map_id=? WHERE id=?",
            (destination_map_id, confirmed["player_id"]),
        )
        world.db.commit()

        with pytest.raises(ValueError, match="Handoff source Map mismatch"):
            commit_handoff(world, confirmed["token"])

        metadata = handoff_metadata(world, "handoff-001")
        assert metadata["status"] == "PREPARED"
    finally:
        world.close()


def test_handoff_rejects_destination_that_is_no_longer_ready():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, prepared = prepare_handoff(
            world,
            name="HandoffDestinationChanged",
        )
        world.db.execute(
            "UPDATE maps SET status='SUSPENDED' WHERE map_id=?",
            (destination_map_id,),
        )
        world.db.commit()

        with pytest.raises(ValueError, match="Destination Map is not READY"):
            commit_handoff(world, confirmed["token"])

        player = world._p(confirmed["player_id"])
        assert player["map_id"] == prepared["source_map_id"]
        assert player["x"] == 248
        assert player["y"] == 0
        assert handoff_metadata(world, "handoff-001")["status"] == "PREPARED"
    finally:
        world.close()


def test_handoff_rejects_combat_started_after_prepare():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, prepared = prepare_handoff(
            world,
            name="HandoffCombat",
        )
        world.db.execute(
            "INSERT INTO combats(id,a,b,started,done) VALUES(?,?,?,?,0)",
            ("handoff-combat", confirmed["player_id"], "enemy", world.clock()),
        )
        world.db.commit()

        with pytest.raises(ValueError, match="Handoff is disabled during Combat"):
            commit_handoff(world, confirmed["token"])

        assert world._p(confirmed["player_id"])["map_id"] == prepared["source_map_id"]
        assert handoff_metadata(world, "handoff-001")["status"] == "PREPARED"
    finally:
        world.close()


def test_handoff_rejects_post_defeat_state_started_after_prepare():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, prepared = prepare_handoff(
            world,
            name="HandoffDefeat",
        )
        world.db.execute(
            "UPDATE actors SET resolved=1 WHERE owner=?",
            (confirmed["player_id"],),
        )
        world.db.commit()

        with pytest.raises(ValueError, match="Handoff is disabled during post-defeat resolution"):
            commit_handoff(world, confirmed["token"])

        assert world._p(confirmed["player_id"])["map_id"] == prepared["source_map_id"]
        assert handoff_metadata(world, "handoff-001")["status"] == "PREPARED"
    finally:
        world.close()


def test_handoff_commit_resets_actor_to_idle_without_movement_cooldown():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, prepared = prepare_handoff(
            world,
            name="HandoffActorReset",
        )
        world.db.execute(
            "UPDATE actors SET state='moving',until_at=999,move_after=999 WHERE owner=?",
            (confirmed["player_id"],),
        )
        world.db.commit()

        commit_handoff(world, confirmed["token"])

        actor = world._actor(confirmed["player_id"])
        assert actor["state"] == "idle"
        assert actor["until_at"] == 0
        assert actor["move_after"] == 0
    finally:
        world.close()


def test_handoff_commit_is_atomic_when_metadata_update_fails():
    world = World(":memory:")
    try:
        confirmed, destination_map_id, prepared = prepare_handoff(
            world,
            name="HandoffAtomicFailure",
        )
        world.db.execute(
            "CREATE TRIGGER fail_handoff_commit BEFORE UPDATE ON metadata "
            "WHEN NEW.key='handoff:handoff-001' "
            "BEGIN SELECT RAISE(ABORT,'forced handoff failure'); END"
        )
        world.db.commit()

        with pytest.raises(Exception, match="forced handoff failure"):
            commit_handoff(world, confirmed["token"])

        player = world._p(confirmed["player_id"])
        assert player["map_id"] == prepared["source_map_id"]
        assert player["x"] == 248
        assert player["y"] == 0
        assert handoff_metadata(world, "handoff-001")["status"] == "PREPARED"
    finally:
        world.close()
