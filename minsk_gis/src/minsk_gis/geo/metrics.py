
from collections.abc import Callable, Mapping

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from minsk_gis.domain.models import CategoryProfile
from minsk_gis.geo.population import estimate_occupants


# Если в слое нет ни одного объекта, расстояние одинаково для всех ячеек
# и после нормализации не меняет порядок мест.
EMPTY_TARGET_DISTANCE_M = 10_000.0


MetricCalculator = Callable[
    [
        gpd.GeoDataFrame,
        Mapping[str, gpd.GeoDataFrame],
        CategoryProfile,
    ],
    pd.Series,
]


class MetricsError(ValueError):
    """Ошибка расчёта пространственных показателей."""


METRIC_REGISTRY: dict[str, MetricCalculator] = {}


def register_metric(
    key: str,
    calculator: MetricCalculator,
) -> None:
    """Регистрирует новый алгоритм расчёта показателя."""

    if not key or not key.strip():
        raise ValueError("Название метрики не может быть пустым.")

    if key in METRIC_REGISTRY:
        raise ValueError(f"Метрика '{key}' уже зарегистрирована.")

    if not callable(calculator):
        raise TypeError("Алгоритм метрики должен быть вызываемым объектом.")

    METRIC_REGISTRY[key] = calculator


def require_layer(
    layers: Mapping[str, gpd.GeoDataFrame],
    name: str,
) -> gpd.GeoDataFrame:
    if name not in layers:
        raise MetricsError(f"Отсутствует слой '{name}'.")

    layer = layers[name]

    if layer.empty:
        raise MetricsError(f"Слой '{name}' не содержит объектов.")

    if layer.crs is None:
        raise MetricsError(f"У слоя '{name}' не задана CRS.")

    return layer


def align_crs(
    data: gpd.GeoDataFrame,
    reference: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    if data.crs is None or reference.crs is None:
        raise MetricsError("Не определена система координат.")

    if data.crs != reference.crs:
        return data.to_crs(reference.crs)

    return data


def _building_uid(buildings: gpd.GeoDataFrame) -> pd.Series:
    if "osm_id" not in buildings.columns:
        raise MetricsError("В зданиях отсутствует osm_id.")

    if "osm_type" in buildings.columns:
        return (
            buildings["osm_type"].astype(str)
            + ":"
            + buildings["osm_id"].astype(str)
        )

    return buildings["osm_id"].astype(str)


def population_by_cell(
    cells: gpd.GeoDataFrame,
    buildings: gpd.GeoDataFrame,
) -> pd.DataFrame:
    """Суммирует оценку жителей по ячейкам и считает плотность."""

    cached_count = cells.attrs.get("population_count_series")
    cached_density = cells.attrs.get("population_density_series")

    if cached_count is not None and cached_density is not None:
        return pd.DataFrame(
            {
                "population_count": cached_count,
                "population_density": cached_density,
            }
        )

    if "cell_id" not in cells.columns:
        raise MetricsError("В сетке отсутствует cell_id.")

    if not cells["cell_id"].is_unique:
        raise MetricsError("Идентификаторы ячеек должны быть уникальными.")

    if "cell_area_km2" not in cells.columns:
        raise MetricsError("В сетке отсутствует площадь ячеек.")

    buildings = align_crs(buildings, cells)

    areas_m2 = buildings.geometry.area.to_numpy(dtype=float)
    building_types = (
        buildings["building"]
        if "building" in buildings.columns
        else pd.Series("residential", index=buildings.index)
    )

    points = gpd.GeoDataFrame(
        {
            "object_uid": _building_uid(buildings).to_numpy(),
            "occupants": estimate_occupants(building_types, areas_m2),
        },
        geometry=buildings.geometry.representative_point(),
        crs=buildings.crs,
    )

    joined = gpd.sjoin(
        points,
        cells[["cell_id", "geometry"]],
        how="inner",
        predicate="intersects",
    )

    # Точка на границе двух ячеек не должна учитываться дважды.
    joined = joined.drop_duplicates("object_uid")

    counts = joined.groupby("cell_id")["occupants"].sum()

    areas = cells.set_index("cell_id")["cell_area_km2"]

    if (areas <= 0).any():
        raise MetricsError("Обнаружена ячейка с нулевой площадью.")

    population = counts.reindex(areas.index, fill_value=0.0).astype(float)
    density = population / areas

    population.name = "population_count"
    density.name = "population_density"

    cells.attrs["population_count_series"] = population
    cells.attrs["population_density_series"] = density

    return pd.DataFrame(
        {
            "population_count": population,
            "population_density": density,
        }
    )


def supply_kernel(
    cells: gpd.GeoDataFrame,
    targets: gpd.GeoDataFrame,
    radius_m: float,
) -> pd.Series:
    """Сумма exp(-d/R) по объектам не дальше радиуса обслуживания.

    Ближний объект даёт вклад около 1, объект на границе радиуса — около 0,37.
    Пустой слой даёт нулевое предложение: спрос остаётся неудовлетворённым.
    """

    if "cell_id" not in cells.columns:
        raise MetricsError("В сетке отсутствует cell_id.")

    supply = pd.Series(
        0.0,
        index=cells["cell_id"].to_numpy(),
        dtype=float,
    )

    if targets is None or targets.empty or radius_m <= 0:
        supply.name = "supply"
        return supply

    targets = align_crs(targets, cells)
    targets = targets[
        targets.geometry.notna() & ~targets.geometry.is_empty
    ]

    if targets.empty:
        supply.name = "supply"
        return supply

    origins = cells.geometry.representative_point()
    origin_geoms = origins.to_numpy()
    target_geoms = targets.geometry.to_numpy()

    tree = shapely.STRtree(target_geoms)
    pairs = tree.query(
        origin_geoms,
        predicate="dwithin",
        distance=float(radius_m),
    )

    if pairs.size == 0:
        supply.name = "supply"
        return supply

    origin_index = pairs[0]
    target_index = pairs[1]
    distances = shapely.distance(
        origin_geoms[origin_index],
        target_geoms[target_index],
    )
    weights = np.exp(-distances / float(radius_m))

    cell_ids = cells["cell_id"].to_numpy()
    summed = (
        pd.Series(weights, index=cell_ids[origin_index])
        .groupby(level=0)
        .sum()
    )

    supply = summed.reindex(cell_ids, fill_value=0.0).astype(float)
    supply.index = cells["cell_id"].to_numpy()
    supply.name = "supply"

    return supply


def compute_nearest_distance(
    cells: gpd.GeoDataFrame,
    targets: gpd.GeoDataFrame,
    column_name: str,
) -> pd.Series:
    if targets.empty:
        return pd.Series(
            EMPTY_TARGET_DISTANCE_M,
            index=cells["cell_id"].to_numpy(),
            name=column_name,
        )

    if "cell_id" not in cells.columns:
        raise MetricsError("В сетке отсутствует cell_id.")

    if not cells["cell_id"].is_unique:
        raise MetricsError("Идентификаторы ячеек должны быть уникальными.")

    targets = align_crs(targets, cells)

    targets = targets[
        targets.geometry.notna()
        & ~targets.geometry.is_empty
    ].copy()

    if targets.empty:
        raise MetricsError(
            f"Нет корректной геометрии для '{column_name}'."
        )

    cell_points = gpd.GeoDataFrame(
        cells[["cell_id"]].copy(),
        geometry=cells.geometry.representative_point(),
        crs=cells.crs,
    )

    target_geometries = targets[["geometry"]].copy()

    joined = gpd.sjoin_nearest(
        cell_points,
        target_geometries,
        how="left",
        distance_col=column_name,
    )

    distances = (
        joined.groupby("cell_id")[column_name]
        .min()
        .reindex(cells["cell_id"])
    )

    values = distances.to_numpy(dtype=float)

    if not np.isfinite(values).all():
        raise MetricsError(
            f"Для некоторых ячеек не удалось рассчитать '{column_name}'."
        )

    return pd.Series(
        values,
        index=cells["cell_id"],
        name=column_name,
    )


def _population_column(cells, layers, column_name: str) -> pd.Series:
    buildings = require_layer(layers, "buildings")
    frame = population_by_cell(cells, buildings)

    values = frame[column_name]
    values.name = column_name

    return values


def metric_population_density(cells, layers, profile):
    return _population_column(cells, layers, "population_density")


def metric_population_count(cells, layers, profile):
    return _population_column(cells, layers, "population_count")


def metric_unmet_demand(cells, layers, profile):
    buildings = require_layer(layers, "buildings")
    population = population_by_cell(cells, buildings)["population_count"]

    facilities = require_layer(layers, "facilities")
    similar = facilities[
        facilities["category"].isin(profile.target_categories)
    ]

    supply = supply_kernel(
        cells,
        similar,
        profile.service_radius_m,
    )

    unmet = population.to_numpy(dtype=float) / (1.0 + supply.to_numpy(dtype=float))

    return pd.Series(
        unmet,
        index=cells["cell_id"].to_numpy(),
        name="unmet_demand",
    )


def metric_distance_to_similar(cells, layers, profile):
    facilities = require_layer(layers, "facilities")

    similar = facilities[
        facilities["category"].isin(profile.target_categories)
    ]

    return compute_nearest_distance(
        cells,
        similar,
        "distance_to_similar",
    )


def metric_distance_to_transport(cells, layers, profile):
    stops = require_layer(layers, "public_transport_stops")

    return compute_nearest_distance(
        cells,
        stops,
        "distance_to_transport",
    )


def metric_distance_to_road(cells, layers, profile):
    roads = require_layer(layers, "roads")

    return compute_nearest_distance(
        cells,
        roads,
        "distance_to_road",
    )


def metric_distance_to_related(cells, layers, profile):
    facilities = require_layer(layers, "facilities")

    related = facilities[
        facilities["category"].isin(profile.related_categories)
    ]

    return compute_nearest_distance(
        cells,
        related,
        "distance_to_related",
    )


def metric_distance_to_parking(cells, layers, profile):
    facilities = require_layer(layers, "facilities")

    parking = facilities[
        facilities["category"] == "parking"
    ]

    return compute_nearest_distance(
        cells,
        parking,
        "distance_to_parking",
    )


# --------------------------------------------------
# Реестр встроенных метрик
# --------------------------------------------------

register_metric(
    "population_density",
    metric_population_density,
)

register_metric(
    "population_count",
    metric_population_count,
)

register_metric(
    "unmet_demand",
    metric_unmet_demand,
)

register_metric(
    "distance_to_similar",
    metric_distance_to_similar,
)

register_metric(
    "distance_to_transport",
    metric_distance_to_transport,
)

register_metric(
    "distance_to_road",
    metric_distance_to_road,
)

register_metric(
    "distance_to_related",
    metric_distance_to_related,
)

register_metric(
    "distance_to_parking",
    metric_distance_to_parking,
)


def compute_cell_metrics(
    cells: gpd.GeoDataFrame,
    layers: Mapping[str, gpd.GeoDataFrame],
    profile: CategoryProfile,
) -> gpd.GeoDataFrame:
    if cells.empty:
        raise MetricsError("Нет ячеек для проведения анализа.")

    result = cells.copy()

    for criterion_key in profile.criteria_weights:
        calculator = METRIC_REGISTRY.get(criterion_key)

        if calculator is None:
            raise MetricsError(
                f"Для критерия '{criterion_key}' "
                "не зарегистрирован алгоритм расчёта."
            )

        values = calculator(result, layers, profile)

        if not isinstance(values, pd.Series):
            raise MetricsError(
                f"Метрика '{criterion_key}' должна возвращать pandas.Series."
            )

        values = values.reindex(result["cell_id"])

        numeric_values = pd.to_numeric(
            values,
            errors="coerce",
        ).to_numpy(dtype=float, na_value=np.nan)

        if not np.isfinite(numeric_values).all():
            raise MetricsError(
                f"Метрика '{criterion_key}' "
                "вернула отсутствующие или некорректные значения."
            )

        result[criterion_key] = numeric_values

    return result
