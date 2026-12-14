import math
import pytest
from digit_world.spatial_cells import (
    cell_at, cell_id, cell_bounds, nearby_cells,
)

@pytest.mark.parametrize("position,expected", [
    ((-255,-255),(0,0)),
    ((-1,-1),(7,7)),
    ((0,0),(8,8)),
    ((31,31),(8,8)),
    ((32,32),(9,9)),
    ((255,255),(15,15)),
    ((-224,-224),(1,1)),
])
def test_position_to_cell(position, expected):
    assert cell_at(*position) == expected

@pytest.mark.parametrize("bad", [-256,256,float('nan'),float('inf'),-float('inf'),True,None,'1'])
def test_invalid_positions(bad):
    with pytest.raises(ValueError):
        cell_at(bad,0)


def test_bounds_and_ids():
    assert cell_bounds(0,0) == {'min_x':-256,'max_x':-224,'min_y':-256,'max_y':-224}
    assert cell_bounds(15,15) == {'min_x':224,'max_x':256,'min_y':224,'max_y':256}
    assert cell_id(8,8) == 'cell-08-08'
    assert len({cell_id(x,y) for x in range(16) for y in range(16)}) == 256


def test_neighbors():
    assert len(nearby_cells(8,8)) == 9
    assert nearby_cells(0,0) == [(0,0),(0,1),(1,0),(1,1)]
    assert nearby_cells(15,15,0) == [(15,15)]
    assert len(nearby_cells(8,8,15)) == 256


@pytest.mark.parametrize("indices", [(-1,0),(16,0),(0,16),(True,1),(0,1.5)])
def test_invalid_indices(indices):
    with pytest.raises(ValueError):
        cell_bounds(*indices)


def test_internal_only_api_has_no_sql_or_network_dependencies():
    import inspect
    import digit_world.spatial_cells as module
    source = inspect.getsource(module)
    assert 'sqlite3' not in source
    assert 'requests' not in source
    assert 'http://' not in source
