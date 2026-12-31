import pytest

from review_budget.allocator import Demand, Route, decide, minute_price
from review_budget.attention import measure
from review_budget.policy import Policy, PolicyError
from review_budget.risk import Evidence, assess

POLICY = Policy.load()


def look(tool, facts, evidence=None):
    return assess(POLICY, tool, facts, evidence or Evidence())


def choose(a, price=float("inf"), guard=False):
    return decide(a, POLICY.review, catch_rate=0.8, price=price, guard=guard).route


def test_signals_raise_the_chance_of_a_mistake(facts):
    plain = look("issue_refund", facts | {"amount": 50, "order_total": 50})
    odd = look("issue_refund", facts | {"amount": 90, "order_total": 50})
    assert odd.probability == pytest.approx(plain.probability * 25)


def test_missing_facts_do_not_trigger_signals():
    assert look("issue_refund", {"amount": 10}).signals == ()


def test_checked_risky_actions_do_not_make_plain_ones_look_bad(facts):
    risky_work = Evidence(bad=2, exposure=8 * 25)
    assert look("issue_refund", facts | {"amount": 50}, risky_work).probability < 0.012


def test_deletes_always_need_a_person(facts):
    assert choose(look("delete_customer", facts)) == Route.REVIEW


def test_large_risk_is_never_waved_through_when_time_runs_out(facts):
    a = look("issue_refund", facts | {"amount": 4800, "order_total": 4800, "account_age_days": 1})
    assert a.expected_loss > POLICY.review.max_unreviewed_loss
    assert choose(a) == Route.REVIEW


def test_small_risk_is_automatic_when_time_runs_out(facts):
    assert choose(look("send_email", facts)) == Route.AUTO


def test_slipping_reviews_tighten_the_limit(facts):
    a = look("update_payout_account", facts | {"hours_since_password_reset": 2})
    assert (choose(a), choose(a, guard=True)) == (Route.AUTO, Route.REVIEW)


def test_price_of_a_minute():
    history = [Demand(value, 1.0) for value in (10, 8, 6, 4, 2)]
    assert minute_price(history, minutes_left=2, actions_left=5) == 6
    assert minute_price(history, minutes_left=99, actions_left=5) == 0
    assert minute_price(history, minutes_left=0, actions_left=5) == float("inf")
    assert minute_price(history, minutes_left=2, actions_left=2.5) == 2


def test_attention_starts_cautious_and_only_looks_at_recent_probes():
    assert measure([]).rate == 0.8
    assert measure([False] * 100 + [True] * 40).caught == 40
    assert measure([False] * 10).rate < POLICY.review.min_catch_rate


@pytest.mark.parametrize("change", [{"audit_rate": 2}, {"minutes_per_day": -1}, {"guard_max_unreviewed_loss": 9999}])
def test_impossible_settings_are_refused(change):
    with pytest.raises(PolicyError):
        POLICY.with_review(**change)
