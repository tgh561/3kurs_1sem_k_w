
import json
import re
import shutil
import uuid
import zipfile

from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import pandas as pd


def _slug(value: str) -> str:
    result = re.sub(
        r"[^a-zA-Z0-9_-]+",
        "_",
        value,
    )

    return result.strip("_").lower() or "analysis"


def save_analysis_run(
    result: gpd.GeoDataFrame,
    project_root: Path,
    category_key: str,
    category_name: str,
    weights: dict[str, float],
    settings: dict,
    duration_seconds: float | None = None,
) -> dict:
    if result.empty:
        raise ValueError("Нельзя сохранить пустой результат.")

    if result.crs is None:
        raise ValueError("У результатов отсутствует CRS.")

    if "score" not in result.columns:
        raise ValueError("Отсутствует итоговая оценка.")

    if not result["score"].between(0, 1).all():
        raise ValueError("Найдены некорректные итоговые оценки.")

    timestamp = datetime.now(timezone.utc)

    run_id = (
        timestamp.strftime("%Y%m%d_%H%M%S")
        + "_"
        + _slug(category_key)
        + "_"
        + uuid.uuid4().hex[:6]
    )

    runs_root = (
        project_root
        / "data"
        / "processed"
        / "runs"
    )

    runs_root.mkdir(
        parents=True,
        exist_ok=True,
    )

    temp_dir = runs_root / f".{run_id}.tmp"
    final_dir = runs_root / run_id

    temp_dir.mkdir()

    try:
        # Табличный результат без геометрии.
        geometry_column = result.geometry.name

        table = result.drop(
            columns=[geometry_column]
        ).copy()

        csv_path = temp_dir / "results.csv"

        table.to_csv(
            csv_path,
            index=False,
            encoding="utf-8-sig",
        )

        # Географический результат в GeoJSON.
        geojson_path = temp_dir / "results.geojson"

        geojson = result.to_crs(
            "EPSG:4326"
        ).to_json(
            to_wgs84=True,
            drop_id=True,
            na="null",
        )

        geojson_path.write_text(
            geojson,
            encoding="utf-8",
        )

        # Полноценный географический результат в GeoPackage.
        gpkg_path = temp_dir / "results.gpkg"

        result.to_file(
            gpkg_path,
            layer="ranked_cells",
            driver="GPKG",
            engine="pyogrio",
            index=False,
        )

        data_path = (
            project_root
            / settings["data"]["geopackage_path"]
        )

        source_info = None

        if data_path.is_file():
            stat = data_path.stat()

            source_info = {
                "file": str(
                    data_path.relative_to(project_root)
                ),
                "size_bytes": stat.st_size,
                "modified_utc": datetime.fromtimestamp(
                    stat.st_mtime,
                    timezone.utc,
                ).isoformat(),
            }

        metadata = {
            "run_id": run_id,
            "created_at_utc": timestamp.isoformat(),
            "category_key": category_key,
            "category_name": category_name,

            "analysis": {
                "cells_count": int(len(result)),
                "best_cell": str(result.iloc[0]["cell_id"]),
                "best_score": float(result["score"].max()),
                "average_score": float(result["score"].mean()),
                "minimum_score": float(result["score"].min()),
                "maximum_score": float(result["score"].max()),
                "duration_seconds": (
                    round(float(duration_seconds), 3)
                    if duration_seconds is not None
                    else None
                ),
            },

            "weights": {
                key: float(value)
                for key, value in weights.items()
            },

            "settings": {
                "city": settings["app"]["city"],
                "working_crs": settings["geo"]["working_crs"],
                "grid_cell_size_m": settings["geo"]["grid_cell_size_m"],
                "study_area_buffer_km": settings["geo"].get(
                    "study_area_buffer_km",
                    0,
                ),
                "min_cell_coverage_ratio": settings["geo"].get(
                    "min_cell_coverage_ratio",
                ),
                "max_restriction_overlap_ratio": settings["geo"].get(
                    "max_restriction_overlap_ratio",
                ),
            },

            "algorithm": {
                "method": "Weighted Sum Model",
                "normalization": "Min-Max",
                "score_range": [0, 1],
            },

            "source": {
                "provider": "OpenStreetMap",
                "license": "ODbL",
                "attribution": "© OpenStreetMap contributors",
                "geopackage": source_info,
            },

            "files": [
                "results.csv",
                "results.geojson",
                "results.gpkg",
            ],
        }

        metadata_path = temp_dir / "metadata.json"

        metadata_path.write_text(
            json.dumps(
                metadata,
                ensure_ascii=False,
                indent=4,
            ),
            encoding="utf-8",
        )

        # Формируем полный архив.
        archive_path = temp_dir / "complete_results.zip"

        with zipfile.ZipFile(
            archive_path,
            "w",
            compression=zipfile.ZIP_DEFLATED,
        ) as archive:
            for file_path in [
                metadata_path,
                csv_path,
                geojson_path,
                gpkg_path,
            ]:
                archive.write(
                    file_path,
                    arcname=file_path.name,
                )

        # Публикуем результат только после успешной записи всех файлов.
        temp_dir.replace(final_dir)

    except Exception:
        shutil.rmtree(
            temp_dir,
            ignore_errors=True,
        )

        raise

    return {
        "run_id": run_id,
        "run_dir": final_dir,
        "metadata": metadata,
    }


def list_analysis_runs(
    project_root: Path,
) -> list[dict]:
    runs_root = (
        project_root
        / "data"
        / "processed"
        / "runs"
    )

    if not runs_root.exists():
        return []

    runs = []

    for metadata_path in runs_root.glob("*/metadata.json"):
        if metadata_path.parent.name.startswith("."):
            continue

        try:
            metadata = json.loads(
                metadata_path.read_text(
                    encoding="utf-8"
                )
            )

            metadata["run_dir"] = str(
                metadata_path.parent
            )

            runs.append(metadata)

        except (json.JSONDecodeError, OSError):
            continue

    return sorted(
        runs,
        key=lambda item: item.get("created_at_utc", ""),
        reverse=True,
    )
