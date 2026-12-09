import sqlite3

import pytest

from digit_world.core import World


def insert_map(
    world,
    map_id="87654321",
    map_seed="resource-layout-seed",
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
            map_seed,
            "resource-layout-visual-seed",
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
    return map_id


def rows_for_map(world, map_id):
    return [
        dict(row)
        for row in world.db.execute(
            "SELECT id,name,item,x,y,yield_min,yield_max,harvest_seconds,"
            "respawn_seconds,depleted_until,reserved_by,reserved_until,map_id "
            "FROM resource_nodes WHERE map_id=? ORDER BY id",
            (map_id,),
        ).fetchall()
    ]


def test_commit_resource_layout_inserts_generated_candidates_atomically():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        result = world._commit_map_resource_layout(map_id)
        rows = rows_for_map(world, map_id)

        assert result["map_id"] == map_id
        assert result["status"] == "COMMITTED"
        assert result["resource_count"] == 12
        assert result["generator_id"] == "starter_field_generator_v1"
        assert result["layout_version"] == 1
        assert len(result["resource_ids"]) == 12
        assert result["resource_ids"] == sorted(result["resource_ids"])
        assert rows and len(rows) == 12
        assert [row["id"] for row in rows] == result["resource_ids"]
        assert all(row["map_id"] == map_id for row in rows)
        assert all(row["depleted_until"] == 0 for row in rows)
        assert all(row["reserved_by"] is None for row in rows)
        assert all(row["reserved_until"] is None for row in rows)
    finally:
        world.close()


def test_resource_ids_are_deterministic_and_map_scoped():
    world = World(":memory:")
    try:
        first_map = insert_map(world, map_id="87654321", map_seed="same-seed")
        second_map = insert_map(
            world,
            map_id="76543210",
            map_seed="same-seed",
            world_x=2,
            world_y=0,
        )

        first = world._commit_map_resource_layout(first_map)
        second = world._commit_map_resource_layout(second_map)

        assert first["resource_ids"] != second["resource_ids"]
        assert all(resource_id.startswith(first_map + ":") for resource_id in first["resource_ids"])
        assert all(resource_id.startswith(second_map + ":") for resource_id in second["resource_ids"])
        first_positions = [(row["x"], row["y"]) for row in rows_for_map(world, first_map)]
        second_positions = [(row["x"], row["y"]) for row in rows_for_map(world, second_map)]
        assert first_positions == second_positions
    finally:
        world.close()


def test_retry_returns_sql_layout_without_duplicate_resources():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        first = world._commit_map_resource_layout(map_id)
        before = rows_for_map(world, map_id)
        second = world._commit_map_resource_layout(map_id)
        after = rows_for_map(world, map_id)

        assert second == first
        assert after == before
        assert len(after) == 12
    finally:
        world.close()


def test_sql_rows_are_authoritative_after_commit():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        committed = world._commit_map_resource_layout(map_id)
        first_id = committed["resource_ids"][0]
        world.db.execute(
            "UPDATE resource_nodes SET depleted_until=123,reserved_by='p1',reserved_until=456 "
            "WHERE id=?",
            (first_id,),
        )
        world.db.commit()

        retried = world._commit_map_resource_layout(map_id)
        row = world.db.execute(
            "SELECT depleted_until,reserved_by,reserved_until FROM resource_nodes WHERE id=?",
            (first_id,),
        ).fetchone()

        assert retried == committed
        assert row["depleted_until"] == 123
        assert row["reserved_by"] == "p1"
        assert row["reserved_until"] == 456
    finally:
        world.close()


def test_existing_conflicting_candidate_row_rejects_without_partial_insert():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        candidate = world._generate_map_candidate(
            map_seed="resource-layout-seed",
            template_id="starter_field_v1",
            generation_version=1,
            width=512,
            height=512,
        )["resources"][0]
        resource_id = map_id + ":" + candidate["candidate_id"]
        world.db.execute(
            "INSERT INTO resource_nodes("
            "id,name,item,x,y,yield_min,yield_max,harvest_seconds,"
            "respawn_seconds,map_id"
            ") VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                resource_id,
                "Conflicting Node",
                "stone",
                candidate["x"] + 1,
                candidate["y"],
                1,
                2,
                4.0,
                90.0,
                map_id,
            ),
        )
        world.db.commit()

        with pytest.raises(ValueError, match="Resource layout conflict"):
            world._commit_map_resource_layout(map_id)

        rows = rows_for_map(world, map_id)
        assert len(rows) == 1
        assert rows[0]["name"] == "Conflicting Node"
    finally:
        world.close()


def test_unrelated_existing_resources_block_layout_commit():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        world.db.execute(
            "INSERT INTO resource_nodes("
            "id,name,item,x,y,yield_min,yield_max,harvest_seconds,"
            "respawn_seconds,map_id"
            ") VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                "legacy-resource",
                "Legacy Node",
                "wood",
                100.0,
                100.0,
                1,
                2,
                3.0,
                60.0,
                map_id,
            ),
        )
        world.db.commit()

        with pytest.raises(ValueError, match="Map already has a different resource layout"):
            world._commit_map_resource_layout(map_id)

        assert [row["id"] for row in rows_for_map(world, map_id)] == ["legacy-resource"]
    finally:
        world.close()


def test_insert_failure_rolls_back_all_generated_resources():
    world = World(":memory:")
    try:
        map_id = insert_map(world)
        world.db.execute(
            "CREATE TRIGGER fail_generated_resource BEFORE INSERT ON resource_nodes "
            "WHEN NEW.id LIKE '87654321:resource-05' "
            "BEGIN SELECT RAISE(ABORT,'forced resource failure'); END"
        )
        world.db.commit()

        with pytest.raises(sqlite3.IntegrityError, match="forced resource failure"):
            world._commit_map_resource_layout(map_id)

        assert rows_for_map(world, map_id) == []
    finally:
        world.close()


def test_missing_or_unsupported_map_metadata_is_rejected_without_writes():
    world = World(":memory:")
    try:
        with pytest.raises(ValueError, match="Map not found"):
            world._commit_map_resource_layout("87654321")

        map_id = insert_map(world)
        world.db.execute(
            "UPDATE maps SET generation_version=2 WHERE map_id=?",
            (map_id,),
        )
        world.db.commit()
        with pytest.raises(ValueError, match="Unsupported generation version"):
            world._commit_map_resource_layout(map_id)
        assert rows_for_map(world, map_id) == []
    finally:
        world.close()


def test_initial_legacy_resources_are_not_rewritten():
    world = World(":memory:")
    try:
        initial = world.db.execute(
            "SELECT map_id FROM maps WHERE world_x=0 AND world_y=0"
        ).fetchone()["map_id"]
        before = rows_for_map(world, initial)

        with pytest.raises(ValueError, match="Map already has a different resource layout"):
            world._commit_map_resource_layout(initial)

        assert rows_for_map(world, initial) == before
    finally:
        world.close()
