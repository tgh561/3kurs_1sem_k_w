import argparse
import logging
import math
import sys

from pathlib import Path

import geopandas as gpd
import osmnx as ox
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from minsk_gis.settings import load_settings


ROAD_CLASSES = [
    "motorway",
    "trunk",
    "primary",
    "secondary",
    "tertiary",
    "unclassified",
    "residential",
    "living_street",
    "service",
]

BUILDING_TAGS = {
    "building": [
        "residential",
        "apartments",
        "house",
        "detached",
        "semidetached_house",
        "terrace",
        "dormitory",
    ]
}

FACILITY_TAGS = {
    "amenity": [
        "pharmacy",
        "school",
        "clinic",
        "doctors",
        "hospital",
        "cafe",
        "restaurant",
        "fast_food",
        "food_court",
        "charging_station",
        "parking",
        "bus_station",
    ],
    "shop": True,
    "leisure": [
        "pitch",
        "sports_centre",
        "playground",
        "park",
    ],
    "landuse": ["recreation_ground"],
}

TRANSPORT_TAGS = {
    "highway": ROAD_CLASSES + ["bus_stop"],
    "public_transport": ["platform", "stop_position"],
    "railway": ["tram_stop", "station"],
}

RESTRICTION_TAGS = {
    "natural": ["water", "wetland"],
    "water": True,
    "landuse": ["industrial", "construction"],
    "military": True,
}


def normalize_osm_features(
    raw: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    if raw.empty:
        return gpd.GeoDataFrame(
            {
                "osm_id": pd.Series(dtype="str"),
                "osm_type": pd.Series(dtype="str"),
            },
            geometry=gpd.GeoSeries([], crs="EPSG:4326"),
            crs="EPSG:4326",
        )

    index = raw.index

    if isinstance(index, pd.MultiIndex):
        osm_type = index.get_level_values(0).astype(str)
        osm_id = index.get_level_values(1).astype(str)
    else:
        osm_type = pd.Index(["unknown"] * len(raw))
        osm_id = index.astype(str)

    result = raw.copy().reset_index(drop=True)

    result["osm_type"] = osm_type
    result["osm_id"] = osm_id

    result = result[
        result.geometry.notna() & ~result.geometry.is_empty
    ].copy()

    result = result.set_geometry(
        result.geometry.make_valid()
    )

    result = result[
        result.geometry.notna() & ~result.geometry.is_empty
    ].copy()

    return result


def get_tag(row: pd.Series, key: str) -> str | None:
    value = row.get(key)

    if value is None:
        return None

    if isinstance(value, float) and math.isnan(value):
        return None

    value = str(value).strip()

    return value or None


def classify_facility(row: pd.Series) -> str | None:
    amenity = get_tag(row, "amenity")
    shop = get_tag(row, "shop")
    leisure = get_tag(row, "leisure")
    landuse = get_tag(row, "landuse")

    if amenity == "pharmacy":
        return "pharmacy"

    if amenity == "school":
        return "school"

    if amenity in {"clinic", "doctors", "hospital"}:
        return "clinic"

    if amenity == "charging_station":
        return "ev_charging"

    if amenity == "parking":
        return "parking"

    if leisure in {"pitch", "sports_centre", "playground"}:
        return "sports_ground"

    if leisure == "park" or landuse == "recreation_ground":
        return "park"

    if amenity in {"cafe", "restaurant", "fast_food", "food_court"}:
        return "cafe"

    if shop is not None:
        return "shop"

    return None


def point_layer(
    data: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    result = data.copy()

    result = result.set_geometry(
        result.geometry.representative_point()
    )

    return result


def select_columns(
    data: gpd.GeoDataFrame,
    columns: list[str],
) -> gpd.GeoDataFrame:
    selected = [
        column for column in columns
        if column in data.columns
    ]

    selected.append("geometry")

    return data[selected].copy()


def download_features(
    polygon,
    tags: dict,
    title: str,
) -> gpd.GeoDataFrame:
    print(f"\nЗагрузка: {title}")

    raw = ox.features_from_polygon(
        polygon,
        tags=tags,
    )

    result = normalize_osm_features(raw)

    print(f"Получено объектов: {len(result)}")

    return result


def write_layers(
    layers: dict[str, gpd.GeoDataFrame],
    output_path: Path,
) -> None:
    temporary_path = output_path.with_name(
        output_path.stem + ".tmp.gpkg"
    )

    if temporary_path.exists():
        temporary_path.unlink()

    try:
        first_layer = True

        for layer_name, data in layers.items():
            if data.empty:
                print(
                    f"Предупреждение: слой '{layer_name}' пуст, пропускаем."
                )
                continue

            data.to_file(
                temporary_path,
                layer=layer_name,
                driver="GPKG",
                engine="pyogrio",
                mode="w" if first_layer else "a",
                index=False,
            )

            first_layer = False
            print(f"Сохранён слой '{layer_name}': {len(data)} объектов")

        if first_layer:
            raise RuntimeError("Не удалось сохранить ни одного слоя.")

        # Публикуем результат только после успешной записи всех слоёв.
        temporary_path.replace(output_path)

    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise


def prepare_data(
    place_query: str,
    working_crs: str,
    output_path: Path,
    buffer_km: float,
) -> None:
    print(f"Получение границы территории: {place_query}")

    place = ox.geocode_to_gdf(place_query)

    if place.empty:
        raise RuntimeError(
            "Не удалось получить границу исследуемой территории."
        )

    if place.crs is None:
        raise RuntimeError(
            "У полученной границы отсутствует система координат."
        )

    if buffer_km < 0:
        raise ValueError(
            "Размер буфера не может быть отрицательным."
        )

    # Получаем административную границу Минска.
    boundary_geometry = place.geometry.union_all()

    boundary = gpd.GeoDataFrame(
        {"name": ["Минск"]},
        geometry=[boundary_geometry],
        crs=place.crs,
    ).to_crs(working_crs)

    city_geometry = boundary.geometry.union_all()

    buffer_m = buffer_km * 1000

    study_geometry = city_geometry.buffer(buffer_m)

    study_area = gpd.GeoDataFrame(
        {
            "name": [f"Минск и окрестности ({buffer_km} км)"],
            "buffer_km": [buffer_km],
        },
        geometry=[study_geometry],
        crs=working_crs,
    )

    polygon = study_area.to_crs(
        "EPSG:4326"
    ).geometry.iloc[0]

    print(f"Размер дополнительного буфера: {buffer_km} км")
    print("Загрузка данных будет выполняться по расширенной территории.")


    buildings_raw = download_features(
        polygon,
        BUILDING_TAGS,
        "жилые здания",
    )

    facilities_raw = download_features(
        polygon,
        FACILITY_TAGS,
        "объекты инфраструктуры",
    )

    transport_raw = download_features(
        polygon,
        TRANSPORT_TAGS,
        "дороги и транспорт",
    )

    restrictions_raw = download_features(
        polygon,
        RESTRICTION_TAGS,
        "территории с ограничениями",
    )

    facilities_raw["category"] = facilities_raw.apply(
        classify_facility,
        axis=1,
    )

    facilities = facilities_raw[
        facilities_raw["category"].notna()
    ].copy()

    roads = transport_raw[
        transport_raw["highway"].isin(ROAD_CLASSES)
        if "highway" in transport_raw.columns
        else pd.Series(False, index=transport_raw.index)
    ].copy()

    roads = roads[
        roads.geometry.geom_type.isin(
            ["LineString", "MultiLineString"]
        )
    ].copy()

    if "highway" in transport_raw.columns:
        is_bus_stop = transport_raw["highway"].eq("bus_stop")
    else:
        is_bus_stop = pd.Series(
            False,
            index=transport_raw.index,
        )

    if "public_transport" in transport_raw.columns:
        is_public_transport = transport_raw[
            "public_transport"
        ].isin(["platform", "stop_position"])
    else:
        is_public_transport = pd.Series(
            False,
            index=transport_raw.index,
        )

    if "railway" in transport_raw.columns:
        is_rail_stop = transport_raw["railway"].isin(
            ["tram_stop", "station"]
        )
    else:
        is_rail_stop = pd.Series(
            False,
            index=transport_raw.index,
        )

    if "amenity" in transport_raw.columns:
        is_bus_station = transport_raw["amenity"].eq("bus_station")
    else:
        is_bus_station = pd.Series(
            False,
            index=transport_raw.index,
        )

    stops = transport_raw[
        is_bus_stop
        | is_public_transport
        | is_rail_stop
        | is_bus_station
    ].copy()

    restrictions = restrictions_raw[
        restrictions_raw.geometry.geom_type.isin(
            ["Polygon", "MultiPolygon"]
        )
    ].copy()

    # Объекты, используемые для определения расстояний,
    # переводим в точечное представление.
    facilities = point_layer(facilities)
    stops = point_layer(stops)

    buildings = select_columns(
        buildings_raw,
        ["osm_id", "osm_type", "building", "name"],
    )

    facilities = select_columns(
        facilities,
        [
            "osm_id",
            "osm_type",
            "category",
            "name",
            "amenity",
            "shop",
            "leisure",
            "landuse",
        ],
    )

    roads = select_columns(
        roads,
        ["osm_id", "osm_type", "name", "highway"],
    )

    stops = select_columns(
        stops,
        [
            "osm_id",
            "osm_type",
            "name",
            "highway",
            "public_transport",
            "railway",
            "amenity",
        ],
    )

    restrictions = select_columns(
        restrictions,
        [
            "osm_id",
            "osm_type",
            "landuse",
            "natural",
            "water",
            "military",
        ],
    )

    layers = {
        "city_boundary": boundary,
        "study_area": study_area,
        "buildings": buildings,
        "facilities": facilities,
        "roads": roads,
        "public_transport_stops": stops,
    }

    if not restrictions.empty:
        layers["restrictions"] = restrictions

    required = [
        "city_boundary",
        "buildings",
        "facilities",
        "roads",
        "public_transport_stops",
    ]

    empty_required = [
        name for name in required
        if layers[name].empty
    ]

    if empty_required:
        raise RuntimeError(
            "Не получены обязательные слои: "
            + ", ".join(empty_required)
        )

    for name in layers:
        layers[name] = layers[name].to_crs(working_crs)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    write_layers(layers, output_path)

    print("\nПодготовка географических данных завершена.")
    print(f"Файл: {output_path}")

    print("\nКоличество объектов:")
    for name, data in layers.items():
        print(f"{name}: {len(data)}")


def main():
    parser = argparse.ArgumentParser(
        description="Загрузка и подготовка геоданных Минска из OSM."
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Разрешить замену существующего GeoPackage.",
    )

    args = parser.parse_args()

    settings = load_settings(ROOT / "config" / "settings.toml")

    osm_settings = settings.get("osm", {})
    place_query = osm_settings.get(
        "place_query",
        "Minsk, Belarus",
    )

    output_path = ROOT / settings["data"]["geopackage_path"]
    working_crs = settings["geo"]["working_crs"]

    if output_path.exists() and not args.force:
        parser.error(
            f"Файл уже существует: {output_path}. "
            "Для замены используй параметр --force."
        )

    cache_path = ROOT / ".cache" / "osmnx"
    cache_path.mkdir(parents=True, exist_ok=True)

    ox.settings.use_cache = True
    ox.settings.cache_folder = str(cache_path)
    ox.settings.requests_timeout = 180
    ox.settings.overpass_rate_limit = True
    ox.settings.http_user_agent = osm_settings.get(
        "user_agent",
        "MinskGISCourseProject/0.1.0",
    )
    ox.settings.log_console = True

    buffer_km = settings["geo"].get(
        "study_area_buffer_km",
        10,
    )

    prepare_data(
        place_query=place_query,
        working_crs=working_crs,
        output_path=output_path,
        buffer_km=buffer_km,
    )


if __name__ == "__main__":
    main()