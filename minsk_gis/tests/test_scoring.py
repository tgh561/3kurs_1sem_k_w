import pandas as pd
import pytest

from minsk_gis.analysis.scoring import calculate_scores
from minsk_gis.domain.models import (
    CategoryCatalog,
    CategoryProfile,
    CriterionDefinition,
    CriterionDirection,
)


def create_test_data():
    criteria = {
        "density": CriterionDefinition(
            key="density",
            name="Плотность",
            description="Плотность жилой застройки",
            unit="зданий/км²",
            direction=CriterionDirection.MAXIMIZE,
        ),
        "distance": CriterionDefinition(
            key="distance",
            name="Расстояние",
            description="Расстояние до объекта",
            unit="м",
            direction=CriterionDirection.MINIMIZE,
        ),
    }

    catalog = CategoryCatalog(
        criteria=criteria,
        categories={},
    )

    profile = CategoryProfile(
        key="test",
        name="Тестовая категория",
        description="Проверка алгоритма",
        target_categories=("pharmacy",),
        related_categories=(),
        criteria_weights={
            "density": 0.6,
            "distance": 0.4,
        },
    )

    data = pd.DataFrame({
        "cell_id": ["cell_1", "cell_2", "cell_3"],
        "density": [10, 20, 30],
        "distance": [100, 200, 300],
    })

    return data, profile, catalog


def test_calculate_scores():
    data, profile, catalog = create_test_data()

    result = calculate_scores(
        data,
        profile,
        catalog,
    )

    expected = [0.4, 0.5, 0.6]

    assert result["score"].tolist() == pytest.approx(
        expected
    )


def test_scores_are_between_zero_and_one():
    data, profile, catalog = create_test_data()

    result = calculate_scores(
        data,
        profile,
        catalog,
    )

    assert result["score"].between(0, 1).all()


def test_better_cell_has_higher_score():
    data, profile, catalog = create_test_data()

    result = calculate_scores(
        data,
        profile,
        catalog,
    )

    assert result.iloc[2]["score"] > result.iloc[0]["score"]