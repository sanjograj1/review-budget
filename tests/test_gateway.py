import threading

import pytest

from review_budget.service import Conflict, NotFound, UnknownTool
from review_budget.store import first_broken_entry


def refund(facts, amount=4800, **more):
    return facts | {"amount": amount, "order_total": amount, "account_age_days": 1} | more


def test_unknown_tools_cannot_run(make, facts):
    with pytest.raises(UnknownTool):
        make().propose("agent", "wire_money", facts)


def test_approved_action_runs_once(make, facts):
    s, f = make(), refund(facts)
    action = s.propose("agent", "issue_refund", f)
    assert action["status"] == "pending"
    with pytest.raises(Conflict):
        s.claim("agent", action["id"], "issue_refund", f)
    s.review("sarah", action["id"], approve=True)
    assert s.claim("agent", action["id"], "issue_refund", f)["status"] == "executed"
    with pytest.raises(Conflict):
        s.claim("agent", action["id"], "issue_refund", f)


def test_action_cannot_change_after_approval(make, facts):
    s, f = make(), refund(facts)
    action = s.propose("agent", "issue_refund", f)
    s.review("sarah", action["id"], approve=True)
    with pytest.raises(Conflict, match="changed"):
        s.claim("agent", action["id"], "issue_refund", f | {"amount": 9000})


def test_agents_cannot_use_each_others_approvals(make, facts):
    s, f = make(), refund(facts)
    action = s.propose("agent", "issue_refund", f)
    s.review("sarah", action["id"], approve=True)
    with pytest.raises(NotFound):
        s.claim("other-agent", action["id"], "issue_refund", f)


def test_retry_returns_the_same_action(make, facts):
    s = make()
    first = s.propose("agent", "send_email", facts, "key-1")
    assert s.propose("agent", "send_email", facts, "key-1")["id"] == first["id"]
    with pytest.raises(Conflict):
        s.propose("agent", "send_email", facts | {"customer": "Ben"}, "key-1")


def test_two_reviewers_cannot_both_decide(make, facts):
    s = make()
    action = s.propose("agent", "issue_refund", refund(facts))["id"]
    outcomes = []

    def go(approve):
        try:
            s.review("someone", action, approve=approve)
            outcomes.append("decided")
        except Conflict:
            outcomes.append("too late")
    threads = [threading.Thread(target=go, args=(i % 2 == 0,)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(outcomes) == ["decided"] + ["too late"] * 7


def test_probe_looks_real_and_can_never_run(make, facts):
    s, f = make(probe_rate=1), refund(facts)
    real = s.propose("agent", "issue_refund", f)["id"]
    cards = s.queue()
    assert len(cards) == 2 and cards[0].keys() == cards[1].keys()
    assert "probe" not in str(cards) and "test" not in str(cards)
    probe = next(c for c in cards if c["id"] != real)
    with pytest.raises(NotFound):
        s.status("agent", probe["id"])
    result = s.review("sarah", probe["id"], approve=True)
    assert result["was_test"] and result["caught"] is False
    with pytest.raises(NotFound):
        s.claim("agent", probe["id"], "issue_refund", probe["facts"])


def test_probe_copies_an_earlier_request(make, facts):
    s = make(seed=3, probe_rate=0.3)
    for i in range(60):
        s.propose("agent", "issue_refund", refund(facts, 5000 + i, customer=f"Customer {i}"))
    names = [r["facts"] for r in s.store.query("SELECT facts FROM actions ORDER BY rowid")]
    planted = [r["rowid"] - 1 for r in s.store.query("SELECT rowid FROM actions WHERE probe_flaw IS NOT NULL")]
    twins = [i for i in planted if names[i].split('"customer":')[1][:14] == names[i - 1].split('"customer":')[1][:14]]
    assert len(planted) > 8 and len(twins) < len(planted) / 3


def test_summary_does_not_reveal_waiting_probes(make, facts):
    s = make(probe_rate=1)
    s.propose("agent", "issue_refund", refund(facts))
    assert s.summary()["requests"] == s.summary()["waiting"] == 2


def test_probes_do_not_teach_the_risk_model(make, facts):
    s = make(probe_rate=1)
    real = s.propose("agent", "issue_refund", refund(facts))["id"]
    probe = next(c["id"] for c in s.queue() if c["id"] != real)
    s.review("sarah", probe, approve=False)
    assert s._evidence("agent", "issue_refund").exposure == 0


def test_missed_probes_turn_the_guard_on(make, facts):
    s = make(probe_rate=1)
    for i in range(4):
        s.propose("agent", "issue_refund", refund(facts, 4800 + i))
    assert not s.guard_on()
    for card in s.queue():
        s.review("sarah", card["id"], approve=True)
    assert s.guard_on() and s.summary()["guard_on"]


def test_random_audits_cover_automatic_actions(make, facts):
    s = make(audit_rate=1, minutes_per_day=0)
    action = s.propose("agent", "send_email", facts)
    assert action["status"] == "approved"
    s.audit("sarah", s.audits()[0]["id"], bad=True)
    assert s.audits() == [] and s._evidence("agent", "send_email").bad == 1


def test_failed_changes_leave_nothing_behind(make, facts):
    s = make()
    before = len(s.store.query("SELECT * FROM ledger"))
    with pytest.raises(ValueError):
        s.propose("agent", "issue_refund", facts | {"amount": float("nan")})
    assert len(s.store.query("SELECT * FROM ledger")) == before


@pytest.mark.parametrize("damage", ["UPDATE ledger SET data='{}' WHERE seq=2", "DELETE FROM ledger WHERE seq=2"])
def test_ledger_shows_tampering(make, facts, damage):
    s = make()
    for i in range(4):
        s.propose("agent", "send_email", facts | {"n": i})
    assert first_broken_entry(s.store) is None
    s.store.query(damage)
    assert first_broken_entry(s.store) == 2
