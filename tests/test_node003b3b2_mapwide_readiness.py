"""NODE-003B.3B.2 RED contract: Map-wide readiness, no activation.

No fixture radius or ruleset is a production default. Tests do not enable
Runtime/Local movement enforcement or CITY-004B respawn enforcement.
"""

import copy

import pytest

from digit_world.core import World


def first_map(world):
    return world.db.execute(
        'SELECT map_id FROM maps WHERE world_x=0 AND world_y=0'
    ).fetchone()['map_id']


def terrain(mid):
    return {
        'terrain_version': 1, 'map_id': mid,
        'bounds': [-256.0, -256.0, 256.0, 256.0],
        'heightfield': [[0.0, 0.0], [0.0, 0.0]],
        'walkable': True,
    }


def collision(mid, kind, identifier):
    return {
        'collision_version': 1, 'map_id': mid,
        'entity_type': kind, 'entity_id': identifier,
        'geometry': {'shape': 'circle', 'radius': 1.0},
    }


def add_player(world, mid, identifier):
    world.db.execute(
        'INSERT INTO players(id,name,token,x,y,map_id) VALUES(?,?,?,?,?,?)',
        (identifier, identifier, 'token-'+identifier, 10.0, 10.0, mid),
    )
    world.db.execute(
        'INSERT OR REPLACE INTO sessions(owner,online) VALUES(?,1)',
        (identifier,),
    )
    world.db.commit()


def check(world, mid):
    return world._map_wide_movement_readiness(mid)


def test_empty_map_still_requires_terrain_rules_and_path_readiness():
    world = World(':memory:')
    try:
        mid = first_map(world)
        result = check(world, mid)
        assert result['map_id'] == mid
        assert result['ready'] is False
        assert 'terrain' in result['missing']
        assert 'movement_rules' in result['missing']
        assert 'movement_paths' in result['missing']
    finally:
        world.close()


def test_terrain_alone_does_not_make_map_ready():
    world = World(':memory:')
    try:
        mid = first_map(world)
        world._commit_authoritative_map_terrain(mid, terrain(mid))
        result = check(world, mid)
        assert result['ready'] is False
        assert 'terrain' not in result['missing']
        assert 'movement_rules' in result['missing']
    finally:
        world.close()


def test_every_online_player_requires_own_collision_definition():
    world = World(':memory:')
    try:
        mid = first_map(world)
        add_player(world, mid, 'player-a')
        add_player(world, mid, 'player-b')
        world._commit_authoritative_collision_definition(collision(mid, 'player', 'player-a'))
        result = check(world, mid)
        assert result['ready'] is False
        assert 'player:player-b' in result['missing_definitions']
        assert 'player:player-a' not in result['missing_definitions']
    finally:
        world.close()


def test_missing_object_and_resource_definitions_are_not_ignored():
    world = World(':memory:')
    try:
        mid = first_map(world)
        world.db.execute(
            'INSERT INTO objects(id,kind,x,y,progress,map_id) VALUES(?,?,?,?,?,?)',
            ('wall-1', 'wall', 20.0, 20.0, 4, mid),
        )
        world.db.commit()
        result = check(world, mid)
        assert result['ready'] is False
        assert 'object:wall-1' in result['missing_definitions']
        assert any(item.startswith('resource:') for item in result['missing_definitions'])
    finally:
        world.close()


def test_other_map_entities_do_not_affect_current_map_readiness():
    world = World(':memory:')
    try:
        mid = first_map(world)
        world.db.execute(
            'INSERT INTO maps(map_id,world_x,world_y,template_id,map_seed,visual_seed,'
            'generation_version,asset_set_id,width,height,status,spawn_enabled,created_at) '
            'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            ('87654321', 1, 0, 'starter_field_v1', 'other-seed', 'other-visual',
             1, 'starter_field_v1', 512, 512, 'READY', 1, world.clock()),
        )
        world.db.execute(
            'INSERT INTO objects(id,kind,x,y,progress,map_id) VALUES(?,?,?,?,?,?)',
            ('remote-wall', 'wall', 0.0, 0.0, 4, '87654321'),
        )
        world.db.commit()
        result = check(world, mid)
        assert 'object:remote-wall' not in result['missing_definitions']
    finally:
        world.close()


def test_map_wide_readiness_is_read_only_and_deterministic():
    world = World(':memory:')
    try:
        mid = first_map(world)
        before = {
            table: [tuple(row) for row in world.db.execute('SELECT * FROM '+table)]
            for table in ('players', 'sessions', 'objects', 'resource_nodes',
                          'actors', 'map_warps', 'metadata')
        }
        first = check(world, mid)
        second = check(world, mid)
        assert first == second
        after = {
            table: [tuple(row) for row in world.db.execute('SELECT * FROM '+table)]
            for table in before
        }
        assert before == after
    finally:
        world.close()


def test_missing_or_unknown_map_is_rejected():
    world = World(':memory:')
    try:
        with pytest.raises(ValueError, match='Map not found'):
            check(world, '87654321')
    finally:
        world.close()


def test_readiness_cannot_activate_runtime_or_local_movement():
    world = World(':memory:')
    try:
        mid = first_map(world)
        check(world, mid)
        assert world._movement_enforcement_enabled() is False
        with pytest.raises(ValueError, match='Movement enforcement not ready'):
            world._enable_movement_enforcement(mid, 'player-test', authority='central')
        assert world._movement_enforcement_enabled() is False
        assert not hasattr(world, '_enable_resource_respawn_enforcement')
    finally:
        world.close()
