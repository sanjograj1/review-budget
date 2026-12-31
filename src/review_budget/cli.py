"""Command line: `review-budget demo` or `review-budget serve`."""

from __future__ import annotations

import argparse
import json
import os
import random
import secrets
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import uvicorn

from .api import Person, create_app
from .policy import DEFAULT_POLICY, Policy
from .service import ReviewBudget
from .store import Store
from .world import arrival

WEB = Path(__file__).resolve().parents[2] / "web" / "dist"


def seed(service: ReviewBudget, rng: random.Random, count: int, leave: int) -> None:
    """Add a day of traffic. A scripted reviewer handles it, leaving the last few items in the queue."""
    truth: dict[str, bool] = {}
    for _ in range(count):
        a = arrival(rng)
        truth[service.propose(a.agent, a.tool, a.facts)["id"]] = a.bad
        for card in sorted(service.queue(), key=lambda c: c["created_at"], reverse=True)[leave:]:
            row = service.store.one("SELECT probe_flaw FROM actions WHERE id=?", card["id"])
            bad = row["probe_flaw"] is not None or truth.get(card["id"], False)
            service.review("sam", card["id"], approve=not (bad and rng.random() < 0.85))
    for card in service.audits()[leave // 2:]:
        service.audit("sam", card["id"], bad=truth[card["id"]])


def trickle(service: ReviewBudget, rng: random.Random, every: float) -> None:
    while True:
        time.sleep(every)
        a = arrival(rng)
        service.propose(a.agent, a.tool, a.facts)


def main() -> None:
    parser = argparse.ArgumentParser(prog="review-budget")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("demo", "serve"):
        c = commands.add_parser(name)
        c.add_argument("--port", type=int, default=8400)
        c.add_argument("--policy", type=Path, default=DEFAULT_POLICY)
    commands.choices["serve"].add_argument("--database", type=Path, default=Path("review-budget.db"))
    args = parser.parse_args()
    policy = Policy.load(args.policy)
    if args.command == "demo":
        rng, token = random.Random(11), secrets.token_urlsafe(24)
        clock = [datetime.now(UTC) - timedelta(days=8)]
        service = ReviewBudget(Store(), policy, rng=rng, now=lambda: clock[0] if clock else datetime.now(UTC))
        for _ in range(8):
            seed(service, rng, policy.review.expected_actions_per_day, leave=0)
            clock[0] += timedelta(days=1)
        clock.clear()
        seed(service, rng, 130, leave=6)
        threading.Thread(target=trickle, args=(service, random.Random(12), 20), daemon=True).start()
        app = create_app(service, {token: Person("Sarah", "manager")}, demo_token=token, web=WEB)
    else:
        try:
            tokens = {t: Person(p["name"], p["role"]) for t, p in json.loads(os.environ["REVIEW_BUDGET_TOKENS"]).items()}
        except KeyError:
            parser.error('set REVIEW_BUDGET_TOKENS to JSON such as {"<token>": {"name": "Sarah", "role": "reviewer"}}')
        app = create_app(ReviewBudget(Store(args.database), policy), tokens, web=WEB)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
