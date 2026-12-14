"""NODE-003 isolated 2.5D terrain and collision contract foundation.

Pure validation only. No movement integration, SQL writes, client APIs, or
production defaults for entity radii, slope limits, or sampling intervals.
"""

import math


def _number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(label + ' must be finite')
    return float(value)


def _point(point):
    if not isinstance(point, (tuple, list)) or len(point) != 2:
        raise ValueError('Expected XY position')
    return _number(point[0], 'x'), _number(point[1], 'y')


def validate_collision_shape(shape):
    if not isinstance(shape, dict) or shape.get('shape') != 'circle':
        raise ValueError('Explicit authoritative circle geometry required')
    radius = _number(shape.get('radius'), 'Collision radius')
    if radius < 0:
        raise ValueError('Collision radius cannot be negative')
    return {'shape': 'circle', 'radius': radius}


def _terrain(terrain):
    if not isinstance(terrain, dict) or terrain.get('terrain_version') != 1:
        raise ValueError('Unsupported or missing terrain contract')
    if not isinstance(terrain.get('map_id'), str) or not terrain['map_id']:
        raise ValueError('Terrain Map ID required')
    bounds = terrain.get('bounds')
    if not isinstance(bounds, (tuple, list)) or len(bounds) != 4:
        raise ValueError('Terrain bounds required')
    x0, y0, x1, y1 = (_number(v, 'Terrain bound') for v in bounds)
    if x0 >= x1 or y0 >= y1:
        raise ValueError('Invalid terrain bounds')
    field = terrain.get('heightfield')
    if not isinstance(field, (tuple, list)) or len(field) < 2:
        raise ValueError('Authoritative heightfield required')
    width = len(field[0]) if isinstance(field[0], (tuple, list)) else 0
    if width < 2 or any(not isinstance(row, (tuple, list)) or len(row) != width for row in field):
        raise ValueError('Invalid heightfield dimensions')
    heights = tuple(tuple(_number(v, 'Terrain height') for v in row) for row in field)
    if not isinstance(terrain.get('walkable'), bool):
        raise ValueError('Authoritative walkability required')
    return (x0, y0, x1, y1), heights


def query_terrain_height(terrain, x, y):
    bounds, heights = _terrain(terrain)
    x, y = _number(x, 'x'), _number(y, 'y')
    x0, y0, x1, y1 = bounds
    if not (x0 < x < x1 and y0 < y < y1):
        raise ValueError('Position outside Map bounds')
    fx = (x - x0) / (x1 - x0) * (len(heights[0]) - 1)
    fy = (y - y0) / (y1 - y0) * (len(heights) - 1)
    ix = min(int(fx), len(heights[0]) - 2)
    iy = min(int(fy), len(heights) - 2)
    tx, ty = fx - ix, fy - iy
    top = heights[iy][ix] * (1 - tx) + heights[iy][ix + 1] * tx
    bottom = heights[iy + 1][ix] * (1 - tx) + heights[iy + 1][ix + 1] * tx
    return {'map_id': terrain['map_id'], 'x': x, 'y': y,
            'height': top * (1 - ty) + bottom * ty,
            'walkable': terrain['walkable'], 'terrain_version': 1}


def collision_overlap(a, b):
    if not isinstance(a, dict) or not isinstance(b, dict):
        raise ValueError('Entity records required')
    if not a.get('map_id') or not b.get('map_id'):
        raise ValueError('Entity Map identity required')
    if a['map_id'] != b['map_id']:
        return False
    ar = validate_collision_shape(a.get('collision'))['radius']
    br = validate_collision_shape(b.get('collision'))['radius']
    return math.hypot(_number(a.get('x'), 'x') - _number(b.get('x'), 'x'),
                      _number(a.get('y'), 'y') - _number(b.get('y'), 'y')) <= ar + br


def _segment_distance(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    length_squared = dx * dx + dy * dy
    if length_squared == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_squared))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def validate_movement_path(map_id, start, end, terrain, moving_shape, blockers, rules):
    if not isinstance(map_id, str) or not map_id:
        raise ValueError('Map ID required')
    if not isinstance(terrain, dict) or terrain.get('map_id') != map_id:
        raise ValueError('Authoritative terrain Map mismatch')
    ax, ay = _point(start)
    bx, by = _point(end)
    moving_radius = validate_collision_shape(moving_shape)['radius']
    if not isinstance(rules, dict):
        raise ValueError('Movement rules required')
    max_slope = _number(rules.get('max_slope'), 'Max slope')
    sample_step = _number(rules.get('sample_step'), 'Sample step')
    if max_slope < 0 or sample_step <= 0:
        raise ValueError('Invalid movement rules')
    distance = math.hypot(bx - ax, by - ay)
    steps = max(1, math.ceil(distance / sample_step))
    previous = None
    endpoint_height = None
    for i in range(steps + 1):
        t = i / steps
        x, y = ax + t * (bx - ax), ay + t * (by - ay)
        surface = query_terrain_height(terrain, x, y)
        if not surface['walkable']:
            return {'allowed': False, 'reason': 'TERRAIN_BLOCKED'}
        if previous is not None:
            px, py, ph = previous
            horizontal = math.hypot(x - px, y - py)
            if horizontal > 0 and abs(surface['height'] - ph) / horizontal > max_slope:
                return {'allowed': False, 'reason': 'SLOPE_BLOCKED'}
        previous = x, y, surface['height']
        endpoint_height = surface['height']
    for blocker in blockers:
        if not isinstance(blocker, dict):
            raise ValueError('Invalid collision entity')
        if blocker.get('map_id') != map_id:
            continue
        radius = validate_collision_shape(blocker.get('collision'))['radius']
        px, py = _number(blocker.get('x'), 'Blocker x'), _number(blocker.get('y'), 'Blocker y')
        if _segment_distance(px, py, ax, ay, bx, by) <= moving_radius + radius:
            return {'allowed': False, 'reason': 'COLLISION'}
    return {'allowed': True, 'end': (bx, by), 'terrain_height': endpoint_height}
