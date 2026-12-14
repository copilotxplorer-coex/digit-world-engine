"""CITY-003 contract tests. Expected RED until city_roads is implemented."""

import pytest

from digit_world.city_roads import (
    city_center_bounds,
    main_road_rectangles,
    reserved_at,
    intersects_reserved_rectangle,
    validate_main_road_connectivity,
    reserved_cells,
)
from digit_world.spatial_cells import cell_at
from digit_world.zoning_masks import masks_at


def test_city_center_is_exactly_64_by_64():
    assert city_center_bounds() == {
        'min_x': -32.0, 'max_x': 32.0,
        'min_y': -32.0, 'max_y': 32.0,
    }


def test_four_main_roads_have_exact_12_unit_width():
    assert main_road_rectangles() == (
        {'direction': 'north', 'min_x': -6.0, 'max_x': 6.0,
         'min_y': 32.0, 'max_y': 248.0},
        {'direction': 'east', 'min_x': 32.0, 'max_x': 248.0,
         'min_y': -6.0, 'max_y': 6.0},
        {'direction': 'south', 'min_x': -6.0, 'max_x': 6.0,
         'min_y': -248.0, 'max_y': -32.0},
        {'direction': 'west', 'min_x': -248.0, 'max_x': -32.0,
         'min_y': -6.0, 'max_y': 6.0},
    )


def test_roads_connect_city_center_and_all_four_warps():
    assert validate_main_road_connectivity() is True
    for point in ((0, 248), (248, 0), (0, -248), (-248, 0)):
        assert 'ROAD' in reserved_at(*point)


def test_exact_geometry_does_not_reject_whole_road_cell():
    assert 'ROAD' in masks_at(20, 100)
    assert reserved_at(20, 100) == ()
    assert 'ROAD' in reserved_at(0, 100)
    assert 'CITY_CENTER' in reserved_at(20, 20)
    assert 'CITY_CENTER' not in reserved_at(33, 33)


def test_center_and_road_meet_without_gap():
    assert 'CITY_CENTER' in reserved_at(0, 32)
    assert 'ROAD' in reserved_at(0, 32)
    assert 'ROAD' in reserved_at(0, 33)
    assert 'ROAD' in reserved_at(33, 0)


def test_full_footprint_intersection_not_just_center_point():
    assert intersects_reserved_rectangle(7, 99, 21, 110) is False
    assert intersects_reserved_rectangle(5, 99, 21, 110) is True
    assert intersects_reserved_rectangle(31, 30, 40, 40) is True
    assert intersects_reserved_rectangle(33, 33, 40, 40) is False


def test_touching_reserved_boundary_is_conservatively_intersection():
    assert intersects_reserved_rectangle(6, 99, 10, 110) is True
    assert intersects_reserved_rectangle(32, 50, 40, 60) is False


def test_deterministic_map_local_reserved_cell_index():
    first = reserved_cells()
    assert first == reserved_cells()
    assert first
    assert len(first) == len(set(first))
    assert all(0 <= x < 16 and 0 <= y < 16 for x, y in first)
    assert cell_at(0, 0) in first
    assert cell_at(0, 248) in first
    assert cell_at(20, 100) in first


@pytest.mark.parametrize('rectangle', [
    (10, 10, 9, 20),
    (0, 0, 1, float('nan')),
    (-257, 0, -250, 10),
    (0, 0, 257, 10),
])
def test_invalid_footprints_rejected(rectangle):
    with pytest.raises(ValueError):
        intersects_reserved_rectangle(*rectangle)


def test_city_contract_is_internal_only_and_read_only():
    import inspect
    import digit_world.city_roads as module
    source = inspect.getsource(module)
    for forbidden in ('sqlite3', 'requests', 'INSERT INTO', 'UPDATE players', 'http://'):
        assert forbidden not in source
