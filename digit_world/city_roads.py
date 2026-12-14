"""CITY-003: exact reserved geometry for roads and the 64-unit City Center.

Internal-only, read-only geometry. Cell masks are an advisory spatial index,
not construction authorization. No gameplay SQL, collision, or client API.
"""

import math

from .spatial_cells import cell_at, cell_bounds

_CENTER = {'min_x': -32.0, 'max_x': 32.0, 'min_y': -32.0, 'max_y': 32.0}
_ROADS = (
    {'direction': 'north', 'min_x': -6.0, 'max_x': 6.0, 'min_y': 32.0, 'max_y': 248.0},
    {'direction': 'east', 'min_x': 32.0, 'max_x': 248.0, 'min_y': -6.0, 'max_y': 6.0},
    {'direction': 'south', 'min_x': -6.0, 'max_x': 6.0, 'min_y': -248.0, 'max_y': -32.0},
    {'direction': 'west', 'min_x': -248.0, 'max_x': -32.0, 'min_y': -6.0, 'max_y': 6.0},
)


def city_center_bounds():
    return dict(_CENTER)


def main_road_rectangles():
    return tuple(dict(road) for road in _ROADS)


def _inside(x, y, rectangle):
    return (rectangle['min_x'] <= x <= rectangle['max_x']
            and rectangle['min_y'] <= y <= rectangle['max_y'])


def reserved_at(x, y):
    """Return exact point reservations, not the entire cell's masks."""
    cell_at(x, y)
    result = []
    if _inside(x, y, _CENTER):
        result.append('CITY_CENTER')
    if any(_inside(x, y, road) for road in _ROADS):
        result.append('ROAD')
    return tuple(result)


def _overlaps(a, b):
    # Touching boundaries count as overlap, by contract.
    return (a['min_x'] <= b['max_x'] and b['min_x'] <= a['max_x']
            and a['min_y'] <= b['max_y'] and b['min_y'] <= a['max_y'])


def intersects_reserved_rectangle(min_x, min_y, max_x, max_y):
    """Check a complete axis-aligned footprint against exact reservations."""
    values = (min_x, min_y, max_x, max_y)
    if any(isinstance(v, bool) or not isinstance(v, (int, float))
           or not math.isfinite(v) for v in values):
        raise ValueError('Footprint coordinates must be finite numbers')
    if min_x > max_x or min_y > max_y:
        raise ValueError('Footprint bounds are reversed')
    if min_x < -256 or min_y < -256 or max_x > 256 or max_y > 256:
        raise ValueError('Footprint is outside Map bounds')
    footprint = {'min_x': min_x, 'min_y': min_y,
                 'max_x': max_x, 'max_y': max_y}
    return _overlaps(footprint, _CENTER) or any(
        _overlaps(footprint, road) for road in _ROADS
    )


def validate_main_road_connectivity():
    """Validate road continuity from center boundary to each Warp endpoint."""
    expected = (
        ('north', 0.0, 32.0, 0.0, 248.0),
        ('east', 32.0, 0.0, 248.0, 0.0),
        ('south', 0.0, -32.0, 0.0, -248.0),
        ('west', -32.0, 0.0, -248.0, 0.0),
    )
    roads = {road['direction']: road for road in _ROADS}
    if len(roads) != 4:
        return False
    for direction, start_x, start_y, end_x, end_y in expected:
        road = roads.get(direction)
        if road is None or not _inside(start_x, start_y, _CENTER):
            return False
        if not _inside(start_x, start_y, road) or not _inside(end_x, end_y, road):
            return False
        if direction in ('north', 'south'):
            if road['min_x'] != -6 or road['max_x'] != 6:
                return False
        elif road['min_y'] != -6 or road['max_y'] != 6:
            return False
    return True


def reserved_cells():
    """Conservative Map-local index of cells touching exact reserved shapes."""
    result = []
    for x in range(16):
        for y in range(16):
            bounds = cell_bounds(x, y)
            if _overlaps(bounds, _CENTER) or any(
                _overlaps(bounds, road) for road in _ROADS
            ):
                result.append((x, y))
    return tuple(result)
