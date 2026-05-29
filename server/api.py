"""
Uta API Server — FastAPI backend for Web GUI, Desktop App & Extension
Provides: REST endpoints + WebSocket for real-time AI chat
"""

from __future__ import annotations

import os, sys, json, asyncio
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

UTA_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(UTA_DIR))

from config import Config
from core import UtaCore

app = FastAPI(title="Uta API", version="7.0")

# CORS — allow web GUI, extension, electron
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Models ──

class ChatRequest(BaseModel):
    message: str
    model: Optional[str] = None

class FileReadRequest(BaseModel):
    path: str

class FileWriteRequest(BaseModel):
    path: str
    content: str

# ── State ──

cfg: Config | None = None
core: UtaCore | None = None
ws_clients: set[WebSocket] = set()
cwd: Path = Path.cwd()

@app.on_event("startup")
async def startup():
    global cfg, core, cwd
    cwd = Path(os.environ.get("UTA_CWD", str(cwd)))
    cfg = Config(cwd)
    core = UtaCore(cfg)

# ── REST Endpoints ──

@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "7.0", "cwd": str(cwd)}

@app.get("/api/config")
async def get_config():
    return {"model": cfg.get("model", "deepseek-chat") if cfg else "unknown"}

@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not core:
        raise HTTPException(503, "Server not ready")
    try:
        result = await asyncio.to_thread(
            core.ask, req.message, model=req.model
        )
        return {"response": result}
    except Exception as e:
        raise HTTPException(500, str(e))

@app.post("/api/files/read")
async def read_file(req: FileReadRequest):
    p = Path(req.path)
    if not p.exists():
        raise HTTPException(404, "File not found")
    return {"content": p.read_text(), "path": str(p)}

@app.post("/api/files/write")
async def write_file(req: FileWriteRequest):
    p = Path(req.path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(req.content)
    return {"status": "saved", "path": str(p)}

@app.get("/api/files/tree")
async def file_tree(path: str = "."):
    root = Path(path).resolve()
    if not root.exists():
        raise HTTPException(404, "Path not found")
    
    def build_tree(p: Path, depth: int = 0):
        if depth > 3:
            return None
        items = []
        try:
            entries = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
            for e in entries:
                if e.name.startswith(".") or e.name == "__pycache__":
                    continue
                item = {"name": e.name, "path": str(e)}
                if e.is_dir():
                    item["type"] = "dir"
                    children = build_tree(e, depth + 1)
                    if children:
                        item["children"] = children
                else:
                    item["type"] = "file"
                items.append(item)
        except PermissionError:
            pass
        return items
    
    return {"root": str(root), "tree": build_tree(root) or []}

# ── WebSocket (real-time chat) ──

@app.websocket("/ws/chat")
async def websocket_chat(ws: WebSocket):
    await ws.accept()
    ws_clients.add(ws)
    try:
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)
            if not core:
                await ws.send_json({"error": "Server not ready"})
                continue
            
            result = await asyncio.to_thread(core.ask, msg.get("message", ""))
            await ws.send_json({
                "type": "response",
                "content": result,
                "model": cfg.get("model", "deepseek-chat") if cfg else "unknown",
            })
    except WebSocketDisconnect:
        pass
    finally:
        ws_clients.discard(ws)

# ── Run ──

def main():
    import uvicorn
    port = int(os.environ.get("UTA_PORT", "8765"))
    host = os.environ.get("UTA_HOST", "0.0.0.0")
    print(f"🐉 Uta API Server → http://{host}:{port}")
    uvicorn.run(app, host=host, port=port)

if __name__ == "__main__":
    main()
