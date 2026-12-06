
import math
from dataclasses import replace
from pathlib import Path
from typing import Mapping

import geopandas as gpd
from shapely.geometry.base import BaseGeometry

from minsk_gis.analysis.pipeline import AnalysisError, run_analysis
from minsk_gis.data.repository import (
    load_base_layers,
    read_layer,
)
from minsk_gis.domain.catalog import load_catalog
from minsk_gis.geo.grid import build_grid
from minsk_gis.settings import load_settings


SCALE_STEPS_M = (2000, 1000, 500, 250)


def next_finer_scale(cell_size_m: float) -> float | None:
    """Следующий более мелкий шаг сетки. None — дальше дробить некуда."""

    size = int(round(cell_size_m))

    for current, following in zip(SCALE_STEPS_M, SCALE_STEPS_M[1:]):
        if size == current:
            return float(following)

    return None


def load_analysis_cells(
    project_root: Path,
    settings: dict,
    cell_size_m: float,
) -> gpd.GeoDataFrame:
    """Берёт готовую сетку 250 м или строит и кэширует более крупный шаг."""

    default_size = float(settings["geo"]["grid_cell_size_m"])
    base_path = project_root / settings["data"]["geopackage_path"]
    analysis_path = (
        project_root / settings["data"]["analysis_geopackage_path"]
    )

    if (
        math.isclose(cell_size_m, default_size, abs_tol=0.1)
        and analysis_path.is_file()
    ):
        return read_layer(analysis_path, "grid_cells")

    cache_path = (
        project_root
        / "data"
        / "processed"
        / "grids"
        / f"grid_{int(round(cell_size_m))}.gpkg"
    )

    if cache_path.is_file():
        return read_layer(cache_path, "grid_cells")

    boundary = read_layer(base_path, "study_area")

    grid = build_grid(
        boundary=boundary,
        cell_size_m=float(cell_size_m),
        target_crs=settings["geo"]["working_crs"],
        min_coverage_ratio=settings["geo"]["min_cell_coverage_ratio"],
    )

    cache_path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = cache_path.with_suffix(".tmp.gpkg")

    try:
        grid.to_file(
            temporary_path,
            layer="grid_cells",
            driver="GPKG",
            engine="pyogrio",
            index=False,
        )
        temporary_path.replace(cache_path)
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise

    return grid


def clip_cells_to_focus(
    cells: gpd.GeoDataFrame,
    focus: BaseGeometry | None,
) -> gpd.GeoDataFrame:
    if focus is None:
        return cells

    if focus.is_empty:
        raise AnalysisError("Область уточнения пуста.")

    selected = cells[cells.geometry.intersects(focus)].copy()

    if selected.empty:
        raise AnalysisError(
            "В выбранной области нет ячеек этого масштаба. "
            "Вернитесь на шаг назад и выберите другую ячейку."
        )

    return selected.reset_index(drop=True)


def run_project_analysis(
    project_root: Path,
    category_key: str,
    weights_override: Mapping[str, float] | None = None,
    cell_size_m: float | None = None,
    focus: BaseGeometry | None = None,
) -> gpd.GeoDataFrame:
    settings = load_settings(
        project_root / "config" / "settings.toml"
    )

    catalog = load_catalog(
        project_root / "config" / "categories.json"
    )

    if category_key not in catalog.categories:
        raise ValueError(
            f"Неизвестная категория: {category_key}"
        )

    profile = catalog.categories[category_key]

    if weights_override is not None:
        expected_keys = set(profile.criteria_weights)
        actual_keys = set(weights_override)

        if expected_keys != actual_keys:
            raise ValueError(
                "Набор весов не соответствует профилю категории."
            )

        weights = {}

        for key, value in weights_override.items():
            if isinstance(value, bool):
                raise ValueError(
                    f"Некорректный вес критерия '{key}'."
                )

            try:
                value = float(value)
            except (TypeError, ValueError):
                raise ValueError(
                    f"Вес критерия '{key}' должен быть числом."
                ) from None

            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(
                    f"Вес критерия '{key}' должен быть от 0 до 1."
                )

            weights[key] = value

        total = math.fsum(weights.values())

        if not math.isclose(
            total,
            1.0,
            rel_tol=0.0,
            abs_tol=1e-6,
        ):
            raise ValueError(
                f"Сумма весов должна равняться 1. Сейчас: {total:.4f}."
            )

        profile = replace(
            profile,
            criteria_weights=weights,
        )

    base_path = (
        project_root /
        settings["data"]["geopackage_path"]
    )

    layers = load_base_layers(base_path)

    if cell_size_m is None:
        cell_size_m = float(settings["geo"]["grid_cell_size_m"])

    if cell_size_m <= 0:
        raise ValueError("Размер ячейки должен быть положительным.")

    cells = load_analysis_cells(
        project_root,
        settings,
        cell_size_m,
    )

    cells = clip_cells_to_focus(cells, focus)

    return run_analysis(
        cells=cells,
        layers=layers,
        profile=profile,
        catalog=catalog,
        max_restriction_overlap_ratio=settings["geo"][
            "max_restriction_overlap_ratio"
        ],
    )
