"""NODE-003B.1 RED tests: persisted, authoritative per-Map terrain.

This contract intentionally does not enable production movement enforcement.
Synthetic heightfields and movement rules are test fixtures only.
"""

import copy
import json
import sqlite3

import pytest

from digit_world.core import World
from digit_world.terrain_collision import query_terrain_height, validate_movement_path


def map_id(world):
    return world.db.execute(
        'SELECT map_id FROM maps WHERE world_x=0 AND world_y=0'
    ).fetchone()['map_id']


def terrain(mid, heightfield=None, walkable=True):
    return {
        'terrain_version': 1,
        'map_id': mid,
        'bounds': [-256.0, -256.0, 256.0, 256.0],
        'heightfield': [[0.0, 0.0], [0.0, 0.0]] if heightfield is None else heightfield,
        'walkable': walkable,
    }


def store(world, mid, payload):
    return world._commit_authoritative_map_terrain(mid, payload, authority='central')


def load(world, mid):
    return world._load_authoritative_map_terrain(mid)


def test_no_terrain_record_fails_closed_without_creating_default():
    world = World(':memory:')
    try:
        mid = map_id(world)
        before = world.db.execute('SELECT COUNT(*) FROM maps').fetchone()[0]
        with pytest.raises(ValueError, match='Authoritative terrain unavailable'):
            load(world, mid)
        assert world.db.execute('SELECT COUNT(*) FROM maps').fetchone()[0] == before
    finally:
        world.close()


def test_central_commits_and_reads_exact_terrain_contract():
    world = World(':memory:')
    try:
        mid = map_id(world)
        payload = terrain(mid, [[1.0, 3.0], [5.0, 7.0]])
        result = store(world, mid, payload)
        assert result['map_id'] == mid
        assert result['terrain_version'] == 1
        assert result['status'] == 'COMMITTED'
        assert load(world, mid) == payload
        assert query_terrain_height(load(world, mid), 0.0, 0.0)['height'] == 4.0
    finally:
        world.close()


def test_non_central_authority_cannot_commit_terrain():
    world = World(':memory:')
    try:
        mid = map_id(world)
        with pytest.raises(ValueError, match='Central authority required'):
            world._commit_authoritative_map_terrain(
                mid, terrain(mid), authority='node'
            )
        with pytest.raises(ValueError, match='Authoritative terrain unavailable'):
            load(world, mid)
    finally:
        world.close()


def test_unknown_map_and_cross_map_payload_are_rejected():
    world = World(':memory:')
    try:
        mid = map_id(world)
        with pytest.raises(ValueError, match='Map not found'):
            store(world, '87654321', terrain('87654321'))
        with pytest.raises(ValueError, match='Terrain Map mismatch'):
            store(world, mid, terrain('87654321'))
        with pytest.raises(ValueError, match='Authoritative terrain unavailable'):
            load(world, mid)
    finally:
        world.close()


def test_unsupported_version_and_invalid_heightfield_are_rejected_atomically():
    world = World(':memory:')
    try:
        mid = map_id(world)
        invalid = [
            dict(terrain(mid), terrain_version=2),
            dict(terrain(mid), heightfield=None),
            dict(terrain(mid), heightfield=[[0.0], [1.0]]),
            dict(terrain(mid), heightfield=[[0.0, float('nan')], [0.0, 0.0]]),
        ]
        for payload in invalid:
            with pytest.raises(ValueError):
                store(world, mid, payload)
            with pytest.raises(ValueError, match='Authoritative terrain unavailable'):
                load(world, mid)
    finally:
        world.close()


def test_committed_retry_is_idempotent_and_conflicting_payload_rejected():
    world = World(':memory:')
    try:
        mid = map_id(world)
        payload = terrain(mid)
        first = store(world, mid, payload)
        assert store(world, mid, copy.deepcopy(payload)) == first
        with pytest.raises(ValueError, match='Terrain contract conflict'):
            store(world, mid, terrain(mid, [[1.0, 1.0], [1.0, 1.0]]))
        assert load(world, mid) == payload
    finally:
        world.close()


def test_persisted_terrain_survives_world_restart(tmp_path):
    path = tmp_path / 'terrain-persistence.sqlite3'
    first = World(path)
    try:
        mid = map_id(first)
        payload = terrain(mid, [[2.0, 2.0], [2.0, 2.0]])
        store(first, mid, payload)
    finally:
        first.close()
    second = World(path)
    try:
        assert load(second, mid) == payload
    finally:
        second.close()


def test_terrain_from_other_map_cannot_be_used_for_movement():
    world = World(':memory:')
    try:
        mid = map_id(world)
        store(world, mid, terrain(mid))
        with pytest.raises(ValueError, match='Authoritative terrain unavailable'):
            load(world, '87654321')
        with pytest.raises(ValueError, match='Authoritative terrain Map mismatch'):
            validate_movement_path(
                map_id='87654321', start=(0, 0), end=(2, 0),
                terrain=load(world, mid), moving_shape={'shape': 'circle', 'radius': 1.0},
                blockers=[], rules={'max_slope': 0.5, 'sample_step': 1.0},
            )
    finally:
        world.close()


def test_unwalkable_committed_terrain_blocks_validation():
    world = World(':memory:')
    try:
        mid = map_id(world)
        store(world, mid, terrain(mid, walkable=False))
        result = validate_movement_path(
            map_id=mid, start=(0, 0), end=(2, 0), terrain=load(world, mid),
            moving_shape={'shape': 'circle', 'radius': 1.0}, blockers=[],
            rules={'max_slope': 0.5, 'sample_step': 1.0},
        )
        assert result == {'allowed': False, 'reason': 'TERRAIN_BLOCKED'}
    finally:
        world.close()


def test_committing_terrain_does_not_change_player_or_movement_state():
    world = World(':memory:')
    try:
        mid = map_id(world)
        before_players = [tuple(row) for row in world.db.execute(
            'SELECT id,map_id,x,y FROM players ORDER BY id'
        )]
        before_actors = [tuple(row) for row in world.db.execute(
            'SELECT owner,state,move_after FROM actors ORDER BY owner'
        )]
        store(world, mid, terrain(mid))
        assert [tuple(row) for row in world.db.execute(
            'SELECT id,map_id,x,y FROM players ORDER BY id'
        )] == before_players
        assert [tuple(row) for row in world.db.execute(
            'SELECT owner,state,move_after FROM actors ORDER BY owner'
        )] == before_actors
    finally:
        world.close()


def test_terrain_commit_does_not_enable_respawn_enforcement():
    world = World(':memory:')
    try:
        mid = map_id(world)
        before = [tuple(row) for row in world.db.execute(
            'SELECT id,depleted_until,reserved_by,reserved_until FROM resource_nodes ORDER BY id'
        )]
        store(world, mid, terrain(mid))
        after = [tuple(row) for row in world.db.execute(
            'SELECT id,depleted_until,reserved_by,reserved_until FROM resource_nodes ORDER BY id'
        )]
        assert before == after
    finally:
        world.close()
