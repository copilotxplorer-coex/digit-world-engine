"""NODE-003B.3B RED gate for opt-in movement enforcement.

All collision radii and rules are test fixtures. Existing maps must not be
silently converted to flat terrain, and no production flag is enabled here.
"""

import pytest

from digit_world.core import World


def first_map(world):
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


def definition(mid, kind, identifier):
    return {
        'collision_version': 1, 'map_id': mid,
        'entity_type': kind, 'entity_id': identifier,
        'geometry': {'shape': 'circle', 'radius': 1.0},
    }


def test_enforcement_disabled_by_default():
    world = World(':memory:')
    try:
        assert world._movement_enforcement_enabled() is False
    finally:
        world.close()


def test_readiness_rejects_missing_terrain_and_player_collision():
    world = World(':memory:')
    try:
        mid = first_map(world)
        result = world._movement_enforcement_readiness(mid, 'player-test')
        assert result['ready'] is False
        assert 'terrain' in result['missing']
        assert 'player_collision' in result['missing']
    finally:
        world.close()


def test_readiness_does_not_assume_movement_rules():
    world = World(':memory:')
    try:
        mid = first_map(world)
        world._commit_authoritative_map_terrain(mid, terrain(mid))
        world._commit_authoritative_collision_definition(
            definition(mid, 'player', 'player-test')
        )
        result = world._movement_enforcement_readiness(mid, 'player-test')
        assert result['ready'] is False
        assert 'movement_rules' in result['missing']
    finally:
        world.close()


def test_readiness_is_read_only():
    world = World(':memory:')
    try:
        mid = first_map(world)
        before = {
            table: [tuple(row) for row in world.db.execute('SELECT * FROM '+table)]
            for table in ('players', 'actors', 'resource_nodes', 'map_warps', 'metadata')
        }
        world._movement_enforcement_readiness(mid, 'player-test')
        after = {
            table: [tuple(row) for row in world.db.execute('SELECT * FROM '+table)]
            for table in before
        }
        assert after == before
    finally:
        world.close()


def test_enforcement_cannot_activate_without_complete_readiness():
    world = World(':memory:')
    try:
        mid = first_map(world)
        with pytest.raises(ValueError, match='Movement enforcement not ready'):
            world._enable_movement_enforcement(mid, 'player-test', authority='central')
        assert world._movement_enforcement_enabled() is False
    finally:
        world.close()


def test_noncentral_cannot_activate_enforcement():
    world = World(':memory:')
    try:
        mid = first_map(world)
        with pytest.raises(ValueError, match='Central authority required'):
            world._enable_movement_enforcement(mid, 'player-test', authority='node')
        assert world._movement_enforcement_enabled() is False
    finally:
        world.close()


def test_readiness_never_enables_city004b_respawn():
    world = World(':memory:')
    try:
        mid = first_map(world)
        world._movement_enforcement_readiness(mid, 'player-test')
        assert world._movement_enforcement_enabled() is False
        assert not hasattr(world, '_enable_resource_respawn_enforcement')
    finally:
        world.close()
