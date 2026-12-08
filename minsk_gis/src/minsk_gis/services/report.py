import math

from datetime import datetime, timezone

import pandas as pd

from minsk_gis.domain.models import CategoryCatalog


def format_duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"

    if seconds < 60:
        return f"{seconds:.2f} с"

    minutes, remainder = divmod(seconds, 60)

    if minutes < 60:
        return f"{int(minutes)} мин {remainder:.1f} с"

    hours, minutes = divmod(minutes, 60)

    return f"{int(hours)} ч {int(minutes)} мин {remainder:.0f} с"


def build_text_report(
    result: pd.DataFrame,
    category_name: str,
    category_key: str,
    weights: dict[str, float],
    catalog: CategoryCatalog,
    duration_seconds: float | None = None,
    top_n: int = 20,
) -> str:
    if result.empty:
        raise ValueError("Нельзя сформировать отчёт по пустому результату.")

    line = "=" * 78
    thin_line = "-" * 78

    lines = [
        line,
        "ОТЧЁТ О РЕЗУЛЬТАТАХ ПРОСТРАНСТВЕННОГО АНАЛИЗА",
        "Геоинформационная система Минска",
        line,
        "",
        f"Дата формирования: {datetime.now(timezone.utc).strftime('%d.%m.%Y %H:%M UTC')}",
        f"Категория инфраструктуры: {category_name} ({category_key})",
        f"Время выполнения анализа: {format_duration(duration_seconds)}",
        "",
        "ПАРАМЕТРЫ АНАЛИЗА",
        thin_line,
        f"Проанализировано ячеек: {len(result)}",
        f"Максимальная оценка: {float(result['score'].max()):.4f}",
        f"Средняя оценка: {float(result['score'].mean()):.4f}",
        f"Минимальная оценка: {float(result['score'].min()):.4f}",
        "",
        "Веса критериев:",
    ]

    for criterion_key, weight in weights.items():
        criterion = catalog.criteria[criterion_key]
        lines.append(
            f"  - {criterion.name}: {float(weight):.2f} "
            f"({float(weight):.0%})"
        )

    best = result.iloc[0]

    lines.extend([
        "",
        "ЛУЧШАЯ ЯЧЕЙКА",
        thin_line,
        f"Ячейка: {best['cell_id']}",
        f"Место в рейтинге: {int(best['rank'])}",
        f"Итоговая оценка: {float(best['score']):.4f}",
        "",
        "Вклад критериев для лучшей ячейки:",
    ])

    for criterion_key, weight in weights.items():
        criterion = catalog.criteria[criterion_key]

        raw_value = float(best[criterion_key])
        normalized_key = f"{criterion_key}_normalized"

        if normalized_key in best:
            normalized_value = float(best[normalized_key])
        else:
            normalized_value = math.nan

        contribution = normalized_value * float(weight)

        lines.append(
            f"  - {criterion.name}: "
            f"исходное {raw_value:.3f} {criterion.unit}, "
            f"нормализованное {normalized_value:.3f}, "
            f"вес {float(weight):.2f}, "
            f"вклад {contribution:.4f}"
        )

    lines.extend([
        "",
        f"ТОП-{min(top_n, len(result))} ЯЧЕЕК ПО ИТОГОВОЙ ОЦЕНКЕ",
        thin_line,
        f"{'Место':>5}  {'Ячейка':<16}  {'Оценка':>8}",
        thin_line,
    ])

    for _, row in result.head(top_n).iterrows():
        lines.append(
            f"{int(row['rank']):>5}  {str(row['cell_id']):<16}  "
            f"{float(row['score']):>8.4f}"
        )

    lines.extend([
        "",
        line,
        "Источник географических данных: OpenStreetMap contributors.",
        "Лицензия: Open Database License (ODbL).",
        line,
    ])

    return "\n".join(lines) + "\n"
