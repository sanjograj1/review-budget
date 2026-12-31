import socket
import threading
import time

import pytest
import uvicorn
from fastapi.testclient import TestClient

from review_budget.api import Person, create_app
from review_budget.client import GuardedTool, Rejected

TOKENS = {"a": Person("refund-agent", "agent"), "r": Person("sarah", "reviewer"), "m": Person("mo", "manager")}
BIG = {"amount": 4800, "order_total": 4800, "account_age_days": 1}


@pytest.fixture
def service(make):
    return make()


@pytest.fixture
def http(service):
    return TestClient(create_app(service, TOKENS))


def as_(token):
    return {"Authorization": f"Bearer {token}"}


def test_agent_cannot_review_and_reviewer_cannot_change_rules(http):
    action = http.post("/api/actions", json={"tool": "issue_refund", "facts": BIG}, headers=as_("a")).json()
    assert action.keys() == {"id", "status"}
    assert http.post(f"/api/queue/{action['id']}", json={"approve": True}, headers=as_("a")).status_code == 403
    assert http.patch("/api/settings", json={"minutes_per_day": 5}, headers=as_("r")).status_code == 403
    assert http.get("/api/queue").status_code == 401


def test_manager_changes_the_budget(http):
    assert http.patch("/api/settings", json={"minutes_per_day": 5}, headers=as_("m")).json()["minutes_per_day"] == 5
    assert http.patch("/api/settings", json={"probe_rate": 0}, headers=as_("m")).status_code == 422
    assert http.patch("/api/settings", json={"audit_rate": 7}, headers=as_("m")).status_code == 422
    assert http.get("/api/ledger/check", headers=as_("m")).json()["intact"]


def test_demo_sign_in_is_off_unless_asked_for(http):
    assert http.get("/api/demo-session").status_code == 404


def test_client_waits_for_a_person(service):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(service, TOKENS), port=port, log_level="error"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    done = []
    tool = GuardedTool(f"http://127.0.0.1:{port}", "a", "issue_refund", lambda **f: done.append(f["amount"]),
                       poll_seconds=0.02)

    def person(approve):
        while not service.queue():
            time.sleep(0.01)
        service.review("sarah", service.queue()[0]["id"], approve=approve)
    try:
        for approve in (True, False):
            helper = threading.Thread(target=person, args=(approve,))
            helper.start()
            if approve:
                tool(idempotency_key="1", timeout=5, **BIG)
            else:
                with pytest.raises(Rejected):
                    tool(idempotency_key="2", timeout=5, **BIG)
            helper.join()
    finally:
        server.should_exit = True
        thread.join()
    assert done == [4800]
