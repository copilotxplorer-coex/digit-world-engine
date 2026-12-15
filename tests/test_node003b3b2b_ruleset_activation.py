"""NODE-003B.3B.2B RED contract: movement rules and safe activation.

No production movement enforcement is enabled by these tests. Numerical
rules below are synthetic fixtures, not defaults for live players.
"""

import copy
import pytest
from digit_world.core import World


def map_id(world):
    return world.db.execute(
        'SELECT map_id FROM maps WHERE world_x=0 AND world_y=0'
    ).fetchone()['map_id']


def rules(mid):
    return {
        'ruleset_version': 1,
        'map_id': mid,
        'max_slope': 0.5,
        'sample_step': 1.0,
    }


def commit(world, payload, authority='central'):
    return world._commit_authoritative_movement_ruleset(payload, authority=authority)


def load(world, mid):
    return world._load_authoritative_movement_ruleset(mid)


def test_missing_ruleset_fails_closed():
    world = World(':memory:')
    try:
        with pytest.raises(ValueError, match='Authoritative movement rules unavailable'):
            load(world, map_id(world))
    finally:
        world.close()


def test_central_commits_explicit_versioned_ruleset():
    world = World(':memory:')
    try:
        mid = map_id(world)
        payload = rules(mid)
        result = commit(world, payload)
        assert result['status'] == 'COMMITTED'
        assert result['map_id'] == mid
        assert load(world, mid) == payload
    finally:
        world.close()


def test_noncentral_ruleset_commit_is_rejected():
    world = World(':memory:')
    try:
        mid = map_id(world)
        with pytest.raises(ValueError, match='Central authority required'):
            commit(world, rules(mid), authority='node')
        with pytest.raises(ValueError, match='Authoritative movement rules unavailable'):
            load(world, mid)
    finally:
        world.close()


@pytest.mark.parametrize('change', [
    {'ruleset_version': 2},
    {'max_slope': -1.0},
    {'sample_step': 0.0},
    {'sample_step': float('nan')},
    {'max_slope': True},
    {'unexpected': 'field'},
])
def test_invalid_rulesets_are_rejected_atomically(change):
    world = World(':memory:')
    try:
        mid = map_id(world)
        payload = dict(rules(mid), **change)
        with pytest.raises(ValueError):
            commit(world, payload)
        with pytest.raises(ValueError, match='Authoritative movement rules unavailable'):
            load(world, mid)
    finally:
        world.close()


def test_retry_is_idempotent_and_conflict_is_rejected():
    world = World(':memory:')
    try:
        mid = map_id(world)
        payload = rules(mid)
        first = commit(world, payload)
        assert commit(world, copy.deepcopy(payload)) == first
        with pytest.raises(ValueError, match='Movement ruleset conflict'):
            commit(world, dict(payload, max_slope=0.25))
        assert load(world, mid) == payload
    finally:
        world.close()


def test_unknown_map_and_cross_map_ruleset_are_rejected():
    world = World(':memory:')
    try:
        mid = map_id(world)
        with pytest.raises(ValueError, match='Map not found'):
            commit(world, rules('87654321'))
        commit(world, rules(mid))
        with pytest.raises(ValueError, match='Authoritative movement rules unavailable'):
            load(world, '87654321')
    finally:
        world.close()


def test_ruleset_persists_across_restart(tmp_path):
    db = tmp_path / 'movement-rules.sqlite3'
    first = World(db)
    try:
        mid = map_id(first)
        commit(first, rules(mid))
    finally:
        first.close()
    second = World(db)
    try:
        assert load(second, mid) == rules(mid)
    finally:
        second.close()


def test_ruleset_alone_does_not_activate_enforcement():
    world = World(':memory:')
    try:
        mid = map_id(world)
        commit(world, rules(mid))
        assert world._movement_enforcement_enabled() is False
        report = world._map_wide_movement_readiness(mid)
        assert report['ready'] is False
        with pytest.raises(ValueError, match='Movement enforcement not ready'):
            world._enable_movement_enforcement(mid, 'player-test', authority='central')
        assert world._movement_enforcement_enabled() is False
    finally:
        world.close()


def test_stale_or_missing_activation_attestation_fails_closed():
    world = World(':memory:')
    try:
        mid = map_id(world)
        with pytest.raises(ValueError, match='Movement enforcement not ready'):
            world._activate_map_movement_enforcement(
                map_id=mid,
                authority='central',
                attestation=None,
            )
        assert world._movement_enforcement_enabled() is False
    finally:
        world.close()


def test_noncentral_activation_is_rejected():
    world = World(':memory:')
    try:
        with pytest.raises(ValueError, match='Central authority required'):
            world._activate_map_movement_enforcement(
                map_id=map_id(world), authority='node', attestation=None
            )
    finally:
        world.close()


def test_ruleset_commit_does_not_change_gameplay_or_respawn():
    world = World(':memory:')
    try:
        mid = map_id(world)
        tables = ('players', 'actors', 'resource_nodes', 'map_warps')
        before = {table: [tuple(row) for row in world.db.execute('SELECT * FROM '+table)]
                  for table in tables}
        commit(world, rules(mid))
        after = {table: [tuple(row) for row in world.db.execute('SELECT * FROM '+table)]
                 for table in tables}
        assert before == after
        assert world._movement_enforcement_enabled() is False
        assert not hasattr(world, '_enable_resource_respawn_enforcement')
    finally:
        world.close()
