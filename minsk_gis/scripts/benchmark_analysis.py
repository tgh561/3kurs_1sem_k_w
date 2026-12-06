import argparse
import sys
import time

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from minsk_gis.domain.catalog import load_catalog
from minsk_gis.services.analysis_service import run_project_analysis


def main():
    catalog = load_catalog(
        ROOT / "config" / "categories.json"
    )

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--category",
        choices=list(catalog.categories.keys()),
        default="pharmacy",
    )

    args = parser.parse_args()

    print("Начало измерения производительности...")
    print(f"Категория: {catalog.categories[args.category].name}")

    start = time.perf_counter()

    result = run_project_analysis(
        ROOT,
        args.category,
    )

    elapsed = time.perf_counter() - start

    print("\nРЕЗУЛЬТАТЫ")
    print("-" * 40)

    print(f"Количество ячеек: {len(result)}")
    print(f"Время анализа: {elapsed:.3f} сек.")
    print(f"Средняя оценка: {result['score'].mean():.4f}")
    print(f"Минимальная оценка: {result['score'].min():.4f}")
    print(f"Максимальная оценка: {result['score'].max():.4f}")

    print("\nПервые пять результатов:")

    print(
        result[
            ["rank", "cell_id", "score"]
        ].head()
    )

    output_path = (
        ROOT
        / "data"
        / "processed"
        / f"results_{args.category}.csv"
    )

    result.drop(
        columns="geometry",
        errors="ignore",
    ).to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig",
    )

    print(f"\nРезультаты сохранены: {output_path}")


if __name__ == "__main__":
    main()