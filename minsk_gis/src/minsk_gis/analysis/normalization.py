import numpy as np
import pandas as pd

from minsk_gis.domain.models import (
    CategoryCatalog,
    CategoryProfile,
    CriterionDirection,
)


class NormalizationError(ValueError):
    pass


def normalize_metrics(
    data: pd.DataFrame,
    profile: CategoryProfile,
    catalog: CategoryCatalog,
) -> pd.DataFrame:
    result = data.copy()

    for criterion_key in profile.criteria_weights:
        if criterion_key not in result.columns:
            raise NormalizationError(
                f"Отсутствует показатель '{criterion_key}'."
            )

        criterion = catalog.criteria[criterion_key]

        values = pd.to_numeric(
            result[criterion_key],
            errors="coerce",
        )

        numeric_values = values.to_numpy(
                            dtype=float,
                            na_value=np.nan,
                        )

        if not np.isfinite(numeric_values).all():
            raise NormalizationError(
                f"Показатель '{criterion_key}' "
                "содержит отсутствующие или некорректные значения."
            )

        minimum = float(values.min())
        maximum = float(values.max())

        if np.isclose(minimum, maximum):
            normalized = pd.Series(
                0.5,
                index=values.index,
                dtype=float,
            )
        elif criterion.direction == CriterionDirection.MAXIMIZE:
            normalized = (
                (values - minimum)
                / (maximum - minimum)
            )
        else:
            normalized = (
                (maximum - values)
                / (maximum - minimum)
            )

        result[f"{criterion_key}_normalized"] = (
            normalized.clip(0.0, 1.0)
        )

    return result