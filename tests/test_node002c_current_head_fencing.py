"""NODE-002C RED: current-head gameplay commit fencing foundation.

The immutable NODE-002A record is NOT a trusted, mutable current head.
No test promotes a Node, commits gameplay, or enables movement/respawn.
All times and IDs are synthetic fixtures.
"""

import pytest
from digit_world.core import World


def mid(world):
    return world.db.execute(
        'SELECT map_id FROM maps WHERE world_x=0 AND world_y=0'
    ).fetchone()['map_id']


def lease(m):
    return {'lease_version': 1, 'map_id': m, 'node_id': 'node-a',
            'lease_id': 'lease-a', 'issued_at': 100.0, 'expires_at': 200.0}


def epoch(m):
    return {'record_version': 1, 'map_id': m, 'node_id': 'node-a',
            'lease_id': 'lease-a', 'region_epoch': 3, 'authority_version': 7}


def seed(world, m):
    world._commit_map_authority_lease(lease(m))
    world._commit_map_authority_epoch(epoch(m))


def check(world, m, **changes):
    request = {'map_id': m, 'node_id': 'node-a', 'lease_id': 'lease-a',
               'region_epoch': 3, 'authority_version': 7, 'now': 150.0}
    request.update(changes)
    return world._gameplay_authority_commit_readiness(**request)


def test_matching_immutable_records_do_not_grant_gameplay_commit():
    w = World(':memory:')
    try:
        m = mid(w); seed(w, m)
        result = check(w, m)
        assert result['authorized'] is False
        assert 'trusted_current_head' in result['missing']
        assert 'atomic_commit_fencing' in result['missing']
    finally:
        w.close()


def test_missing_authority_records_fail_closed():
    w = World(':memory:')
    try:
        with pytest.raises(ValueError):
            check(w, mid(w))
    finally:
        w.close()


@pytest.mark.parametrize('change', [
    {'node_id': 'old-node'}, {'lease_id': 'old-lease'},
    {'region_epoch': 2}, {'region_epoch': 4},
    {'authority_version': 6}, {'authority_version': 8},
    {'now': 99.0}, {'now': 200.0},
])
def test_stale_or_expired_authority_rejected(change):
    w = World(':memory:')
    try:
        m = mid(w); seed(w, m)
        with pytest.raises(ValueError, match='Map authority fencing rejected'):
            check(w, m, **change)
    finally:
        w.close()


@pytest.mark.parametrize('change', [
    {'region_epoch': True}, {'authority_version': True},
    {'now': float('nan')}, {'now': float('inf')},
])
def test_invalid_authority_values_rejected(change):
    w = World(':memory:')
    try:
        m = mid(w); seed(w, m)
        with pytest.raises(ValueError, match='Map authority fencing rejected'):
            check(w, m, **change)
    finally:
        w.close()


def test_cross_map_cannot_inherit_current_head():
    w = World(':memory:')
    try:
        m = mid(w); seed(w, m)
        with pytest.raises(ValueError):
            check(w, '87654321')
    finally:
        w.close()


def test_current_head_readiness_is_read_only_and_repeatable():
    w = World(':memory:')
    try:
        m = mid(w); seed(w, m)
        tables = ('metadata', 'players', 'actors', 'resource_nodes',
                  'map_warps', 'receipt_v2')
        before = {t: [tuple(r) for r in w.db.execute('SELECT * FROM '+t)]
                  for t in tables}
        assert check(w, m) == check(w, m)
        after = {t: [tuple(r) for r in w.db.execute('SELECT * FROM '+t)]
                 for t in tables}
        assert before == after
    finally:
        w.close()


def test_no_node_promotion_movement_or_respawn_activation():
    w = World(':memory:')
    try:
        m = mid(w); seed(w, m)
        assert check(w, m)['authorized'] is False
        assert w._movement_enforcement_enabled() is False
        assert not hasattr(w, '_enable_resource_respawn_enforcement')
        with pytest.raises(ValueError, match='Movement enforcement not ready'):
            w._activate_map_movement_enforcement(m, authority='central', attestation=None)
    finally:
        w.close()
