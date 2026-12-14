"""NODE-003B.2 RED tests: explicit, versioned collision definitions.

All radii in these tests are synthetic fixtures, never production defaults.
Definitions are internal-only and do not enable movement or respawn enforcement.
"""

import copy
import pytest

from digit_world.core import World


def initial_map(world):
    return world.db.execute(
        'SELECT map_id FROM maps WHERE world_x=0 AND world_y=0'
    ).fetchone()['map_id']


def definition(map_id, kind, identifier, radius=1.25):
    return {
        'collision_version': 1,
        'map_id': map_id,
        'entity_type': kind,
        'entity_id': identifier,
        'geometry': {'shape': 'circle', 'radius': radius},
    }


def commit(world, payload, authority='central'):
    return world._commit_authoritative_collision_definition(
        payload, authority=authority
    )


def load(world, map_id, kind, identifier):
    return world._load_authoritative_collision_definition(
        map_id, kind, identifier
    )


def test_missing_definition_fails_closed():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        with pytest.raises(ValueError, match='Authoritative collision unavailable'):
            load(world, mid, 'player', 'player-a')
    finally:
        world.close()


@pytest.mark.parametrize('kind,identifier', [
    ('player', 'player-a'),
    ('object', 'wall-a'),
    ('resource', 'starter-stone-01'),
])
def test_central_commits_exact_definition_for_each_entity_category(kind, identifier):
    world = World(':memory:')
    try:
        mid = initial_map(world)
        payload = definition(mid, kind, identifier)
        result = commit(world, payload)
        assert result == {
            'map_id': mid, 'entity_type': kind, 'entity_id': identifier,
            'collision_version': 1, 'status': 'COMMITTED',
        }
        assert load(world, mid, kind, identifier) == payload
    finally:
        world.close()


def test_no_implicit_player_or_resource_radius():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        for kind, identifier in [('player', 'player-a'), ('resource', 'starter-stone-01')]:
            with pytest.raises(ValueError, match='Authoritative collision unavailable'):
                load(world, mid, kind, identifier)
    finally:
        world.close()


def test_non_central_cannot_commit():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        with pytest.raises(ValueError, match='Central authority required'):
            commit(world, definition(mid, 'player', 'player-a'), authority='node')
        with pytest.raises(ValueError, match='Authoritative collision unavailable'):
            load(world, mid, 'player', 'player-a')
    finally:
        world.close()


def test_invalid_versions_types_and_geometry_are_rejected_without_writes():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        base = definition(mid, 'player', 'player-a')
        invalid = [
            dict(base, collision_version=2),
            dict(base, entity_type='decorative'),
            dict(base, geometry=None),
            dict(base, geometry={'shape': 'box', 'width': 2}),
            dict(base, geometry={'shape': 'circle', 'radius': -1}),
            dict(base, geometry={'shape': 'circle', 'radius': float('nan')}),
            dict(base, geometry={'shape': 'circle', 'radius': True}),
            dict(base, geometry={'shape': 'circle'}),
            dict(base, unexpected_field='not-allowed'),
        ]
        for payload in invalid:
            with pytest.raises(ValueError):
                commit(world, payload)
            with pytest.raises(ValueError, match='Authoritative collision unavailable'):
                load(world, mid, 'player', 'player-a')
    finally:
        world.close()


def test_missing_map_and_map_isolation():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        payload = definition(mid, 'object', 'wall-a')
        with pytest.raises(ValueError, match='Map not found'):
            commit(world, definition('87654321', 'object', 'wall-a'))
        commit(world, payload)
        with pytest.raises(ValueError, match='Authoritative collision unavailable'):
            load(world, '87654321', 'object', 'wall-a')
        assert load(world, mid, 'object', 'wall-a') == payload
    finally:
        world.close()


def test_idempotent_retry_and_payload_conflict():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        payload = definition(mid, 'resource', 'starter-stone-01')
        first = commit(world, payload)
        assert commit(world, copy.deepcopy(payload)) == first
        with pytest.raises(ValueError, match='Collision definition conflict'):
            commit(world, definition(mid, 'resource', 'starter-stone-01', radius=2.0))
        assert load(world, mid, 'resource', 'starter-stone-01') == payload
    finally:
        world.close()


def test_definitions_are_separate_by_entity_type():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        for kind in ('player', 'object', 'resource'):
            commit(world, definition(mid, kind, 'shared-id'))
        for kind in ('player', 'object', 'resource'):
            assert load(world, mid, kind, 'shared-id')['entity_type'] == kind
    finally:
        world.close()


def test_persistence_across_restart(tmp_path):
    db_path = tmp_path / 'collision-definitions.sqlite3'
    first = World(db_path)
    try:
        mid = initial_map(first)
        payload = definition(mid, 'object', 'wall-a')
        commit(first, payload)
    finally:
        first.close()
    second = World(db_path)
    try:
        assert load(second, mid, 'object', 'wall-a') == payload
    finally:
        second.close()


def test_commit_does_not_modify_gameplay_or_resource_state():
    world = World(':memory:')
    try:
        mid = initial_map(world)
        before = {}
        for table, columns in (
            ('players', 'id,map_id,x,y'),
            ('actors', 'owner,state,move_after'),
            ('resource_nodes', 'id,depleted_until,reserved_by,reserved_until'),
            ('objects', 'id,map_id,x,y,progress'),
        ):
            before[table] = [tuple(row) for row in world.db.execute(
                'SELECT ' + columns + ' FROM ' + table
            )]
        commit(world, definition(mid, 'player', 'player-a'))
        for table, columns in (
            ('players', 'id,map_id,x,y'),
            ('actors', 'owner,state,move_after'),
            ('resource_nodes', 'id,depleted_until,reserved_by,reserved_until'),
            ('objects', 'id,map_id,x,y,progress'),
        ):
            assert [tuple(row) for row in world.db.execute(
                'SELECT ' + columns + ' FROM ' + table
            )] == before[table]
    finally:
        world.close()
