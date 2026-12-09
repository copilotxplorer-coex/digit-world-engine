import sqlite3

import pytest

from digit_world.core import World


EXPANSION_COST = 100
RULESET_VERSION = "map_expansion_v1"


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


def prepare_pending_operation(
    world,
    name="AtomicExpansion",
    soul=150,
    operation_id="atomic-expand-001",
    direction="east",
    target_world_x=1,
    target_world_y=0,
    quoted_cost=EXPANSION_COST,
    ruleset_version=RULESET_VERSION,
):
    confirmed = confirmed_player(world, name)
    player_id = confirmed["player_id"]
    world.db.execute(
        "UPDATE players SET soul=? WHERE id=?",
        (soul, player_id),
    )
    world.db.commit()
    operation = world._create_map_expansion_operation(
        player_id,
        {
            "operation_id": operation_id,
            "direction": direction,
            "target_world_x": target_world_x,
            "target_world_y": target_world_y,
            "quoted_cost": quoted_cost,
            "ruleset_version": ruleset_version,
        },
    )
    operation = world._transition_map_expansion_operation(
        operation["operation_id"],
        "PENDING",
    )
    return player_id, operation


def operation_row(world, operation_id):
    return world.db.execute(
        "SELECT status,resulting_map_id FROM map_expansion_operations "
        "WHERE operation_id=?",
        (operation_id,),
    ).fetchone()


def map_count(world):
    return world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0]


def warp_count(world, map_id):
    return world.db.execute(
        "SELECT COUNT(direction) FROM map_warps WHERE map_id=?",
        (map_id,),
    ).fetchone()[0]


def test_atomic_commit_creates_map_warps_charges_soul_and_commits_operation():
    world = World(":memory:")
    try:
        player_id, operation = prepare_pending_operation(world)
        before_maps = map_count(world)

        result = world._commit_map_expansion_operation(operation["operation_id"])

        assert result["status"] == "COMMITTED"
        assert result["resulting_map_id"]
        assert len(result["resulting_map_id"]) == 8
        assert map_count(world) == before_maps + 1
        destination = world.db.execute(
            "SELECT world_x,world_y,template_id,asset_set_id,width,height,status,"
            "spawn_enabled,created_by FROM maps WHERE map_id=?",
            (result["resulting_map_id"],),
        ).fetchone()
        assert tuple(destination) == (
            1,
            0,
            "starter_field_v1",
            "starter_field_v1",
            512,
            512,
            "READY",
            1,
            player_id,
        )
        assert warp_count(world, result["resulting_map_id"]) == 4
        assert world._p(player_id)["soul"] == 50
        stored = operation_row(world, operation["operation_id"])
        assert stored["status"] == "COMMITTED"
        assert stored["resulting_map_id"] == result["resulting_map_id"]
    finally:
        world.close()


def test_committed_retry_returns_same_map_without_second_charge():
    world = World(":memory:")
    try:
        player_id, operation = prepare_pending_operation(
            world,
            name="AtomicRetry",
            soul=250,
        )
        first = world._commit_map_expansion_operation(operation["operation_id"])
        maps_after_first = map_count(world)
        balance_after_first = world._p(player_id)["soul"]

        second = world._commit_map_expansion_operation(operation["operation_id"])

        assert second == first
        assert map_count(world) == maps_after_first
        assert world._p(player_id)["soul"] == balance_after_first
        assert warp_count(world, first["resulting_map_id"]) == 4
    finally:
        world.close()


def test_insufficient_balance_rolls_back_everything():
    world = World(":memory:")
    try:
        player_id, operation = prepare_pending_operation(
            world,
            name="AtomicLowBalance",
            soul=99,
        )
        before_maps = map_count(world)

        with pytest.raises(ValueError, match="Insufficient Digit Soul"):
            world._commit_map_expansion_operation(operation["operation_id"])

        assert map_count(world) == before_maps
        assert world._p(player_id)["soul"] == 99
        assert operation_row(world, operation["operation_id"])["status"] == "PENDING"
    finally:
        world.close()


def test_existing_destination_rolls_back_without_charge():
    world = World(":memory:")
    try:
        player_id, operation = prepare_pending_operation(
            world,
            name="AtomicOccupied",
            soul=150,
        )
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
                "occupied-map-seed",
                "occupied-visual-seed",
                1,
                "starter_field_v1",
                512,
                512,
                "READY",
                1,
                world.clock(),
            ),
        )
        world.db.commit()
        before_maps = map_count(world)

        with pytest.raises(ValueError, match="Destination Map already exists"):
            world._commit_map_expansion_operation(operation["operation_id"])

        assert map_count(world) == before_maps
        assert world._p(player_id)["soul"] == 150
        assert operation_row(world, operation["operation_id"])["status"] == "PENDING"
    finally:
        world.close()


@pytest.mark.parametrize(
    "quoted_cost,ruleset_version,error",
    [
        (101, RULESET_VERSION, "Expansion quote mismatch"),
        (EXPANSION_COST, "map_expansion_v2", "Expansion ruleset mismatch"),
    ],
)
def test_quote_or_ruleset_mismatch_rolls_back(
    quoted_cost,
    ruleset_version,
    error,
):
    world = World(":memory:")
    try:
        player_id, operation = prepare_pending_operation(
            world,
            name="AtomicQuoteCheck" + str(quoted_cost),
            quoted_cost=quoted_cost,
            ruleset_version=ruleset_version,
        )
        before_maps = map_count(world)

        with pytest.raises(ValueError, match=error):
            world._commit_map_expansion_operation(operation["operation_id"])

        assert map_count(world) == before_maps
        assert world._p(player_id)["soul"] == 150
        assert operation_row(world, operation["operation_id"])["status"] == "PENDING"
    finally:
        world.close()


def test_source_map_or_target_coordinate_mismatch_rolls_back():
    world = World(":memory:")
    try:
        player_id, operation = prepare_pending_operation(
            world,
            name="AtomicTargetMismatch",
            target_world_x=2,
        )
        before_maps = map_count(world)

        with pytest.raises(ValueError, match="Expansion target mismatch"):
            world._commit_map_expansion_operation(operation["operation_id"])

        assert map_count(world) == before_maps
        assert world._p(player_id)["soul"] == 150
        assert operation_row(world, operation["operation_id"])["status"] == "PENDING"
    finally:
        world.close()


def test_warp_insert_failure_rolls_back_map_payment_and_operation():
    world = World(":memory:")
    try:
        player_id, operation = prepare_pending_operation(
            world,
            name="AtomicWarpFailure",
            soul=150,
        )
        source_map_id = world._p(player_id)["map_id"]
        world.db.execute(
            "CREATE TRIGGER fail_destination_warp BEFORE INSERT ON map_warps "
            "WHEN NEW.map_id != '" + source_map_id + "' "
            "BEGIN SELECT RAISE(ABORT,'forced warp failure'); END"
        )
        world.db.commit()
        before_maps = map_count(world)

        with pytest.raises(sqlite3.IntegrityError, match="forced warp failure"):
            world._commit_map_expansion_operation(operation["operation_id"])

        assert map_count(world) == before_maps
        assert world._p(player_id)["soul"] == 150
        stored = operation_row(world, operation["operation_id"])
        assert stored["status"] == "PENDING"
        assert stored["resulting_map_id"] is None
    finally:
        world.close()


def test_operation_must_be_pending_before_atomic_commit():
    world = World(":memory:")
    try:
        confirmed = confirmed_player(world, "AtomicPendingOnly")
        operation = world._create_map_expansion_operation(
            confirmed["player_id"],
            {
                "operation_id": "atomic-received-only",
                "direction": "east",
                "target_world_x": 1,
                "target_world_y": 0,
                "quoted_cost": 100,
                "ruleset_version": RULESET_VERSION,
            },
        )
        with pytest.raises(ValueError, match="must be PENDING"):
            world._commit_map_expansion_operation(operation["operation_id"])
        assert operation_row(world, operation["operation_id"])["status"] == "RECEIVED"
    finally:
        world.close()


def test_atomic_commit_does_not_move_player_or_start_handoff():
    world = World(":memory:")
    try:
        player_id, operation = prepare_pending_operation(
            world,
            name="AtomicNoHandoff",
            soul=150,
        )
        before = world.db.execute(
            "SELECT map_id,x,y FROM players WHERE id=?",
            (player_id,),
        ).fetchone()

        world._commit_map_expansion_operation(operation["operation_id"])

        after = world.db.execute(
            "SELECT map_id,x,y FROM players WHERE id=?",
            (player_id,),
        ).fetchone()
        assert tuple(after) == tuple(before)
        assert world.db.execute(
            "SELECT COUNT(key) FROM metadata WHERE key LIKE 'handoff:%'"
        ).fetchone()[0] == 0
    finally:
        world.close()
