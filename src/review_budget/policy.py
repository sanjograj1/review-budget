"""Loads the policy file and answers questions about tools and warning signs."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

DEFAULT_POLICY = Path(__file__).with_name("policy.yaml")


class PolicyError(ValueError):
    pass


@dataclass(frozen=True)
class ReviewSettings:
    minutes_per_day: float
    expected_actions_per_day: int
    audit_rate: float
    probe_rate: float
    min_catch_rate: float
    max_unreviewed_loss: float
    guard_max_unreviewed_loss: float

    def __post_init__(self) -> None:
        for name in ("audit_rate", "probe_rate", "min_catch_rate"):
            if not 0 <= getattr(self, name) <= 1:
                raise PolicyError(f"{name} must be between 0 and 1")
        for name in ("minutes_per_day", "max_unreviewed_loss", "guard_max_unreviewed_loss"):
            if getattr(self, name) < 0:
                raise PolicyError(f"{name} cannot be negative")
        if self.expected_actions_per_day < 1:
            raise PolicyError("expected_actions_per_day must be at least 1")
        if self.guard_max_unreviewed_loss > self.max_unreviewed_loss:
            raise PolicyError("the guard limit cannot be looser than the normal limit")


@dataclass(frozen=True)
class ToolRule:
    name: str
    label: str
    harm_base: float
    harm_per_dollar: float
    recoverable: float
    minutes: float
    prior_bad_rate: float
    always_review: bool = False

    def harm(self, amount: float) -> float:
        """Loss if this action turns out to be wrong, after what can be recovered."""
        return (self.harm_base + self.harm_per_dollar * max(amount, 0)) * (1 - self.recoverable)


@dataclass(frozen=True)
class Signal:
    name: str
    label: str
    multiplier: float
    when: Mapping[str, Any]

    def matches(self, facts: Mapping[str, Any]) -> bool:
        value = facts.get(self.when["field"])
        if value is None:
            return False
        if "below" in self.when:
            return value < self.when["below"]
        if "at_least" in self.when:
            return value >= self.when["at_least"]
        other = facts.get(self.when["above_field"])
        return other is not None and value > other


@dataclass(frozen=True)
class Policy:
    review: ReviewSettings
    tools: Mapping[str, ToolRule]
    signals: tuple[Signal, ...]

    @classmethod
    def load(cls, path: Path = DEFAULT_POLICY) -> Policy:
        raw = yaml.safe_load(path.read_text())
        tools = {}
        for name, t in raw["tools"].items():
            rule = ToolRule(name, t["label"], t["harm"]["base"], t["harm"]["per_dollar"], t["recoverable"],
                            t["minutes"], t["prior_bad_rate"], t.get("always_review", False))
            if rule.minutes <= 0 or not 0 < rule.prior_bad_rate < 1 or not 0 <= rule.recoverable <= 1:
                raise PolicyError(f"invalid numbers for tool {name}")
            tools[name] = rule
        signals = []
        for name, s in raw["signals"].items():
            if not {"below", "at_least", "above_field"} & s["when"].keys():
                raise PolicyError(f"signal {name} has no known condition")
            signals.append(Signal(name, s["label"], s["multiplier"], s["when"]))
        return cls(ReviewSettings(**raw["review"]), tools, tuple(signals))

    def with_review(self, **changes: float) -> Policy:
        return replace(self, review=replace(self.review, **changes))

    def signals_for(self, facts: Mapping[str, Any]) -> tuple[Signal, ...]:
        return tuple(s for s in self.signals if s.matches(facts))
