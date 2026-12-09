import pytest

from digit_world.core import World


def insert_map(
    world,
    map_id,
    world_x,
    world_y,
    status="READY",
    spawn_enabled=1,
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
            "spawn-map-seed-" + map_id,
            "spawn-visual-seed-" + map_id,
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


def register(world, name):
    return world.execute(
        "",
        "key_register",
        {"name": name, "ack_key_loss": True},
    )


def player_map(world, player_id):
    return world.db.execute(
        "SELECT map_id FROM players WHERE id=?",
        (player_id,),
    ).fetchone()["map_id"]


def set_active_player(world, map_id, name="ActiveAnchor"):
    pending = register(world, name)
    world.db.execute(
        "UPDATE players SET map_id=? WHERE id=?",
        (map_id, pending["player_id"]),
    )
    world.db.execute(
        "UPDATE sessions SET online=1 WHERE owner=?",
        (pending["player_id"],),
    )
    world.db.commit()
    return pending["player_id"]


def test_new_player_selects_existing_eligible_map_within_ten_of_active_map():
    world = World(":memory:")
    try:
        initial = world.db.execute(
            "SELECT map_id FROM maps WHERE world_x=0 AND world_y=0"
        ).fetchone()["map_id"]
        insert_map(world, "87654321", 5, 5)
        set_active_player(world, initial)

        pending = register(world, "SpawnCandidate")

        assert player_map(world, pending["player_id"]) == "87654321"
        assert world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == 2
    finally:
        world.close()


def test_spawn_selection_excludes_maps_beyond_manhattan_distance_ten():
    world = World(":memory:")
    try:
        initial = world.db.execute(
            "SELECT map_id FROM maps WHERE world_x=0 AND world_y=0"
        ).fetchone()["map_id"]
        insert_map(world, "87654321", 10, 0)
        insert_map(world, "76543210", 10, 1)
        set_active_player(world, initial)

        pending = register(world, "SpawnDistance")

        assert player_map(world, pending["player_id"]) == "87654321"
    finally:
        world.close()


def test_spawn_selection_excludes_disabled_and_non_ready_maps():
    world = World(":memory:")
    try:
        initial = world.db.execute(
            "SELECT map_id FROM maps WHERE world_x=0 AND world_y=0"
        ).fetchone()["map_id"]
        insert_map(world, "87654321", 1, 0, spawn_enabled=0)
        insert_map(world, "76543210", 2, 0, status="DORMANT")
        insert_map(world, "65432109", 3, 0, status="SUSPENDED")
        insert_map(world, "54321098", 4, 0)
        set_active_player(world, initial)

        pending = register(world, "SpawnEligibility")

        assert player_map(world, pending["player_id"]) == "54321098"
    finally:
        world.close()


def test_spawn_selection_uses_deterministic_lowest_population_then_coordinates():
    world = World(":memory:")
    try:
        initial = world.db.execute(
            "SELECT map_id FROM maps WHERE world_x=0 AND world_y=0"
        ).fetchone()["map_id"]
        insert_map(world, "87654321", 1, 0)
        insert_map(world, "76543210", 0, 1)
        insert_map(world, "65432109", -1, 0)
        set_active_player(world, initial)
        occupied = register(world, "SpawnOccupied")
        world.db.execute(
            "UPDATE players SET map_id=? WHERE id=?",
            ("65432109", occupied["player_id"]),
        )
        world.db.commit()

        first = register(world, "SpawnOrderOne")
        second = register(world, "SpawnOrderTwo")

        assert player_map(world, first["player_id"]) == "76543210"
        assert player_map(world, second["player_id"]) == "87654321"
    finally:
        world.close()


def test_empty_world_uses_existing_initial_map_as_safe_active_anchor():
    world = World(":memory:")
    try:
        initial = world.db.execute(
            "SELECT map_id FROM maps WHERE world_x=0 AND world_y=0"
        ).fetchone()["map_id"]
        before_maps = world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0]

        pending = register(world, "SpawnFirstPlayer")

        assert player_map(world, pending["player_id"]) == initial
        assert world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == before_maps
    finally:
        world.close()


def test_registration_fails_when_no_existing_map_is_spawn_eligible():
    world = World(":memory:")
    try:
        world.db.execute("UPDATE maps SET spawn_enabled=0")
        world.db.commit()
        before_players = world.db.execute("SELECT COUNT(id) FROM players").fetchone()[0]
        before_maps = world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0]

        with pytest.raises(ValueError, match="No eligible spawn Map"):
            register(world, "SpawnUnavailable")

        assert world.db.execute("SELECT COUNT(id) FROM players").fetchone()[0] == before_players
        assert world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0] == before_maps
    finally:
        world.close()


def test_new_registration_does_not_rebalance_existing_players():
    world = World(":memory:")
    try:
        initial = world.db.execute(
            "SELECT map_id FROM maps WHERE world_x=0 AND world_y=0"
        ).fetchone()["map_id"]
        insert_map(world, "87654321", 1, 0)
        existing = set_active_player(world, initial, name="ExistingStable")
        before = player_map(world, existing)

        register(world, "SpawnNoRebalance")

        assert player_map(world, existing) == before
    finally:
        world.close()
