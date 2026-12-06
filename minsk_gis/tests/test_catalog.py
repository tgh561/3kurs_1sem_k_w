import json
import math

from pathlib import Path

import pytest

from minsk_gis.domain.catalog import (
    CatalogError,
    load_catalog,
    parse_catalog,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

CATALOG_PATH = PROJECT_ROOT / "config" / "categories.json"


def test_catalog_loads():
    catalog = load_catalog(CATALOG_PATH)

    assert len(catalog.categories) == 6
    assert len(catalog.criteria) > 0


def test_all_category_weights_sum_to_one():
    catalog = load_catalog(CATALOG_PATH)

    for category in catalog.categories.values():
        total = math.fsum(category.criteria_weights.values())

        assert math.isclose(total, 1.0, abs_tol=1e-6)


def test_all_weights_are_valid():
    catalog = load_catalog(CATALOG_PATH)

    for category in catalog.categories.values():
        for weight in category.criteria_weights.values():
            assert 0 <= weight <= 1


def test_all_used_criteria_exist():
    catalog = load_catalog(CATALOG_PATH)

    for category in catalog.categories.values():
        for criterion_key in category.criteria_weights:
            assert criterion_key in catalog.criteria


def test_invalid_weight_sum_is_rejected():
    with CATALOG_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    data["categories"]["pharmacy"]["criteria_weights"][
        "residential_density"
    ] = 0.50

    with pytest.raises(CatalogError, match="Сумма весов"):
        parse_catalog(data)


def test_unknown_criterion_is_rejected():
    with CATALOG_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    data["categories"]["pharmacy"]["criteria_weights"][
        "unknown_criterion"
    ] = 0.10

    with pytest.raises(
        CatalogError,
        match=r"(?i)неизвестный критерий",
    ):   
        parse_catalog(data)