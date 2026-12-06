import geopandas as gpd

from shapely.geometry import box

from minsk_gis.geo.grid import build_grid


def test_grid_builds_four_cells():
    boundary = gpd.GeoDataFrame(
        {"name": ["test"]},
        geometry=[box(0, 0, 500, 500)],
        crs="EPSG:32635",
    )

    grid = build_grid(
        boundary=boundary,
        cell_size_m=250,
        target_crs="EPSG:32635",
        min_coverage_ratio=0.5,
    )

    assert len(grid) == 4
    assert grid["cell_id"].is_unique
    assert (grid["coverage_ratio"] == 1.0).all()
    assert (grid["cell_area_m2"] == 62500).all()