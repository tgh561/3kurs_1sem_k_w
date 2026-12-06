import geopandas as gpd

from minsk_gis.analysis.ranking import rank_cells
from minsk_gis.analysis.scoring import calculate_scores
from minsk_gis.domain.models import (
    CategoryCatalog,
    CategoryProfile,
)
from minsk_gis.geo.metrics import compute_cell_metrics
from minsk_gis.geo.restrictions import exclude_restricted_cells


class AnalysisError(ValueError):
    pass


def run_analysis(
    cells: gpd.GeoDataFrame,
    layers: dict[str, gpd.GeoDataFrame],
    profile: CategoryProfile,
    catalog: CategoryCatalog,
    max_restriction_overlap_ratio: float = 0.5,
) -> gpd.GeoDataFrame:
    candidates = exclude_restricted_cells(
        cells,
        layers.get("restrictions"),
        max_overlap_ratio=max_restriction_overlap_ratio,
    )

    if candidates.empty:
        raise AnalysisError(
            "После применения территориальных ограничений "
            "не осталось ячеек для анализа."
        )

    metrics = compute_cell_metrics(
        candidates,
        layers,
        profile,
    )

    scored = calculate_scores(
        metrics,
        profile,
        catalog,
    )

    ranked = rank_cells(scored)

    return ranked