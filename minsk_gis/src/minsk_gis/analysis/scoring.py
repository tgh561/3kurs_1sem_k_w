import numpy as np

from minsk_gis.analysis.normalization import normalize_metrics
from minsk_gis.domain.models import (
    CategoryCatalog,
    CategoryProfile,
)


def calculate_scores(
    data,
    profile: CategoryProfile,
    catalog: CategoryCatalog,
):
    result = normalize_metrics(
        data,
        profile,
        catalog,
    )

    scores = np.zeros(len(result), dtype=float)

    for criterion_key, weight in profile.criteria_weights.items():
        normalized_column = f"{criterion_key}_normalized"

        scores += (
            result[normalized_column].to_numpy(dtype=float)
            * weight
        )

    result["score"] = scores

    return result