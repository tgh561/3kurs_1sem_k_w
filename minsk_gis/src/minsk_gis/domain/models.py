from dataclasses import dataclass
from enum import StrEnum
from typing import Mapping


class CriterionDirection(StrEnum):
    MAXIMIZE = "maximize"
    MINIMIZE = "minimize"


@dataclass(frozen=True, slots=True)
class CriterionDefinition:
    key: str
    name: str
    description: str
    unit: str
    direction: CriterionDirection


@dataclass(frozen=True, slots=True)
class CategoryProfile:
    key: str
    name: str
    description: str
    target_categories: tuple[str, ...]
    related_categories: tuple[str, ...]
    criteria_weights: Mapping[str, float]
    service_radius_m: float = 800.0


@dataclass(frozen=True, slots=True)
class CategoryCatalog:
    criteria: Mapping[str, CriterionDefinition]
    categories: Mapping[str, CategoryProfile]