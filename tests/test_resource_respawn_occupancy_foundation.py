"""CITY-004A: occupancy foundation only, no respawn enforcement.

The geometry provider is authoritative. Unknown geometry is not clear space.
These tests must fail until the internal occupancy module exists.
"""

import copy

import pytest

from digit_world.resource_occupancy import (
    CLEAR,
    OCCUPIED,
    UNKNOWN,
    check_resource_occupancy,
    candidate_cells,
)


RESOURCE = {'id': 'resource-01', 'map_id': 'map-a', 'x': 0.0, 'y': 0.0}


def circle(radius):
    return {'shape': 'circle', 'radius': radius}


def actor(entity_id, x, y, map_id='map-a', geometry=None, online=True):
    return {'id': entity_id, 'map_id': map_id, 'x': x, 'y': y,
            'online': online, 'collision': geometry}


def obj(entity_id, x, y, map_id='map-a', geometry=None, collidable=True):
    return {'id': entity_id, 'map_id': map_id, 'x': x, 'y': y,
            'collidable': collidable, 'collision': geometry}


def check(resource=None, players=(), objects=(), resource_geometry=None):
    return check_resource_occupancy(
        resource=RESOURCE if resource is None else resource,
        players=list(players),
        objects=list(objects),
        resource_geometry=resource_geometry,
    )


def test_explicit_clear_when_geometry_is_known_and_no_occupants():
    assert check(resource_geometry=circle(1.0))['state'] == CLEAR


def test_overlapping_online_player_is_occupied():
    result = check(
        players=[actor('p1', 1.5, 0, geometry=circle(1.0))],
        resource_geometry=circle(1.0),
    )
    assert result['state'] == OCCUPIED
    assert result['blocker_ids'] == ['p1']


def test_exact_tangent_counts_as_occupied():
    assert check(
        players=[actor('p1', 2.0, 0, geometry=circle(1.0))],
        resource_geometry=circle(1.0),
    )['state'] == OCCUPIED


def test_distant_player_in_same_cell_is_not_occupied():
    assert check(
        players=[actor('p1', 20.0, 20.0, geometry=circle(1.0))],
        resource_geometry=circle(1.0),
    )['state'] == CLEAR


def test_other_map_player_and_object_are_ignored():
    assert check(
        players=[actor('p1', 0, 0, map_id='map-b', geometry=circle(1.0))],
        objects=[obj('o1', 0, 0, map_id='map-b', geometry=circle(1.0))],
        resource_geometry=circle(1.0),
    )['state'] == CLEAR


def test_offline_player_is_not_an_active_blocker():
    assert check(
        players=[actor('p1', 0, 0, geometry=circle(1.0), online=False)],
        resource_geometry=circle(1.0),
    )['state'] == CLEAR


def test_collidable_object_blocks_and_decorative_object_does_not():
    assert check(
        objects=[obj('o1', 1.0, 0, geometry=circle(1.0))],
        resource_geometry=circle(1.0),
    )['state'] == OCCUPIED
    assert check(
        objects=[obj('decor-01', 0, 0, geometry=None, collidable=False)],
        resource_geometry=circle(1.0),
    )['state'] == CLEAR


def test_missing_authoritative_resource_geometry_is_unknown():
    assert check()['state'] == UNKNOWN


def test_missing_player_geometry_near_resource_is_unknown_not_clear():
    assert check(
        players=[actor('p1', 0, 0, geometry=None)],
        resource_geometry=circle(1.0),
    )['state'] == UNKNOWN


def test_missing_collidable_object_geometry_is_unknown():
    assert check(
        objects=[obj('o1', 0, 0, geometry=None)],
        resource_geometry=circle(1.0),
    )['state'] == UNKNOWN


def test_known_overlap_takes_priority_over_unknown():
    result = check(
        players=[actor('unknown', 0, 0), actor('occupied', 0, 0, geometry=circle(1.0))],
        resource_geometry=circle(1.0),
    )
    assert result['state'] == OCCUPIED
    assert result['blocker_ids'] == ['occupied']


def test_spatial_broad_phase_includes_adjacent_boundary_cells():
    cells = candidate_cells(31.5, 0.0, 2.0)
    assert (8, 8) in cells
    assert (9, 8) in cells
    assert all(0 <= x < 16 and 0 <= y < 16 for x, y in cells)


def test_spatial_broad_phase_is_deterministic_and_map_bounded():
    first = candidate_cells(250.0, 250.0, 3.0)
    assert first == candidate_cells(250.0, 250.0, 3.0)
    assert len(first) == len(set(first))
    assert all(0 <= x < 16 and 0 <= y < 16 for x, y in first)


@pytest.mark.parametrize('invalid_radius', [-1.0, float('nan'), float('inf'), True])
def test_invalid_collision_radius_is_rejected(invalid_radius):
    with pytest.raises(ValueError):
        check(resource_geometry=circle(invalid_radius))


def test_occupancy_check_does_not_mutate_input_state():
    resource = copy.deepcopy(RESOURCE)
    players = [actor('p1', 0, 0, geometry=circle(1.0))]
    objects = [obj('o1', 3, 0, geometry=circle(1.0))]
    before = copy.deepcopy((resource, players, objects))
    check(resource, players, objects, circle(1.0))
    assert (resource, players, objects) == before


def test_foundation_has_no_sql_respawn_or_client_side_effects():
    import inspect
    import digit_world.resource_occupancy as module
    source = inspect.getsource(module)
    for forbidden in (
        'sqlite3', 'UPDATE resource_nodes', 'depleted_until=',
        'INSERT INTO', 'requests', 'http://',
    ):
        assert forbidden not in source
