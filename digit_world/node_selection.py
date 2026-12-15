"""Pure Central-side Balanced Latency candidate ranking.

This does not issue a lease, epoch, checkpoint, or gameplay authority.
Eligibility, capacity, reliability and measured RTT must be supplied by
trusted upstream validation; this function does not measure or attest them.
"""

import math


def _unit(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(label + ' must be a finite numeric value')
    if not 0 <= value <= 1:
        raise ValueError(label + ' must be between 0 and 1')
    return value


def select_node_candidate(map_id, player_ids, candidates):
    """Minimize worst-player RTT among hard-gated candidates.

    Ties: higher spare capacity, higher reliability score, then node ID.
    Returns a candidate recommendation only, never an authority grant.
    """
    if not isinstance(map_id, str) or not map_id.strip():
        raise ValueError('Map ID required')
    if not isinstance(player_ids, (list, tuple)) or not player_ids:
        raise ValueError('At least one player is required')
    if any(not isinstance(p, str) or not p.strip() for p in player_ids):
        raise ValueError('Invalid player ID')
    if len(set(player_ids)) != len(player_ids):
        raise ValueError('Duplicate player ID')
    if not isinstance(candidates, (list, tuple)):
        raise ValueError('Candidate collection required')
    seen = set()
    ranked = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            raise ValueError('Invalid candidate record')
        node_id = candidate.get('node_id')
        if not isinstance(node_id, str) or not node_id.strip():
            raise ValueError('Invalid node ID')
        if node_id in seen:
            raise ValueError('Duplicate node ID')
        seen.add(node_id)
        for gate in ('eligible', 'capacity_ok', 'reliability_ok'):
            if type(candidate.get(gate)) is not bool:
                raise ValueError('Missing or invalid candidate gate: ' + gate)
        spare = _unit(candidate.get('spare_capacity'), 'Spare capacity')
        reliability = _unit(candidate.get('reliability_score'), 'Reliability score')
        measurements = candidate.get('rtt_ms')
        if not isinstance(measurements, dict) or set(measurements) != set(player_ids):
            raise ValueError('RTT measurements must cover exactly the requested players')
        for value in measurements.values():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError('RTT must be a finite nonnegative number')
        if not (candidate['eligible'] and candidate['capacity_ok'] and candidate['reliability_ok']):
            continue
        worst = max(measurements[p] for p in player_ids)
        ranked.append((worst, -spare, -reliability, node_id))
    if not ranked:
        return {'status': 'NO_CANDIDATE', 'node_id': None, 'authority_granted': False}
    worst, _, _, winner = min(ranked)
    return {'status': 'CANDIDATE', 'node_id': winner,
            'worst_rtt_ms': worst, 'authority_granted': False}
