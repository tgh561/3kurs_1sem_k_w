import geopandas as gpd


class CRSValidationError(ValueError):
    pass


def ensure_projected(
    data: gpd.GeoDataFrame,
    target_crs: str,
) -> gpd.GeoDataFrame:
    if data.empty:
        raise CRSValidationError(
            "Нельзя преобразовать пустой географический слой."
        )

    if data.crs is None:
        raise CRSValidationError(
            "У географического слоя не задана система координат."
        )

    result = data.copy()

    if result.crs.to_string() != target_crs:
        result = result.to_crs(target_crs)

    if not result.crs.is_projected:
        raise CRSValidationError(
            "Для пространственных измерений требуется "
            "проецируемая система координат."
        )

    return result