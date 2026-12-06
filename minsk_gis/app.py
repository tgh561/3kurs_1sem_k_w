
import math
from pathlib import Path

import pandas as pd
import streamlit as st

from streamlit_folium import st_folium

from minsk_gis.data.repository import read_layer
from minsk_gis.domain.catalog import load_catalog
from minsk_gis.services.analysis_service import run_project_analysis
from minsk_gis.settings import load_settings
from minsk_gis.ui.map_view import create_results_map


from minsk_gis.services.run_storage import (
    save_analysis_run,
    list_analysis_runs,
)

PROJECT_ROOT = Path(__file__).resolve().parent

settings = load_settings(
    PROJECT_ROOT / "config" / "settings.toml"
)

catalog = load_catalog(
    PROJECT_ROOT / "config" / "categories.json"
)


st.set_page_config(
    page_title=settings["app"]["title"],
    page_icon="🗺️",
    layout="wide",
)


@st.cache_data(show_spinner=False)
def load_map_data(gpkg_path: str):
    path = Path(gpkg_path)

    boundary = read_layer(
        path,
        "city_boundary",
    )

    study_area = read_layer(
        path,
        "study_area",
    )

    facilities = read_layer(
        path,
        "facilities",
    )

    return boundary, study_area, facilities


def weights_are_equal(first: dict, second: dict) -> bool:
    if set(first) != set(second):
        return False

    return all(
        math.isclose(
            float(first[key]),
            float(second[key]),
            rel_tol=0.0,
            abs_tol=1e-9,
        )
        for key in first
    )


def main():
    st.title(settings["app"]["title"])

    st.caption(
        "Анализ городской инфраструктуры и поиск "
        "перспективных мест размещения новых объектов"
    )

    st.divider()

    st.subheader("Параметры анализа")

    category_key = st.selectbox(
        "Категория инфраструктуры",
        options=list(catalog.categories.keys()),
        format_func=lambda key: catalog.categories[key].name,
    )

    profile = catalog.categories[category_key]

    st.write(profile.description)

    st.markdown("#### Настройка весов критериев")

    st.caption(
        "Установите значимость каждого критерия. "
        "Сумма всех весов должна составлять 100%."
    )

    entered_weights = {}

    with st.form(key=f"analysis_form_{category_key}"):
        columns = st.columns(2)

        for index, (criterion_key, default_weight) in enumerate(
            profile.criteria_weights.items()
        ):
            criterion = catalog.criteria[criterion_key]

            with columns[index % 2]:
                weight = st.slider(
                    label=criterion.name,
                    min_value=0.0,
                    max_value=1.0,
                    value=float(default_weight),
                    step=0.05,
                    format="%.2f",
                    help=(
                        f"{criterion.description}. "
                        f"Единица измерения: {criterion.unit}. "
                        f"Вес по умолчанию: {default_weight:.2f}."
                    ),
                    key=f"weight_{category_key}_{criterion_key}",
                )

                entered_weights[criterion_key] = weight

        total_weight = math.fsum(entered_weights.values())

        submitted = st.form_submit_button(
            "Запустить анализ",
            type="primary",
            width="stretch",
        )

    if submitted:
        st.session_state.pop("analysis_result", None)

        if not math.isclose(
            total_weight,
            1.0,
            rel_tol=0.0,
            abs_tol=1e-6,
        ):
            st.error(
                f"Сумма весов равна {total_weight:.2f}. "
                "Необходимо установить сумму 1.00."
            )

        else:
            try:
                with st.spinner(
                    "Выполняется пространственный анализ..."
                ):
                    result = run_project_analysis(
                        project_root=PROJECT_ROOT,
                        category_key=category_key,
                        weights_override=entered_weights,
                    )
                    st.session_state["analysis_result"] = result
                    st.session_state["analysis_category"] = category_key
                    st.session_state["analysis_weights"] = entered_weights.copy()

                    try:
                        run_info = save_analysis_run(
                            result=result,
                            project_root=PROJECT_ROOT,
                            category_key=category_key,
                            category_name=profile.name,
                            weights=entered_weights,
                            settings=settings,
                        )

                        st.session_state["analysis_run_dir"] = str(
                            run_info["run_dir"]
                        )

                        st.session_state["analysis_run_id"] = (
                            run_info["run_id"]
                        )

                    except Exception as storage_error:
                        st.warning(
                            "Анализ выполнен, но не удалось создать архив: "
                            f"{storage_error}"
                        )                    

                st.session_state["analysis_result"] = result
                st.session_state["analysis_category"] = category_key
                st.session_state["analysis_weights"] = (
                    entered_weights.copy()
                )

                st.success("Анализ успешно завершён.")

            except Exception as error:
                st.error(
                    f"Не удалось выполнить анализ: {error}"
                )

    current_weights = {
        key: float(
            st.session_state.get(
                f"weight_{category_key}_{key}",
                default,
            )
        )
        for key, default in profile.criteria_weights.items()
    }

    st.caption(
        f"Текущая сумма весов: "
        f"{math.fsum(current_weights.values()):.2f}"
    )

    result = st.session_state.get("analysis_result")

    result_matches_settings = (
        result is not None
        and st.session_state.get("analysis_category") == category_key
        and weights_are_equal(
            st.session_state.get("analysis_weights", {}),
            current_weights,
        )
    )

    if result is None:
        st.info(
            "Настройте критерии и запустите анализ."
        )
        return

    if not result_matches_settings:
        st.warning(
            "Параметры изменились после предыдущего анализа. "
            "Запустите анализ повторно, чтобы получить актуальные результаты."
        )
        return

    if result.empty:
        st.warning("Нет результатов для отображения.")
        return

    st.divider()

    st.subheader("Результаты анализа")

    best_cell = result.iloc[0]

    average_score = float(result["score"].mean())

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Проанализировано ячеек",
            len(result),
        )

    with col2:
        st.metric(
            "Лучший результат",
            best_cell["cell_id"],
        )

    with col3:
        st.metric(
            "Максимальная оценка",
            f"{best_cell['score']:.3f}",
        )

    with col4:
        st.metric(
            "Средняя оценка",
            f"{average_score:.3f}",
        )

    # Выбор ячейки для подробного просмотра.
    cell_ids = result["cell_id"].tolist()

    score_lookup = result.set_index("cell_id")["score"].to_dict()

    st.markdown("### Выбор ячейки")

    selected_cell_id = st.selectbox(
        "Выберите ячейку территории",
        options=cell_ids,
        index=0,
        format_func=lambda cell_id: (
            f"{cell_id} — оценка {score_lookup[cell_id]:.3f}"
        ),
    )

    st.markdown("### Тематическая карта")

    base_path = (
        PROJECT_ROOT /
        settings["data"]["geopackage_path"]
    )

    try:
        boundary, study_area, facilities = load_map_data(
            str(base_path)
        )

        map_object, shown_facilities, total_facilities = (
            create_results_map(
                results=result,
                boundary=boundary,
                study_area=study_area,
                facilities=facilities,
                profile=profile,
                selected_cell_id=selected_cell_id,
                            )
                        )

        st_folium(
            map_object,
            height=650,
            width=1400,
            returned_objects=[],
            key=f"results_map_{category_key}_{selected_cell_id}",
        )

        st.caption(
            f"Показано существующих объектов: "
            f"{shown_facilities} из {total_facilities}."
        )

    except Exception as error:
        st.error(f"Ошибка построения карты: {error}")

    st.divider()

    st.subheader("Подробная информация о ячейке")

    selected_row = result[
        result["cell_id"] == selected_cell_id
    ].iloc[0]

    detail_rows = []

    for criterion_key, weight in current_weights.items():
        criterion = catalog.criteria[criterion_key]

        raw_value = float(
            selected_row[criterion_key]
        )

        normalized_value = float(
            selected_row[f"{criterion_key}_normalized"]
        )

        contribution = normalized_value * weight

        detail_rows.append({
            "Критерий": criterion.name,
            "Исходное значение": round(raw_value, 3),
            "Нормализованное значение": round(
                normalized_value,
                3,
            ),
            "Вес": f"{weight:.0%}",
            "Вклад в оценку": round(contribution, 4),
            "Единица": criterion.unit,
        })

    detail_col1, detail_col2 = st.columns(2)

    with detail_col1:
        st.metric(
            "Место в рейтинге",
            int(selected_row["rank"]),
        )

    with detail_col2:
        st.metric(
            "Итоговая оценка",
            f"{float(selected_row['score']):.4f}",
        )

    st.dataframe(
        detail_rows,
        width="stretch",
        hide_index=True,
    )

    st.divider()

    st.subheader("Сравнение территорий")

    st.caption(
        "Выберите не более пяти ячеек для сравнения их характеристик."
    )

    comparison_ids = st.multiselect(
        "Ячейки для сравнения",
        options=cell_ids,
        default=cell_ids[:3],
        max_selections=5,
    )

    if comparison_ids:
        comparison = result[
            result["cell_id"].isin(comparison_ids)
        ].copy()

        comparison_columns = [
            "rank",
            "cell_id",
            "score",
        ]

        for criterion_key in current_weights:
            comparison_columns.append(criterion_key)

        comparison = comparison[
            comparison_columns
        ].sort_values("rank")

        st.dataframe(
            comparison,
            width="stretch",
            hide_index=True,
        )

    else:
        st.info("Выберите ячейки для сравнения.")


    # -------------------------------------------------
    # экспорт результатов
    # ------------------------------------------------

    st.divider()

    st.subheader("Экспорт результатов")

    run_dir_value = st.session_state.get(
        "analysis_run_dir"
    )

    if run_dir_value:
        run_dir = Path(run_dir_value)

        if run_dir.is_dir():
            run_id = st.session_state.get(
                "analysis_run_id",
                "analysis",
            )

            csv_bytes = (
                run_dir / "results.csv"
            ).read_bytes()

            geojson_bytes = (
                run_dir / "results.geojson"
            ).read_bytes()

            gpkg_bytes = (
                run_dir / "results.gpkg"
            ).read_bytes()

            zip_bytes = (
                run_dir / "complete_results.zip"
            ).read_bytes()

            metadata = __import__("json").loads(
                (run_dir / "metadata.json").read_text(
                    encoding="utf-8"
                )
            )

            st.caption(
                f"Архив текущего анализа: {run_id}"
            )

            col1, col2 = st.columns(2)

            with col1:
                st.download_button(
                    "Скачать CSV",
                    data=csv_bytes,
                    file_name=f"{run_id}.csv",
                    mime="text/csv",
                    width="stretch",
                    on_click="ignore",
                )

                st.download_button(
                    "Скачать GeoJSON",
                    data=geojson_bytes,
                    file_name=f"{run_id}.geojson",
                    mime="application/geo+json",
                    width="stretch",
                    on_click="ignore",
                )

            with col2:
                st.download_button(
                    "Скачать GeoPackage",
                    data=gpkg_bytes,
                    file_name=f"{run_id}.gpkg",
                    mime="application/octet-stream",
                    width="stretch",
                    on_click="ignore",
                )

                st.download_button(
                    "Скачать полный архив ZIP",
                    data=zip_bytes,
                    file_name=f"{run_id}.zip",
                    mime="application/zip",
                    width="stretch",
                    type="primary",
                    on_click="ignore",
                )

            with st.expander("Параметры сохранённого анализа"):
                st.json(metadata)

        else:
            st.warning(
                "Архив текущего анализа не найден."
            )
    else:
        st.info(
            "После выполнения анализа здесь появится возможность "
            "сохранить и скачать результаты."
        )

    # --------------------------------------------------
    # История запусков
    # --------------------------------------------------

    st.subheader("История анализов")

    history = list_analysis_runs(PROJECT_ROOT)

    if history:
        history_rows = []

        for item in history[:20]:
            analysis = item["analysis"]

            history_rows.append({
                "Дата": item["created_at_utc"],
                "Категория": item["category_name"],
                "Количество ячеек": analysis["cells_count"],
                "Лучшая ячейка": analysis["best_cell"],
                "Максимальная оценка": round(
                    analysis["maximum_score"],
                    4,
                ),
                "ID": item["run_id"],
            })

        st.dataframe(
            pd.DataFrame(history_rows),
            width="stretch",
            hide_index=True,
        )
    else:
        st.caption("Пока нет сохранённых анализов.")

    st.caption(
        "Географические данные © OpenStreetMap contributors. "
        "Лицензия Open Database License (ODbL)."
    )


if __name__ == "__main__":
    main()
