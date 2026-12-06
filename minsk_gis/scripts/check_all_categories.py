
import sys
import time

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from minsk_gis.domain.catalog import load_catalog
from minsk_gis.services.analysis_service import run_project_analysis


def main():
    catalog = load_catalog(
        ROOT / "config" / "categories.json"
    )

    results_summary = []
    failures = []

    print("=" * 65)
    print("КОМПЛЕКСНАЯ ПРОВЕРКА ГЕОИНФОРМАЦИОННОЙ СИСТЕМЫ")
    print("=" * 65)

    for category_key, profile in catalog.categories.items():
        print(f"\nКатегория: {profile.name}")

        start = time.perf_counter()

        try:
            result = run_project_analysis(
                ROOT,
                category_key,
            )

            elapsed = time.perf_counter() - start

            if result.empty:
                raise ValueError("Результат пуст.")

            if not result["cell_id"].is_unique:
                raise ValueError(
                    "В результатах обнаружены повторяющиеся ячейки."
                )

            scores = result["score"].to_numpy(dtype=float)

            if not np.isfinite(scores).all():
                raise ValueError(
                    "Обнаружены некорректные оценки."
                )

            if ((scores < 0) | (scores > 1)).any():
                raise ValueError(
                    "Оценки выходят за пределы диапазона [0, 1]."
                )

            expected_ranks = list(range(1, len(result) + 1))

            if result["rank"].tolist() != expected_ranks:
                raise ValueError(
                    "Нарушена последовательность рангов."
                )

            score_order = result["score"].tolist()

            if score_order != sorted(score_order, reverse=True):
                raise ValueError(
                    "Результаты отсортированы некорректно."
                )

            if not np.isclose(
                np.sum(list(profile.criteria_weights.values())),
                1.0,
            ):
                raise ValueError(
                    "Сумма весов категории не равна 1."
                )

            results_summary.append({
                "category_key": category_key,
                "category_name": profile.name,
                "cells_count": len(result),
                "time_seconds": round(elapsed, 3),
                "average_score": float(result["score"].mean()),
                "min_score": float(result["score"].min()),
                "max_score": float(result["score"].max()),
                "best_cell": result.iloc[0]["cell_id"],
                "status": "OK",
            })

            print(f"Ячеек: {len(result)}")
            print(f"Время: {elapsed:.3f} сек.")
            print(f"Лучшая ячейка: {result.iloc[0]['cell_id']}")
            print(f"Максимальная оценка: {scores.max():.4f}")
            print("Статус: OK")

        except Exception as error:
            elapsed = time.perf_counter() - start

            failures.append({
                "category": category_key,
                "error": str(error),
            })

            print(f"Ошибка: {error}")
            print(f"Время до ошибки: {elapsed:.3f} сек.")

    output_path = (
        ROOT
        / "data"
        / "processed"
        / "final_validation_report.csv"
    )

    if results_summary:
        pd.DataFrame(results_summary).to_csv(
            output_path,
            index=False,
            encoding="utf-8-sig",
        )

    print("\n" + "=" * 65)
    print("ИТОГ ПРОВЕРКИ")
    print("=" * 65)

    print(
        f"Успешно: {len(results_summary)} / "
        f"{len(catalog.categories)}"
    )

    print(f"Ошибок: {len(failures)}")

    if results_summary:
        average_time = np.mean([
            item["time_seconds"]
            for item in results_summary
        ])

        print(
            f"Среднее время анализа: {average_time:.3f} сек."
        )

    print(f"Отчёт: {output_path}")

    if failures:
        for failure in failures:
            print(
                f"\n{failure['category']}: {failure['error']}"
            )

        sys.exit(1)


if __name__ == "__main__":
    main()
