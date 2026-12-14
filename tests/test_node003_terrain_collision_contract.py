"""NODE-003 RED contract: authoritative shared 2.5D gameplay.

This is a proposed internal interface. Fixtures are synthetic, not production
collision radii or movement thresholds. No gameplay integration is enabled.
"""

import copy
import math

import pytest

from digit_world.terrain_collision import (
    query_terrain_height,
    validate_collision_shape,
    validate_movement_path,
    collision_overlap,
)


MAP = 'map-a'
FLAT = {
    'terrain_version': 1,
    'map_id': MAP,
    'heightfield': ((0.0, 0.0), (0.0, 0.0)),
    'bounds': (-256.0, -256.0, 256.0, 256.0),
    'walkable': True,
}


def circle(radius):
    # Test-only fixture: does not establish a production player radius.
    return {'shape': 'circle', 'radius': radius}


def actor(entity_id, x, y, radius, map_id=MAP):
    return {'id': entity_id, 'map_id': map_id, 'x': x, 'y': y,
            'collision': circle(radius)}


def move(start, end, terrain=None, blockers=(), radius=1.0, rules=None):
    return validate_movement_path(
        map_id=MAP,
        start=start,
        end=end,
        terrain=FLAT if terrain is None else terrain,
        moving_shape=circle(radius),
        blockers=list(blockers),
        rules={'max_slope': 0.5, 'sample_step': 1.0} if rules is None else rules,
    )


def test_flat_terrain_query_is_authoritative_and_deterministic():
    first = query_terrain_height(FLAT, 10.0, 20.0)
    assert first == query_terrain_height(FLAT, 10.0, 20.0)
    assert first == {'map_id': MAP, 'x': 10.0, 'y': 20.0,
                     'height': 0.0, 'walkable': True, 'terrain_version': 1}


def test_height_query_rejects_out_of_bounds_and_nonfinite_coordinates():
    for x, y in ((256.0, 0.0), (-256.0, 0.0), (0.0, float('nan'))):
        with pytest.raises(ValueError):
            query_terrain_height(FLAT, x, y)


def test_missing_or_unsupported_heightfield_is_not_assumed_flat():
    terrain = dict(FLAT)
    del terrain['heightfield']
    with pytest.raises(ValueError):
        query_terrain_height(terrain, 0.0, 0.0)
    terrain = dict(FLAT, terrain_version=2)
    with pytest.raises(ValueError):
        query_terrain_height(terrain, 0.0, 0.0)


def test_collision_radius_requires_authoritative_explicit_shape():
    assert validate_collision_shape(circle(1.0)) == circle(1.0)
    for bad in (None, {'shape': 'circle'}, circle(-1.0),
                circle(float('nan')), circle(True)):
        with pytest.raises(ValueError):
            validate_collision_shape(bad)


def test_circle_overlap_includes_exact_tangency():
    assert collision_overlap(actor('a', 0, 0, 1.0), actor('b', 2, 0, 1.0)) is True
    assert collision_overlap(actor('a', 0, 0, 1.0), actor('b', 2.1, 0, 1.0)) is False


def test_entities_in_different_maps_do_not_collide():
    assert collision_overlap(actor('a', 0, 0, 1.0),
                             actor('b', 0, 0, 1.0, 'map-b')) is False


def test_valid_flat_movement_uses_shared_xy_not_client_type():
    result = move((0.0, 0.0), (2.0, 0.0))
    assert result['allowed'] is True
    assert result['end'] == (2.0, 0.0)
    assert result['terrain_height'] == 0.0


def test_movement_rejects_blocking_authoritative_entity():
    result = move((0.0, 0.0), (4.0, 0.0),
                  blockers=[actor('obstacle', 2.0, 0.0, 1.0)])
    assert result['allowed'] is False
    assert result['reason'] == 'COLLISION'


def test_swept_path_rejects_midpath_obstacle_even_if_endpoint_clear():
    result = move((0.0, 0.0), (10.0, 0.0),
                  blockers=[actor('middle', 5.0, 0.0, 1.0)])
    assert result['allowed'] is False
    assert result['reason'] == 'COLLISION'


def test_other_map_blocker_does_not_affect_movement():
    result = move((0.0, 0.0), (4.0, 0.0),
                  blockers=[actor('remote', 2.0, 0.0, 1.0, 'map-b')])
    assert result['allowed'] is True


def test_unwalkable_terrain_rejects_movement():
    terrain = dict(FLAT, walkable=False)
    result = move((0.0, 0.0), (2.0, 0.0), terrain=terrain)
    assert result['allowed'] is False
    assert result['reason'] == 'TERRAIN_BLOCKED'


def test_missing_collision_geometry_fails_closed():
    blocker = actor('unknown', 2.0, 0.0, 1.0)
    blocker['collision'] = None
    with pytest.raises(ValueError):
        move((0.0, 0.0), (4.0, 0.0), blockers=[blocker])


def test_path_validation_does_not_mutate_inputs():
    terrain = copy.deepcopy(FLAT)
    blockers = [actor('other', 20.0, 20.0, 1.0)]
    original = copy.deepcopy((terrain, blockers))
    move((0.0, 0.0), (2.0, 0.0), terrain=terrain, blockers=blockers)
    assert (terrain, blockers) == original


def test_internal_contract_does_not_depend_on_client_or_sql():
    import inspect
    import digit_world.terrain_collision as module
    source = inspect.getsource(module)
    for forbidden in ('sqlite3', 'requests', 'INSERT INTO', 'UPDATE players',
                      'Unity', 'Unreal', 'Godot', 'http://'):
        assert forbidden not in source
