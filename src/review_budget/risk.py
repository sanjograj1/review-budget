"""How likely an action is to be wrong, and what that would cost.

Each (agent, tool) pair has an underlying bad rate with a Gamma prior. A checked action adds its signal
multiplier as exposure, so ten wrong actions among risky-looking requests do not make the plain ones look
bad. Routing depends only on those same signals, which is what makes learning from a non-random set of
reviews reasonable.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import prod
from typing import Any

from .policy import Policy, Signal

PRIOR_STRENGTH = 50.0
MAX_PROBABILITY = 0.95


@dataclass(frozen=True)
class Evidence:
    bad: float = 0.0
    exposure: float = 0.0


@dataclass(frozen=True)
class Assessment:
    probability: float
    harm: float
    minutes: float
    multiplier: float
    signals: tuple[Signal, ...]
    always_review: bool

    @property
    def expected_loss(self) -> float:
        return self.probability * self.harm

    def value_per_minute(self, catch_rate: float) -> float:
        """Loss a review is expected to prevent for each minute spent."""
        return self.expected_loss * catch_rate / self.minutes


def assess(policy: Policy, tool: str, facts: Mapping[str, Any], evidence: Evidence) -> Assessment:
    rule = policy.tools[tool]
    signals = policy.signals_for(facts)
    multiplier = prod(s.multiplier for s in signals)
    rate = (rule.prior_bad_rate * PRIOR_STRENGTH + evidence.bad) / (PRIOR_STRENGTH + evidence.exposure)
    return Assessment(min(rate * multiplier, MAX_PROBABILITY), rule.harm(float(facts.get("amount") or 0)),
                      rule.minutes, multiplier, signals, rule.always_review)
