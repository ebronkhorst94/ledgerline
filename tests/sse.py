import json
from typing import Any

import httpx


def sse_events(body: str) -> list[tuple[str, dict[str, Any]]]:
    events = []
    for frame in body.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in frame.splitlines() if not line.startswith(":"))
        if lines:
            events.append((lines["event"], json.loads(lines["data"])))
    return events


def done_body(response: httpx.Response) -> dict[str, Any]:
    """The AskResponse carried by the final `done` event of a POST /ask stream."""
    name, data = sse_events(response.text)[-1]
    assert name == "done", data
    body: dict[str, Any] = data["response"]
    return body
