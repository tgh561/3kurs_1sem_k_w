import pandas as pd
import pytest

from minsk_gis.analysis.normalization import normalize_metrics
from minsk_gis.domain.models import (
    CategoryCatalog,
    CategoryProfile,
    CriterionDefinition,
    CriterionDirection,
)


@pytest.fixture
def catalog():
    criterion = CriterionDefinition(
        key="distance",
        name="Расстояние",
        description="Тестовый показатель",
        unit="м",
        direction=CriterionDirection.MINIMIZE,
    )

    return CategoryCatalog(
        criteria={"distance": criterion},
        categories={},
    )


@pytest.fixture
def profile():
    return CategoryProfile(
        key="test",
        name="Тест",
        description="Тестовый профиль",
        target_categories=("pharmacy",),
        related_categories=(),
        criteria_weights={"distance": 1.0},
    )


def test_minimize_normalization(catalog, profile):
    data = pd.DataFrame({
        "distance": [100, 200, 300],
    })

    result = normalize_metrics(
        data,
        profile,
        catalog,
    )

    assert result["distance_normalized"].tolist() == [
        1.0,
        0.5,
        0.0,
    ]


def test_equal_values_are_neutral(catalog, profile):
    data = pd.DataFrame({
        "distance": [100, 100, 100],
    })

    result = normalize_metrics(
        data,
        profile,
        catalog,
    )

    assert result["distance_normalized"].tolist() == [
        0.5,
        0.5,
        0.5,
    ]


def test_missing_values_are_rejected(catalog, profile):
    data = pd.DataFrame({
        "distance": [100, None, 300],
    })

    with pytest.raises(ValueError):
        normalize_metrics(
            data,
            profile,
            catalog,
        )