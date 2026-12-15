"""NODE-002B RED: compare lease and immutable epoch records, fail closed.

This read-only gate never grants gameplay authority. Fixture times and IDs
are synthetic; NODE-002C must separately fence commits and epoch transitions.
"""

import copy
import pytest
from digit_world.core import World


def mid(world):
    return world.db.execute('SELECT map_id FROM maps WHERE world_x=0 AND world_y=0').fetchone()['map_id']


def lease(map_id, node='node-a', lease_id='lease-a'):
    return {'lease_version': 1, 'map_id': map_id, 'node_id': node,
            'lease_id': lease_id, 'issued_at': 100.0, 'expires_at': 200.0}


def epoch(map_id, node='node-a', lease_id='lease-a', region_epoch=3, authority_version=7):
    return {'record_version': 1, 'map_id': map_id, 'node_id': node,
            'lease_id': lease_id, 'region_epoch': region_epoch,
            'authority_version': authority_version}


def seed(world, map_id, lease_payload=None, epoch_payload=None):
    world._commit_map_authority_lease(lease(map_id) if lease_payload is None else lease_payload)
    world._commit_map_authority_epoch(epoch(map_id) if epoch_payload is None else epoch_payload)


def check(world, map_id, node='node-a', lease_id='lease-a', region_epoch=3,
          authority_version=7, now=150.0):
    return world._validate_map_authority_fencing(
        map_id=map_id, node_id=node, lease_id=lease_id,
        region_epoch=region_epoch, authority_version=authority_version, now=now,
    )


def test_matching_records_do_not_yet_grant_gameplay_authority():
    w=World(':memory:')
    try:
        m=mid(w); seed(w,m)
        result=check(w,m)
        assert result['map_id']==m
        assert result['authorized'] is False
        assert 'gameplay_commit_fencing' in result['missing']
    finally: w.close()


@pytest.mark.parametrize('changes', [
    {'node':'old-node'}, {'lease_id':'old-lease'},
    {'region_epoch':2}, {'region_epoch':4},
    {'authority_version':6}, {'authority_version':8},
    {'now':99.0}, {'now':200.0}, {'now':201.0},
])
def test_stale_mismatched_or_expired_request_rejected(changes):
    w=World(':memory:')
    try:
        m=mid(w); seed(w,m)
        with pytest.raises(ValueError,match='Map authority fencing rejected'):
            check(w,m,**changes)
    finally: w.close()


@pytest.mark.parametrize('changes', [
    {'region_epoch':True}, {'region_epoch':0},
    {'authority_version':True}, {'authority_version':0},
    {'now':float('nan')}, {'now':float('inf')}, {'now':True},
])
def test_invalid_fencing_values_rejected(changes):
    w=World(':memory:')
    try:
        m=mid(w); seed(w,m)
        with pytest.raises(ValueError,match='Map authority fencing rejected'):
            check(w,m,**changes)
    finally: w.close()


def test_missing_lease_or_epoch_fails_closed():
    w=World(':memory:')
    try:
        m=mid(w)
        with pytest.raises(ValueError): check(w,m)
        w._commit_map_authority_lease(lease(m))
        with pytest.raises(ValueError): check(w,m)
    finally: w.close()


def test_stored_lease_epoch_disagreement_rejected():
    w=World(':memory:')
    try:
        m=mid(w)
        seed(w,m,epoch_payload=epoch(m,node='node-b'))
        with pytest.raises(ValueError,match='Map authority fencing rejected'):
            check(w,m)
    finally: w.close()


def test_other_map_cannot_inherit_current_authority():
    w=World(':memory:')
    try:
        m=mid(w); seed(w,m)
        with pytest.raises(ValueError): check(w,'87654321')
    finally: w.close()


def test_validation_is_repeatable_and_read_only():
    w=World(':memory:')
    try:
        m=mid(w); seed(w,m)
        tables=('metadata','players','actors','resource_nodes','map_warps')
        before={t:[tuple(r) for r in w.db.execute('SELECT * FROM '+t)] for t in tables}
        assert check(w,m)==check(w,m)
        assert before=={t:[tuple(r) for r in w.db.execute('SELECT * FROM '+t)] for t in tables}
    finally: w.close()


def test_validation_never_activates_movement_or_respawn():
    w=World(':memory:')
    try:
        m=mid(w); seed(w,m)
        assert check(w,m)['authorized'] is False
        assert w._movement_enforcement_enabled() is False
        assert not hasattr(w,'_enable_resource_respawn_enforcement')
    finally: w.close()
