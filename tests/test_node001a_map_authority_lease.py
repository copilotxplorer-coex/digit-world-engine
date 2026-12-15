"""NODE-001A RED: Central-owned Map authority lease storage foundation.

Lease times and node IDs here are synthetic test fixtures. This phase does
not activate movement enforcement, grant real Node authority, or promote a
standby Node. NODE-002 epoch fencing is a separate dependency.
"""

import copy
import pytest
from digit_world.core import World


def first_map(world):
    return world.db.execute(
        'SELECT map_id FROM maps WHERE world_x=0 AND world_y=0'
    ).fetchone()['map_id']


def lease(mid):
    return {
        'lease_version': 1,
        'map_id': mid,
        'node_id': 'node-fixture-a',
        'lease_id': 'lease-fixture-001',
        'issued_at': 100.0,
        'expires_at': 200.0,
    }


def commit(world, payload, authority='central'):
    return world._commit_map_authority_lease(payload, authority=authority)


def load(world, mid):
    return world._load_map_authority_lease(mid)


def test_missing_lease_fails_closed():
    world = World(':memory:')
    try:
        with pytest.raises(ValueError, match='Map authority lease unavailable'):
            load(world, first_map(world))
    finally:
        world.close()


def test_central_commits_exact_map_scoped_lease():
    world = World(':memory:')
    try:
        mid = first_map(world)
        payload = lease(mid)
        receipt = commit(world, payload)
        assert receipt == {'map_id': mid, 'lease_id': payload['lease_id'],
                           'status': 'COMMITTED'}
        assert load(world, mid) == payload
    finally:
        world.close()


def test_noncentral_cannot_issue_lease():
    world = World(':memory:')
    try:
        mid = first_map(world)
        with pytest.raises(ValueError, match='Central authority required'):
            commit(world, lease(mid), authority='node')
        with pytest.raises(ValueError, match='Map authority lease unavailable'):
            load(world, mid)
    finally:
        world.close()


@pytest.mark.parametrize('change', [
    {'lease_version': 2},
    {'lease_version': True},
    {'node_id': ''},
    {'lease_id': ''},
    {'issued_at': float('nan')},
    {'issued_at': True},
    {'expires_at': 100.0},
    {'expires_at': 99.0},
    {'expires_at': float('inf')},
    {'unexpected': 'field'},
])
def test_invalid_lease_rejected_atomically(change):
    world = World(':memory:')
    try:
        mid = first_map(world)
        with pytest.raises(ValueError):
            commit(world, dict(lease(mid), **change))
        with pytest.raises(ValueError, match='Map authority lease unavailable'):
            load(world, mid)
    finally:
        world.close()


def test_unknown_map_rejected_without_creating_map():
    world = World(':memory:')
    try:
        before = world.db.execute('SELECT COUNT(*) FROM maps').fetchone()[0]
        with pytest.raises(ValueError, match='Map not found'):
            commit(world, lease('87654321'))
        assert world.db.execute('SELECT COUNT(*) FROM maps').fetchone()[0] == before
    finally:
        world.close()


def test_idempotent_retry_and_conflicting_lease_rejected():
    world = World(':memory:')
    try:
        mid = first_map(world)
        payload = lease(mid)
        first = commit(world, payload)
        assert commit(world, copy.deepcopy(payload)) == first
        with pytest.raises(ValueError, match='Map authority lease conflict'):
            commit(world, dict(payload, node_id='node-fixture-b'))
        assert load(world, mid) == payload
    finally:
        world.close()


def test_lease_persists_across_restart(tmp_path):
    db = tmp_path / 'node001a-lease.sqlite3'
    first = World(db)
    try:
        mid = first_map(first)
        commit(first, lease(mid))
    finally:
        first.close()
    second = World(db)
    try:
        assert load(second, mid) == lease(mid)
    finally:
        second.close()


def test_expired_lease_never_grants_current_authority():
    world = World(':memory:')
    try:
        mid = first_map(world)
        commit(world, lease(mid))
        assert world._map_authority_lease_readiness(mid, now=201.0)['ready'] is False
    finally:
        world.close()


def test_stored_lease_alone_cannot_grant_movement_authority():
    world = World(':memory:')
    try:
        mid = first_map(world)
        commit(world, lease(mid))
        assert world._movement_enforcement_enabled() is False
        with pytest.raises(ValueError, match='Movement enforcement not ready'):
            world._activate_map_movement_enforcement(mid, authority='central', attestation=None)
        assert world._movement_enforcement_enabled() is False
    finally:
        world.close()


def test_lease_commit_does_not_modify_gameplay_or_respawn():
    world = World(':memory:')
    try:
        mid = first_map(world)
        tables = ('players', 'actors', 'resource_nodes', 'map_warps')
        before = {t: [tuple(r) for r in world.db.execute('SELECT * FROM '+t)] for t in tables}
        commit(world, lease(mid))
        after = {t: [tuple(r) for r in world.db.execute('SELECT * FROM '+t)] for t in tables}
        assert after == before
        assert not hasattr(world, '_enable_resource_respawn_enforcement')
    finally:
        world.close()
