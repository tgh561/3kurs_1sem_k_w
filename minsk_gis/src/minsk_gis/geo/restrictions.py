import geopandas as gpd


def exclude_restricted_cells(
    cells: gpd.GeoDataFrame,
    restrictions: gpd.GeoDataFrame | None,
    max_overlap_ratio: float = 0.5,
) -> gpd.GeoDataFrame:

    if not 0 <= max_overlap_ratio <= 1:
        raise ValueError(
            "Порог пересечения должен находиться в диапазоне от 0 до 1."
        )
    if restrictions is None or restrictions.empty:
        result = cells.copy()
        result["restriction_overlap"] = 0.0
        return result

    if cells.crs is None or restrictions.crs is None:
        raise ValueError(
            "Для фильтрации ограничений необходимо определить CRS."
        )

    if restrictions.crs != cells.crs:
        restrictions = restrictions.to_crs(cells.crs)

    restricted_geometry = restrictions.geometry.union_all()

    overlap_area = cells.geometry.intersection(
        restricted_geometry
    ).area

    overlap_ratio = (
        overlap_area / cells.geometry.area
    ).fillna(0.0)

    result = cells.copy()

    result["restriction_overlap"] = overlap_ratio

    result = result[
        result["restriction_overlap"] <= max_overlap_ratio
    ].copy()

    return result.reset_index(drop=True)