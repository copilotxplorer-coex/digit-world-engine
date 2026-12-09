import json
import math

import pytest

from digit_world.core import World


RESERVED_POINTS = {
    (0.0, 248.0),
    (248.0, 0.0),
    (0.0, -248.0),
    (-248.0, 0.0),
    (0.0, 232.0),
    (232.0, 0.0),
    (0.0, -232.0),
    (-232.0, 0.0),
}


def generate(world, seed="generator-seed-a", template="starter_field_v1", version=1):
    return world._generate_map_candidate(
        map_seed=seed,
        template_id=template,
        generation_version=version,
        width=512,
        height=512,
    )


def test_same_inputs_produce_byte_stable_candidate_layout():
    world = World(":memory:")
    try:
        first = generate(world)
        second = generate(world)
        assert first == second
        assert json.dumps(first, sort_keys=True, separators=(",", ":")) == json.dumps(
            second,
            sort_keys=True,
            separators=(",", ":"),
        )
    finally:
        world.close()


def test_different_seed_changes_resource_layout():
    world = World(":memory:")
    try:
        first = generate(world, seed="generator-seed-a")
        second = generate(world, seed="generator-seed-b")
        assert first["resources"] != second["resources"]
        assert first["reserved"] == second["reserved"]
    finally:
        world.close()


def test_generator_contract_has_stable_template_and_version_metadata():
    world = World(":memory:")
    try:
        candidate = generate(world)
        assert candidate["template_id"] == "starter_field_v1"
        assert candidate["generation_version"] == 1
        assert candidate["width"] == 512
        assert candidate["height"] == 512
        assert candidate["generator_id"] == "starter_field_generator_v1"
        assert candidate["layout_version"] == 1
    finally:
        world.close()


def test_candidate_reserves_warps_arrivals_spawn_and_primary_routes():
    world = World(":memory:")
    try:
        candidate = generate(world)
        reserved = candidate["reserved"]
        assert reserved["warp_points"] == [
            {"direction": "north", "x": 0.0, "y": 248.0, "radius": 3.0},
            {"direction": "east", "x": 248.0, "y": 0.0, "radius": 3.0},
            {"direction": "south", "x": 0.0, "y": -248.0, "radius": 3.0},
            {"direction": "west", "x": -248.0, "y": 0.0, "radius": 3.0},
        ]
        assert reserved["arrival_points"] == [
            {"direction": "north", "x": 0.0, "y": 232.0, "radius": 3.0},
            {"direction": "east", "x": 232.0, "y": 0.0, "radius": 3.0},
            {"direction": "south", "x": 0.0, "y": -232.0, "radius": 3.0},
            {"direction": "west", "x": -232.0, "y": 0.0, "radius": 3.0},
        ]
        assert reserved["spawn_zone"] == {"x": 0.0, "y": 0.0, "radius": 16.0}
        assert reserved["primary_routes"] == [
            {"direction": "north", "axis": "y", "start": 16.0, "end": 248.0, "half_width": 6.0},
            {"direction": "east", "axis": "x", "start": 16.0, "end": 248.0, "half_width": 6.0},
            {"direction": "south", "axis": "y", "start": -16.0, "end": -248.0, "half_width": 6.0},
            {"direction": "west", "axis": "x", "start": -16.0, "end": -248.0, "half_width": 6.0},
        ]
    finally:
        world.close()


def test_resource_candidates_are_ordered_unique_and_inside_bounds():
    world = World(":memory:")
    try:
        resources = generate(world)["resources"]
        assert resources
        assert [item["candidate_id"] for item in resources] == sorted(
            item["candidate_id"] for item in resources
        )
        assert len({item["candidate_id"] for item in resources}) == len(resources)
        assert len({(item["x"], item["y"]) for item in resources}) == len(resources)
        for item in resources:
            assert -256 < item["x"] < 256
            assert -256 < item["y"] < 256
            assert item["item"] in {"stone", "wood", "fiber"}
            assert item["yield_min"] >= 1
            assert item["yield_max"] >= item["yield_min"]
    finally:
        world.close()


def point_to_segment_distance(point_x, point_y, route):
    if route["axis"] == "x":
        low = min(route["start"], route["end"])
        high = max(route["start"], route["end"])
        nearest_x = min(max(point_x, low), high)
        return math.hypot(point_x - nearest_x, point_y)
    low = min(route["start"], route["end"])
    high = max(route["start"], route["end"])
    nearest_y = min(max(point_y, low), high)
    return math.hypot(point_x, point_y - nearest_y)


def test_resources_do_not_overlap_reserved_safety_areas():
    world = World(":memory:")
    try:
        candidate = generate(world)
        reserved = candidate["reserved"]
        for resource in candidate["resources"]:
            x = resource["x"]
            y = resource["y"]
            assert (x, y) not in RESERVED_POINTS
            assert math.hypot(x, y) > reserved["spawn_zone"]["radius"]
            for point in reserved["warp_points"] + reserved["arrival_points"]:
                distance = math.hypot(x - point["x"], y - point["y"])
                assert distance > point["radius"] + 2.0
            for route in reserved["primary_routes"]:
                assert point_to_segment_distance(x, y, route) > route["half_width"] + 2.0
    finally:
        world.close()


def test_generator_is_read_only_for_sql_world_state():
    world = World(":memory:")
    try:
        before = {
            "maps": world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0],
            "warps": world.db.execute("SELECT COUNT(map_id) FROM map_warps").fetchone()[0],
            "resources": world.db.execute("SELECT COUNT(id) FROM resource_nodes").fetchone()[0],
            "players": world.db.execute("SELECT COUNT(id) FROM players").fetchone()[0],
        }
        generate(world)
        after = {
            "maps": world.db.execute("SELECT COUNT(map_id) FROM maps").fetchone()[0],
            "warps": world.db.execute("SELECT COUNT(map_id) FROM map_warps").fetchone()[0],
            "resources": world.db.execute("SELECT COUNT(id) FROM resource_nodes").fetchone()[0],
            "players": world.db.execute("SELECT COUNT(id) FROM players").fetchone()[0],
        }
        assert after == before
    finally:
        world.close()


@pytest.mark.parametrize(
    "template,version,width,height,error",
    [
        ("unknown_template", 1, 512, 512, "Unsupported Map template"),
        ("starter_field_v1", 2, 512, 512, "Unsupported generation version"),
        ("starter_field_v1", 1, 256, 512, "Unsupported Map dimensions"),
        ("starter_field_v1", 1, 512, 256, "Unsupported Map dimensions"),
    ],
)
def test_unsupported_generator_inputs_are_rejected(
    template,
    version,
    width,
    height,
    error,
):
    world = World(":memory:")
    try:
        with pytest.raises(ValueError, match=error):
            world._generate_map_candidate(
                map_seed="generator-seed-a",
                template_id=template,
                generation_version=version,
                width=width,
                height=height,
            )
    finally:
        world.close()
