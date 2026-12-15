"""NODE-001B RED: trusted Map lease authority validation foundation.

Lease persistence is NOT authorization. This suite requires a Central-owned
current-authority check and keeps NODE-002 fencing and movement disabled.
"""

import pytest
from digit_world.core import World


def map_id(world):
    return world.db.execute(
        'SELECT map_id FROM maps WHERE world_x=0 AND world_y=0'
    ).fetchone()['map_id']


def lease(mid):
    return {
        'lease_version': 1, 'map_id': mid,
        'node_id': 'node-fixture-a', 'lease_id': 'lease-fixture-001',
        'issued_at': 100.0, 'expires_at': 200.0,
    }


def check(world, mid, node='node-fixture-a', lease_id='lease-fixture-001', now=150.0):
    return world._validate_current_map_authority_lease(
        map_id=mid, node_id=node, lease_id=lease_id, now=now,
    )


def test_stored_lease_does_not_grant_trusted_authority():
    world = World(':memory:')
    try:
        mid = map_id(world)
        world._commit_map_authority_lease(lease(mid))
        result = check(world, mid)
        assert result['authorized'] is False
        assert 'epoch_fencing' in result['missing']
    finally:
        world.close()


def test_missing_lease_fails_closed():
    world = World(':memory:')
    try:
        with pytest.raises(ValueError, match='Map authority lease unavailable'):
            check(world, map_id(world))
    finally:
        world.close()


@pytest.mark.parametrize('node,lease_id,now', [
    ('wrong-node', 'lease-fixture-001', 150.0),
    ('node-fixture-a', 'wrong-lease', 150.0),
    ('node-fixture-a', 'lease-fixture-001', 99.0),
    ('node-fixture-a', 'lease-fixture-001', 200.0),
    ('node-fixture-a', 'lease-fixture-001', 201.0),
])
def test_mismatch_or_outside_lease_window_is_rejected(node, lease_id, now):
    world = World(':memory:')
    try:
        mid = map_id(world)
        world._commit_map_authority_lease(lease(mid))
        with pytest.raises(ValueError, match='Map authority lease rejected'):
            check(world, mid, node=node, lease_id=lease_id, now=now)
    finally:
        world.close()


@pytest.mark.parametrize('now', [True, float('nan'), float('inf'), -float('inf')])
def test_invalid_clock_values_rejected(now):
    world = World(':memory:')
    try:
        mid = map_id(world)
        world._commit_map_authority_lease(lease(mid))
        with pytest.raises(ValueError):
            check(world, mid, now=now)
    finally:
        world.close()


def test_unknown_map_does_not_inherit_authority():
    world = World(':memory:')
    try:
        mid = map_id(world)
        world._commit_map_authority_lease(lease(mid))
        with pytest.raises(ValueError):
            check(world, '87654321')
    finally:
        world.close()


def test_validation_is_read_only_and_repeatable():
    world = World(':memory:')
    try:
        mid = map_id(world)
        world._commit_map_authority_lease(lease(mid))
        tables = ('metadata', 'players', 'actors', 'resource_nodes', 'map_warps')
        before = {t: [tuple(r) for r in world.db.execute('SELECT * FROM '+t)] for t in tables}
        assert check(world, mid) == check(world, mid)
        after = {t: [tuple(r) for r in world.db.execute('SELECT * FROM '+t)] for t in tables}
        assert before == after
    finally:
        world.close()


def test_validation_does_not_enable_movement_or_respawn():
    world = World(':memory:')
    try:
        mid = map_id(world)
        world._commit_map_authority_lease(lease(mid))
        assert check(world, mid)['authorized'] is False
        assert world._movement_enforcement_enabled() is False
        assert not hasattr(world, '_enable_resource_respawn_enforcement')
    finally:
        world.close()
