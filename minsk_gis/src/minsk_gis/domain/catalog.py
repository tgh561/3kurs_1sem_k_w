import json
import math

from pathlib import Path
from typing import Any

from minsk_gis.domain.models import (
    CategoryCatalog,
    CategoryProfile,
    CriterionDefinition,
    CriterionDirection,
)


class CatalogError(ValueError):
    """Ошибка структуры или содержимого каталога."""


VALID_FACILITY_CATEGORIES = {
    "pharmacy",
    "school",
    "sports_ground",
    "cafe",
    "shop",
    "clinic",
    "ev_charging",
    "parking",
    "park",
    "coffee_machine",
}


def _require_dict(value: Any, location: str) -> dict:
    if not isinstance(value, dict):
        raise CatalogError(
            f"В разделе '{location}' ожидался объект JSON."
        )

    return value


def _require_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CatalogError(
            f"Поле '{field}' должно содержать непустой текст."
        )

    return value.strip()


def _parse_category_list(
    value: Any,
    field: str,
    allow_empty: bool = False,
) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise CatalogError(
            f"Поле '{field}' должно быть списком."
        )

    if not value and not allow_empty:
        raise CatalogError(
            f"Поле '{field}' не должно быть пустым."
        )

    result = []

    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise CatalogError(
                f"Некорректное значение в поле '{field}'."
            )

        item = item.strip()

        if item not in VALID_FACILITY_CATEGORIES:
            raise CatalogError(
                f"Неизвестная категория географического объекта: "
                f"'{item}'."
            )

        if item not in result:
            result.append(item)

    return tuple(result)


def parse_catalog(raw_data: Any) -> CategoryCatalog:
    root = _require_dict(raw_data, "root")

    if root.get("version") != 1:
        raise CatalogError(
            "Неподдерживаемая версия каталога."
        )

    criteria_data = _require_dict(
        root.get("criteria"),
        "criteria",
    )

    categories_data = _require_dict(
        root.get("categories"),
        "categories",
    )

    if not criteria_data or not categories_data:
        raise CatalogError(
            "Каталог критериев или категорий пуст."
        )

    criteria = {}

    for key, item in criteria_data.items():
        item = _require_dict(
            item,
            f"criteria.{key}",
        )

        try:
            direction = CriterionDirection(
                item.get("direction")
            )
        except ValueError:
            raise CatalogError(
                f"Некорректное направление критерия '{key}'."
            ) from None

        criteria[key] = CriterionDefinition(
            key=key,
            name=_require_text(
                item.get("name"),
                f"{key}.name",
            ),
            description=_require_text(
                item.get("description"),
                f"{key}.description",
            ),
            unit=_require_text(
                item.get("unit"),
                f"{key}.unit",
            ),
            direction=direction,
        )

    categories = {}

    for key, item in categories_data.items():
        item = _require_dict(
            item,
            f"categories.{key}",
        )

        target_categories = _parse_category_list(
            item.get("target_categories"),
            f"{key}.target_categories",
        )

        related_categories = _parse_category_list(
            item.get("related_categories", []),
            f"{key}.related_categories",
            allow_empty=True,
        )

        weights_data = _require_dict(
            item.get("criteria_weights"),
            f"{key}.criteria_weights",
        )

        if not weights_data:
            raise CatalogError(
                f"У категории '{key}' нет критериев."
            )

        weights = {}

        for criterion_key, weight in weights_data.items():
            if criterion_key not in criteria:
                raise CatalogError(
                    f"Неизвестный критерий '{criterion_key}' "
                    f"в категории '{key}'."
                )

            if isinstance(weight, bool) or not isinstance(
                weight, (int, float)
            ):
                raise CatalogError(
                    f"Вес критерия '{criterion_key}' "
                    "должен быть числом."
                )

            weight = float(weight)

            if not math.isfinite(weight) or not 0 <= weight <= 1:
                raise CatalogError(
                    f"Некорректный вес критерия '{criterion_key}'."
                )

            weights[criterion_key] = weight

        total = math.fsum(weights.values())

        if not math.isclose(
            total,
            1.0,
            rel_tol=0.0,
            abs_tol=1e-6,
        ):
            raise CatalogError(
                f"Сумма весов категории '{key}' "
                f"должна равняться 1. Сейчас: {total:.6f}."
            )

        if (
            "distance_to_related" in weights
            and not related_categories
        ):
            raise CatalogError(
                f"Для категории '{key}' задан критерий "
                "distance_to_related, но не заданы "
                "related_categories."
            )

        radius = item.get("service_radius_m", 800)

        if isinstance(radius, bool) or not isinstance(radius, (int, float)):
            raise CatalogError(
                f"Радиус обслуживания категории '{key}' "
                "должен быть числом."
            )

        radius = float(radius)

        if not math.isfinite(radius) or radius <= 0:
            raise CatalogError(
                f"Радиус обслуживания категории '{key}' "
                "должен быть положительным."
            )

        categories[key] = CategoryProfile(
            key=key,
            name=_require_text(
                item.get("name"),
                f"{key}.name",
            ),
            description=_require_text(
                item.get("description"),
                f"{key}.description",
            ),
            target_categories=target_categories,
            related_categories=related_categories,
            criteria_weights=weights,
            service_radius_m=radius,
        )

    return CategoryCatalog(
        criteria=criteria,
        categories=categories,
    )


def load_catalog(path: Path) -> CategoryCatalog:
    if not path.is_file():
        raise FileNotFoundError(
            f"Файл каталога не найден: {path}"
        )

    try:
        with path.open("r", encoding="utf-8") as file:
            raw_data = json.load(file)
    except json.JSONDecodeError as error:
        raise CatalogError(
            f"Ошибка чтения JSON: {error}"
        ) from error

    return parse_catalog(raw_data)