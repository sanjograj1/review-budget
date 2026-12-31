"""Compares ways of spending review time in the made-up shop.

The tired-reviewer model is an assumption, not a finding: a reviewer catches 95% of bad actions at first and
gets worse with every item seen that day. It makes "review everything" pay for its own volume.
"""

from __future__ import annotations

import argparse
import random
from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import exp
from statistics import mean, stdev

from .allocator import Demand, Route, decide, minute_price
from .attention import measure
from .policy import Policy
from .risk import Evidence, assess
from .world import Arrival, arrival

DAYS, PER_DAY = 20, 200


@dataclass
class Result:
    loss: float = 0.0
    minutes: float = 0.0
    caught: int = 0
    bad: int = 0


def catch_probability(seen_today: int, fatigue: float) -> float:
    return 0.95 * exp(-fatigue * seen_today)


def run(kind: str, seed: int, fatigue: float, policy: Policy) -> Result:
    world, chance = random.Random(seed), random.Random(seed + 1_000_003)
    result, history, evidence, probes = Result(), [], {}, []
    settings = policy.review
    for _ in range(DAYS):
        seen, spent = 0, 0.0
        for n in range(PER_DAY):
            a: Arrival = arrival(world)
            key = (a.agent, a.tool)
            risk = assess(policy, a.tool, a.facts, evidence.get(key, Evidence()))
            catch_rate = measure(probes).rate
            left = settings.minutes_per_day - spent
            if kind == "nothing":
                review = False
            elif kind == "everything":
                review = True
            elif kind == "random":
                review = left > 0 and chance.random() < 0.18
            elif kind == "over $100":
                review = risk.always_review or (left > 0 and float(a.facts.get("amount") or 0) > 100)
            else:
                price = minute_price(history, left, max(PER_DAY - n, PER_DAY * 0.1))
                guard = catch_rate < settings.min_catch_rate
                review = decide(risk, settings, catch_rate=catch_rate, price=price, guard=guard).route == Route.REVIEW
                history = [*history[-299:], Demand(risk.value_per_minute(catch_rate), risk.minutes)]
            stopped = False
            if review:
                stopped = a.bad and chance.random() < catch_probability(seen, fatigue)
                seen, spent = seen + 1, spent + risk.minutes
                if kind == "review budget" and chance.random() < settings.probe_rate:
                    probes.append(chance.random() < catch_probability(seen, fatigue))
                    seen, spent = seen + 1, spent + risk.minutes
            audited = kind == "review budget" and not review and chance.random() < settings.audit_rate
            if review or audited:
                old = evidence.get(key, Evidence())
                found = stopped or (audited and a.bad)
                evidence[key] = Evidence(old.bad + found, old.exposure + risk.multiplier)
            result.bad += a.bad
            result.caught += stopped
            result.loss += risk.harm if a.bad and not stopped else 0
        result.minutes += spent
    return result


KINDS = ("nothing", "random", "over $100", "everything", "review budget")


def dull_signals(policy: Policy) -> Policy:
    """The same policy with every warning sign badly underestimated (4x becomes 2x, 25x becomes 5x)."""
    return replace(policy, signals=tuple(replace(s, multiplier=s.multiplier ** 0.5) for s in policy.signals))


def compare(runs: int, fatigue: float, policy: Policy, kinds: Sequence[str] = KINDS) -> dict[str, dict[str, float]]:
    table = {}
    for kind in kinds:
        results = [run(kind, seed, fatigue, policy) for seed in range(runs)]
        losses = [r.loss / DAYS for r in results]
        table[kind] = {"loss": mean(losses), "error": 1.96 * stdev(losses) / runs ** 0.5,
                       "minutes": mean(r.minutes / DAYS for r in results),
                       "caught": sum(r.caught for r in results) / max(sum(r.bad for r in results), 1)}
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=100)
    args = parser.parse_args()
    policy = Policy.load()
    for fatigue in (0.0, 0.005, 0.02):
        print(f"\nFatigue {fatigue}: catch rate after 50 items is {catch_probability(50, fatigue):.0%}")
        print(f"{'Strategy':<15}{'Loss per day':>20}{'Minutes per day':>18}{'Bad actions caught':>20}")
        table = compare(args.runs, fatigue, policy)
        table["wrong signals"] = compare(args.runs, fatigue, dull_signals(policy), ["review budget"])["review budget"]
        for kind, r in table.items():
            loss = f"${r['loss']:.0f} ± {r['error']:.0f}"
            print(f"{kind:<15}{loss:>20}{r['minutes']:>18.0f}{r['caught']:>20.0%}")


if __name__ == "__main__":
    main()
