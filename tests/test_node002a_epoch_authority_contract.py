"""NODE-002A RED: Central-owned, Map-scoped epoch/authority-version record.

This is storage/validation only. No Node gameplay authority, promotion,
movement enforcement, or resource respawn enforcement is enabled.
"""
import copy
import pytest
from digit_world.core import World


def first_map(world):
    return world.db.execute('SELECT map_id FROM maps WHERE world_x=0 AND world_y=0').fetchone()['map_id']


def record(mid, epoch=1, version=1, node='node-fixture-a'):
    return {'record_version': 1, 'map_id': mid, 'region_epoch': epoch,
            'authority_version': version, 'node_id': node,
            'lease_id': 'lease-fixture-001'}


def commit(world, payload, authority='central'):
    return world._commit_map_authority_epoch(payload, authority=authority)


def load(world, mid):
    return world._load_map_authority_epoch(mid)


def test_missing_epoch_record_fails_closed():
    w=World(':memory:')
    try:
        with pytest.raises(ValueError, match='Map authority epoch unavailable'):
            load(w, first_map(w))
    finally: w.close()


def test_central_commits_explicit_map_scoped_epoch_record():
    w=World(':memory:')
    try:
        mid=first_map(w); payload=record(mid)
        receipt=commit(w,payload)
        assert receipt['status']=='COMMITTED'
        assert receipt['map_id']==mid
        assert load(w,mid)==payload
    finally: w.close()


def test_noncentral_cannot_commit_epoch():
    w=World(':memory:')
    try:
        mid=first_map(w)
        with pytest.raises(ValueError, match='Central authority required'):
            commit(w,record(mid),authority='node')
        with pytest.raises(ValueError, match='Map authority epoch unavailable'):
            load(w,mid)
    finally: w.close()


@pytest.mark.parametrize('change', [
    {'record_version':2}, {'record_version':True},
    {'region_epoch':0}, {'region_epoch':True}, {'region_epoch':-1},
    {'authority_version':0}, {'authority_version':True},
    {'node_id':''}, {'lease_id':''}, {'unexpected':'field'},
])
def test_invalid_epoch_record_rejected_atomically(change):
    w=World(':memory:')
    try:
        mid=first_map(w)
        with pytest.raises(ValueError): commit(w,dict(record(mid),**change))
        with pytest.raises(ValueError, match='Map authority epoch unavailable'): load(w,mid)
    finally: w.close()


def test_unknown_map_rejected_without_creation():
    w=World(':memory:')
    try:
        before=w.db.execute('SELECT COUNT(*) FROM maps').fetchone()[0]
        with pytest.raises(ValueError, match='Map not found'):
            commit(w,record('87654321'))
        assert w.db.execute('SELECT COUNT(*) FROM maps').fetchone()[0]==before
    finally: w.close()


def test_identical_retry_idempotent_conflict_rejected():
    w=World(':memory:')
    try:
        mid=first_map(w); payload=record(mid)
        first=commit(w,payload)
        assert commit(w,copy.deepcopy(payload))==first
        with pytest.raises(ValueError, match='Map authority epoch conflict'):
            commit(w,record(mid,epoch=2))
        assert load(w,mid)==payload
    finally: w.close()


def test_stored_epoch_survives_restart(tmp_path):
    path=tmp_path/'node002a.sqlite3'; w=World(path)
    try:
        mid=first_map(w); commit(w,record(mid))
    finally: w.close()
    w=World(path)
    try: assert load(w,mid)==record(mid)
    finally: w.close()


def test_epoch_storage_does_not_grant_gameplay_authority():
    w=World(':memory:')
    try:
        mid=first_map(w); commit(w,record(mid))
        assert w._movement_enforcement_enabled() is False
        assert not hasattr(w,'_enable_resource_respawn_enforcement')
        with pytest.raises(ValueError,match='Movement enforcement not ready'):
            w._activate_map_movement_enforcement(mid,authority='central',attestation=None)
    finally: w.close()


def test_epoch_commit_preserves_gameplay_state():
    w=World(':memory:')
    try:
        mid=first_map(w)
        tables=('players','actors','resource_nodes','map_warps')
        before={t:[tuple(r) for r in w.db.execute('SELECT * FROM '+t)] for t in tables}
        commit(w,record(mid))
        assert before=={t:[tuple(r) for r in w.db.execute('SELECT * FROM '+t)] for t in tables}
    finally: w.close()
