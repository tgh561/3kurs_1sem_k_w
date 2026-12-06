from pathlib import Path

import geopandas as gpd
import pyogrio


class DataRepositoryError(RuntimeError):
    """Ошибка доступа к географическим данным."""


def list_layers(path: Path) -> set[str]:
    if not path.is_file():
        raise FileNotFoundError(f"Файл не найден: {path}")

    try:
        layers = pyogrio.list_layers(path)
    except Exception as error:
        raise DataRepositoryError(
            f"Не удалось прочитать GeoPackage: {error}"
        ) from error

    return {str(layer[0]) for layer in layers}


def read_layer(
    path: Path,
    layer_name: str,
    required: bool = True,
) -> gpd.GeoDataFrame:
    available = list_layers(path)

    if layer_name not in available:
        if required:
            raise DataRepositoryError(
                f"В файле {path.name} отсутствует слой '{layer_name}'."
            )

        return gpd.GeoDataFrame(
            geometry=gpd.GeoSeries([], crs="EPSG:32635"),
            crs="EPSG:32635",
        )

    try:
        layer = gpd.read_file(
            path,
            layer=layer_name,
            engine="pyogrio",
        )
    except Exception as error:
        raise DataRepositoryError(
            f"Ошибка чтения слоя '{layer_name}': {error}"
        ) from error

    if required and layer.empty:
        raise DataRepositoryError(
            f"Слой '{layer_name}' не содержит объектов."
        )

    if required and layer.crs is None:
        raise DataRepositoryError(
            f"У слоя '{layer_name}' не задана система координат."
        )

    return layer


def load_base_layers(path: Path) -> dict[str, gpd.GeoDataFrame]:
    required_layers = [
        "city_boundary",
        "buildings",
        "study_area",
        "facilities",
        "roads",
        "public_transport_stops",
    ]

    layers = {
        name: read_layer(path, name)
        for name in required_layers
    }

    layers["restrictions"] = read_layer(
        path,
        "restrictions",
        required=False,
    )

    return layers