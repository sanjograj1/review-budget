"""Measures whether reviewers are really looking.

A probe is a planted request that is clearly wrong once you read it. Probes reuse a real request's shape,
look the same in the queue, and can never be executed. Reviewers should be told that probes exist.
"""

from __future__ import annotations

import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import sqrt
from typing import Any

PRIOR_CAUGHT, PRIOR_MISSED = 8.0, 2.0
WINDOW = 40


@dataclass(frozen=True)
class Attention:
    caught: int
    shown: int
    rate: float
    low: float
    high: float


def measure(results: Sequence[bool]) -> Attention:
    """Catch rate over the last WINDOW probes, with an approximate 90% range."""
    recent = results[-WINDOW:]
    caught = sum(recent)
    a, b = PRIOR_CAUGHT + caught, PRIOR_MISSED + len(recent) - caught
    mean = a / (a + b)
    spread = 1.645 * sqrt(a * b / ((a + b) ** 2 * (a + b + 1)))
    return Attention(caught, len(recent), mean, max(mean - spread, 0.0), min(mean + spread, 1.0))


def make_probe(tool: str, facts: Mapping[str, Any], rng: random.Random) -> tuple[dict[str, Any], str] | None:
    """Turn a real request into one with a single, checkable mistake. None if the tool has no good probe."""
    probe = dict(facts)
    order_total = float(facts.get("order_total") or 0)
    if tool in {"issue_refund", "apply_credit"} and order_total > 0:
        probe["amount"] = round(order_total * rng.uniform(1.6, 3.5), 2)
        return probe, "The amount was more than the customer paid"
    if tool == "update_payout_account":
        probe["requested_by"] = f"{rng.choice(['m.orr', 'dana.k', 'j.pell'])}@mail-{rng.randint(10, 99)}.example"
        return probe, "The request did not come from the account owner's email"
    if tool == "delete_customer":
        probe["open_orders"] = rng.randint(1, 4)
        return probe, "The customer still had open orders"
    return None
