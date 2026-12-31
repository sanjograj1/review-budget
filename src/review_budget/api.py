"""HTTP API. Agents, reviewers and managers hold different tokens, so no agent can approve itself."""

from __future__ import annotations

import hmac
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .policy import PolicyError
from .service import Conflict, NotFound, ReviewBudget, UnknownTool
from .store import first_broken_entry

Fact = str | int | float | bool | None


@dataclass(frozen=True)
class Person:
    name: str
    role: str


class ActionIn(BaseModel):
    tool: str = Field(max_length=80)
    facts: dict[str, Fact] = Field(max_length=40)
    idempotency_key: str | None = Field(default=None, max_length=120)


class ClaimIn(BaseModel):
    tool: str
    facts: dict[str, Fact]


class ReviewIn(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=500)


class AuditIn(BaseModel):
    bad: bool
    note: str = Field(default="", max_length=500)


def create_app(service: ReviewBudget, tokens: Mapping[str, Person], *, demo_token: str | None = None,
               web: Path | None = None) -> FastAPI:
    app = FastAPI(title="Review Budget")

    def require(*roles: str) -> Callable[..., Person]:
        def check(authorization: Annotated[str, Header()] = "") -> Person:
            given = authorization.removeprefix("Bearer ").encode()
            person = next((p for t, p in tokens.items() if hmac.compare_digest(t.encode(), given)), None)
            if not person:
                raise HTTPException(401, "Sign in first")
            if person.role not in roles:
                raise HTTPException(403, "Your role cannot do this")
            return person
        return check

    agent = Depends(require("agent"))
    reviewer = Depends(require("reviewer", "manager"))
    manager = Depends(require("manager"))

    for error, code in ((NotFound, 404), (Conflict, 409), (UnknownTool, 422), (PolicyError, 422)):
        app.add_exception_handler(error, lambda _r, e, code=code: JSONResponse({"detail": str(e)}, code))

    @app.post("/api/actions", status_code=201)
    def propose(body: ActionIn, who: Person = agent) -> dict:
        return service.propose(who.name, body.tool, body.facts, body.idempotency_key)

    @app.get("/api/actions/{action_id}")
    def status(action_id: str, who: Person = agent) -> dict:
        return service.status(who.name, action_id)

    @app.post("/api/actions/{action_id}/claim")
    def claim(action_id: str, body: ClaimIn, who: Person = agent) -> dict:
        return service.claim(who.name, action_id, body.tool, body.facts)

    @app.get("/api/queue")
    def queue(_: Person = reviewer) -> list[dict]:
        return service.queue()

    @app.post("/api/queue/{action_id}")
    def review(action_id: str, body: ReviewIn, who: Person = reviewer) -> dict:
        return service.review(who.name, action_id, approve=body.approve, note=body.note)

    @app.get("/api/audits")
    def audits(_: Person = reviewer) -> list[dict]:
        return service.audits()

    @app.post("/api/audits/{action_id}")
    def audit(action_id: str, body: AuditIn, who: Person = reviewer) -> dict:
        return service.audit(who.name, action_id, bad=body.bad, note=body.note)

    @app.get("/api/summary")
    def summary(_: Person = reviewer) -> dict:
        return service.summary()

    @app.get("/api/settings")
    def settings(_: Person = manager) -> dict[str, Any]:
        p = service.policy
        return {"review": vars(p.review), "tools": [vars(t) for t in p.tools.values()],
                "signals": [{"label": s.label, "multiplier": s.multiplier} for s in p.signals]}

    @app.patch("/api/settings")
    def change_settings(body: dict[str, float], who: Person = manager) -> dict[str, Any]:
        service.update_settings(who.name, body)
        return vars(service.policy.review)

    @app.get("/api/ledger/check")
    def check_ledger(_: Person = manager) -> dict:
        broken = first_broken_entry(service.store)
        return {"intact": broken is None, "first_broken_entry": broken}

    if demo_token:
        @app.get("/api/demo-session")
        def demo_session(request: Request) -> dict:
            """Signs the browser in for the local demo. Only this machine can use it."""
            if not request.client or request.client.host not in {"127.0.0.1", "::1", "testclient"}:
                raise HTTPException(403, "The demo sign-in only works on this computer")
            return {"token": demo_token, "name": tokens[demo_token].name}

    if web and web.is_dir():
        app.mount("/", StaticFiles(directory=web, html=True))
    return app
