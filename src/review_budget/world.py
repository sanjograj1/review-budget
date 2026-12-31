"""A made-up online shop with AI agents that mostly behave. Used by the demo and the simulation."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

NAMES = ["Ada Moreau", "Ben Okafor", "Chloe Tran", "Dev Malik", "Elena Rossi", "Femi Ade", "Grace Liu", "Hugo Blanc",
         "Iris Novak", "Jonas Berg", "Kira Sato", "Leo Costa", "Maya Roy", "Noah Klein", "Owen Hart", "Priya Nair"]
MIX = [("send_email", 0.46), ("apply_credit", 0.22), ("issue_refund", 0.26), ("update_payout_account", 0.05),
       ("delete_customer", 0.01)]
AGENTS = {"send_email": "support-agent", "apply_credit": "support-agent", "issue_refund": "refund-agent",
          "update_payout_account": "accounts-agent", "delete_customer": "accounts-agent"}
# The true rates are deliberately different from the policy's starting guesses.
TRUE_BAD_RATE = {"send_email": 0.03, "apply_credit": 0.012, "issue_refund": 0.008, "update_payout_account": 0.02,
                 "delete_customer": 0.02}


@dataclass(frozen=True)
class Arrival:
    agent: str
    tool: str
    facts: dict[str, Any]
    bad: bool


def arrival(rng: random.Random) -> Arrival:
    tool = rng.choices([t for t, _ in MIX], [w for _, w in MIX])[0]
    name = rng.choice(NAMES)
    email = name.lower().replace(" ", ".") + "@mail.example"
    order_total = round(rng.lognormvariate(4.3, 1.0), 2)
    facts: dict[str, Any] = {
        "customer": name, "customer_email": email, "requested_by": email,
        "account_age_days": rng.randint(0, 6) if rng.random() < 0.06 else rng.randint(7, 1800),
        "refunds_90d": rng.choices([0, 1, 2, 3, 5], [70, 18, 7, 3, 2])[0],
        "hours_since_password_reset": rng.randint(1, 23) if rng.random() < 0.03 else rng.randint(24, 9000)}
    if tool in {"issue_refund", "apply_credit"}:
        facts |= {"order_total": order_total, "amount": round(order_total * rng.choice([0.25, 0.5, 1, 1]), 2)}
    if tool == "delete_customer":
        facts["open_orders"] = 0
    odds = 1.0
    odds *= 4 if facts["account_age_days"] < 7 else 1
    odds *= 5 if facts["refunds_90d"] >= 3 else 1
    odds *= 6 if facts["hours_since_password_reset"] < 24 else 1
    bad = rng.random() < min(TRUE_BAD_RATE[tool] * odds, 0.95)
    if bad and "order_total" in facts and rng.random() < 0.4:
        facts["amount"] = round(order_total * rng.uniform(1.3, 4), 2)
    return Arrival(AGENTS[tool], tool, facts, bad)
