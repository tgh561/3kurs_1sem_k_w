
import json

import geopandas as gpd

from shapely.geometry import box

from minsk_gis.services.run_storage import (
    list_analysis_runs,
    save_analysis_run,
)


def test_save_analysis_run(tmp_path):
    result = gpd.GeoDataFrame(
        {
            "rank": [1, 2],
            "cell_id": ["cell_1", "cell_2"],
            "score": [0.9, 0.7],
        },
        geometry=[
            box(0, 0, 100, 100),
            box(100, 0, 200, 100),
        ],
        crs="EPSG:32635",
    )

    settings = {
        "app": {
            "city": "Минск",
        },
        "geo": {
            "working_crs": "EPSG:32635",
            "grid_cell_size_m": 250,
            "study_area_buffer_km": 10,
            "min_cell_coverage_ratio": 0.5,
            "max_restriction_overlap_ratio": 0.5,
        },
        "data": {
            "geopackage_path": "data/processed/minsk.gpkg",
        },
    }

    run = save_analysis_run(
        result=result,
        project_root=tmp_path,
        category_key="pharmacy",
        category_name="Аптеки",
        weights={"residential_density": 1.0},
        settings=settings,
    )

    run_dir = run["run_dir"]

    assert (run_dir / "results.csv").is_file()
    assert (run_dir / "results.geojson").is_file()
    assert (run_dir / "results.gpkg").is_file()
    assert (run_dir / "metadata.json").is_file()
    assert (run_dir / "complete_results.zip").is_file()

    metadata = json.loads(
        (run_dir / "metadata.json").read_text(
            encoding="utf-8"
        )
    )

    assert metadata["category_key"] == "pharmacy"
    assert metadata["analysis"]["cells_count"] == 2

    runs = list_analysis_runs(tmp_path)

    assert len(runs) == 1
    assert runs[0]["run_id"] == run["run_id"]
