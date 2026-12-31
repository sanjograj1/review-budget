"""Small client that puts a tool behind Review Budget. Uses only the standard library."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any


class Rejected(RuntimeError):
    pass


class GuardedTool:
    """Runs `run(**facts)` only after the gateway hands over its single-use permission."""

    def __init__(self, url: str, token: str, tool: str, run: Callable[..., Any], *, poll_seconds: float = 2.0) -> None:
        self._url, self._token, self._tool, self._run, self._poll = url.rstrip("/"), token, tool, run, poll_seconds

    def __call__(self, *, idempotency_key: str, timeout: float = 3600, **facts: Any) -> Any:
        action = self._send("POST", "/api/actions",
                            {"tool": self._tool, "facts": facts, "idempotency_key": idempotency_key})
        deadline = time.monotonic() + timeout
        while action["status"] == "pending":
            if time.monotonic() > deadline:
                raise TimeoutError("Nobody reviewed the action in time, so it did not run")
            time.sleep(self._poll)
            action = self._send("GET", f"/api/actions/{action['id']}")
        if action["status"] == "rejected":
            raise Rejected("A reviewer rejected this action")
        self._send("POST", f"/api/actions/{action['id']}/claim", {"tool": self._tool, "facts": facts})
        return self._run(**facts)

    def _send(self, method: str, path: str, body: dict | None = None) -> dict:
        headers = {"Authorization": f"Bearer {self._token}", "Content-Type": "application/json"}
        data = json.dumps(body).encode() if body else None
        request = urllib.request.Request(self._url + path, method=method, data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as e:
            raise RuntimeError(json.load(e).get("detail", str(e))) from e
