"""Decides, one action at a time, whether it is worth a person's attention.

Requests arrive one by one, so the queue cannot simply be sorted at the end of the day. Instead we keep a
price for a minute of review: the value the last affordable minute would buy, given recent traffic. An
action gets a review when it is worth more than that price.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from .policy import ReviewSettings
from .risk import Assessment


class Route(StrEnum):
    REVIEW = "review"
    AUTO = "auto"


@dataclass(frozen=True)
class Demand:
    """What an earlier action would have asked of the reviewer."""
    value_per_minute: float
    minutes: float


@dataclass(frozen=True)
class Decision:
    route: Route
    reason: str


def minute_price(history: Sequence[Demand], minutes_left: float, actions_left: float) -> float:
    if minutes_left <= 0:
        return float("inf")
    if not history:
        return 0.0
    scale = actions_left / len(history)
    spent = 0.0
    for d in sorted(history, key=lambda d: d.value_per_minute, reverse=True):
        spent += d.minutes * scale
        if spent > minutes_left:
            return d.value_per_minute
    return 0.0


def decide(a: Assessment, settings: ReviewSettings, *, catch_rate: float, price: float, guard: bool) -> Decision:
    if a.always_review:
        return Decision(Route.REVIEW, "This type of action always needs a person")
    limit = settings.guard_max_unreviewed_loss if guard else settings.max_unreviewed_loss
    if a.expected_loss > limit:
        why = "Reviews are slipping, so the limit is tighter" if guard else "Too much at stake to skip review"
        return Decision(Route.REVIEW, why)
    if a.value_per_minute(catch_rate) > price:
        return Decision(Route.REVIEW, "Worth more than the other uses of review time today")
    return Decision(Route.AUTO, "Low expected loss compared with other actions today")
