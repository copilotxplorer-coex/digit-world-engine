"""NODE-003B.3 RED tests for a shared, fail-closed movement validation gate.

This contract intentionally does not activate validation in World._act yet.
All numerical values are synthetic fixtures, not production rules or radii.
"""

import copy

import pytest

from digit_world.core import World


def initial_map(world):
    return world.db.execute(
        'SELECT map_id FROM maps WHERE world_x=0 AND world_y=0'
    ).fetchone()['map_id']


def terrain(mid, walkable=True):
    return {
        'terrain_version': 1, 'map_id': mid,
        'bounds': [-256.0, -256.0, 256.0, 256.0],
        'heightfield': [[0.0, 0.0], [0.0, 0.0]],
        'walkable': walkable,
    }


def shape(mid, kind, identifier, radius=1.0):
    return {
        'collision_version': 1, 'map_id': mid,
        'entity_type': kind, 'entity_id': identifier,
        'geometry': {'shape': 'circle', 'radius': radius},
    }


def rules():
    return {'max_slope': 0.5, 'sample_step': 1.0}


def setup(world, mid, player_id='p1', walkable=True):
    world._commit_authoritative_map_terrain(mid, terrain(mid, walkable))
    world._commit_authoritative_collision_definition(shape(mid, 'player', player_id))


def validate(world, mid, start=(0.0, 0.0), end=(2.0, 0.0),
             player_id='p1', movement_rules=None, blockers=()):
    return world._validate_authoritative_move(
        map_id=mid, player_id=player_id, start=start, end=end,
        rules=rules() if movement_rules is None else movement_rules,
        blockers=list(blockers),
    )


def test_missing_terrain_fails_closed():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        world._commit_authoritative_collision_definition(shape(mid, 'player', 'p1'))
        with pytest.raises(ValueError, match='Authoritative terrain unavailable'):
            validate(world, mid)
    finally:
        world.close()


def test_missing_player_collision_definition_fails_closed():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        world._commit_authoritative_map_terrain(mid, terrain(mid))
        with pytest.raises(ValueError, match='Authoritative collision unavailable'):
            validate(world, mid)
    finally:
        world.close()


def test_missing_rules_do_not_get_synthetic_defaults():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        setup(world, mid)
        with pytest.raises(ValueError):
            validate(world, mid, movement_rules={})
    finally:
        world.close()


def test_validated_clear_path_uses_committed_terrain_and_player_geometry():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        setup(world, mid)
        result = validate(world, mid)
        assert result['allowed'] is True
        assert result['end'] == (2.0, 0.0)
        assert result['terrain_height'] == 0.0
    finally:
        world.close()


def test_committed_unwalkable_terrain_rejects_movement():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        setup(world, mid, walkable=False)
        result = validate(world, mid)
        assert result == {'allowed': False, 'reason': 'TERRAIN_BLOCKED'}
    finally:
        world.close()


def test_swept_collision_rejects_midpath_gameplay_object():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        setup(world, mid)
        world._commit_authoritative_collision_definition(shape(mid, 'object', 'wall-1'))
        result = validate(world, mid, end=(10.0, 0.0), blockers=[
            {'id': 'wall-1', 'entity_type': 'object', 'map_id': mid,
             'x': 5.0, 'y': 0.0},
        ])
        assert result == {'allowed': False, 'reason': 'COLLISION'}
    finally:
        world.close()


def test_cross_map_blocker_is_ignored():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        setup(world, mid)
        result = validate(world, mid, blockers=[
            {'id': 'remote', 'entity_type': 'object', 'map_id': '87654321',
             'x': 1.0, 'y': 0.0},
        ])
        assert result['allowed'] is True
    finally:
        world.close()


def test_missing_same_map_blocker_geometry_fails_closed():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        setup(world, mid)
        with pytest.raises(ValueError, match='Authoritative collision unavailable'):
            validate(world, mid, blockers=[
                {'id': 'unknown', 'entity_type': 'object', 'map_id': mid,
                 'x': 1.0, 'y': 0.0},
            ])
    finally:
        world.close()


def test_validation_is_read_only_for_gameplay_and_warp_state():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        setup(world, mid)
        before = {
            table: [tuple(row) for row in world.db.execute('SELECT * FROM '+table)]
            for table in ('players', 'actors', 'resource_nodes', 'map_warps')
        }
        validate(world, mid)
        after = {
            table: [tuple(row) for row in world.db.execute('SELECT * FROM '+table)]
            for table in before
        }
        assert after == before
    finally:
        world.close()
