import math

import geopandas as gpd

from shapely.geometry import box
from shapely.geometry.base import BaseGeometry

from minsk_gis.geo.crs import ensure_projected


class GridError(ValueError):
    pass


def build_grid(
    boundary: gpd.GeoDataFrame,
    cell_size_m: float,
    target_crs: str,
    min_coverage_ratio: float = 0.5,
) -> gpd.GeoDataFrame:
    if cell_size_m <= 0:
        raise GridError(
            "Размер ячейки должен быть положительным."
        )

    if not 0 < min_coverage_ratio <= 1:
        raise GridError(
            "Порог покрытия должен находиться в диапазоне (0, 1]."
        )

    boundary = ensure_projected(
        boundary,
        target_crs,
    )

    city_geometry = boundary.geometry.union_all()

    if not city_geometry.is_valid:
        city_geometry = city_geometry.make_valid()

    min_x, min_y, max_x, max_y = city_geometry.bounds

    start_x = math.floor(min_x / cell_size_m) * cell_size_m
    start_y = math.floor(min_y / cell_size_m) * cell_size_m

    rows = []

    y = start_y

    while y < max_y:
        x = start_x

        while x < max_x:
            square = box(
                x,
                y,
                x + cell_size_m,
                y + cell_size_m,
            )

            clipped = square.intersection(city_geometry)

            if not clipped.is_empty:
                full_area = square.area

                coverage = clipped.area / full_area

                if (
                    clipped.area > 0
                    and coverage >= min_coverage_ratio
                ):
                    if clipped.geom_type == "GeometryCollection":
                        polygons = [
                            part for part in clipped.geoms
                            if part.geom_type in {
                                "Polygon",
                                "MultiPolygon",
                            }
                        ]

                        if not polygons:
                            x += cell_size_m
                            continue

                        from shapely import union_all

                        clipped = union_all(polygons)

                    x_index = int(x // cell_size_m)
                    y_index = int(y // cell_size_m)

                    rows.append({
                        "cell_id": f"x{x_index}_y{y_index}",
                        "grid_x": x_index,
                        "grid_y": y_index,
                        "full_area_m2": full_area,
                        "cell_area_m2": clipped.area,
                        "coverage_ratio": coverage,
                        "geometry": clipped,
                    })

            x += cell_size_m

        y += cell_size_m

    if not rows:
        raise GridError(
            "Не удалось сформировать ни одной ячейки."
        )

    result = gpd.GeoDataFrame(
        rows,
        geometry="geometry",
        crs=boundary.crs,
    )

    result["cell_area_km2"] = (
        result["cell_area_m2"] / 1_000_000
    )

    return result