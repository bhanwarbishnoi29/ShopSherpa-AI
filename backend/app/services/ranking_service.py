"""Search ranking, exactly as the PRD gives it (module SS-M4).

Score = 40 x match with attributes + 25 x lowest landed cost / this landed cost
      + 15 x freshness + 10 x reliability / 100 + 10 x arrives by the date
"""
from dataclasses import asdict, dataclass

RANKING_VERSION = "rank-1"
FRESHNESS = {"fresh": 1.0, "aging": 0.5, "old": 0.2, "too_old": 0.0}


@dataclass(frozen=True)
class Candidate:
    match: float         # 0 to 1
    landed_paise: int
    freshness: str
    reliability: float   # 0 to 100
    in_time: bool


@dataclass(frozen=True)
class Parts:
    match: float
    price: float
    freshness: float
    reliability: float
    date: float

    @property
    def total(self) -> float:
        return round(sum(asdict(self).values()), 1)

    def rounded(self) -> dict[str, float]:
        return {k: round(v, 1) for k, v in asdict(self).items()}


def score_all(candidates: list[Candidate]) -> list[Parts]:
    if not candidates:
        return []
    lowest = min(c.landed_paise for c in candidates)
    return [Parts(40 * c.match, 25 * lowest / c.landed_paise, 15 * FRESHNESS[c.freshness], c.reliability / 10,
                  10.0 if c.in_time else 0.0) for c in candidates]
