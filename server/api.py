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
import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Optional

from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

UTA_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(UTA_DIR))

from config import Config
from core import Agent


# ── Lifespan ──


@asynccontextmanager
async def lifespan(app: FastAPI):
    global cfg, agent, cwd
    cwd = Path(os.environ.get("UTA_CWD", str(cwd)))
    cfg = Config(cwd)
    agent = Agent(cwd, cfg=cfg)
    yield


app = FastAPI(title="Uta API", version="7.0", lifespan=lifespan)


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
async def health():
    return {"status": "ok", "version": "7.0", "cwd": str(cwd)}


@app.get("/api/config")
async def get_config():
    if not cfg:
        return {"model": "unknown"}
    return {
        "model": cfg.get("model", "deepseek-chat"),
        "provider": cfg.get("provider", "deepseek"),
        "temperature": cfg.get("temperature", 0.3),
    }


@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not agent:
        raise HTTPException(503, "Server not ready")
    try:
        result = agent.run(req.message)
        return {"response": result}
    except Exception as e:
        raise HTTPException(500, str(e))


@app.post("/api/files/read")
async def read_file(req: FileReadRequest):
    p = Path(req.path)
    if not p.exists():
        raise HTTPException(404, "File not found")
    if not p.is_file():
        raise HTTPException(400, "Path is not a file")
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
    """Streaming chat: send {message: "..."}, receive token-by-token chunks."""
    await ws.accept()
    try:
        data = await ws.receive_text()
        msg = json.loads(data)
        user_message = msg.get("message", "")

        client = _get_llm_client()
        if not client:
            await ws.send_json({"type": "error", "content": "No LLM client configured"})
            return

        model = _get_model()
        stream = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are Uta, an AI coding assistant. Be concise and helpful."},
                {"role": "user", "content": user_message},
            ],
            stream=True,
            temperature=cfg.get("temperature", 0.3) if cfg else 0.3,
            max_tokens=4096,
        )

        full_content = ""
        for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                content = delta.content
                full_content += content
                await ws.send_json({"type": "token", "content": content})

        await ws.send_json({"type": "done", "model": model, "full_content": full_content})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await ws.send_json({"type": "error", "content": str(e)})
        except Exception:
            pass


# ── NEW: Real Terminal WebSocket ──


@app.websocket("/ws/terminal")
async def websocket_terminal(ws: WebSocket):
    """Run shell commands and stream output back."""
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
    host = os.environ.get("UTA_HOST", "0.0.0.0")
    print(f"🐉 Uta API Server → http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
