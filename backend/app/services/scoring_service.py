"""Points for supplier quotations, exactly as the PRD gives them (module SS-M8).

    price points       = weight x lowest landed cost / this landed cost
    speed points       = weight x shortest days / these days
    reliability points = weight x on-time share

The points help people to think. They do not choose.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Weights:
    price: int = 50
    speed: int = 25
    reliability: int = 25


@dataclass(frozen=True)
class Candidate:
    cost_paise: float  # landed cost without GST, for the full quantity
    days: int
    on_time_pct: float


@dataclass(frozen=True)
class Points:
    price: float
    speed: float
    reliability: float

    @property
    def total(self) -> float:
        return round(self.price + self.speed + self.reliability, 1)


def score_all(candidates: list[Candidate], weights: Weights = Weights()) -> list[Points]:
    if not candidates:
        return []
    lowest, shortest = min(c.cost_paise for c in candidates), min(c.days for c in candidates)
    return [Points(price=weights.price * lowest / c.cost_paise, speed=weights.speed * shortest / c.days,
                   reliability=weights.reliability * c.on_time_pct / 100) for c in candidates]
