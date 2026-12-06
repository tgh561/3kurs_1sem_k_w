import argparse
import sys

from pathlib import Path

import geopandas as gpd


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from minsk_gis.data.repository import read_layer
from minsk_gis.geo.grid import build_grid
from minsk_gis.settings import load_settings


def main():
    parser = argparse.ArgumentParser(
        description="Построение сетки ячеек Минска."
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Разрешить замену существующего файла сетки.",
    )

    args = parser.parse_args()

    settings = load_settings(
        ROOT / "config" / "settings.toml"
    )

    base_path = ROOT / settings["data"]["geopackage_path"]

    output_path = ROOT / settings["data"][
        "analysis_geopackage_path"
    ]

    if output_path.exists() and not args.force:
        parser.error(
            f"Файл уже существует: {output_path}. "
            "Для замены используй --force."
        )

    boundary = read_layer(
        base_path,
        "study_area",
    )

    grid = build_grid(
        boundary=boundary,
        cell_size_m=settings["geo"]["grid_cell_size_m"],
        target_crs=settings["geo"]["working_crs"],
        min_coverage_ratio=settings["geo"][
            "min_cell_coverage_ratio"
        ],
    )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = output_path.with_name(
        output_path.stem + ".tmp.gpkg"
    )

    try:
        grid.to_file(
            temporary_path,
            layer="grid_cells",
            driver="GPKG",
            engine="pyogrio",
            index=False,
        )

        temporary_path.replace(output_path)

    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise

    print(f"Сетка сохранена: {output_path}")
    print(f"Количество ячеек: {len(grid)}")
    print(f"Размер ячейки: {settings['geo']['grid_cell_size_m']} м")

    print("\nПервые ячейки:")
    print(
        grid[
            [
                "cell_id",
                "cell_area_m2",
                "coverage_ratio",
            ]
        ].head()
    )


if __name__ == "__main__":
    main()