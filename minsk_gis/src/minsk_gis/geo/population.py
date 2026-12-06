"""Оценка числа жителей по типу и площади жилого здания.

Коэффициенты задают модель, а не данные переписи. Дома считаются
по числу домохозяйств, многоквартирные дома и общежития — по площади
пятна застройки.
"""

import numpy as np
import pandas as pd


HOUSE_TYPES = {
    "house",
    "detached",
    "semidetached_house",
    "terrace",
}

# Человек на 1 м² пятна застройки, если этажность в данных не указана.
FOOTPRINT_RATES = {
    "apartments": 0.22,
    "dormitory": 0.35,
    "residential": 0.06,
}

FOOTPRINT_LIMITS = {
    "apartments": (24.0, 1400.0),
    "dormitory": (40.0, 800.0),
    "residential": (4.0, 400.0),
}

# Если геометрия — точка или площадь пятна неправдоподобна.
POINT_OCCUPANTS = {
    "house": 3.1,
    "detached": 3.4,
    "semidetached_house": 3.2,
    "terrace": 3.0,
    "apartments": 96.0,
    "dormitory": 160.0,
    "residential": 8.0,
}


def estimate_occupants(
    building_types: pd.Series,
    areas_m2: np.ndarray,
) -> np.ndarray:
    """Возвращает оценку числа жителей для каждого здания."""

    kinds = (
        building_types.fillna("residential")
        .astype(str)
        .str.strip()
        .to_numpy()
    )

    areas = np.asarray(areas_m2, dtype=float)
    areas = np.where(np.isfinite(areas) & (areas > 0), areas, 0.0)

    occupants = np.full(len(kinds), POINT_OCCUPANTS["residential"], dtype=float)

    for kind, rate in FOOTPRINT_RATES.items():
        low, high = FOOTPRINT_LIMITS[kind]
        mask = kinds == kind
        if not mask.any():
            continue

        kind_areas = areas[mask]
        estimated = np.where(
            kind_areas >= 80.0,
            np.clip(kind_areas * rate, low, high),
            POINT_OCCUPANTS[kind],
        )
        occupants[mask] = estimated

    house_mask = np.isin(kinds, list(HOUSE_TYPES))

    if house_mask.any():
        house_areas = areas[house_mask]
        plausible = (house_areas >= 40.0) & (house_areas <= 280.0)
        by_area = np.clip(1.8 + house_areas / 90.0, 2.0, 6.0)
        defaults = np.array(
            [
                POINT_OCCUPANTS.get(kind, 3.1)
                for kind in kinds[house_mask]
            ],
            dtype=float,
        )
        occupants[house_mask] = np.where(plausible, by_area, defaults)

    unknown = ~np.isin(
        kinds,
        list(FOOTPRINT_RATES) + list(HOUSE_TYPES),
    )

    if unknown.any():
        unknown_areas = areas[unknown]
        occupants[unknown] = np.where(
            unknown_areas >= 80.0,
            np.clip(unknown_areas * FOOTPRINT_RATES["residential"], 4.0, 400.0),
            POINT_OCCUPANTS["residential"],
        )

    return occupants
