"""CITY-002: internal-only, deterministic Map zoning masks.

Zoning is advisory spatial metadata. It does not grant building permission,
change collision, modify SQL, or create Node/Client authority.
"""

from .spatial_cells import cell_at, cell_bounds, cell_id

MAP_HALF = 256
CELL_SIZE = 32
GRID_SIZE = 16
MASK_NAMES = ('BUILDABLE', 'ROAD', 'WARP', 'ARRIVAL', 'SPAWN', 'LANDMARK')

_WARPS = ((0.0, 248.0), (248.0, 0.0), (0.0, -248.0), (-248.0, 0.0))
_ARRIVALS = ((0.0, 232.0), (232.0, 0.0), (0.0, -232.0), (-232.0, 0.0))


def _distance_to_box(x, y, bounds):
    dx = max(bounds['min_x'] - x, 0.0, x - bounds['max_x'])
    dy = max(bounds['min_y'] - y, 0.0, y - bounds['max_y'])
    return (dx * dx + dy * dy) ** 0.5


def _intersects_vertical_route(bounds):
    return (bounds['min_x'] <= 6 and bounds['max_x'] >= -6
            and (bounds['max_y'] >= 16 or bounds['min_y'] <= -16))


def _intersects_horizontal_route(bounds):
    return (bounds['min_y'] <= 6 and bounds['max_y'] >= -6
            and (bounds['max_x'] >= 16 or bounds['min_x'] <= -16))


def cell_masks(cell_x, cell_y):
    """Return conservative cell-level masks; overlaps are intentional.

    A cell intersecting any protected area is not BUILDABLE. ROAD is a
    corridor reservation, not a guarantee that every point is road surface.
    LANDMARK is reserved as a category with no locations in v1.
    """
    bounds = cell_bounds(cell_x, cell_y)
    masks = set()
    if _distance_to_box(0.0, 0.0, bounds) <= 16:
        masks.add('SPAWN')
    if any(_distance_to_box(x, y, bounds) <= 3 for x, y in _WARPS):
        masks.add('WARP')
    if any(_distance_to_box(x, y, bounds) <= 3 for x, y in _ARRIVALS):
        masks.add('ARRIVAL')
    if _intersects_vertical_route(bounds) or _intersects_horizontal_route(bounds):
        masks.add('ROAD')
    if not masks:
        masks.add('BUILDABLE')
    return tuple(name for name in MASK_NAMES if name in masks)


def masks_at(x, y):
    """Look up masks from a valid world position, without SQL or network I/O."""
    return cell_masks(*cell_at(x, y))


def zoning_grid():
    """Return a deterministic, Map-local 256-cell zoning contract."""
    return tuple(
        {'cell_id': cell_id(x, y), 'cell_x': x, 'cell_y': y,
         'masks': cell_masks(x, y)}
        for x in range(GRID_SIZE)
        for y in range(GRID_SIZE)
    )
