
import geopandas as gpd
import pandas as pd
import folium

from branca.colormap import LinearColormap

from minsk_gis.domain.models import CategoryProfile


FACILITY_NAMES = {
    "pharmacy": "Аптека",
    "school": "Школа",
    "sports_ground": "Спортивная площадка",
    "cafe": "Кафе",
    "shop": "Магазин",
    "clinic": "Медицинское учреждение",
    "ev_charging": "Зарядная станция",
    "parking": "Парковка",
    "park": "Парк",
    "coffee_machine": "Кофейный автомат",
}

MAX_VISIBLE_FACILITIES = 3000

# На мелкой сетке всего города десятки тысяч полигонов
# делают карту нечитаемой. Показываем только лучшие ячейки.
MAX_DISPLAYED_CELLS = 800


def limit_results_for_map(
    results: gpd.GeoDataFrame,
    max_cells: int = MAX_DISPLAYED_CELLS,
) -> gpd.GeoDataFrame:
    if len(results) <= max_cells:
        return results

    return results.head(max_cells)


def create_results_map(
    results: gpd.GeoDataFrame,
    boundary: gpd.GeoDataFrame,
    study_area: gpd.GeoDataFrame,
    facilities: gpd.GeoDataFrame,
    profile: CategoryProfile,
    selected_cell_id: str | None = None,
    max_cells: int = MAX_DISPLAYED_CELLS,
):
    if results.empty:
        raise ValueError("Нет результатов для отображения.")

    if boundary.empty or study_area.empty:
        raise ValueError("Отсутствуют границы исследуемой территории.")

    if results.crs is None:
        raise ValueError("У результатов отсутствует CRS.")

    # На мелкой сетке всего города десятки тысяч полигонов
    # делают карту нечитаемой. Показываем лучшие ячейки и выбранную.
    displayed = limit_results_for_map(results, max_cells)

    if (
        selected_cell_id is not None
        and selected_cell_id not in set(displayed["cell_id"])
    ):
        extra = results[results["cell_id"] == selected_cell_id]
        displayed = gpd.GeoDataFrame(
            pd.concat([displayed, extra], ignore_index=True),
            geometry="geometry",
            crs=results.crs,
        )

    # Переводим геометрию в географические координаты.
    results_wgs = displayed.to_crs("EPSG:4326")
    boundary_wgs = boundary.to_crs("EPSG:4326")
    study_area_wgs = study_area.to_crs("EPSG:4326")

    city_geometry = boundary_wgs.geometry.union_all()
    area_geometry = study_area_wgs.geometry.union_all()

    center = area_geometry.centroid

    map_object = folium.Map(
        location=[center.y, center.x],
        zoom_start=10,
        tiles=None,
        control_scale=True,
        prefer_canvas=True,
    )

    # --------------------------------------------------
    # Базовые картографические слои
    # --------------------------------------------------

    folium.TileLayer(
        tiles="OpenStreetMap",
        name="OpenStreetMap",
        overlay=False,
        control=True,
        show=True,
    ).add_to(map_object)

    folium.TileLayer(
        tiles="CartoDB Voyager",
        name="CartoDB Voyager",
        overlay=False,
        control=True,
        show=False,
    ).add_to(map_object)

    # --------------------------------------------------
    # Расширенная исследуемая территория
    # --------------------------------------------------

    folium.GeoJson(
        study_area_wgs,
        name="Исследуемая территория (+10 км)",
        style_function=lambda feature: {
            "color": "#00897B",
            "weight": 2.5,
            "dashArray": "8, 6",
            "fillOpacity": 0.0,
        },
        tooltip="Граница расширенной исследуемой территории",
    ).add_to(map_object)

    # --------------------------------------------------
    # Административная граница Минска
    # --------------------------------------------------

    folium.GeoJson(
        boundary_wgs,
        name="Административная граница Минска",
        style_function=lambda feature: {
            "color": "#E53935",
            "weight": 3,
            "fillOpacity": 0.0,
        },
        tooltip="Административная граница Минска",
    ).add_to(map_object)

    # --------------------------------------------------
    # Цветовая шкала оценок
    # --------------------------------------------------

    color_scale = LinearColormap(
        colors=[
            "#d73027",
            "#fc8d59",
            "#fee08b",
            "#91cf60",
            "#1a9850",
        ],
        vmin=0,
        vmax=1,
        caption="Итоговая оценка пригодности",
    )

    def style_cell(feature):
        properties = feature["properties"]

        score = float(properties["score"])

        return {
            "fillColor": color_scale(score),
            "color": "#4A4A4A",
            "weight": 0.4,
            "fillOpacity": 0.55,
        }

    # --------------------------------------------------
    # Все оценённые ячейки
    # --------------------------------------------------

    cell_layer = results_wgs[
        ["cell_id", "rank", "score", "geometry"]
    ].copy()

    folium.GeoJson(
        cell_layer,
        name="Оценка территориальных ячеек",
        style_function=style_cell,
        highlight_function=lambda feature: {
            "weight": 2,
            "color": "#212121",
            "fillOpacity": 0.8,
        },
        tooltip=folium.GeoJsonTooltip(
            fields=["cell_id", "rank", "score"],
            aliases=[
                "Ячейка:",
                "Место в рейтинге:",
                "Оценка:",
            ],
            localize=True,
            sticky=True,
        ),
        popup=folium.GeoJsonPopup(
            fields=["cell_id", "rank", "score"],
            aliases=[
                "Ячейка:",
                "Место в рейтинге:",
                "Итоговая оценка:",
            ],
            localize=True,
        ),
    ).add_to(map_object)

    color_scale.add_to(map_object)

    # --------------------------------------------------
    # Существующие объекты выбранной категории
    # --------------------------------------------------

    total_facilities = 0
    displayed_facilities = 0

    if not facilities.empty and "category" in facilities.columns:
        selected_facilities = facilities[
            facilities["category"].isin(
                profile.target_categories
            )
        ].copy()

        total_facilities = len(selected_facilities)

        if not displayed.empty and not selected_facilities.empty:
            view = displayed.to_crs(selected_facilities.crs)
            focus = view.geometry.union_all().buffer(400)
            selected_facilities = selected_facilities[
                selected_facilities.geometry.intersects(focus)
            ].copy()

        if len(selected_facilities) > MAX_VISIBLE_FACILITIES:
            selected_facilities = selected_facilities.head(
                MAX_VISIBLE_FACILITIES
            )

        displayed_facilities = len(selected_facilities)

        if not selected_facilities.empty:
            selected_facilities = selected_facilities.to_crs(
                "EPSG:4326"
            )

            if "name" not in selected_facilities.columns:
                selected_facilities["name"] = None

            selected_facilities["object_name"] = (
                selected_facilities["name"].fillna("Без названия")
            )

            selected_facilities["category_name"] = (
                selected_facilities["category"]
                .map(FACILITY_NAMES)
                .fillna("Другой объект")
            )

            folium.GeoJson(
                selected_facilities[
                    [
                        "object_name",
                        "category_name",
                        "geometry",
                    ]
                ],
                name="Существующие объекты",
                marker=folium.CircleMarker(
                    radius=3,
                    color="#263238",
                    fill=True,
                    fill_color="#1565C0",
                    fill_opacity=0.9,
                ),
                tooltip=folium.GeoJsonTooltip(
                    fields=[
                        "category_name",
                        "object_name",
                    ],
                    aliases=[
                        "Категория:",
                        "Название:",
                    ],
                    localize=True,
                ),
            ).add_to(map_object)

    # --------------------------------------------------
    # Отдельное выделение выбранной ячейки
    # --------------------------------------------------

    if selected_cell_id is not None:
        selected_cell = results_wgs[
            results_wgs["cell_id"] == selected_cell_id
        ].copy()

        if not selected_cell.empty:
            selected_row = selected_cell.iloc[0]

            folium.GeoJson(
                selected_cell[
                    ["cell_id", "rank", "score", "geometry"]
                ],
                name="Выбранная ячейка",
                style_function=lambda feature: {
                    "fillColor": "#FFEA00",
                    "color": "#D500F9",
                    "weight": 5,
                    "fillOpacity": 0.75,
                },
                tooltip=(
                    f"ВЫБРАННАЯ ЯЧЕЙКА: {selected_cell_id}"
                ),
            ).add_to(map_object)

            # Маркер в геометрическом центре ячейки.
            selected_point = (
                selected_cell.geometry
                .representative_point()
                .iloc[0]
            )

            folium.CircleMarker(
                location=[
                    selected_point.y,
                    selected_point.x,
                ],
                radius=8,
                color="#FFFFFF",
                weight=3,
                fill=True,
                fill_color="#D500F9",
                fill_opacity=1,
                tooltip=(
                    f"Выбрана ячейка {selected_cell_id}. "
                    f"Оценка: {float(selected_row['score']):.3f}"
                ),
            ).add_to(map_object)

    # --------------------------------------------------
    # Управление слоями и масштаб карты
    # --------------------------------------------------

    folium.LayerControl(
        collapsed=True,
    ).add_to(map_object)

    bounds = results_wgs.total_bounds

    map_object.fit_bounds([
        [bounds[1], bounds[0]],
        [bounds[3], bounds[2]],
    ])

    return (
        map_object,
        displayed_facilities,
        total_facilities,
    )
