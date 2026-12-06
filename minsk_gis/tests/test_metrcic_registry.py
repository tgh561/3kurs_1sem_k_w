
from pathlib import Path

from minsk_gis.domain.catalog import load_catalog
from minsk_gis.geo.metrics import METRIC_REGISTRY


ROOT = Path(__file__).resolve().parents[1]


def test_all_catalog_metrics_are_registered():
    catalog = load_catalog(
        ROOT / "config" / "categories.json"
    )

    for category in catalog.categories.values():
        for criterion_key in category.criteria_weights:
            assert criterion_key in METRIC_REGISTRY


def test_all_registered_metrics_are_callable():
    for calculator in METRIC_REGISTRY.values():
        assert callable(calculator)
