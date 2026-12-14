import pytest
from digit_world.zoning_masks import MASK_NAMES, cell_masks, masks_at, zoning_grid


def test_complete_grid_and_deterministic_order():
    first = zoning_grid()
    assert len(first) == 256
    assert first == zoning_grid()
    assert len({item['cell_id'] for item in first}) == 256
    assert first[0]['cell_id'] == 'cell-00-00'
    assert first[-1]['cell_id'] == 'cell-15-15'


def test_masks_are_allowlisted_and_nonempty():
    for entry in zoning_grid():
        assert entry['masks']
        assert set(entry['masks']).issubset(set(MASK_NAMES))
        assert entry['masks'] == tuple(name for name in MASK_NAMES if name in entry['masks'])


def test_protected_centers():
    assert 'SPAWN' in masks_at(0, 0)
    for x, y in ((0,248),(248,0),(0,-248),(-248,0)):
        assert 'WARP' in masks_at(x,y)
    for x, y in ((0,232),(232,0),(0,-232),(-232,0)):
        assert 'ARRIVAL' in masks_at(x,y)


def test_routes_and_conservative_buildability():
    assert 'ROAD' in masks_at(0, 100)
    assert 'ROAD' in masks_at(100, 0)
    assert cell_masks(0, 0) == ('BUILDABLE',)
    for entry in zoning_grid():
        if any(mask in entry['masks'] for mask in ('ROAD','WARP','ARRIVAL','SPAWN','LANDMARK')):
            assert 'BUILDABLE' not in entry['masks']


def test_masks_at_matches_cell_index():
    from digit_world.spatial_cells import cell_at
    for point in ((-255,-255),(-1,-1),(0,0),(31,31),(32,32),(255,255)):
        assert masks_at(*point) == cell_masks(*cell_at(*point))


@pytest.mark.parametrize('point', [(-256,0),(256,0),(0,-256),(0,256)])
def test_outside_map_rejected(point):
    with pytest.raises(ValueError):
        masks_at(*point)


def test_landmark_category_reserved_but_not_placed():
    assert 'LANDMARK' in MASK_NAMES
    assert not any('LANDMARK' in item['masks'] for item in zoning_grid())


def test_internal_only_and_no_gameplay_dependencies():
    import inspect
    import digit_world.zoning_masks as module
    source = inspect.getsource(module)
    for forbidden in ('sqlite3', 'requests', 'INSERT INTO', 'UPDATE players', 'http://'):
        assert forbidden not in source
