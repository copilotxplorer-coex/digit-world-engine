"""CITY-004A: internal, read-only occupancy geometry foundation.

The caller must supply authoritative collision shapes. No default player,
object, or resource radius is inferred here. UNKNOWN never means CLEAR.
This module does not enforce respawn or modify gameplay state.
"""

import math

from .spatial_cells import cell_at, cell_bounds

CLEAR = 'CLEAR'
OCCUPIED = 'OCCUPIED'
UNKNOWN = 'UNKNOWN'


def _finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(label + ' must be a finite number')
    return float(value)


def _circle(geometry):
    if geometry is None:
        return None
    if not isinstance(geometry, dict) or geometry.get('shape') != 'circle':
        raise ValueError('Unsupported authoritative collision shape')
    radius = _finite(geometry.get('radius'), 'Collision radius')
    if radius < 0:
        raise ValueError('Collision radius must not be negative')
    return radius


def candidate_cells(x, y, radius):
    """Sorted conservative cells intersecting a circle's bounding box."""
    x = _finite(x, 'Position x')
    y = _finite(y, 'Position y')
    radius = _finite(radius, 'Collision radius')
    if radius < 0:
        raise ValueError('Collision radius must not be negative')
    cell_at(x, y)
    cells = []
    for cx in range(16):
        for cy in range(16):
            bounds = cell_bounds(cx, cy)
            if (bounds['min_x'] <= x + radius and bounds['max_x'] >= x - radius
                    and bounds['min_y'] <= y + radius and bounds['max_y'] >= y - radius):
                cells.append((cx, cy))
    return tuple(cells)


def check_resource_occupancy(resource, players, objects, resource_geometry):
    """Return CLEAR/OCCUPIED/UNKNOWN without changing any supplied records.

    Same-map online players and collidable objects are considered. Geometry
    must be explicitly supplied by an authoritative provider. Unsupported
    geometry is rejected; missing geometry produces UNKNOWN.
    """
    if not isinstance(resource, dict) or not resource.get('map_id'):
        raise ValueError('Resource Map identity is required')
    rx = _finite(resource.get('x'), 'Resource x')
    ry = _finite(resource.get('y'), 'Resource y')
    cell_at(rx, ry)
    resource_radius = _circle(resource_geometry)
    if resource_radius is None:
        return {'state': UNKNOWN, 'blocker_ids': []}
    blockers = []
    unknown = False
    for group, enabled_key in ((players, 'online'), (objects, 'collidable')):
        for entity in group:
            if not isinstance(entity, dict):
                raise ValueError('Invalid occupancy entity')
            if entity.get('map_id') != resource['map_id'] or entity.get(enabled_key) is not True:
                continue
            ex = _finite(entity.get('x'), 'Entity x')
            ey = _finite(entity.get('y'), 'Entity y')
            cell_at(ex, ey)
            radius = _circle(entity.get('collision'))
            if radius is None:
                unknown = True
                continue
            if math.hypot(ex - rx, ey - ry) <= resource_radius + radius:
                blockers.append(str(entity.get('id')))
    if blockers:
        return {'state': OCCUPIED, 'blocker_ids': sorted(set(blockers))}
    if unknown:
        return {'state': UNKNOWN, 'blocker_ids': []}
    return {'state': CLEAR, 'blocker_ids': []}
