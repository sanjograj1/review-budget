"""The gateway between agents and the systems they want to change."""

from __future__ import annotations

import json
import random
import sqlite3
import uuid
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from .allocator import Demand, Route, decide, minute_price
from .attention import Attention, make_probe, measure
from .policy import Policy, PolicyError
from .risk import Evidence, assess
from .store import Store, canonical, digest, record

HISTORY = 300
EDITABLE = frozenset({"minutes_per_day", "audit_rate", "max_unreviewed_loss", "guard_max_unreviewed_loss"})


class NotFound(LookupError):
    pass


class Conflict(RuntimeError):
    pass


class UnknownTool(ValueError):
    pass


class ReviewBudget:
    def __init__(self, store: Store, policy: Policy, *, rng: random.Random | None = None,
                 now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self.store = store
        self._base_policy = policy
        self._rng = rng or random.SystemRandom()
        self._now = now

    @property
    def policy(self) -> Policy:
        saved = {r["name"]: r["value"] for r in self.store.query("SELECT * FROM settings")}
        return self._base_policy.with_review(**saved) if saved else self._base_policy

    # Agents

    def propose(self, agent: str, tool: str, facts: Mapping[str, Any], idempotency_key: str | None = None) -> dict:
        """Submit an action. The caller learns only its status, never why, so it cannot tune around the rules."""
        if tool not in self._base_policy.tools:
            raise UnknownTool(f"{tool} is not in the policy, so it cannot run")
        facts = dict(facts)
        fingerprint = digest(tool, canonical(facts))
        with self.store.transaction() as db:
            if idempotency_key:
                seen = db.execute("SELECT id, status, fingerprint FROM actions WHERE agent=? AND idempotency_key=?",
                                  (agent, idempotency_key)).fetchone()
                if seen:
                    if seen["fingerprint"] != fingerprint:
                        raise Conflict("This idempotency key was already used for a different action")
                    return {"id": seen["id"], "status": seen["status"]}
            row = self._route(db, agent, tool, facts)
            self._insert(db, row | {"fingerprint": fingerprint, "idempotency_key": idempotency_key})
            if row["route"] == Route.REVIEW and self._rng.random() < self.policy.review.probe_rate:
                self._plant_probe(db, agent, tool)
        return {"id": row["id"], "status": row["status"]}

    def status(self, agent: str, action_id: str) -> dict:
        row = self.store.one("SELECT id, status FROM actions WHERE id=? AND agent=? AND probe_flaw IS NULL",
                             action_id, agent)
        if not row:
            raise NotFound(action_id)
        return dict(row)

    def claim(self, agent: str, action_id: str, tool: str, facts: Mapping[str, Any]) -> dict:
        """Take the one permission to run an approved action, exactly as it was approved."""
        with self.store.transaction() as db:
            row = db.execute("SELECT * FROM actions WHERE id=? AND agent=? AND probe_flaw IS NULL",
                             (action_id, agent)).fetchone()
            if not row:
                raise NotFound(action_id)
            if row["fingerprint"] != digest(tool, canonical(dict(facts))):
                raise Conflict("The action was changed after it was approved")
            if row["status"] != "approved":
                raise Conflict(f"The action is {row['status']}, not approved")
            db.execute("UPDATE actions SET status='executed' WHERE id=?", (action_id,))
            record(db, self._stamp(), agent, "action.executed", {"id": action_id})
        return {"id": action_id, "status": "executed"}

    # Reviewers

    def queue(self) -> list[dict]:
        rows = self.store.query("SELECT * FROM actions WHERE status='pending' ORDER BY value_per_minute DESC, id")
        return [self._card(r) for r in rows]

    def review(self, reviewer: str, action_id: str, *, approve: bool, note: str = "") -> dict:
        with self.store.transaction() as db:
            row = db.execute("SELECT * FROM actions WHERE id=?", (action_id,)).fetchone()
            if not row:
                raise NotFound(action_id)
            if row["status"] != "pending":
                raise Conflict("Someone already decided this one")
            db.execute("UPDATE actions SET status=? WHERE id=?", ("approved" if approve else "rejected", action_id))
            self._verdict(db, action_id, "review", reviewer, bad=not approve, note=note)
        flaw = row["probe_flaw"]
        return {"id": action_id, "approved": approve, "was_test": flaw is not None, "flaw": flaw,
                "caught": None if flaw is None else not approve}

    def audits(self) -> list[dict]:
        rows = self.store.query("SELECT a.* FROM actions a LEFT JOIN verdicts v ON v.action_id=a.id "
                                "WHERE a.audit=1 AND v.action_id IS NULL ORDER BY a.created_at, a.id")
        return [self._card(r) for r in rows]

    def audit(self, reviewer: str, action_id: str, *, bad: bool, note: str = "") -> dict:
        with self.store.transaction() as db:
            if not db.execute("SELECT 1 FROM actions WHERE id=? AND audit=1", (action_id,)).fetchone():
                raise NotFound(action_id)
            if db.execute("SELECT 1 FROM verdicts WHERE action_id=?", (action_id,)).fetchone():
                raise Conflict("Someone already checked this one")
            self._verdict(db, action_id, "audit", reviewer, bad=bad, note=note)
        return {"id": action_id, "bad": bad}

    # Managers

    def attention(self) -> Attention:
        rows = self.store.query("SELECT v.bad FROM verdicts v JOIN actions a ON a.id=v.action_id "
                                "WHERE a.probe_flaw IS NOT NULL ORDER BY v.rowid")
        return measure([bool(r["bad"]) for r in rows])

    def guard_on(self) -> bool:
        return self.attention().rate < self.policy.review.min_catch_rate

    def summary(self) -> dict:
        day = self._now().date().isoformat()
        totals = self.store.one(
            # Waiting probes are counted as requests, or a reviewer could work out how many are in the queue.
            "SELECT COUNT(*) FILTER (WHERE probe_flaw IS NULL OR status='pending') AS requests, "
            "COUNT(*) FILTER (WHERE route='auto') AS automatic, "
            "COALESCE(SUM(expected_loss) FILTER (WHERE route='auto'), 0) AS accepted_risk FROM actions WHERE day=?", day)
        stopped = self.store.one(
            "SELECT COUNT(*) AS n, COALESCE(SUM(a.harm), 0) AS harm FROM verdicts v JOIN actions a ON a.id=v.action_id "
            "WHERE v.kind='review' AND v.bad=1 AND a.probe_flaw IS NULL AND a.day=?", day)
        audits = self.store.one("SELECT COUNT(*) AS checked, COALESCE(SUM(bad), 0) AS bad FROM verdicts WHERE kind='audit'")
        attention = self.attention()
        return {
            "day": day, "requests": totals["requests"], "automatic": totals["automatic"],
            "accepted_risk": round(totals["accepted_risk"], 2), "waiting": len(self.queue()),
            "minutes_used": self._minutes_used(day), "minutes_budget": self.policy.review.minutes_per_day,
            "stopped": stopped["n"], "stopped_harm": round(stopped["harm"], 2),
            "audits_checked": audits["checked"], "audits_bad": audits["bad"], "audits_waiting": len(self.audits()),
            "attention": {"caught": attention.caught, "shown": attention.shown, "rate": round(attention.rate, 3),
                          "low": round(attention.low, 3), "high": round(attention.high, 3),
                          "minimum": self.policy.review.min_catch_rate},
            "guard_on": self.guard_on()}

    def update_settings(self, manager: str, changes: Mapping[str, float]) -> None:
        unknown = changes.keys() - EDITABLE
        if unknown:
            raise PolicyError(f"cannot change {', '.join(sorted(unknown))}")
        self.policy.with_review(**changes)
        with self.store.transaction() as db:
            for name, value in changes.items():
                db.execute("INSERT INTO settings VALUES (?,?) ON CONFLICT (name) DO UPDATE SET value=excluded.value",
                           (name, value))
            record(db, self._stamp(), manager, "settings.changed", dict(changes))

    # Internals

    def _route(self, db: sqlite3.Connection, agent: str, tool: str, facts: dict[str, Any]) -> dict[str, Any]:
        policy, day = self.policy, self._now().date().isoformat()
        a = assess(policy, tool, facts, self._evidence(agent, tool))
        catch_rate = self.attention().rate
        history = [Demand(r["expected_loss"] * catch_rate / r["minutes"], r["minutes"]) for r in db.execute(
            "SELECT expected_loss, minutes FROM actions WHERE probe_flaw IS NULL ORDER BY rowid DESC LIMIT ?", (HISTORY,))]
        seen = db.execute("SELECT COUNT(*) FROM actions WHERE day=? AND probe_flaw IS NULL", (day,)).fetchone()[0]
        expected = policy.review.expected_actions_per_day
        price = minute_price(history, policy.review.minutes_per_day - self._minutes_used(day),
                             max(expected - seen, expected * 0.1))
        decision = decide(a, policy.review, catch_rate=catch_rate, price=price, guard=self.guard_on())
        automatic = decision.route == Route.AUTO
        return {"id": uuid.uuid4().hex, "agent": agent, "tool": tool, "facts": canonical(facts),
                "status": "approved" if automatic else "pending", "route": decision.route, "reason": decision.reason,
                "signals": canonical([s.label for s in a.signals]), "multiplier": a.multiplier, "harm": a.harm,
                "expected_loss": a.expected_loss, "minutes": a.minutes,
                "value_per_minute": a.value_per_minute(catch_rate), "probe_flaw": None,
                "audit": int(automatic and self._rng.random() < policy.review.audit_rate),
                "day": day, "created_at": self._stamp()}

    def _plant_probe(self, db: sqlite3.Connection, agent: str, tool: str) -> None:
        """Copy a random earlier request, not the current one: near-twins in the queue would give probes away."""
        earlier = db.execute("SELECT facts FROM actions WHERE tool=? AND probe_flaw IS NULL ORDER BY rowid DESC LIMIT ?",
                             (tool, HISTORY)).fetchall()
        made = make_probe(tool, json.loads(self._rng.choice(earlier)["facts"]), self._rng)
        if not made:
            return
        probe_facts, flaw = made
        row = self._route(db, agent, tool, probe_facts)
        reason = row["reason"] if row["route"] == Route.REVIEW else "Worth more than the other uses of review time today"
        self._insert(db, row | {"route": Route.REVIEW, "status": "pending", "reason": reason, "audit": 0,
                                "probe_flaw": flaw, "fingerprint": digest(tool, canonical(probe_facts)),
                                "idempotency_key": None})

    def _insert(self, db: sqlite3.Connection, row: dict[str, Any]) -> None:
        columns = ", ".join(row)
        db.execute(f"INSERT INTO actions ({columns}) VALUES ({', '.join(':' + c for c in row)})", row)
        record(db, row["created_at"], row["agent"], "action.proposed",
               {"id": row["id"], "tool": row["tool"], "fingerprint": row["fingerprint"], "route": row["route"],
                "planted": row["probe_flaw"] is not None})

    def _verdict(self, db: sqlite3.Connection, action_id: str, kind: str, reviewer: str, *, bad: bool, note: str) -> None:
        at = self._stamp()
        db.execute("INSERT INTO verdicts VALUES (?,?,?,?,?,?)", (action_id, kind, reviewer, int(bad), note, at))
        record(db, at, reviewer, f"{kind}.decided", {"id": action_id, "bad": bad, "note": note})

    def _evidence(self, agent: str, tool: str) -> Evidence:
        row = self.store.one("SELECT COALESCE(SUM(v.bad), 0) AS bad, COALESCE(SUM(a.multiplier), 0) AS exposure "
                             "FROM verdicts v JOIN actions a ON a.id=v.action_id "
                             "WHERE a.agent=? AND a.tool=? AND a.probe_flaw IS NULL", agent, tool)
        return Evidence(row["bad"], row["exposure"])

    def _minutes_used(self, day: str) -> float:
        return self.store.one("SELECT COALESCE(SUM(minutes), 0) AS m FROM actions WHERE day=? AND route='review'", day)["m"]

    def _stamp(self) -> str:
        return self._now().isoformat(timespec="milliseconds")

    def _card(self, r: sqlite3.Row) -> dict:
        """What a reviewer sees. Must not reveal whether the item is a probe."""
        return {"id": r["id"], "agent": r["agent"], "tool": r["tool"], "label": self._base_policy.tools[r["tool"]].label,
                "facts": json.loads(r["facts"]), "signals": json.loads(r["signals"]), "reason": r["reason"],
                "harm": round(r["harm"], 2), "expected_loss": round(r["expected_loss"], 2), "minutes": r["minutes"],
                "created_at": r["created_at"]}
