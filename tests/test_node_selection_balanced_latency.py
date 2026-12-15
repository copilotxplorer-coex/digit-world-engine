"""RED tests: Central-side Balanced Latency node candidate selection.

This is a pure, read-only decision contract, not a Node authority grant.
All thresholds and RTT values are synthetic fixtures, not live defaults.
"""

import copy
import math

import pytest

from digit_world.node_selection import select_node_candidate


def node(identifier, latency, *, eligible=True, capacity=True, reliable=True,
         spare_capacity=0.25, reliability_score=0.99):
    return {
        'node_id': identifier,
        'eligible': eligible,
        'capacity_ok': capacity,
        'reliability_ok': reliable,
        'spare_capacity': spare_capacity,
        'reliability_score': reliability_score,
        'rtt_ms': latency,
    }


def select(nodes, players=('p1', 'p2', 'p3')):
    return select_node_candidate(
        map_id='map-a',
        player_ids=list(players),
        candidates=copy.deepcopy(nodes),
    )


def test_minimizes_worst_player_rtt_not_mean_or_best_player():
    result = select([
        node('node-a', {'p1': 20, 'p2': 35, 'p3': 180}),
        node('node-b', {'p1': 65, 'p2': 70, 'p3': 85}),
        node('node-c', {'p1': 15, 'p2': 25, 'p3': 210}),
    ])
    assert result['status'] == 'CANDIDATE'
    assert result['node_id'] == 'node-b'
    assert result['worst_rtt_ms'] == 85
    assert result['authority_granted'] is False


def test_capacity_is_a_hard_gate_not_a_score_bonus():
    result = select([
        node('fast-overloaded', {'p1': 5, 'p2': 5, 'p3': 5}, capacity=False),
        node('eligible', {'p1': 50, 'p2': 55, 'p3': 60}),
    ])
    assert result['node_id'] == 'eligible'


def test_reliability_is_a_hard_gate():
    result = select([
        node('fast-unstable', {'p1': 5, 'p2': 5, 'p3': 5}, reliable=False),
        node('reliable', {'p1': 60, 'p2': 65, 'p3': 70}),
    ])
    assert result['node_id'] == 'reliable'


def test_authority_eligibility_is_a_hard_gate():
    result = select([
        node('unauthorized', {'p1': 1, 'p2': 1, 'p3': 1}, eligible=False),
        node('authorized', {'p1': 70, 'p2': 75, 'p3': 80}),
    ])
    assert result['node_id'] == 'authorized'


def test_tie_break_prefers_spare_capacity_then_reliability():
    result = select([
        node('less-spare', {'p1': 40, 'p2': 50, 'p3': 80}, spare_capacity=0.1),
        node('more-spare', {'p1': 60, 'p2': 70, 'p3': 80}, spare_capacity=0.4),
    ])
    assert result['node_id'] == 'more-spare'
    result = select([
        node('less-reliable', {'p1': 40, 'p2': 50, 'p3': 80}, reliability_score=0.97),
        node('more-reliable', {'p1': 60, 'p2': 70, 'p3': 80}, reliability_score=0.995),
    ])
    assert result['node_id'] == 'more-reliable'


def test_final_tie_break_is_stable_node_id_independent_of_input_order():
    candidates = [
        node('node-z', {'p1': 50, 'p2': 60, 'p3': 80}),
        node('node-a', {'p1': 50, 'p2': 60, 'p3': 80}),
    ]
    assert select(candidates)['node_id'] == 'node-a'
    assert select(list(reversed(candidates)))['node_id'] == 'node-a'


def test_no_eligible_nodes_returns_no_candidate_without_fallback():
    result = select([
        node('bad', {'p1': 1, 'p2': 2, 'p3': 3}, reliable=False),
    ])
    assert result['status'] == 'NO_CANDIDATE'
    assert result['node_id'] is None
    assert result['authority_granted'] is False


def test_missing_player_measurement_does_not_get_zero_latency():
    with pytest.raises(ValueError, match='RTT'):
        select([node('incomplete', {'p1': 10, 'p2': 20})])


@pytest.mark.parametrize('invalid', [-1, float('nan'), float('inf'), True, '10'])
def test_invalid_rtt_is_rejected(invalid):
    with pytest.raises(ValueError, match='RTT'):
        select([node('bad', {'p1': 10, 'p2': invalid, 'p3': 30})])


def test_duplicate_node_ids_are_rejected():
    with pytest.raises(ValueError, match='Duplicate'):
        select([
            node('same', {'p1': 20, 'p2': 30, 'p3': 40}),
            node('same', {'p1': 50, 'p2': 60, 'p3': 70}),
        ])


def test_empty_player_set_does_not_invent_a_latency_score():
    with pytest.raises(ValueError, match='player'):
        select([node('a', {})], players=())


def test_candidate_selection_is_pure_and_deterministic():
    candidates = [
        node('a', {'p1': 40, 'p2': 50, 'p3': 80}),
        node('b', {'p1': 50, 'p2': 60, 'p3': 70}),
    ]
    original = copy.deepcopy(candidates)
    assert select(candidates) == select(candidates)
    assert candidates == original


def test_selection_never_issues_lease_epoch_or_checkpoint():
    result = select([node('a', {'p1': 20, 'p2': 30, 'p3': 40})])
    assert result['authority_granted'] is False
    for forbidden in ('lease_id', 'region_epoch', 'authority_version',
                      'checkpoint_id', 'promoted', 'commit_id'):
        assert forbidden not in result


def test_internal_only_module_has_no_sql_or_network_side_effects():
    import inspect
    import digit_world.node_selection as module
    source = inspect.getsource(module)
    for forbidden in ('sqlite3', 'requests', 'INSERT INTO', 'UPDATE maps',
                      'http://', 'https://'):
        assert forbidden not in source
