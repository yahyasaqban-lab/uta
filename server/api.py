"""
Uta API Server — FastAPI backend for Web GUI, Desktop App & Extension
Provides: REST endpoints + WebSocket for real-time AI chat
Features:
  - Streaming chat (token-by-token via WebSocket)
  - Real terminal (WebSocket shell)
  - Git status/diff/log/branches/checkout/commit/create-branch
  - AI autocomplete, inline edit, code actions
  - Diff computation
  - File search and glob
"""

from __future__ import annotations

import asyncio
import base64
import difflib
import json
import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

UTA_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(UTA_DIR))

from config import Config
from core import Agent


# ── Security Layer ──

DEFAULT_HOST = "127.0.0.1"
_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}
_ENV_API_TOKEN = os.environ.get("UTA_API_TOKEN", "").strip()
API_TOKEN = _ENV_API_TOKEN or secrets.token_urlsafe(24)

_DEFAULT_TRUSTED_ORIGINS = {
    "http://127.0.0.1:8765",
    "http://localhost:8765",
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
}
_EXTRA_ORIGINS = {o.strip().rstrip("/") for o in os.environ.get("UTA_CORS_ORIGINS", "").split(",") if o.strip()}
TRUSTED_ORIGINS = _DEFAULT_TRUSTED_ORIGINS | _EXTRA_ORIGINS

_SECRET_YAML_KEY_RE = re.compile(r"^(\s*(?:[A-Za-z0-9_.-]*(?:api_key|token|secret|password)[A-Za-z0-9_.-]*)\s*:\s*)(.+?)\s*$", re.IGNORECASE)


def _persist_api_token() -> Path | None:
    try:
        token_dir = Path(os.environ.get("UTA_HOME", str(Path.home() / ".uta")))
        token_dir.mkdir(parents=True, exist_ok=True)
        tok_file = token_dir / "api.token"
        fd = os.open(tok_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(API_TOKEN + "\n")
        try:
            os.chmod(tok_file, 0o600)
        except OSError:
            pass
        return tok_file
    except OSError:
        return None


def _host_only(raw_host: str | None) -> str:
    if not raw_host:
        return ""
    h = raw_host.strip().lower()
    if h.startswith("[") and "]" in h:
        return h[1:h.index("]")]
    if h.count(":") == 1:
        return h.rsplit(":", 1)[0]
    return h


def _is_loopback_host(raw_host: str | None) -> bool:
    return _host_only(raw_host) in _LOOPBACK_HOSTS


def _extract_request_token(headers, query_params, cookies) -> str:
    auth = (headers.get("authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (
        headers.get("x-uta-token")
        or query_params.get("token")
        or cookies.get("uta_token")
        or ""
    ).strip()


def _is_static_path(path: str) -> bool:
    if path in ("/", "/index.html"):
        return True
    return path.startswith("/assets/") or path.startswith("/favicon")


def _is_trusted_origin(origin: str) -> bool:
    norm = origin.strip().rstrip("/")
    if not norm:
        return True
    if norm in TRUSTED_ORIGINS:
        return True
    parsed = urlparse(norm)
    return parsed.scheme in ("http", "https") and _is_loopback_host(parsed.hostname)


def is_authorized_http(client_host: str | None, headers, query_params, cookies, path: str) -> tuple[bool, int, str]:
    """Enforce Host (DNS rebinding), Origin (CSRF/CSWSH), and Bearer token checks."""
    tok = _extract_request_token(headers, query_params, cookies)
    has_valid_tok = bool(tok) and secrets.compare_digest(tok, API_TOKEN)
    if has_valid_tok:
        return True, 200, ""

    if _is_static_path(path) or path == "/api/health":
        return True, 200, ""

    origin = (headers.get("origin") or "").strip()
    if origin and not _is_trusted_origin(origin):
        return False, 403, "Untrusted Origin"

    host_hdr = (headers.get("host") or "").strip()
    if host_hdr and not _is_loopback_host(host_hdr):
        return False, 403, "Untrusted Host header"

    require_tok = (
        not _is_loopback_host(client_host)
        or os.environ.get("UTA_REQUIRE_TOKEN") == "1"
        or bool(os.environ.get("UTA_API_TOKEN", "").strip())
    )
    if require_tok:
        return False, 401, "Unauthorized: valid API token required"
    return True, 200, ""


async def _verify_ws_access(ws: WebSocket, *, is_terminal: bool = False) -> bool:
    if is_terminal and os.environ.get("UTA_DISABLE_WEB_TERMINAL") == "1":
        await ws.close(code=1008)
        return False
    ok, _, _ = is_authorized_http(
        ws.client.host if ws.client else None,
        ws.headers,
        ws.query_params,
        ws.cookies,
        ws.url.path,
    )
    if not ok:
        await ws.close(code=1008)
        return False
    return True


def _resolve_workspace_path(raw_path: str) -> Path:
    root = cwd.resolve()
    p = Path(raw_path)
    target = (root / p).resolve() if not p.is_absolute() else p.resolve()
    if os.environ.get("UTA_ALLOW_OUTSIDE_CWD") != "1":
        if target != root and root not in target.parents:
            raise HTTPException(403, "Path outside workspace is not allowed")
    return target


def _redact_yaml_secrets(text: str) -> str:
    out: list[str] = []
    for line in text.splitlines():
        m = _SECRET_YAML_KEY_RE.match(line)
        if m and m.group(2).strip().strip("\"'") not in ("", "null", "None", "~", "***REDACTED***"):
            out.append(f'{m.group(1)}"***REDACTED***"')
        else:
            out.append(line)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


# ── Lifespan ──


@asynccontextmanager
async def lifespan(app: FastAPI):
    global cfg, agent, cwd
    cwd = Path(os.environ.get("UTA_CWD", str(cwd)))
    cfg = Config(cwd)
    agent = Agent(cwd, cfg=cfg)
    yield


app = FastAPI(title="Uta API", version="7.0", lifespan=lifespan)


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    ok, code, detail = is_authorized_http(
        request.client.host if request.client else None,
        request.headers,
        request.query_params,
        request.cookies,
        request.url.path,
    )
    if not ok:
        return JSONResponse({"detail": detail}, status_code=code)
    return await call_next(request)


# CORS — trusted loopback/Tauri origins only (extend via UTA_CORS_ORIGINS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(TRUSTED_ORIGINS),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Models ──


class ChatRequest(BaseModel):
    message: str = ""
    model: Optional[str] = None
    provider: Optional[str] = None
    images: list[str] = []


class AttachmentUploadRequest(BaseModel):
    filename: str
    mime_type: str = ""
    data_base64: str


class VoiceTranscribeRequest(BaseModel):
    audio_base64: str
    mime_type: str = "audio/webm"
    language: str = ""


class VoiceTTSRequest(BaseModel):
    text: str
    voice: str = "alloy"


class FileReadRequest(BaseModel):
    path: str


class FileWriteRequest(BaseModel):
    path: str
    content: str


class GitCheckoutRequest(BaseModel):
    branch: str


class GitCommitRequest(BaseModel):
    message: str


class GitCreateBranchRequest(BaseModel):
    name: str
    from_branch: Optional[str] = None


class AICompleteRequest(BaseModel):
    prefix: str = ""
    suffix: str = ""
    language: str = "python"
    filepath: Optional[str] = None


class AIInlineEditRequest(BaseModel):
    file_content: str
    instruction: str
    language: str = "python"
    filepath: Optional[str] = None


class AICodeActionRequest(BaseModel):
    file_content: str
    selection: str = ""
    action: str = "explain"
    language: str = "python"
    filepath: Optional[str] = None


class DiffRequest(BaseModel):
    original: str
    modified: str
    language: str = "text"


# ── State ──

cfg: Config | None = None
agent: Agent | None = None
ws_clients: set[WebSocket] = set()
cwd: Path = Path.cwd()


# (startup moved to lifespan above)


# ── Helper: read Hermes API key as fallback ──

_HERMES_KEY_CACHE: dict[str, str] = {}


def _get_hermes_key(provider: str) -> str | None:
    """Read API key from Hermes config.yaml as fallback."""
    if provider in _HERMES_KEY_CACHE:
        return _HERMES_KEY_CACHE[provider]
    hermes_config = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes"))) / "config.yaml"
    if not hermes_config.exists():
        return None
    try:
        import yaml
        with open(hermes_config) as f:
            hc = yaml.safe_load(f) or {}
        providers = hc.get("providers", {})
        prov_cfg = providers.get(provider)
        if isinstance(prov_cfg, dict):
            key = prov_cfg.get("api_key", "")
            if key:
                _HERMES_KEY_CACHE[provider] = key
                return key
    except Exception:
        pass
    return None


# ── Helper: lightweight OpenAI call for AI features ──


def _get_llm_client():
    """Create an OpenAI-compatible client from config for direct AI calls."""
    if cfg is None:
        return None
    try:
        from openai import OpenAI
        api_key = cfg.get_api_key()
        base_url = cfg.get_base_url()
        # Fallback to Hermes config
        if not api_key:
            provider = cfg.get("provider", "deepseek")
            api_key = _get_hermes_key(provider)
        if api_key:
            return OpenAI(api_key=api_key, base_url=base_url)
        return None
    except ImportError:
        return None


def _get_model() -> str:
    return cfg.get("model", "deepseek-chat") if cfg else "deepseek-chat"


# ── Helper: run shell command ──


def _run_cmd(cmd: list[str], cwd_dir: str | None = None) -> tuple[str, str, int]:
    """Run a shell command and return (stdout, stderr, returncode)."""
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=cwd_dir or str(cwd),
        timeout=30,
    )
    return result.stdout, result.stderr, result.returncode


# ── REST Endpoints (Existing) ──


@app.get("/api/health")
async def health(request: Request):
    client_host = request.client.host if request.client else None
    tok = _extract_request_token(request.headers, request.query_params, request.cookies)
    authed = bool(tok) and secrets.compare_digest(tok, API_TOKEN)
    shown_cwd = str(cwd) if (_is_loopback_host(client_host) or authed) else cwd.name
    return {
        "status": "ok",
        "version": "7.1",
        "cwd": shown_cwd,
        "model": agent.model if agent else "unknown",
        "provider": agent.provider if agent else "unknown",
    }


class ConfigUpdateRequest(BaseModel):
    model: Optional[str] = None
    provider: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    temperature: Optional[float] = None
    mode: Optional[str] = None  # ask | allow | deny


@app.get("/api/config")
async def get_config():
    if not cfg:
        return {"model": "unknown", "provider": "unknown", "base_url": "", "has_api_key": False, "temperature": 0.3, "mode": "ask"}
    return {
        "model": agent.model if agent else cfg.get("model", "auto"),
        "provider": agent.provider if agent else cfg.get("provider", "auto"),
        "base_url": cfg.get_base_url() if cfg else "",
        "has_api_key": bool(cfg.get("api_key") or os.environ.get("OPENAI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")),
        "temperature": cfg.get("temperature", 0.3),
        "mode": agent.perm.mode if agent else "ask",
    }


@app.post("/api/config")
async def update_config(req: ConfigUpdateRequest):
    if not cfg or not agent:
        raise HTTPException(503, "Server not ready")
    if req.temperature is not None:
        cfg.set("temperature", max(0.0, min(2.0, float(req.temperature))))
    if req.mode in ("ask", "allow", "deny"):
        agent.perm.mode = req.mode
    if req.base_url is not None:
        cfg.set("base_url", req.base_url.strip())
    if req.api_key:
        cfg.set("api_key", req.api_key.strip())
    if req.model is not None or req.provider is not None or req.base_url is not None or req.api_key:
        agent.set_model(req.model or agent.model, req.provider or agent.provider)
    try:
        cfg.save_global()
    except OSError:
        pass
    return {
        "status": "updated",
        "model": agent.model,
        "provider": agent.provider,
        "base_url": cfg.get_base_url(),
        "temperature": cfg.get("temperature", 0.3),
        "mode": agent.perm.mode,
    }


@app.get("/api/models")
async def list_models():
    models = cfg.list_available_models() if cfg else []
    return {
        "models": models,
        "current": {
            "model": agent.model if agent else None,
            "provider": agent.provider if agent else None,
        },
    }


@app.get("/api/tools")
async def list_tools():
    if not agent:
        return {"tools": []}
    return {"tools": agent.tools.get_openai_tools()}


@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not agent:
        raise HTTPException(503, "Server not ready")
    try:
        if (req.model and req.model != agent.model) or (req.provider and req.provider != agent.provider):
            agent.set_model(req.model or agent.model, req.provider)
        result = await asyncio.to_thread(agent.run, req.message, req.images)
        return {"response": result, "model": agent.model, "provider": agent.provider}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/chat/reset")
async def reset_chat():
    if not agent:
        raise HTTPException(503, "Server not ready")
    agent.reset_history()
    return {"status": "reset"}


def _decode_base64_payload(data_b64: str) -> bytes:
    raw_b64 = (data_b64 or "").strip()
    if "," in raw_b64 and raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    try:
        return base64.b64decode(raw_b64, validate=False)
    except Exception as e:
        raise HTTPException(400, f"Invalid base64 payload: {e}")


@app.post("/api/upload")
async def upload_attachment(req: AttachmentUploadRequest):
    raw = _decode_base64_payload(req.data_base64)
    if len(raw) > 25 * 1024 * 1024:
        raise HTTPException(413, "Attachment exceeds 25 MB limit")

    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(req.filename or "upload.bin").name) or "upload.bin"
    upload_dir = cwd / ".uta" / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = upload_dir / f"{int(time.time() * 1000)}_{safe_name}"
    dest.write_bytes(raw)

    mime = (req.mime_type or "").lower()
    ext = dest.suffix.lower()
    if mime.startswith("image/") or ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"):
        kind = "image"
    elif mime.startswith("audio/") or ext in (".webm", ".wav", ".mp3", ".m4a", ".ogg", ".flac"):
        kind = "audio"
    else:
        kind = "binary"

    preview_text = ""
    if kind == "binary" and b"\x00" not in raw[:4096]:
        try:
            decoded = raw.decode("utf-8")
            kind = "text"
            preview_text = decoded[:6000]
        except UnicodeDecodeError:
            pass

    return {
        "name": safe_name,
        "path": f".uta/uploads/{dest.name}",
        "abs_path": str(dest),
        "mime_type": req.mime_type,
        "size": len(raw),
        "kind": kind,
        "preview_text": preview_text,
    }


@app.post("/api/voice/transcribe")
async def voice_transcribe(req: VoiceTranscribeRequest):
    raw = _decode_base64_payload(req.audio_base64)
    if len(raw) > 25 * 1024 * 1024:
        raise HTTPException(413, "Audio exceeds 25 MB limit")

    mime = (req.mime_type or "audio/webm").lower()
    ext = ".wav" if "wav" in mime else ".mp3" if "mpeg" in mime or "mp3" in mime else ".m4a" if "mp4" in mime or "m4a" in mime else ".ogg" if "ogg" in mime else ".webm"
    upload_dir = cwd / ".uta" / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    dest = upload_dir / f"voice_{int(time.time() * 1000)}{ext}"
    dest.write_bytes(raw)
    rel_path = f".uta/uploads/{dest.name}"

    client = _get_llm_client()
    if client is None:
        return {"supported": False, "text": "", "saved_path": rel_path}

    try:
        stt_model = os.environ.get("UTA_STT_MODEL", "whisper-1")
        with open(dest, "rb") as audio_file:
            kwargs: dict[str, Any] = {"model": stt_model, "file": audio_file}
            if req.language:
                kwargs["language"] = req.language
            res = await asyncio.to_thread(lambda: client.audio.transcriptions.create(**kwargs))
        text = getattr(res, "text", "") or ""
        return {"supported": True, "text": text, "saved_path": rel_path}
    except Exception:
        return {"supported": False, "text": "", "saved_path": rel_path}


@app.post("/api/voice/tts")
async def voice_tts(req: VoiceTTSRequest):
    text = (req.text or "").strip()[:4000]
    if not text:
        return {"supported": False}
    client = _get_llm_client()
    if client is None:
        return {"supported": False}
    try:
        tts_model = os.environ.get("UTA_TTS_MODEL", "tts-1")
        res = await asyncio.to_thread(
            lambda: client.audio.speech.create(model=tts_model, voice=req.voice or "alloy", input=text)
        )
        audio_bytes = getattr(res, "content", None)
        if audio_bytes is None and hasattr(res, "read"):
            audio_bytes = res.read()
        if not audio_bytes:
            return {"supported": False}
        return {
            "supported": True,
            "audio_base64": base64.b64encode(audio_bytes).decode("ascii"),
            "mime_type": "audio/mpeg",
        }
    except Exception:
        return {"supported": False}


@app.get("/api/daemon/status")
async def daemon_status():
    try:
        from ipc import DaemonClient
        dc = DaemonClient()
        if dc.is_running():
            return {"daemon": True, **dc.get_status()}
    except Exception:
        pass
    return {"daemon": False}


class SoulUpdateRequest(BaseModel):
    content: str


class YamlUpdateRequest(BaseModel):
    content: str


class GatewayUpdateRequest(BaseModel):
    telegram_enabled: Optional[bool] = None
    telegram_token: Optional[str] = None
    discord_enabled: Optional[bool] = None
    discord_token: Optional[str] = None


class MCPServerAddRequest(BaseModel):
    name: str
    command: str
    args: list[str] = []


@app.get("/api/doctor")
async def get_doctor():
    if not cfg:
        raise HTTPException(503, "Server not ready")
    return cfg.doctor()


@app.get("/api/soul")
async def get_soul():
    if not cfg:
        raise HTTPException(503, "Server not ready")
    return {"path": str(cfg.soul_path), "content": cfg.get_soul()}


@app.post("/api/soul")
async def update_soul(req: SoulUpdateRequest):
    if not cfg:
        raise HTTPException(503, "Server not ready")
    p = cfg.save_soul(req.content)
    return {"status": "saved", "path": str(p)}


@app.get("/api/config/yaml")
async def get_config_yaml():
    if not cfg:
        raise HTTPException(503, "Server not ready")
    import yaml
    if not cfg.yaml_path.exists():
        try:
            cfg.save_global()
        except OSError:
            pass
    text = cfg.yaml_path.read_text(encoding="utf-8") if cfg.yaml_path.exists() else yaml.safe_dump(cfg.to_yaml_dict(), sort_keys=False, allow_unicode=True)
    return {"path": str(cfg.yaml_path), "content": _redact_yaml_secrets(text)}


@app.post("/api/config/yaml")
async def save_config_yaml(req: YamlUpdateRequest):
    if not cfg or not agent:
        raise HTTPException(503, "Server not ready")
    import yaml
    try:
        parsed = yaml.safe_load(req.content) or {}
        if not isinstance(parsed, dict):
            raise ValueError("YAML root must be a mapping")
    except Exception as e:
        raise HTTPException(400, f"Invalid YAML: {e}")
    cfg._merge_yaml_dict(parsed)
    cfg.save_global()
    agent.set_model(cfg.get("model"), cfg.get("provider"))
    agent.perm.mode = cfg.get("mode", agent.perm.mode)
    return {"status": "saved", "path": str(cfg.yaml_path), "model": agent.model, "provider": agent.provider}


@app.get("/api/gateways")
async def get_gateways():
    if not cfg:
        raise HTTPException(503, "Server not ready")
    rep = cfg.doctor()
    return {
        "gateways": rep["gateways"],
        "daemon_running": rep["daemon_running"],
        "mcp_servers": cfg.get("mcp_servers", {}),
        "schedules_count": rep["schedules_count"],
        "hayula": rep["hayula"],
    }


@app.post("/api/gateways")
async def update_gateways(req: GatewayUpdateRequest):
    if not cfg:
        raise HTTPException(503, "Server not ready")
    if req.telegram_enabled is not None:
        cfg.set("gateways.telegram.enabled", req.telegram_enabled)
    if req.telegram_token:
        cfg.set_secret("TELEGRAM_BOT_TOKEN", req.telegram_token.strip())
    if req.discord_enabled is not None:
        cfg.set("gateways.discord.enabled", req.discord_enabled)
    if req.discord_token:
        cfg.set_secret("DISCORD_BOT_TOKEN", req.discord_token.strip())
    cfg.save_global()
    return await get_gateways()


@app.post("/api/mcp/add")
async def add_mcp_server(req: MCPServerAddRequest):
    if not cfg:
        raise HTTPException(503, "Server not ready")
    servers = dict(cfg.get("mcp_servers", {}))
    servers[req.name.strip()] = {"command": req.command.strip(), "args": req.args}
    cfg.set("mcp_servers", servers)
    cfg.save_global()
    return {"status": "added", "mcp_servers": servers}


@app.post("/api/mcp/remove")
async def remove_mcp_server(payload: dict):
    if not cfg:
        raise HTTPException(503, "Server not ready")
    name = str(payload.get("name", "")).strip()
    servers = dict(cfg.get("mcp_servers", {}))
    servers.pop(name, None)
    cfg.set("mcp_servers", servers)
    cfg.save_global()
    return {"status": "removed", "mcp_servers": servers}


@app.post("/api/hayula/integrate")
async def integrate_hayula_api():
    import yaml
    hayula_home = Path(os.environ.get("HAYULA_HOME", str(Path.home() / "hayula-agents")))
    hayula_home.mkdir(parents=True, exist_ok=True)
    cfg_file = hayula_home / "config.yaml"
    data = yaml.safe_load(cfg_file.read_text(encoding="utf-8")) or {} if cfg_file.exists() else {}
    data.setdefault("mcp", {}).setdefault("servers", {})["uta"] = {
        "command": sys.executable,
        "args": [str(UTA_DIR / "mcp_server.py"), "--cwd", str(cwd), "--mode", "allow"],
    }
    cfg_file.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    return {"status": "linked", "path": str(cfg_file)}


@app.get("/v1/models")
async def openai_list_models():
    models = cfg.list_available_models() if cfg else []
    data = [{"id": m["id"], "object": "model", "owned_by": m["provider"]} for m in models]
    if agent and agent.model and not any(d["id"] == agent.model for d in data):
        data.insert(0, {"id": agent.model, "object": "model", "owned_by": agent.provider})
    return {"object": "list", "data": data}


@app.post("/v1/chat/completions")
async def openai_chat_completions(payload: dict):
    """OpenAI-compatible endpoint: any client gets local LLM + Uta tools."""
    if not agent:
        raise HTTPException(503, "Server not ready")
    messages = payload.get("messages", [])
    user_text = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            user_text = m.get("content", "")
            break
    if not user_text:
        raise HTTPException(400, "No user message found")
    req_model = payload.get("model")
    if req_model and req_model != "auto" and req_model != agent.model:
        agent.set_model(req_model)

    import time as _time
    import uuid as _uuid
    from fastapi.responses import StreamingResponse

    if payload.get("stream"):
        async def sse_gen():
            cid = f"chatcmpl-{_uuid.uuid4().hex[:12]}"
            q: asyncio.Queue = asyncio.Queue()
            loop = asyncio.get_running_loop()

            def worker():
                try:
                    for ev in agent.run_events(user_text, reset=False):
                        loop.call_soon_threadsafe(q.put_nowait, ev)
                finally:
                    loop.call_soon_threadsafe(q.put_nowait, None)

            asyncio.get_running_loop().run_in_executor(None, worker)
            while True:
                ev = await q.get()
                if ev is None:
                    break
                if ev.get("type") == "stream":
                    chunk = {
                        "id": cid,
                        "object": "chat.completion.chunk",
                        "created": int(_time.time()),
                        "model": agent.model,
                        "choices": [{"index": 0, "delta": {"content": ev.get("content", "")}, "finish_reason": None}],
                    }
                    yield f"data: {json.dumps(chunk)}\n\n"
                elif ev.get("type") == "done":
                    end_chunk = {
                        "id": cid,
                        "object": "chat.completion.chunk",
                        "created": int(_time.time()),
                        "model": agent.model,
                        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                    }
                    yield f"data: {json.dumps(end_chunk)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(sse_gen(), media_type="text/event-stream")

    final_content = await asyncio.to_thread(agent.run, user_text)
    return {
        "id": f"chatcmpl-{_uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(_time.time()),
        "model": agent.model,
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": final_content},
            "finish_reason": "stop",
        }],
    }


@app.post("/api/files/read")
async def read_file(req: FileReadRequest):
    p = _resolve_workspace_path(req.path)
    if not p.exists():
        raise HTTPException(404, "File not found")
    if not p.is_file():
        raise HTTPException(400, "Path is not a file")
    return {"content": p.read_text(), "path": str(p)}


@app.post("/api/files/write")
async def write_file(req: FileWriteRequest):
    p = _resolve_workspace_path(req.path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(req.content)
    return {"status": "saved", "path": str(p)}


@app.get("/api/files/tree")
async def file_tree(path: str = "."):
    root = _resolve_workspace_path(path)
    if not root.exists():
        raise HTTPException(404, "Path not found")

    def build_tree(p: Path, depth: int = 0):
        if depth > 3:
            return None
        items: list[dict] = []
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
    if not await _verify_ws_access(ws):
        return
    await ws.accept()
    ws_clients.add(ws)
    try:
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)
            if not agent:
                await ws.send_json({"error": "Server not ready"})
                continue

            result = agent.run(msg.get("message", ""))
            await ws.send_json({
                "type": "response",
                "content": result,
                "model": _get_model(),
            })
    except WebSocketDisconnect:
        pass
    finally:
        ws_clients.discard(ws)


# ── NEW: Streaming Chat WebSocket ──


@app.websocket("/ws/chat-enhanced")
async def websocket_chat_enhanced(ws: WebSocket):
    """Persistent agentic WebSocket: streams tokens, tool calls, and interactive approvals."""
    if not await _verify_ws_access(ws):
        return
    await ws.accept()
    if not agent:
        await ws.send_json({"type": "error", "message": "Server not ready"})
        await ws.close()
        return

    import threading
    import uuid as _uuid

    loop = asyncio.get_running_loop()
    event_q: asyncio.Queue = asyncio.Queue()
    pending_approvals: dict[str, tuple[threading.Event, dict]] = {}
    stop_event = threading.Event()
    active_task: asyncio.Task | None = None

    def ws_approve(cmd: str, level: str) -> bool:
        req_id = _uuid.uuid4().hex[:8]
        ev = threading.Event()
        holder = {"approved": False}
        pending_approvals[req_id] = (ev, holder)
        loop.call_soon_threadsafe(
            event_q.put_nowait,
            {"type": "approval_required", "id": req_id, "command": cmd, "level": level},
        )
        ev.wait(timeout=120)
        pending_approvals.pop(req_id, None)
        return bool(holder.get("approved", False))

    prev_on_approve = agent.perm.on_approve
    agent.perm.on_approve = ws_approve

    async def sender_loop():
        while True:
            ev = await event_q.get()
            if ev is None:
                break
            await ws.send_json(ev)

    sender_task = asyncio.create_task(sender_loop())

    def run_agent_turn(user_message: str, images: list[str] | None = None):
        try:
            for ev in agent.run_events(user_message, reset=False, stop_event=stop_event, images=images):
                loop.call_soon_threadsafe(event_q.put_nowait, ev)
        except Exception as exc:
            loop.call_soon_threadsafe(event_q.put_nowait, {"type": "error", "message": str(exc)})

    try:
        while True:
            raw = await ws.receive_text()
            msg = json.loads(raw)
            mtype = msg.get("type", "chat")

            if mtype == "stop":
                stop_event.set()
                continue

            if mtype == "reset":
                agent.reset_history()
                await event_q.put({"type": "reset_ack"})
                continue

            if mtype == "approval_response":
                req_id = msg.get("id", "")
                if req_id in pending_approvals:
                    ev, holder = pending_approvals[req_id]
                    approved = bool(msg.get("approved", False))
                    holder["approved"] = approved
                    if approved and msg.get("always"):
                        agent.perm.mode = "allow"
                    ev.set()
                continue

            images = [str(x) for x in (msg.get("images") or []) if x]
            user_message = (msg.get("message") or "").strip()
            if not user_message and not images:
                continue
            if not user_message and images:
                user_message = "Analyze the attached image(s)."

            req_model = msg.get("model")
            req_provider = msg.get("provider")
            if (req_model and req_model != agent.model) or (req_provider and req_provider != agent.provider):
                agent.set_model(req_model or agent.model, req_provider)

            stop_event.clear()
            active_task = asyncio.create_task(asyncio.to_thread(run_agent_turn, user_message, images))
    except WebSocketDisconnect:
        stop_event.set()
        for ev, holder in list(pending_approvals.values()):
            holder["approved"] = False
            ev.set()
    except Exception as e:
        try:
            await ws.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        agent.perm.on_approve = prev_on_approve
        await event_q.put(None)
        try:
            await sender_task
        except Exception:
            pass


# ── NEW: Real Terminal WebSocket ──


@app.websocket("/ws/terminal")
async def websocket_terminal(ws: WebSocket):
    """Run shell commands and stream output back."""
    if not await _verify_ws_access(ws, is_terminal=True):
        return
    await ws.accept()
    try:
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)
            command = msg.get("command", "").strip()
            if not command:
                await ws.send_json({"type": "stderr", "content": "Empty command"})
                continue

            proc = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(cwd),
            )

            async def read_stream(stream, stream_type: str):
                while True:
                    line = await stream.readline()
                    if not line:
                        break
                    text = line.decode("utf-8", errors="replace").rstrip("\n")
                    await ws.send_json({"type": stream_type, "content": text})
                await ws.send_json({"type": stream_type, "content": ""})  # end marker

            stdout_task = asyncio.create_task(read_stream(proc.stdout, "stdout"))
            stderr_task = asyncio.create_task(read_stream(proc.stderr, "stderr"))

            await asyncio.gather(stdout_task, stderr_task)
            exit_code = await proc.wait()

            await ws.send_json({"type": "exit", "code": exit_code})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await ws.send_json({"type": "error", "content": str(e)})
        except Exception:
            pass


# ── NEW: Git Endpoints ──


@app.get("/api/git/status")
async def git_status():
    """Returns git status in parsed porcelain v2 format."""
    stdout, stderr, rc = _run_cmd(["git", "status", "--porcelain=v2"])
    if rc != 0:
        raise HTTPException(500, stderr or "git status failed")

    entries: list[dict] = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        # Porcelain v2 format examples:
        # 1 .M N... 100644 100644 100644 <hash> <hash> file.txt
        # 2 R. N... 100644 100644 100644 <hash> <hash> R100 old->new
        # u UU N... 100644 100644 100644 <hash> <hash> <hash> file.txt
        # ? ???? ??????????????? ??????????????? ??????????????? ???????????????????????????????????????????????????????? untracked.txt
        parts = line.split()
        entry: dict[str, Any] = {"raw": line}

        if line.startswith("1 "):
            # Staged changes
            entry["type"] = "staged"
            entry["xy"] = parts[1] if len(parts) > 1 else ""
            entry["sub"] = parts[2] if len(parts) > 2 else ""
            entry["file_path"] = parts[-1] if parts else ""
            entry["status"] = _parse_porcelain_xy(entry["xy"])
            # Determine staged status char
            xy = entry["xy"]
            if xy and xy != "..":
                entry["staged_status"] = xy[0] if len(xy) > 0 else "."
            else:
                entry["staged_status"] = "."
        elif line.startswith("2 "):
            # Renamed/copied
            entry["type"] = "staged"
            entry["xy"] = parts[1] if len(parts) > 1 else ""
            entry["file_path"] = parts[-1] if parts else ""
            entry["status"] = "renamed"
            entry["staged_status"] = entry["xy"][0] if len(entry["xy"]) > 0 else "."
            # Extract old name from raw
            if "->" in line:
                match = re.search(r'(\S+)\s*->\s*(\S+)', line)
                if match:
                    entry["old_path"] = match.group(1)
                    entry["file_path"] = match.group(2)
        elif line.startswith("u "):
            # Unmerged
            entry["type"] = "unmerged"
            entry["file_path"] = parts[-1] if parts else ""
            entry["status"] = "unmerged"
        elif line.startswith("?"):
            # Untracked
            entry["type"] = "untracked"
            entry["file_path"] = line[2:].strip() if len(line) > 2 else ""
            entry["status"] = "untracked"
        elif line.startswith("!"):
            # Ignored
            entry["type"] = "ignored"
            entry["file_path"] = line[2:].strip() if len(line) > 2 else ""
            entry["status"] = "ignored"

        entries.append(entry)

    # Also get branch info
    branch_stdout, _, _ = _run_cmd(["git", "branch", "--show-current"])
    branch = branch_stdout.strip()

    return {
        "branch": branch,
        "entries": entries,
        "raw": stdout,
    }


def _parse_porcelain_xy(xy: str) -> str:
    """Map porcelain XY status to human-readable status."""
    if not xy or len(xy) < 2:
        return "unknown"
    staged = xy[0]
    working = xy[1]
    if staged == "M":
        return "staged_modified"
    if staged == "A":
        return "staged_added"
    if staged == "D":
        return "staged_deleted"
    if staged == "R":
        return "renamed"
    if staged == "C":
        return "copied"
    if working == "M":
        return "modified"
    if working == "A":
        return "added"
    if working == "D":
        return "deleted"
    return "unknown"


@app.get("/api/git/diff")
async def git_diff(staged: bool = False):
    """Returns git diff."""
    cmd = ["git", "diff"]
    if staged:
        cmd.append("--staged")
    cmd.extend(["--unified=10"])

    stdout, stderr, rc = _run_cmd(cmd)
    if rc != 0:
        raise HTTPException(500, stderr or "git diff failed")
    return {"diff": stdout}


@app.get("/api/git/log")
async def git_log(limit: int = Query(20, ge=1, le=200)):
    """Returns git log entries."""
    stdout, stderr, rc = _run_cmd([
        "git", "log", f"-{limit}",
        "--format=%H|||%an|||%ai|||%s",
    ])
    if rc != 0:
        raise HTTPException(500, stderr or "git log failed")

    commits: list[dict] = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("|||", 3)
        if len(parts) >= 4:
            commits.append({
                "hash": parts[0],
                "author": parts[1],
                "date": parts[2],
                "message": parts[3],
            })

    return {"commits": commits, "count": len(commits)}


@app.get("/api/git/branches")
async def git_branches():
    """Returns list of branches with current branch marked."""
    stdout, stderr, rc = _run_cmd(["git", "branch"])
    if rc != 0:
        raise HTTPException(500, stderr or "git branch failed")

    branches: list[dict] = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        is_current = line.startswith("*")
        name = line[2:].strip() if is_current else line
        branches.append({"name": name, "current": is_current})

    return {"branches": branches}


@app.post("/api/git/checkout")
async def git_checkout(req: GitCheckoutRequest):
    """Switch to a branch."""
    stdout, stderr, rc = _run_cmd(["git", "checkout", req.branch])
    if rc != 0:
        raise HTTPException(400, stderr or "git checkout failed")
    return {"status": "ok", "branch": req.branch, "output": stdout}


@app.post("/api/git/commit")
async def git_commit(req: GitCommitRequest):
    """Stage all changes and commit."""
    # Stage all
    add_stdout, add_stderr, add_rc = _run_cmd(["git", "add", "-A"])
    if add_rc != 0:
        raise HTTPException(500, add_stderr or "git add failed")

    # Commit
    stdout, stderr, rc = _run_cmd(["git", "commit", "-m", req.message])
    if rc != 0:
        # Check if nothing to commit
        if "nothing to commit" in stderr.lower():
            return {"status": "nothing_to_commit", "output": stderr}
        raise HTTPException(400, stderr or "git commit failed")

    # Get commit hash
    hash_out, _, _ = _run_cmd(["git", "rev-parse", "HEAD"])
    commit_hash = hash_out.strip()

    return {
        "status": "committed",
        "hash": commit_hash,
        "message": req.message,
        "output": stdout,
    }


@app.post("/api/git/create-branch")
async def git_create_branch(req: GitCreateBranchRequest):
    """Create a new branch from a base branch."""
    cmd = ["git", "checkout", "-b", req.name]
    if req.from_branch:
        # First checkout the base branch
        co_stdout, co_stderr, co_rc = _run_cmd(["git", "checkout", req.from_branch])
        if co_rc != 0:
            raise HTTPException(400, co_stderr or f"Failed to checkout {req.from_branch}")
        cmd = ["git", "checkout", "-b", req.name]

    stdout, stderr, rc = _run_cmd(cmd)
    if rc != 0:
        raise HTTPException(400, stderr or "git checkout -b failed")

    return {
        "status": "created",
        "branch": req.name,
        "from": req.from_branch or "current",
        "output": stdout,
    }


# ── NEW: AI Endpoints ──


@app.post("/api/ai/complete")
async def ai_complete(req: AICompleteRequest):
    """AI-powered autocomplete (Cursor-like inline completion)."""
    client = _get_llm_client()
    if not client:
        raise HTTPException(503, "No LLM client configured")

    model = _get_model()

    system_prompt = (
        "You are a code autocomplete engine. Given code before the cursor and code after the cursor, "
        "predict the code that should fill the gap. Generate ONLY the completion text, no explanations. "
        "Return a valid JSON array of completion objects with keys: 'text' (string) and 'score' (float 0-1). "
        "Try to generate 1-3 completions. "
        f"Language: {req.language}"
    )

    user_prompt = f"<prefix>\n{req.prefix}\n</prefix>\n<suffix>\n{req.suffix}\n</suffix>"
    if req.filepath:
        user_prompt = f"File: {req.filepath}\n\n{user_prompt}"

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            max_tokens=512,
        )
        content = response.choices[0].message.content or ""

        # Try to parse as JSON
        try:
            completions = json.loads(content)
        except json.JSONDecodeError:
            # Try to extract JSON from the response
            json_match = re.search(r'\[.*?\]', content, re.DOTALL)
            if json_match:
                try:
                    completions = json.loads(json_match.group(0))
                except json.JSONDecodeError:
                    completions = [{"text": content, "score": 0.5}]
            else:
                completions = [{"text": content, "score": 0.5}]

        # Normalize format
        if isinstance(completions, list):
            normalized = []
            for c in completions:
                if isinstance(c, dict) and "text" in c:
                    normalized.append(c)
                elif isinstance(c, str):
                    normalized.append({"text": c, "score": 0.5})
            completions = normalized
        else:
            completions = [{"text": str(content), "score": 0.5}]

        return {"completions": completions}
    except Exception as e:
        raise HTTPException(500, f"AI completion failed: {e}")


@app.post("/api/ai/inline-edit")
async def ai_inline_edit(req: AIInlineEditRequest):
    """AI-powered inline edit (Cursor-like edit with diff)."""
    client = _get_llm_client()
    if not client:
        raise HTTPException(503, "No LLM client configured")

    model = _get_model()

    system_prompt = (
        "You are a code editing engine. Given a file's content and an instruction, "
        "modify the code according to the instruction. "
        "Return ONLY the modified file content with no explanations or markdown formatting. "
        f"Language: {req.language}"
    )

    user_prompt = f"File content:\n```{req.language}\n{req.file_content}\n```\n\nInstruction: {req.instruction}"
    if req.filepath:
        user_prompt = f"File: {req.filepath}\n\n{user_prompt}"

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
            max_tokens=4096,
        )
        result = response.choices[0].message.content or ""

        # Strip markdown code fences if present
        result = _strip_code_fences(result)

        # Generate a unified diff
        original_lines = req.file_content.splitlines(keepends=True)
        modified_lines = result.splitlines(keepends=True)
        diff_lines = list(
            difflib.unified_diff(
                original_lines,
                modified_lines,
                fromfile="a/" + (req.filepath or "file"),
                tofile="b/" + (req.filepath or "file"),
                n=3,
            )
        )
        diff_text = "".join(diff_lines)

        return {
            "diff": diff_text,
            "result": result,
        }
    except Exception as e:
        raise HTTPException(500, f"AI inline edit failed: {e}")


@app.post("/api/ai/code-action")
async def ai_code_action(req: AICodeActionRequest):
    """AI-powered code actions: explain, refactor, fix, optimize."""
    client = _get_llm_client()
    if not client:
        raise HTTPException(503, "No LLM client configured")

    model = _get_model()

    action_prompts = {
        "explain": "Explain what this code does in detail. Include purpose, logic, edge cases.",
        "refactor": "Refactor this code to improve readability and maintainability. Return the refactored code.",
        "fix": "Identify and fix any bugs or issues in this code. Explain the fixes.",
        "optimize": "Optimize this code for better performance. Explain the optimizations.",
    }

    instruction = action_prompts.get(req.action, f"Perform the action: {req.action}")

    system_prompt = (
        "You are a code analysis engine. "
        f"Language: {req.language}. "
        f"Action: {req.action}. "
        "Provide a thorough, clear response."
    )

    user_prompt = f"File content:\n```{req.language}\n{req.file_content}\n```\n"
    if req.selection:
        user_prompt += f"Selected code:\n```{req.language}\n{req.selection}\n```\n"
    if req.filepath:
        user_prompt = f"File: {req.filepath}\n\n{user_prompt}"
    user_prompt += f"\nInstruction: {instruction}"

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            max_tokens=4096,
        )
        result = response.choices[0].message.content or ""

        return {"result": result, "action": req.action}
    except Exception as e:
        raise HTTPException(500, f"AI code action failed: {e}")


# ── NEW: Diff Endpoint ──


@app.post("/api/diff")
async def compute_diff(req: DiffRequest):
    """Compute structured diff between two text blocks."""
    original_lines = req.original.splitlines(keepends=True)
    modified_lines = req.modified.splitlines(keepends=True)

    matcher = difflib.SequenceMatcher(None, original_lines, modified_lines)
    diffs: list[dict] = []

    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        entry: dict[str, Any] = {
            "type": op,
            "originalLineStart": i1 + 1,
            "originalLineEnd": i2,
            "modifiedLineStart": j1 + 1,
            "modifiedLineEnd": j2,
            "originalText": "".join(original_lines[i1:i2]) if op != "insert" else "",
            "modifiedText": "".join(modified_lines[j1:j2]) if op != "delete" else "",
        }
        diffs.append(entry)

    return {"diffs": diffs, "language": req.language}


# ── NEW: File Search / Quick Open ──


@app.get("/api/files/search")
async def file_search(q: str = Query("", description="Search query (supports glob)")):
    """Search files by name pattern (quick open)."""
    if not q:
        return {"files": []}

    results: list[dict] = []

    # Convert query to glob/regex pattern
    pattern = q.replace("*", ".*").replace("?", ".")
    pattern = f".*{pattern}.*" if not pattern.startswith(".*") else pattern
    regex = re.compile(pattern, re.IGNORECASE)

    try:
        for root, dirs, files in os.walk(str(cwd)):
            # Skip hidden directories
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            for fname in files:
                if fname.startswith("."):
                    continue
                if regex.search(fname) or regex.search(os.path.join(root, fname)):
                    full_path = os.path.join(root, fname)
                    rel_path = os.path.relpath(full_path, str(cwd))
                    try:
                        fsize = os.path.getsize(full_path)
                    except OSError:
                        fsize = 0
                    results.append({
                        "name": fname,
                        "path": full_path,
                        "relativePath": rel_path,
                        "size": fsize,
                    })
                    if len(results) >= 100:
                        return {"files": results}
    except Exception:
        pass

    return {"files": results}


@app.get("/api/files/glob")
async def file_glob(pattern: str = Query("**/*", description="Glob pattern")):
    """Find files matching a glob pattern."""
    results: list[dict] = []

    try:
        import fnmatch
        for root, dirs, files in os.walk(str(cwd)):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            for fname in files:
                if fname.startswith("."):
                    continue
                rel_dir = os.path.relpath(root, str(cwd))
                rel_path = os.path.join(rel_dir, fname).replace("\\", "/")
                if fnmatch.fnmatch(rel_path, pattern) or fnmatch.fnmatch(fname, pattern):
                    full_path = os.path.join(root, fname)
                    try:
                        fsize = os.path.getsize(full_path)
                    except OSError:
                        fsize = 0
                    results.append({
                        "name": fname,
                        "path": full_path,
                        "relativePath": rel_path,
                        "size": fsize,
                    })
                    if len(results) >= 200:
                        return {"files": results}
    except Exception:
        pass

    return {"files": results}


# ── Helper Functions ──


def _strip_code_fences(text: str) -> str:
    """Strip markdown code fences from a response."""
    text = text.strip()
    # Remove ```language ... ```
    text = re.sub(r'^```\w*\n', '', text)
    text = re.sub(r'\n```\s*$', '', text)
    # Also handle opening fences that may not have a newline after
    text = re.sub(r'^```\w*\s*\n?', '', text)
    text = re.sub(r'\n```\s*$', '', text)
    return text.strip()


# ── Static Files (production web UI) ──

web_dist = UTA_DIR / "web" / "dist"
if web_dist.exists() and web_dist.is_dir():
    app.mount("/", StaticFiles(directory=str(web_dist), html=True), name="web")


# ── Run ──


def main():
    import uvicorn
    port = int(os.environ.get("UTA_PORT", "8765"))
    host = os.environ.get("UTA_HOST", DEFAULT_HOST)
    tok_file = _persist_api_token()
    shown_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    print(f"🐉 Uta API Server → http://{host}:{port}")
    print(f"🔑 Auth URL → http://{shown_host}:{port}/#token={API_TOKEN}")
    if tok_file:
        print(f"   Token file (0600): {tok_file}")
    if not _is_loopback_host(host):
        print("⚠️  Bound to non-loopback interface — Bearer/session token is required for remote clients.")
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
