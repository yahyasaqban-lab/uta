"""Uta A2A — agent-to-agent HTTP endpoint (Gemini CLI a2a-server derived).

Exposes a Uta agent so other agents/services can call it over HTTP.
Minimal surface, self-contained; run with: python3 a2a_server.py

Endpoints:
  GET  /agent.json      → agent card (name, version, capabilities, skills)
  POST /a2a/tasks       → {"message": "...", "session": "optional-id"}
                          runs the agent, returns {"result": "..."}
                          (or {"error": ...} for bad input)
  GET  /health          → liveness

Auth: bearer token from $UTA_A2A_TOKEN env (required unless UTA_A2A_OPEN=1).
License note: protocol design adapted from google-gemini/gemini-cli
(Apache-2.0) a2a-server package; implementation is original.
"""
from __future__ import annotations

import json
import os
import secrets
import sys
import uuid
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

APP_VERSION = "1.0.0"
AGENT_NAME = os.environ.get("UTA_A2A_NAME", "uta")
TOKEN = os.environ.get("UTA_A2A_TOKEN", "")
OPEN_MODE = os.environ.get("UTA_A2A_OPEN", "") == "1"

app = FastAPI(title="Uta A2A", version=APP_VERSION)

# in-memory session store (last N results), swap for persistence later
_SESSIONS: dict[str, list[dict]] = {}
_MAX_SESSION_TURNS = 20


def _check_auth(request: Request) -> None:
    if OPEN_MODE:
        return
    if not TOKEN:
        raise HTTPException(503, "A2A auth not configured (set UTA_A2A_TOKEN)")
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "missing bearer token")
    if not secrets.compare_digest(auth[7:], TOKEN):
        raise HTTPException(403, "invalid token")


class TaskReq(BaseModel):
    message: str
    session: str | None = None


class AgentRunner:
    """Lazy wrapper around core.Agent so importing is cheap and tests can swap it."""

    def __init__(self):
        self._agent = None

    def _ensure(self):
        if self._agent is None:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from core import Agent  # noqa: PLC0415
            self._agent = Agent(cwd=Path.cwd(), mode=os.environ.get("UTA_MODE", "allow"))
        return self._agent

    def run(self, message: str, session: str | None) -> str:
        agent = self._ensure()
        reset = not session
        result = agent.run(message)  # Agent.run(task) -> final text
        return result if isinstance(result, str) else str(result)


RUNNER = AgentRunner()


@app.get("/agent.json")
def agent_card():
    return {
        "name": AGENT_NAME,
        "description": "Uta AI coding agent (Hayula Labs)",
        "version": APP_VERSION,
        "protocol": "uta-a2a/1",
        "capabilities": {"streaming": False, "sessions": True},
        "endpoints": {"tasks": "/a2a/tasks"},
        "auth": "bearer-token" if not OPEN_MODE else "open",
    }


@app.post("/a2a/tasks")
async def create_task(req: TaskReq, request: Request):
    _check_auth(request)
    if not req.message.strip():
        raise HTTPException(422, "empty message")
    try:
        result = RUNNER.run(req.message, req.session)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"error": f"{type(e).__name__}: {e}"}, status_code=502)
    sid = req.session or uuid.uuid4().hex[:12]
    hist = _SESSIONS.setdefault(sid, [])
    hist.append({"message": req.message[:2000], "result_len": len(result)})
    if len(hist) > _MAX_SESSION_TURNS:
        del hist[:-_MAX_SESSION_TURNS]
    return {"result": result, "session": sid}


@app.get("/health")
def health():
    return {"ok": True, "agent": AGENT_NAME, "version": APP_VERSION}


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("UTA_HOST", "127.0.0.1")
    port = int(os.environ.get("UTA_A2A_PORT", "8650"))
    uvicorn.run(app, host=host, port=port)