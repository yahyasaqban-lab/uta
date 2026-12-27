"""Uta — Web Dashboard Server

FastAPI backend providing HTTP + WebSocket interface for the Uta dashboard.
Connects to the running daemon via IPC for task execution.

Usage:
  uta --serve           # Start dashboard on default port
  uta --serve --port 9090
"""

import sys, os, json, asyncio, threading, time, uuid, subprocess, secrets
from pathlib import Path
from datetime import datetime

UTA_DIR = Path(__file__).resolve().parent.parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

# Try importing FastAPI dependencies
try:
    from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Query, Request
    from fastapi.responses import HTMLResponse, JSONResponse
    from fastapi.staticfiles import StaticFiles
    import uvicorn
except ImportError:
    print("Installing FastAPI dependencies...")
    subprocess.run([sys.executable, "-m", "pip", "install", "fastapi", "uvicorn", "-q", "--break-system-packages"],
                   capture_output=True)
    from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Query, Request
    from fastapi.responses import HTMLResponse, JSONResponse
    from fastapi.staticfiles import StaticFiles
    import uvicorn

from ipc import DaemonClient
from task_queue import TaskQueue
from watcher import WatcherManager

_ENV_TOKEN = os.environ.get("UTA_API_TOKEN", "").strip()
DASH_TOKEN = _ENV_TOKEN or secrets.token_urlsafe(24)
_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def _is_loopback_host(host: str | None) -> bool:
    if not host:
        return False
    h = host.strip().lower()
    if h.startswith("[") and "]" in h:
        h = h[1:h.index("]")]
    elif ":" in h and h.count(":") == 1:
        h = h.rsplit(":", 1)[0]
    return h in _LOOPBACK_HOSTS


def _extract_token(headers, query_params, cookies) -> str:
    auth = (headers.get("authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (headers.get("x-uta-token") or query_params.get("token") or cookies.get("uta_token") or "").strip()


def _check_access(client_host: str | None, headers, query_params, cookies, path: str) -> tuple[bool, int, str]:
    tok = _extract_token(headers, query_params, cookies)
    has_valid_tok = bool(tok) and secrets.compare_digest(tok, DASH_TOKEN)
    if has_valid_tok:
        return True, 200, ""
    if path == "/" and not os.environ.get("UTA_REQUIRE_TOKEN"):
        return True, 200, ""
    host_hdr = headers.get("host", "")
    if host_hdr and not _is_loopback_host(host_hdr):
        return False, 403, "Untrusted Host header"
    origin = (headers.get("origin") or "").strip()
    if origin:
        from urllib.parse import urlparse
        if not _is_loopback_host(urlparse(origin).hostname):
            return False, 403, "Untrusted Origin"
    if not _is_loopback_host(client_host) or _ENV_TOKEN or os.environ.get("UTA_REQUIRE_TOKEN") == "1":
        return False, 401, "Unauthorized: provide UTA_API_TOKEN"
    return True, 200, ""


app = FastAPI(title="Uta Dashboard", version="3.5")


@app.middleware("http")
async def _security_middleware(request: Request, call_next):
    ok, code, msg = _check_access(
        request.client.host if request.client else None,
        request.headers,
        request.query_params,
        request.cookies,
        request.url.path,
    )
    if not ok:
        return JSONResponse({"detail": msg}, status_code=code)
    return await call_next(request)


daemon_client = DaemonClient()
task_queue = TaskQueue()
watcher_manager = WatcherManager()

# ── WebSocket connections ──
connected_clients: set[WebSocket] = set()


async def broadcast(msg: dict):
    dead = set()
    for ws in connected_clients:
        try:
            await ws.send_json(msg)
        except Exception:
            dead.add(ws)
    connected_clients.difference_update(dead)


# ── API Routes ──

@app.get("/api/status")
async def api_status():
    """Daemon + system status."""
    status = {"daemon": False, "pid": 0, "uptime": "0s", "tasks": 0, "model": "N/A"}
    try:
        if daemon_client.is_running():
            s = daemon_client.get_status()
            status = {
                "daemon": True,
                "pid": s.get("pid", 0),
                "uptime": s.get("uptime", "0s"),
                "tasks": s.get("task_count", 0),
                "model": s.get("model", "?"),
                "last_task": s.get("last_task", None),
                "idle_minutes": s.get("idle_minutes", 0),
            }
    except Exception:
        pass
    return status


@app.get("/api/queue")
async def api_queue():
    """Task queue stats and items."""
    stats = task_queue.stats()
    tasks = task_queue.list_tasks(limit=20)
    return {
        "stats": stats,
        "tasks": [t.to_dict() for t in tasks],
    }


@app.get("/api/watchers")
async def api_watchers():
    """List file watchers."""
    return {"watchers": watcher_manager.list_watchers()}


@app.post("/api/task")
async def api_task(data: dict):
    """Send a task to the daemon (sync or queue)."""
    goal = data.get("goal", "")
    if not goal:
        raise HTTPException(400, "goal required")

    if data.get("queue", False):
        tid = task_queue.add(goal=goal, priority=data.get("priority", "normal"))
        return {"status": "queued", "task_id": tid}

    if not daemon_client.is_running():
        raise HTTPException(503, "Daemon not running")

    # Run task async — return task_id, client polls for result
    try:
        result = daemon_client.send(goal, timeout=300)
        return {"status": "completed", "result": result.get("content", "")}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/watchers/add")
async def api_watcher_add(data: dict):
    """Add a file watcher."""
    result = watcher_manager.add(
        name=data.get("name", "unnamed"),
        path=data.get("path", "."),
        pattern=data.get("pattern", "*"),
        watch_type=data.get("watch_type", "file_modified"),
        recursive=data.get("recursive", False),
        action=data.get("action", ""),
        cooldown=data.get("cooldown", 10),
    )
    return {"result": result}


@app.delete("/api/watchers/{name}")
async def api_watcher_remove(name: str):
    result = watcher_manager.remove(name)
    return {"result": result}


@app.get("/api/memory")
async def api_memory():
    """Read today's memory."""
    from datetime import date
    mem_file = Path.home() / ".uta" / "memory" / f"{date.today().isoformat()}.md"
    if mem_file.exists():
        return {"notes": mem_file.read_text()[:3000]}
    return {"notes": "No notes for today."}


# ── WebSocket ──

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    ok, _, _ = _check_access(
        ws.client.host if ws.client else None,
        ws.headers,
        ws.query_params,
        ws.cookies,
        "/ws",
    )
    if not ok:
        await ws.close(code=1008)
        return
    await ws.accept()
    connected_clients.add(ws)
    try:
        while True:
            data = await ws.receive_json()
            msg_type = data.get("type", "")

            if msg_type == "task":
                goal = data.get("goal", "")
                if daemon_client.is_running():
                    try:
                        result = daemon_client.send(goal, timeout=300)
                        await ws.send_json({"type": "result", "content": result.get("content", "")})
                    except Exception as e:
                        await ws.send_json({"type": "error", "message": str(e)})
                else:
                    await ws.send_json({"type": "error", "message": "Daemon not running"})

            elif msg_type == "status":
                status = await api_status()
                await ws.send_json({"type": "status", **status})

    except WebSocketDisconnect:
        pass
    finally:
        connected_clients.discard(ws)


# ── Serve HTML ──

@app.get("/")
async def index():
    ui_dir = Path(__file__).resolve().parent
    html_file = ui_dir / "index.html"
    if html_file.exists():
        return HTMLResponse(html_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Uta Dashboard</h1><p>index.html not found</p>")


@app.get("/rich-ui.js")
async def rich_ui_js():
    from fastapi.responses import Response
    js_file = Path(__file__).resolve().parent / "rich-ui.js"
    if js_file.exists():
        return Response(js_file.read_text(encoding="utf-8"), media_type="text/javascript; charset=utf-8")
    return Response("// rich-ui.js missing", status_code=404, media_type="text/javascript")


def run(host=None, port=9090):
    bind_host = host or os.environ.get("UTA_HOST", "127.0.0.1")
    shown = "127.0.0.1" if bind_host in ("0.0.0.0", "::") else bind_host
    print(f"🌐 Uta Dashboard: http://{bind_host}:{port}")
    print(f"   Auth URL:  http://{shown}:{port}/#token={DASH_TOKEN}")
    print(f"   WebSocket: ws://{shown}:{port}/ws")
    print(f"   API: http://{shown}:{port}/api/status")
    uvicorn.run(app, host=bind_host, port=port, log_level="info")


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=9090)
    p.add_argument("--host", default=os.environ.get("UTA_HOST", "127.0.0.1"))
    a = p.parse_args()
    run(host=a.host, port=a.port)
