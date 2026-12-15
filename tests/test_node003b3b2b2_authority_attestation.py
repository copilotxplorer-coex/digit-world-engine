"""NODE-003B.3B.2B.2 RED: authority attestation foundation.

Fail closed until NODE-001 leases, NODE-002 epoch fencing and both movement
paths are authoritative. No test enables movement or resource respawn.
"""

import copy
import pytest
from digit_world.core import World


def map_id(world):
    return world.db.execute(
        'SELECT map_id FROM maps WHERE world_x=0 AND world_y=0'
    ).fetchone()['map_id']


def attestation(mid):
    return {
        'attestation_version': 1,
        'map_id': mid,
        'region_epoch': 1,
        'authority_version': 1,
        'node_id': 'node-test',
        'ruleset_version': 1,
        'terrain_version': 1,
        'dependency_digest': 'a' * 64,
        'runtime_path_ready': True,
        'local_path_ready': True,
    }


def test_attestation_validation_requires_current_trusted_authority():
    world = World(':memory:')
    try:
        mid = map_id(world)
        result = world._movement_activation_attestation_readiness(mid, attestation(mid))
        assert result['ready'] is False
        assert 'map_authority' in result['missing']
        assert 'epoch_fencing' in result['missing']
    finally:
        world.close()


@pytest.mark.parametrize('change', [
    {'attestation_version': 2},
    {'map_id': '87654321'},
    {'region_epoch': 0},
    {'region_epoch': True},
    {'authority_version': -1},
    {'node_id': ''},
    {'dependency_digest': 'invalid'},
    {'runtime_path_ready': False},
    {'local_path_ready': False},
])
def test_invalid_or_unready_attestation_is_never_accepted(change):
    world = World(':memory:')
    try:
        mid = map_id(world)
        payload = dict(attestation(mid), **change)
        with pytest.raises(ValueError, match='Movement activation attestation rejected'):
            world._movement_activation_attestation_readiness(mid, payload)
        assert world._movement_enforcement_enabled() is False
    finally:
        world.close()


def test_missing_attestation_is_rejected_without_side_effects():
    world = World(':memory:')
    try:
        mid = map_id(world)
        before = [tuple(row) for row in world.db.execute('SELECT * FROM metadata')]
        with pytest.raises(ValueError, match='Movement activation attestation rejected'):
            world._movement_activation_attestation_readiness(mid, None)
        assert [tuple(row) for row in world.db.execute('SELECT * FROM metadata')] == before
    finally:
        world.close()


def test_readiness_is_read_only_and_deterministic():
    world = World(':memory:')
    try:
        mid = map_id(world)
        payload = attestation(mid)
        original = copy.deepcopy(payload)
        tables = ('players', 'actors', 'resource_nodes', 'map_warps', 'metadata')
        before = {t: [tuple(r) for r in world.db.execute('SELECT * FROM ' + t)] for t in tables}
        a = world._movement_activation_attestation_readiness(mid, payload)
        b = world._movement_activation_attestation_readiness(mid, payload)
        assert a == b
        assert payload == original
        assert before == {t: [tuple(r) for r in world.db.execute('SELECT * FROM ' + t)] for t in tables}
    finally:
        world.close()


def test_central_cannot_activate_from_untrusted_attestation():
    world = World(':memory:')
    try:
        mid = map_id(world)
        with pytest.raises(ValueError, match='Movement enforcement not ready'):
            world._activate_map_movement_enforcement(
                map_id=mid, authority='central', attestation=attestation(mid)
            )
        assert world._movement_enforcement_enabled() is False
    finally:
        world.close()


def test_noncentral_activation_is_rejected_first():
    world = World(':memory:')
    try:
        mid = map_id(world)
        with pytest.raises(ValueError, match='Central authority required'):
            world._activate_map_movement_enforcement(
                map_id=mid, authority='node', attestation=attestation(mid)
            )
    finally:
        world.close()


def test_activation_never_changes_gameplay_or_respawn():
    world = World(':memory:')
    try:
        mid = map_id(world)
        tables = ('players', 'actors', 'resource_nodes', 'map_warps', 'metadata')
        before = {t: [tuple(r) for r in world.db.execute('SELECT * FROM ' + t)] for t in tables}
        with pytest.raises(ValueError, match='Movement enforcement not ready'):
            world._activate_map_movement_enforcement(
                map_id=mid, authority='central', attestation=attestation(mid)
            )
        assert before == {t: [tuple(r) for r in world.db.execute('SELECT * FROM ' + t)] for t in tables}
        assert world._movement_enforcement_enabled() is False
        assert not hasattr(world, '_enable_resource_respawn_enforcement')
    finally:
        world.close()
