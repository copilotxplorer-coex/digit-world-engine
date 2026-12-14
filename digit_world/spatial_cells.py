"""Internal-only spatial cell geometry for a centered 512-unit Map.

This module has no client API, SQL persistence, Node authority, or gameplay side effects.
"""

import math

MAP_HALF_EXTENT = 256
CELL_SIZE = 32
CELLS_PER_AXIS = 16


def _index(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Position must be a finite number")
    if not math.isfinite(value):
        raise ValueError("Position must be a finite number")
    if not -MAP_HALF_EXTENT < value < MAP_HALF_EXTENT:
        raise ValueError("Position outside Map movement bounds")
    return math.floor((value + MAP_HALF_EXTENT) / CELL_SIZE)


def cell_at(x, y):
    """Return (cell_x, cell_y), each from 0 through 15."""
    return (_index(x), _index(y))


def cell_id(cell_x, cell_y):
    """Return a deterministic Map-local identifier, not a globally unique ID."""
    _validate_cell(cell_x, cell_y)
    return f"cell-{cell_x:02d}-{cell_y:02d}"


def _validate_cell(cell_x, cell_y):
    for value in (cell_x, cell_y):
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < CELLS_PER_AXIS:
            raise ValueError("Cell index must be an integer from 0 to 15")


def cell_bounds(cell_x, cell_y):
    """Return half-open mathematical cell bounds; movement limits remain strict."""
    _validate_cell(cell_x, cell_y)
    min_x = -MAP_HALF_EXTENT + cell_x * CELL_SIZE
    min_y = -MAP_HALF_EXTENT + cell_y * CELL_SIZE
    return {
        "min_x": min_x,
        "max_x": min_x + CELL_SIZE,
        "min_y": min_y,
        "max_y": min_y + CELL_SIZE,
    }


def nearby_cells(cell_x, cell_y, radius=1):
    """Return sorted neighboring cells, including the origin, clipped to the Map."""
    _validate_cell(cell_x, cell_y)
    if isinstance(radius, bool) or not isinstance(radius, int) or radius < 0 or radius > 15:
        raise ValueError("Cell radius must be an integer from 0 to 15")
    return [
        (x, y)
        for x in range(max(0, cell_x - radius), min(15, cell_x + radius) + 1)
        for y in range(max(0, cell_y - radius), min(15, cell_y + radius) + 1)
    ]
