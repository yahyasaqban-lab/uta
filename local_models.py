"""Find LLM servers and the models they serve.

- On this machine: looks at which processes are listening (Ollama, LM Studio,
  oMLX, mlx_lm.server, llama.cpp, vLLM, Jan, ...) on whatever port they use,
  plus the usual default ports, and asks each server for its models.
- On other machines: probes a base URL you give it (e.g. 192.168.1.20:11434),
  or scans the local /24 network for servers on common ports.

Everything is standard library, so it works in the CLI's minimal venv.
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

# kind -> (label, default port). Ports are only hints: detection by process wins.
SERVER_KINDS: dict[str, tuple[str, int | None]] = {
    "ollama": ("Ollama", 11434),
    "lmstudio": ("LM Studio", 1234),
    "omlx": ("oMLX", 8000),
    "mlx": ("MLX (mlx_lm.server)", 8080),
    "llamacpp": ("llama.cpp", 8080),
    "vllm": ("vLLM", 8000),
    "jan": ("Jan", 1337),
    "koboldcpp": ("KoboldCpp", 5001),
    "localai": ("LocalAI", 8080),
    "textgen": ("text-generation-webui", 5000),
    "hayula": ("Hayula Gateway", 3456),
    "openai-compatible": ("OpenAI-compatible server", None),
}

# Ports worth trying even when no matching process name is found.
DEFAULT_PORTS = [11434, 1234, 8000, 8080, 1337, 5001, 5000, 3456]
LAN_PORTS = [11434, 1234, 8000, 8080, 1337, 5001]

# Process / command-line patterns that identify a server kind.
_PROC_PATTERNS = [
    ("ollama", re.compile(r"\bollama\b", re.I)),
    ("lmstudio", re.compile(r"lm ?studio|\blms\b|llmworker", re.I)),
    ("omlx", re.compile(r"\bomlx\b", re.I)),
    ("mlx", re.compile(r"mlx_lm|mlx-lm|mlx_vlm|mlx-openai-server|mlx-omni", re.I)),
    ("llamacpp", re.compile(r"llama-server|llama_cpp|llama\.cpp", re.I)),
    ("vllm", re.compile(r"\bvllm\b", re.I)),
    ("jan", re.compile(r"(^|/)jan(\b|\.app)|cortex", re.I)),
    ("koboldcpp", re.compile(r"koboldcpp", re.I)),
    ("localai", re.compile(r"local-ai|localai", re.I)),
    ("textgen", re.compile(r"text-generation-webui|server\.py.*--api", re.I)),
]


def normalize_base_url(url: str) -> str:
    """'192.168.1.20:11434' -> 'http://192.168.1.20:11434/v1'. Keeps an explicit path."""
    url = url.strip().rstrip("/")
    if "://" not in url:
        url = "http://" + url
    p = urllib.parse.urlparse(url)
    path = p.path.rstrip("/")
    if not path:
        path = "/v1"
    return urllib.parse.urlunparse((p.scheme, p.netloc, path, "", "", ""))


def _root(base_url: str) -> str:
    p = urllib.parse.urlparse(base_url)
    return f"{p.scheme}://{p.netloc}"


def _get_json(url: str, timeout: float, api_key: str | None = None):
    headers = {"Accept": "application/json"}
    if api_key and api_key != "no-key":
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        server = r.headers.get("Server", "")
        return json.loads(r.read().decode("utf-8", "replace")), server


def _kind_from_models(models_json: dict, server_header: str) -> str | None:
    data = models_json.get("data") if isinstance(models_json, dict) else None
    owners = {str(m.get("owned_by", "")).lower() for m in data or [] if isinstance(m, dict)}
    hdr = server_header.lower()
    if "vllm" in owners:
        return "vllm"
    if "llamacpp" in owners or "llama" in hdr:
        return "llamacpp"
    if "organization_owner" in owners:
        return "lmstudio"
    if "omlx" in owners or "omlx" in hdr:
        return "omlx"
    if any("mlx" in o for o in owners):
        return "mlx"
    if "library" in owners:
        return "ollama"
    return None


def probe(base_url: str, api_key: str | None = None, kind_hint: str | None = None,
          timeout: float = 1.5) -> dict | None:
    """Ask one server for its models. Returns None if nothing answers there.

    Result: {kind, label, base_url, models: [{id, loaded}], loaded_known}
    """
    base_url = normalize_base_url(base_url)
    root = _root(base_url)
    kind = kind_hint
    models: list[dict] = []
    loaded_known = False

    # Ollama native API: full list plus which models are loaded in memory.
    if kind in (None, "ollama"):
        try:
            tags, _ = _get_json(f"{root}/api/tags", timeout, api_key)
            if isinstance(tags, dict) and isinstance(tags.get("models"), list):
                kind = "ollama"
                loaded = set()
                try:
                    ps, _ = _get_json(f"{root}/api/ps", timeout, api_key)
                    loaded = {m.get("name") for m in ps.get("models", [])}
                    loaded_known = True
                except Exception:
                    pass
                models = [{"id": m.get("name", ""), "loaded": m.get("name") in loaded}
                          for m in tags["models"] if m.get("name")]
                base_url = f"{root}/v1"
        except Exception:
            pass

    # LM Studio REST API reports state: loaded / not-loaded.
    if not models and kind in (None, "lmstudio"):
        try:
            v0, _ = _get_json(f"{root}/api/v0/models", timeout, api_key)
            data = v0.get("data") if isinstance(v0, dict) else None
            if isinstance(data, list) and data and "state" in data[0]:
                kind = "lmstudio"
                loaded_known = True
                models = [{"id": m.get("id", ""), "loaded": m.get("state") == "loaded"}
                          for m in data if m.get("id") and m.get("type") != "embeddings"]
        except Exception:
            pass

    # Any OpenAI-compatible server.
    if not models:
        try:
            mj, server = _get_json(f"{base_url}/models", timeout, api_key)
            data = mj.get("data") if isinstance(mj, dict) else None
            if not isinstance(data, list):
                return None
            kind = kind or _kind_from_models(mj, server) or "openai-compatible"
            models = [{"id": m.get("id", ""), "loaded": False} for m in data
                      if isinstance(m, dict) and m.get("id")]
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return {"kind": kind or "openai-compatible",
                        "label": SERVER_KINDS.get(kind or "openai-compatible", ("Server",))[0],
                        "base_url": base_url, "models": [], "loaded_known": False,
                        "error": "needs an API key"}
            return None
        except Exception:
            return None

    label = SERVER_KINDS.get(kind, (kind or "Server", None))[0]
    return {"kind": kind, "label": label, "base_url": base_url, "models": models,
            "loaded_known": loaded_known}


# ── this machine ─────────────────────────────────────────────────────────────

def _listening_processes() -> list[tuple[int, str]]:
    """(port, full command line) for local TCP listeners, via lsof + ps (macOS/Linux)."""
    if sys.platform.startswith("win"):
        return []
    try:
        out = subprocess.run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-F", "pcn"],
                             capture_output=True, text=True, timeout=4).stdout
        ps = subprocess.run(["ps", "-axo", "pid=,command="],
                            capture_output=True, text=True, timeout=4).stdout
    except Exception:
        return []
    cmdlines = {}
    for line in ps.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2:
            cmdlines[parts[0]] = parts[1]
    results, pid, short = [], None, ""
    for line in out.splitlines():
        tag, val = line[:1], line[1:]
        if tag == "p":
            pid, short = val, ""
        elif tag == "c":
            short = val
        elif tag == "n" and pid:
            m = re.search(r":(\d+)$", val)
            host = val.rsplit(":", 1)[0]
            if not m or host not in ("127.0.0.1", "*", "[::1]", "[::]", "localhost", "0.0.0.0"):
                continue
            results.append((int(m.group(1)), cmdlines.get(pid, short)))
    return results


def _is_internal_worker(cmd: str) -> bool:
    """Per-model workers that Ollama starts itself; talk to Ollama instead."""
    return bool(re.search(r"ollama\S*\s+runner\b|Ollama\.app/Contents/Resources/llama-server|"
                          r"\.ollama/models/blobs", cmd, re.I))


def _kind_for_cmd(cmd: str) -> str | None:
    if _is_internal_worker(cmd):
        return None
    for kind, pat in _PROC_PATTERNS:
        if pat.search(cmd):
            return kind
    return None


def discover_local(timeout: float = 1.2) -> list[dict]:
    """Model servers running on this machine, one entry per port."""
    candidates: dict[int, str | None] = {}
    skip: set[int] = set()
    for port, cmd in _listening_processes():
        if _is_internal_worker(cmd):
            skip.add(port)
            continue
        kind = _kind_for_cmd(cmd)
        if kind:
            candidates.setdefault(port, kind)
    for port in DEFAULT_PORTS:
        if port not in skip:
            candidates.setdefault(port, None)

    def one(item):
        port, kind = item
        res = probe(f"http://127.0.0.1:{port}/v1", kind_hint=kind, timeout=timeout)
        if res is None and kind:  # the process looked right but its API differs; try plain
            res = probe(f"http://127.0.0.1:{port}/v1", timeout=timeout)
        if res is not None and kind and res["kind"] == "openai-compatible":
            res["kind"], res["label"] = kind, SERVER_KINDS[kind][0]
        return res

    with ThreadPoolExecutor(max_workers=12) as ex:
        found = [r for r in ex.map(one, sorted(candidates.items())) if r]

    # Drop answers with nothing usable (e.g. macOS AirPlay on :5000 replies 403)
    found = [r for r in found if r["models"]]
    # The same server reachable on two ports (Ollama.app proxies its API): keep one,
    # preferring the kind's usual port.
    best: dict[tuple, dict] = {}
    for r in found:
        key = (r["kind"], tuple(sorted(m["id"] for m in r["models"])))
        port = urllib.parse.urlparse(r["base_url"]).port
        default = SERVER_KINDS.get(r["kind"], ("", None))[1]
        if key not in best or port == default:
            best[key] = r
    found = list(best.values())
    for r in found:
        r["local"] = True
        r["base_url"] = r["base_url"].replace("127.0.0.1", "localhost")
    return found


# ── local network ────────────────────────────────────────────────────────────

def local_ipv4() -> str | None:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 9))  # no packet is sent for UDP connect
        ip = s.getsockname()[0]
        s.close()
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def scan_lan(ports: list[int] | None = None, timeout: float = 0.35,
             progress=None) -> list[dict]:
    """Probe every host in this machine's /24 for model servers on common ports."""
    ip = local_ipv4()
    if not ip:
        return []
    ports = ports or LAN_PORTS
    net = ipaddress.ip_network(f"{ip}/24", strict=False)
    targets = [(str(h), p) for h in net.hosts() if str(h) != ip for p in ports]

    def is_open(t):
        host, port = t
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return t
        except OSError:
            return None

    with ThreadPoolExecutor(max_workers=128) as ex:
        open_ports = [t for t in ex.map(is_open, targets) if t]
    if progress:
        progress(len(open_ports))

    def one(t):
        r = probe(f"http://{t[0]}:{t[1]}/v1", timeout=1.5)
        if r:
            r["local"] = False
        return r

    with ThreadPoolExecutor(max_workers=16) as ex:
        return [r for r in ex.map(one, open_ports) if r]
