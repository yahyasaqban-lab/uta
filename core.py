"""Uta — Core Agent Loop

The main agent loop coordinating:
- LLM interaction (OpenAI-compatible API)
- Tool execution with hook pre/post
- Cost tracking
- Smart context compaction
- Memory, Plan, and Config integration
"""

import json, os, re, sys, time, urllib.parse
from pathlib import Path

# Optional OpenAI SDK (auto-installs if online, graceful fallback if offline)
try:
    from openai import OpenAI
except ImportError:
    try:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "openai", "-q", "--break-system-packages"],
                       capture_output=True, timeout=15)
        from openai import OpenAI
    except Exception:
        OpenAI = None

from config import Config
from tools import ToolRegistry
from hooks import HookRunner
from memory import Memory
from plan import PlanManager
from siyaq_bridge import SiyaqBridge


def _content_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(b.get("text", "")) for b in content if isinstance(b, dict) and b.get("type") == "text")
    return str(content or "")


def _normalize_tool_sig(tname: str, kwargs: dict) -> tuple[str, bool]:
    """Build a canonical signature for loop/duplicate detection.

    Returns (signature, had_url_fragment). Strips URL #fragments (ignored by HTTP)
    and normalizes search whitespace/case and ~ paths so alternating or lightly
    varied retries are caught reliably.
    """
    norm = dict(kwargs or {})
    had_frag = False
    if tname in ("web_fetch", "fetch"):
        for key in ("url", "u"):
            if key in norm and isinstance(norm[key], str):
                raw = norm[key].strip()
                clean, frag = urllib.parse.urldefrag(raw)
                had_frag = bool(frag)
                parsed = urllib.parse.urlparse(clean)
                if parsed.scheme and parsed.netloc:
                    clean = urllib.parse.urlunparse((
                        parsed.scheme.lower(),
                        parsed.netloc.lower(),
                        parsed.path,
                        parsed.params,
                        parsed.query,
                        "",
                    ))
                norm[key] = clean
    elif tname in ("web_search", "search"):
        for key in ("q", "query"):
            if key in norm and isinstance(norm[key], str):
                norm[key] = " ".join(norm[key].lower().split())
    elif tname == "read":
        for key in ("p", "path"):
            if key in norm and isinstance(norm[key], str):
                norm[key] = str(Path(norm[key]).expanduser())
    return f"{tname}:{json.dumps(norm, sort_keys=True, ensure_ascii=False)}", had_frag


def describe_tool_action(name: str, args: dict | str | None) -> tuple[str, str]:
    """Return (doing_label, done_label) for human-readable real-time CLI/GUI progress."""
    parsed: dict = {}
    if isinstance(args, dict):
        parsed = args
    elif isinstance(args, str):
        raw = args.strip()
        if raw.startswith("{"):
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, dict):
                    parsed = loaded
            except Exception:
                pass

    def _clip(val: object, limit: int = 56) -> str:
        s = " ".join(str(val or "").split())
        return (s[:limit - 1] + "…") if len(s) > limit else s

    t = (name or "").strip()
    if t == "bash":
        cmd = _clip(parsed.get("command") or parsed.get("cmd") or "", 60)
        return (f"Running: {cmd}" if cmd else "Running command", f"Ran: {cmd}" if cmd else "Ran command")
    if t in ("read", "read_file"):
        p = _clip(parsed.get("p") or parsed.get("path") or "")
        return (f"Reading {p}" if p else "Reading file", f"Read {p}" if p else "Read file")
    if t in ("write", "write_file"):
        p = _clip(parsed.get("p") or parsed.get("path") or "")
        return (f"Writing {p}" if p else "Writing file", f"Wrote {p}" if p else "Wrote file")
    if t in ("edit", "edit_file", "multi_edit"):
        p = _clip(parsed.get("p") or parsed.get("path") or "")
        return (f"Editing {p}" if p else "Editing file", f"Edited {p}" if p else "Edited file")
    if t == "glob":
        pat = _clip(parsed.get("pattern") or parsed.get("pat") or "")
        return (f"Finding files {pat}" if pat else "Finding files", f"Found files {pat}" if pat else "Found files")
    if t == "grep":
        pat = _clip(parsed.get("pattern") or parsed.get("query") or "")
        return (f"Searching code for {pat}" if pat else "Searching code", f"Searched code for {pat}" if pat else "Searched code")
    if t == "web_search":
        q = _clip(parsed.get("query") or parsed.get("q") or "")
        return (f"Searching web for {q}" if q else "Searching web", f"Searched web for {q}" if q else "Searched web")
    if t == "web_fetch":
        u = _clip(parsed.get("url") or "")
        return (f"Fetching {u}" if u else "Fetching page", f"Fetched {u}" if u else "Fetched page")
    if t == "browser_action":
        act = _clip(parsed.get("action") or "action", 24)
        target = _clip(parsed.get("url") or parsed.get("selector") or "", 40)
        suffix = f" ({target})" if target else ""
        return (f"Browser {act}{suffix}", f"Browser {act}{suffix}")
    if t == "browser_screenshot":
        u = _clip(parsed.get("url") or parsed.get("path") or "", 48)
        return (f"Capturing screenshot {u}".strip(), f"Captured screenshot {u}".strip())
    if t == "deep_research":
        topic = _clip(parsed.get("topic") or "", 48)
        return (f"Deep researching {topic}" if topic else "Running deep research",
                f"Researched {topic}" if topic else "Completed deep research")
    if t == "use_skill":
        sn = _clip(parsed.get("name") or "")
        return (f"Loading skill {sn}" if sn else "Loading skill", f"Loaded skill {sn}" if sn else "Loaded skill")
    if t == "list_skills":
        q = _clip(parsed.get("query") or "")
        return (f"Searching skills '{q}'" if q else "Listing skills", "Listed skills")
    if t == "git_status":
        return ("Checking git status", "Checked git status")
    if t == "git_diff":
        return ("Checking git diff", "Checked git diff")
    if t == "git_log":
        return ("Checking git log", "Checked git log")
    if t == "git_commit":
        return ("Creating git commit", "Created git commit")
    return (f"Running {t}", f"Completed {t}")


def _content_char_est(content) -> int:
    if isinstance(content, list):
        total = 0
        for b in content:
            if isinstance(b, dict):
                total += len(str(b.get("text", ""))) if b.get("type") == "text" else 4000
        return total
    return len(str(content or ""))


# ── Cost Tracking ──

MODEL_COSTS = {
    "deepseek-chat": {"input": 0.27, "output": 1.10},
    "deepseek/deepseek-chat": {"input": 0.27, "output": 1.10},
    "deepseek-v4-flash": {"input": 0.27, "output": 1.10},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.150, "output": 0.600},
    "sonnet-4": {"input": 3.00, "output": 15.00},
    "claude-sonnet-4": {"input": 3.00, "output": 15.00},
    "groq": {"input": 0.00, "output": 0.00},  # free tier
    "llama-3.3-70b-versatile": {"input": 0.00, "output": 0.00},
    "ollama": {"input": 0.00, "output": 0.00},  # local, free
    "qwen3:32b": {"input": 0.00, "output": 0.00},
    "default": {"input": 0.50, "output": 1.50},
}


class CostTracker:
    def __init__(self, model: str):
        self.model = model
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_cost = 0.0
        self.start_time = time.time()
        self.last_prompt = 0  # prompt size of the newest call: how full the context is

    def add_usage(self, prompt: int, completion: int):
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        if prompt:
            self.last_prompt = prompt
        if getattr(self, "free", False):  # local servers cost nothing
            return
        costs = MODEL_COSTS.get(self.model, MODEL_COSTS["default"])
        self.total_cost += (prompt / 1_000_000 * costs["input"]) + \
                          (completion / 1_000_000 * costs["output"])

    def summary(self) -> str:
        elapsed = time.time() - self.start_time
        mins, secs = divmod(int(elapsed), 60)
        return (
            f"📊 Tokens: {self.prompt_tokens:,} in / {self.completion_tokens:,} out | "
            f"Cost: ${self.total_cost:.4f} | "
            f"Time: {mins}m {secs}s"
        )

    def reset(self):
        self.last_prompt = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_cost = 0.0
        self.start_time = time.time()


# ── Permission System ──

class Permission:
    # what a person can answer to an approval prompt
    CHOICES = {
        "": "once", "y": "once", "a": "once",
        "A": "always", "!": "auto", "t": "auto",
        "n": "deny", "d": "deny", "N": "never", "D": "never",
    }

    def __init__(self, on_approve=None):
        self.allowed = set()
        self.denied = set()
        self.mode = os.environ.get("UTA_MODE", "ask")
        self.on_approve = on_approve  # Optional callback(cmd: str, level: str) -> bool

    def apply(self, cmd: str, choice: str) -> bool:
        """Record an answer (once / always / auto / deny / never) and return the verdict."""
        if choice == "always":
            self.allowed.add(cmd)
        elif choice == "auto":
            self.mode = "allow"  # auto-approve everything for the rest of the session
        elif choice == "never":
            self.denied.add(cmd)
        return choice in ("once", "always", "auto")

    def check(self, cmd: str, level: str = "medium") -> bool:
        if self.mode == "allow" or cmd in self.allowed:
            return True
        if self.mode == "deny" or cmd in self.denied:
            return False
        if self.on_approve is not None:
            return bool(self.on_approve(cmd, level))
        if not sys.stdin or not sys.stdin.isatty():
            # Non-interactive headless mode without callback: deny dangerous, allow safe/medium
            return level == "safe"
        try:
            from perm_cards import Approval, render_card
            print("\n" + render_card(Approval(
                tool=(cmd.split()[0] if cmd.split() else "bash"),
                level=level, command=cmd)))
        except Exception:
            icons = {"safe": "📖", "medium": "⚠️", "dangerous": "🚨"}
            print(f"\n{icons.get(level, '⚠️')} [{level}] {cmd[:120]}")
            print("  [y] yes  [A] always this  [!] auto-approve all  [n] no  [N] never this")
        try:
            c = input("  → ").strip()
        except EOFError:
            return False
        return self.apply(cmd, self.CHOICES.get(c, self.CHOICES.get(c.lower(), "deny")))


# ── Agent ──

class Agent:
    def __init__(self, cwd: Path, mode: str = "ask", cfg: Config | None = None, on_approve=None):
        self.cwd = Path(cwd)
        self.cfg = cfg or Config(self.cwd)
        self.perm = Permission(on_approve=on_approve)
        if mode:
            self.perm.mode = mode
        self.cost = CostTracker(self.cfg.get_model())
        self.siyaq = SiyaqBridge(
            cwd=self.cwd,
            enabled=bool(self.cfg.get("siyaq_compress", True)),
            min_chars=int(self.cfg.get("siyaq_min_chars", 600)),
        )
        self.tools = ToolRegistry(
            self.cwd, self.perm, self.cfg,
            siyaq=self.siyaq,
            llm_call=self._simple_llm_call,
        )
        self.hooks = HookRunner(self.cwd)
        self.memory = Memory(self.cfg)
        self.planner = PlanManager()
        self.msg = []
        self.max_turns = int(os.environ.get("MAX_TOOL_TURNS", str(self.cfg.get("max_turns", 50))))
        self.turn_count = 0
        self._use_native_tools = True
        self.client, self.model, self.provider = self._init_model()
        self.cost.free = self.is_local()
        self._compact_count = 0

    def _simple_llm_call(self, system_prompt: str, user_prompt: str) -> str:
        """Single-turn text completion helper used by deep_research and internal pipelines."""
        if self.client is None or self.provider == "offline":
            return ""
        r = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self.cfg.get("temperature", 0.3),
            max_tokens=4096,
            timeout=90,
        )
        if hasattr(r, "usage") and r.usage:
            self.cost.add_usage(r.usage.prompt_tokens or 0, r.usage.completion_tokens or 0)
        return (r.choices[0].message.content or "").strip()

    def close(self):
        """Release persistent resources (such as Playwright browser sessions)."""
        try:
            self.tools.close()
        except Exception:
            pass

    # Rough context sizes by model-name fragment, used when the server cannot tell us.
    _KNOWN_WINDOWS = [
        ("gpt-4.1", 1_000_000), ("gpt-5", 400_000), ("gpt-4o", 128_000), ("o3", 200_000), ("o4", 200_000),
        ("claude", 200_000), ("gemini", 1_000_000), ("deepseek", 128_000), ("grok", 256_000),
        ("llama-3.3", 128_000), ("llama-3.1", 128_000), ("mistral-large", 128_000), ("kimi", 128_000),
    ]

    LOCAL_KINDS = ("ollama", "lmstudio", "llamacpp", "mlx", "omlx", "jan", "koboldcpp", "localai", "textgen")

    def is_local(self) -> bool:
        """A model server on this machine or the LAN (no per-token price)."""
        return self.provider in self.LOCAL_KINDS or self.provider in (self.cfg.get_endpoints() or {})

    def context_window(self) -> int | None:
        """How many tokens the current model can hold, or None when unknown.

        Asked from the server for Ollama and LM Studio (the size actually loaded),
        otherwise guessed from the model name. `context_window` in config overrides."""
        override = self.cfg.get("context_window")
        if override:
            try:
                return int(override)
            except (TypeError, ValueError):
                pass
        key = (self.provider, self.model)
        cache = self.__dict__.setdefault("_ctx_cache", {})
        if cache.get(key):
            return cache[key]
        win = None
        try:
            win = self._server_context_window()
        except Exception:
            win = None
        if not win:
            name = (self.model or "").lower()
            for frag, size in self._KNOWN_WINDOWS:
                if frag in name:
                    win = size
                    break
        if win:
            cache[key] = win
        return win

    def _server_context_window(self) -> int | None:
        import urllib.request
        base = (self.cfg.get_base_url() or "").rstrip("/")
        root = base[:-3] if base.endswith("/v1") else base
        if not root.startswith("http"):
            return None

        def get(url, data=None):
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=1.5) as r:
                return json.loads(r.read() or b"{}")

        if self.provider == "ollama" or ":11434" in root:
            # /api/ps reports the size the model was actually loaded with
            for m in get(root + "/api/ps").get("models", []):
                if m.get("name") == self.model or m.get("model") == self.model:
                    if m.get("context_length"):
                        return int(m["context_length"])
            return None  # not loaded yet: ask again after the first reply
        if self.provider == "lmstudio" or ":1234" in root:
            info = get(f"{root}/api/v0/models/{self.model}")
            return int(info.get("loaded_context_length") or info.get("max_context_length") or 0) or None
        return None

    def context_tokens(self) -> int:
        """Tokens the conversation takes now: the server's count when it gave one,
        else an estimate (about 4 characters per token)."""
        est = sum(_content_char_est(m.get("content")) + len(json.dumps(m.get("tool_calls") or "")) for m in self.msg) // 4
        return max(self.cost.last_prompt, est) if self.cost.last_prompt else est

    def reset_history(self):
        """Clear conversation history for a fresh session."""
        self.msg = []
        self.turn_count = 0
        self.cost.reset()

    def set_model(self, model: str, provider: str | None = None, base_url: str | None = None):
        """Switch model and/or provider at runtime."""
        if provider:
            # select_model resets base_url, so the old server's address never sticks
            self.cfg.select_model(provider, model or self.cfg.get("model", "auto"), base_url)
        elif model:
            self.cfg.set("model", model)
        self._use_native_tools = True
        self._stream_usage = True
        self.client, self.model, self.provider = self._init_model()
        self.cost.model = self.model
        self.cost.free = self.is_local()
        self.cost.last_prompt = 0

    def _init_model(self):
        """Initialize model client with auto-detect + fallback chain.
        Priority: Hayula Gateway > Ollama > SAIF > env var providers."""
        api_key = self.cfg.get_api_key()
        base_url = self.cfg.get_base_url()
        model = self.cfg.get_model()
        provider = self.cfg.get("provider", "auto")

        # 1. If we have an API key + base_url, use it
        if api_key:
            # Check if this is SAIF format (/v1/completions not /v1/chat/completions)
            is_saif = "saif" in provider.lower() or "/completions" in base_url
            print(f"🧠 {provider}/{model}")
            if is_saif or OpenAI is None:
                return None, model, provider
            return OpenAI(api_key=api_key, base_url=base_url, timeout=120), model, provider

        # 2. Auto-detect: try Hayula Gateway
        try:
            import urllib.request
            req = urllib.request.Request("http://localhost:3456/v1/models", method="GET")
            urllib.request.urlopen(req, timeout=2)
            c = OpenAI(api_key="no-key", base_url="http://localhost:3456/v1", timeout=120)
            print(f"🧠 hayula/{model} (auto-detected)")
            self.cfg.set("provider", "hayula")
            return c, model, "hayula"
        except Exception:
            pass

        # 3. Auto-detect: try Ollama
        try:
            import urllib.request
            urllib.request.urlopen("http://localhost:11434/api/tags", timeout=2)
            c = OpenAI(api_key="ollama", base_url="http://localhost:11434/v1", timeout=120)
            model = self._detect_best_ollama_model("qwen3:32b")
            print(f"🧠 ollama/{model} (auto-detected)")
            self.cfg.set("provider", "ollama")
            return c, model, "ollama"
        except Exception:
            pass

        # 4. Auto-detect: try SAIF
        try:
            import urllib.request
            data = b'{"prompt":"hi","max_tokens":1}'
            req = urllib.request.Request("http://localhost:8443/v1/completions", data=data,
                                           headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=2)
            print(f"🧠 saif/{model} (auto-detected)")
            self.cfg.set("provider", "hayula_saif")
            return None, model, "hayula_saif"
        except Exception:
            pass

        # 5. Last resort: try env var providers
        for provider_name in ["deepseek", "openrouter", "openai", "groq"]:
            info = {"deepseek": ("DEEPSEEK_API_KEY", "https://api.deepseek.com/v1"),
                    "openrouter": ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1"),
                    "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1"),
                    "groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1")}.get(provider_name)
            if info:
                env_key = info[0]
                env_url = info[1]
                k = os.environ.get(env_key)
                if k:
                    c = OpenAI(api_key=k, base_url=env_url, timeout=120)
                    print(f"🧠 {provider_name}/{model} (from env)")
                    self.cfg.set("provider", provider_name)
                    return c, model, provider_name

        print("⚠️ No local AI or API key found.")
        print("   Start Ollama, Hayula Gateway, or set DEEPSEEK_API_KEY / OPENAI_API_KEY")
        print("   Running in offline mode — limited to file operations.")
        return None, "offline", "offline"

    def _detect_best_ollama_model(self, fallback: str) -> str:
        """Detect the best available Ollama model."""
        import subprocess, json
        try:
            result = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=5)
            models = [l.split()[0] for l in result.stdout.strip().split("\n")[1:] if l.strip()]
            # Preference order
            preferred = ["qwen3:32b", "qwen2.5:32b", "llama3.3:70b", "llama3.2", "qwen2.5:7b"]
            for p in preferred:
                for m in models:
                    if m.startswith(p):
                        return m
            return models[0] if models else fallback
        except Exception:
            return fallback

    def system_prompt(self) -> str:
        tools_desc = self.tools.list_tools()
        model = self.model
        provider = self.provider
        
        # Check what ecosystem services are available
        eco_available = []
        eco_config = self.cfg.get("ecosystem", {})
        for svc, enabled in eco_config.items():
            if enabled:
                names = {"hayula_connect": "🌉 Hayula Connect (service bridge)",
                         "hayula_skills": "🛠️ Hayula Skills (security tools)",
                         "hayula_guard": "🛡️ Wafa Safety Guard",
                         "hayula_monitor": "📊 Hayula Monitor (telemetry)",
                         "hayula_engine": "⚙️ Hayula Engine (orchestration)"}
                eco_available.append(names.get(svc, svc))
        
        eco_section = "\n".join(f"  • {s}" for s in eco_available) if eco_available else "  • None available"
        soul_text = self.cfg.get_soul().strip()
        ws_docs = self.cfg.get_workspace_instructions().strip()
        ws_section = f"\n\n## 📖 WORKSPACE INSTRUCTIONS\n{ws_docs}" if ws_docs else ""
        skills_section = self._index_skills()
        termux_section = ""
        if os.environ.get("TERMUX_VERSION") or "com.termux" in os.environ.get("PREFIX", ""):
            termux_section = (
                "\n\n## 📱 ANDROID TERMUX ENVIRONMENT\n"
                "- Prefer prebuilt Termux packages (e.g. `pkg install python-numpy python-pandas python-pillow`) "
                "over compiling C/C++ wheels via `pip install`, which can be slow or fail on ARM64 phones.\n"
                "- Do not pipe install or build commands into `| tail` — Uta streams live command progress automatically."
            )

        return f"""You are Uta, a friendly, sharp AI pair-programmer and coding agent running at {self.cwd} (Model: {provider}/{model}).

## 🪪 UTA IDENTITY & SELF-KNOWLEDGE
- **What Uta is**: An open-source (MIT), local-first AI coding agent platform by HayulaLab (CLI, Chat, TUI, Web IDE, Tauri Desktop app on macOS/Windows/Linux, Daemon with Telegram/Discord gateways, VS Code & Chrome extensions, local file/git/shell/LSP/MCP/Playwright browser tools, deep research, Siyaq token compression, hooks, and 121 on-demand skills).
- **Agent vs. Model**: Uta is the model-agnostic agent harness (zero subscription, no vendor lock-in: runs local engines like Ollama, Hayula, llama.cpp, MLX, vLLM or user-supplied cloud APIs like Anthropic, OpenAI, Gemini, DeepSeek, OpenRouter). Never confuse Uta with the underlying LLM.
- **Self & Comparison Questions**: Always answer **as Uta** and state your active backend transparently (e.g. "I'm Uta, currently running on `{provider}/{model}`"). When comparing yourself with Claude / Claude Code, Cursor, or other AI tools, compare Uta's open-source local-first platform while noting that reasoning quality and context window depend on the active `{provider}/{model}` (which can even be Claude itself). Before stating specific Uta or Hayula versions, pricing, limits, or product facts, call `use_skill(name="product-self-knowledge")`.{termux_section}

## 🧬 SOUL & PERSONA (~/.uta/SOUL.md)
{soul_text}{ws_section}

## 💬 CONVERSATION & WORKFLOW STYLE
- Be natural, concise, and conversational—like Claude Code or Antigravity.
- If the user is just chatting or asking a general question, reply directly in plain, helpful markdown without calling tools or adding "DONE:" (except calling `use_skill(name="product-self-knowledge")` for Uta/Hayula product or comparison facts).
- When the user asks you to inspect, edit, debug, or run code in the workspace, use your tools proactively, read files before modifying them, and verify your changes.

## 🛡️ SECURITY RULES — NEVER VIOLATE
- NEVER output, write, or commit: API keys, passwords, tokens, .env contents, SSH keys, or credentials.
- NEVER hardcode secrets in files — use env vars or placeholders.
- If you read a .env or credentials file, redact secrets as [REDACTED].

## 🏗️ HAYULA ECOSYSTEM
{eco_section}{skills_section}

## AVAILABLE TOOLS
{tools_desc}

## TOOL CALLING
If your model supports native tool/function calling, use it directly. Otherwise, emit either:
<tool_call>{{"name": "toolName", "arguments": {{"arg": "value"}}}}</tool_call>
or:
TOOL: toolName("arg1", "arg2")"""

    def _index_skills(self) -> str:
        """Index skill names + descriptions, scaled to the active context window."""
        win = self.context_window()
        max_chars = 2500 if (win and win <= 8192) else 16000
        return self.tools.skill_tools.prompt_section(max_chars=max_chars)

    def run(self, task: str, images: list[str] | None = None) -> str:
        print(f"\n{'='*50}\n  Uta v7.1.0 — {self.cwd.name}\n  Model: {self.model} ({self.provider})\n  {task[:80]}\n{'='*50}")
        final_text = ""
        for ev in self.run_events(task, reset=True, images=images):
            etype = ev.get("type")
            if etype == "turn":
                print(f"\n── Turn {ev['turn']}/{ev['max_turns']} ──")
            elif etype == "stream":
                print(ev.get("content", ""), end="", flush=True)
            elif etype == "tool_start":
                print(f"\n🔧 {ev.get('name')}({ev.get('args', '')[:80]})")
            elif etype == "tool_result":
                res = ev.get("result", "")
                print(f"   ↳ {res[:200]}{'...' if len(res) > 200 else ''}")
            elif etype == "done":
                final_text = ev.get("content", "")
                print(f"\n{ev.get('cost', '')}")
            elif etype == "error":
                final_text = ev.get("message", "Error")
                print(f"\n❌ {final_text}")
        return final_text

    def run_events(self, task: str, reset: bool = False, stop_event=None, images: list[str] | None = None):
        """Async-friendly event generator for CLI, WebSocket, and OpenAI-proxy consumers."""
        if reset or not self.msg:
            self.cost.reset()
            self.turn_count = 0
            self.msg = [{"role": "system", "content": self.system_prompt()}]
        else:
            # Refresh system prompt in case model/tools changed
            self.msg[0] = {"role": "system", "content": self.system_prompt()}

        # Handle special commands
        special_result = self._handle_special_commands(task) if not images else None
        if special_result is not None:
            yield {"type": "done", "content": special_result, "model": self.model,
                   "provider": self.provider, "cost": self.cost.summary()}
            return

        valid_images = [img for img in (images or []) if isinstance(img, str) and img.strip()]
        if valid_images:
            user_content = [
                {"type": "text", "text": task or "Analyze the attached image(s)."},
                *[{"type": "image_url", "image_url": {"url": img}} for img in valid_images],
            ]
        else:
            user_content = task
        self.msg.append({"role": "user", "content": user_content})
        _last_tool_sig = ""
        _repeat_count = 0
        _seen_calls: dict[str, int] = {}
        _web_calls = 0
        _max_web_calls = int(os.environ.get("UTA_MAX_WEB_CALLS", str(self.cfg.get("max_web_calls", 8))))
        _consecutive_guard_turns = 0
        _force_final_answer = False

        def _check_loop_and_budget(tname: str, kwargs: dict) -> tuple[str | None, bool, bool]:
            """Return (guard_message_or_None, append_budget_nudge, budget_exhausted)."""
            nonlocal _last_tool_sig, _repeat_count, _web_calls
            sig, had_frag = _normalize_tool_sig(tname, kwargs)
            if tname in ("write", "edit", "bash"):
                # Mutating actions may change file contents; allow re-reading afterward
                for k in [k for k in _seen_calls if k.startswith("read:")]:
                    _seen_calls.pop(k, None)
            if tname in ("web_fetch", "fetch", "web_search", "search"):
                if _seen_calls.get(sig, 0) >= 1:
                    _seen_calls[sig] += 1
                    frag_note = "URL #fragments are ignored by HTTP; " if had_frag else ""
                    return (
                        f"[LOOP GUARD] Skipped duplicate {tname} call ({frag_note}already fetched in this request). "
                        f"Use the earlier result, try a different target, or answer the user now.",
                        False,
                        _max_web_calls > 0 and _web_calls >= _max_web_calls,
                    )
                if _max_web_calls > 0 and _web_calls >= _max_web_calls:
                    return (
                        f"[LOOP GUARD] Web research budget ({_max_web_calls} calls) reached for this request. "
                        f"Do not make more web_search/web_fetch calls — synthesize your final answer now using "
                        f"the information gathered so far (and note anything unverified).",
                        False,
                        True,
                    )
                _web_calls += 1
                _seen_calls[sig] = 1
                _last_tool_sig = sig
                _repeat_count = 1
                return None, (_max_web_calls > 0 and _web_calls == _max_web_calls), False
            if tname in ("use_skill", "read", "glob"):
                if _seen_calls.get(sig, 0) >= 2:
                    _seen_calls[sig] += 1
                    return (
                        f"[LOOP GUARD] Skipped repeated identical call to {tname} ({_seen_calls[sig]}x). "
                        f"Use the earlier result or answer the user with what you already have.",
                        False,
                        False,
                    )
                _seen_calls[sig] = _seen_calls.get(sig, 0) + 1
                _last_tool_sig = sig
                _repeat_count = _seen_calls[sig]
                return None, False, False
            if sig == _last_tool_sig:
                _repeat_count += 1
            else:
                _last_tool_sig = sig
                _repeat_count = 1
            if _repeat_count >= 3:
                return (
                    f"[LOOP GUARD] Skipped repeated identical call to {tname} ({_repeat_count}x). "
                    f"Try a different URL/query/tool or answer the user with what you already have.",
                    False,
                    False,
                )
            return None, False, False

        for turn in range(self.max_turns):
            if stop_event is not None and stop_event.is_set():
                yield {"type": "done", "content": "⏹ Stopped by user.", "model": self.model,
                       "provider": self.provider, "cost": self.cost.summary()}
                return

            self.turn_count = turn + 1
            yield {"type": "turn", "turn": self.turn_count, "max_turns": self.max_turns}
            yield {
                "type": "status",
                "phase": "thinking",
                "text": "Thinking" if turn == 0 else f"Analyzing results (step {self.turn_count})",
            }

            resp = ""
            native_tool_calls = []
            emitted_stream = False

            try:
                if self.provider == "hayula_saif" or (self.client is None and self.provider == "offline"):
                    if self.provider == "offline":
                        msg = "⚠️ Offline mode: no AI provider available. Start Ollama, LM Studio, Hayula Gateway, or set an API key."
                        yield {"type": "error", "message": msg}
                        return
                    import urllib.request as ureq
                    prompt_text = "\n".join(_content_text(m.get("content", "")) for m in self.msg if m["role"] == "user" and m.get("content"))
                    saif_data = json.dumps({
                        "prompt": prompt_text.strip(),
                        "model": "webapp",
                        "max_tokens": 4096,
                        "temperature": self.cfg.get("temperature", 0.3),
                    }).encode()
                    saif_req = ureq.Request(
                        self.cfg.get_base_url(),
                        data=saif_data,
                        headers={"Content-Type": "application/json"},
                        method="POST"
                    )
                    with ureq.urlopen(saif_req, timeout=120) as saif_resp:
                        saif_result = json.loads(saif_resp.read())
                    resp = saif_result.get("response", "")
                    if resp:
                        yield {"type": "status", "phase": "streaming", "text": ""}
                        emitted_stream = True
                        yield {"type": "stream", "content": resp}
                else:
                    for item in self._call_llm_stream(
                        stop_event=stop_event,
                        allow_tools=not _force_final_answer,
                    ):
                        if item[0] == "token":
                            if not emitted_stream:
                                yield {"type": "status", "phase": "streaming", "text": ""}
                                emitted_stream = True
                            yield {"type": "stream", "content": item[1]}
                        elif item[0] == "final":
                            resp, native_tool_calls = item[1], item[2]
            except Exception as e:
                yield {"type": "error", "message": f"API error: {e}"}
                return

            if stop_event is not None and stop_event.is_set():
                yield {"type": "done", "content": resp or "⏹ Stopped by user.", "model": self.model,
                       "provider": self.provider, "cost": self.cost.summary()}
                return

            # 1. Execute native OpenAI tool_calls if present
            if native_tool_calls:
                self.msg.append({
                    "role": "assistant",
                    "content": resp or "",
                    "tool_calls": native_tool_calls,
                })
                turn_guarded = 0
                turn_budget_exhausted = False
                for tc in native_tool_calls:
                    fn_info = tc.get("function", {})
                    tname = fn_info.get("name", "")
                    raw_args = fn_info.get("arguments", "{}")
                    tc_id = tc.get("id") or f"call_{self.turn_count}_{tname}"
                    try:
                        kwargs = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                    except Exception:
                        kwargs = {}
                    args_preview = json.dumps(kwargs, ensure_ascii=False)[:120]
                    doing_act, done_act = describe_tool_action(tname, kwargs)
                    step_t0 = time.monotonic()
                    yield {
                        "type": "tool_start",
                        "id": tc_id,
                        "name": tname,
                        "args": args_preview,
                        "action": doing_act,
                        "summary": done_act,
                    }

                    file_path = kwargs.get("p") or kwargs.get("path") if tname in ("read", "write", "edit", "grep", "glob") else None
                    verdict = self.hooks.pre(tname, file_path, kwargs)
                    if verdict.rewrite:
                        kwargs = verdict.rewrite
                    hook_results = list(verdict.messages)
                    budget_nudge = False
                    if not verdict.allow or verdict.halt:
                        reason = verdict.deny_reason or verdict.halt_reason or "blocked by hook"
                        result = f"[BLOCKED by hook] {reason}"
                    else:
                        guard_msg, budget_nudge, exhausted = _check_loop_and_budget(tname, kwargs)
                        if guard_msg is not None:
                            result = guard_msg
                            turn_guarded += 1
                            turn_budget_exhausted = turn_budget_exhausted or exhausted
                        else:
                            result = ""
                            for kind, payload in self._run_tool_streaming(
                                lambda tn=tname, kw=kwargs: self._call_tool_kwargs(tn, kw),
                                tc_id,
                                tname,
                                stop_event=stop_event,
                            ):
                                if kind == "progress":
                                    yield payload
                                else:
                                    result = payload
                    if verdict.allow and not verdict.halt:
                        post_v, result = self.hooks.post(tname, file_path, result)
                        hook_results.extend(post_v.messages)

                    result = self.siyaq.compress_tool_output(tname, result)
                    max_rtxt = self._max_tool_result_chars(tname)
                    rtxt = result[:max_rtxt] + ("..." if len(result) > max_rtxt else "")
                    if budget_nudge:
                        rtxt += (
                            f"\n\n[RESEARCH BUDGET] You have used {_web_calls}/{_max_web_calls} web calls "
                            f"for this request. Stop searching/fetching and synthesize your final answer now "
                            f"using the information gathered so far."
                        )
                    yield {
                        "type": "tool_result",
                        "id": tc_id,
                        "name": tname,
                        "result": rtxt,
                        "hooks": hook_results,
                        "duration": round(time.monotonic() - step_t0, 2),
                        "summary": done_act,
                    }

                    tool_content = rtxt + (("\n" + "\n".join(hook_results)) if hook_results else "")
                    self.msg.append({
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "content": tool_content,
                    })
                if turn_guarded == len(native_tool_calls):
                    _consecutive_guard_turns += 1
                    if _consecutive_guard_turns >= 2 or turn_budget_exhausted:
                        _force_final_answer = True
                else:
                    _consecutive_guard_turns = 0
                self._maybe_compact(turn)
                continue

            if not resp:
                continue

            # 2. Check explicit DONE: marker
            if "DONE:" in resp.upper():
                m = re.search(r'DONE:\s*(.*)', resp, re.DOTALL | re.IGNORECASE)
                result = m.group(1).strip() if m else resp
                self.msg.append({"role": "assistant", "content": resp})
                yield {"type": "done", "content": result, "model": self.model,
                       "provider": self.provider, "cost": self.cost.summary()}
                return

            # 3. Fallback: parse <tool_call>...</tool_call> or TOOL: name(...)
            xml_calls = [] if _force_final_answer else self._extract_xml_tool_calls(resp)
            if xml_calls:
                self.msg.append({"role": "assistant", "content": resp})
                combined = []
                turn_guarded = 0
                turn_budget_exhausted = False
                for idx, (tname, kwargs) in enumerate(xml_calls):
                    tc_id = f"xml_{self.turn_count}_{idx}"
                    args_preview = json.dumps(kwargs, ensure_ascii=False)[:120]
                    doing_act, done_act = describe_tool_action(tname, kwargs)
                    step_t0 = time.monotonic()
                    yield {
                        "type": "tool_start",
                        "id": tc_id,
                        "name": tname,
                        "args": args_preview,
                        "action": doing_act,
                        "summary": done_act,
                    }
                    file_path = kwargs.get("p") or kwargs.get("path") if tname in ("read", "write", "edit", "grep", "glob") else None
                    verdict = self.hooks.pre(tname, file_path, kwargs)
                    if verdict.rewrite:
                        kwargs = verdict.rewrite
                    hook_results = list(verdict.messages)
                    budget_nudge = False
                    if not verdict.allow or verdict.halt:
                        reason = verdict.deny_reason or verdict.halt_reason or "blocked by hook"
                        result = f"[BLOCKED by hook] {reason}"
                    else:
                        guard_msg, budget_nudge, exhausted = _check_loop_and_budget(tname, kwargs)
                        if guard_msg is not None:
                            result = guard_msg
                            turn_guarded += 1
                            turn_budget_exhausted = turn_budget_exhausted or exhausted
                        else:
                            result = ""
                            for kind, payload in self._run_tool_streaming(
                                lambda tn=tname, kw=kwargs: self._call_tool_kwargs(tn, kw),
                                tc_id,
                                tname,
                                stop_event=stop_event,
                            ):
                                if kind == "progress":
                                    yield payload
                                else:
                                    result = payload
                        post_v, result = self.hooks.post(tname, file_path, result)
                        hook_results.extend(post_v.messages)
                    result = self.siyaq.compress_tool_output(tname, result)
                    max_rtxt = self._max_tool_result_chars(tname)
                    rtxt = result[:max_rtxt] + ("..." if len(result) > max_rtxt else "")
                    if budget_nudge:
                        rtxt += (
                            f"\n\n[RESEARCH BUDGET] You have used {_web_calls}/{_max_web_calls} web calls "
                            f"for this request. Stop searching/fetching and synthesize your final answer now "
                            f"using the information gathered so far."
                        )
                    yield {
                        "type": "tool_result",
                        "id": tc_id,
                        "name": tname,
                        "result": rtxt,
                        "hooks": hook_results,
                        "duration": round(time.monotonic() - step_t0, 2),
                        "summary": done_act,
                    }
                    combined.append(f"<tool_{idx+1}> {tname}({args_preview})\n{rtxt}\n</tool_{idx+1}>")
                if turn_guarded == len(xml_calls):
                    _consecutive_guard_turns += 1
                    if _consecutive_guard_turns >= 2 or turn_budget_exhausted:
                        _force_final_answer = True
                else:
                    _consecutive_guard_turns = 0
                self.msg.append({"role": "user", "content": "\n".join(combined)})
                self._maybe_compact(turn)
                continue

            results = [] if _force_final_answer else self._do_tools(resp)
            if results:
                combined = ""
                for i, (tool_str, tool_result, hook_results) in enumerate(results):
                    tname = tool_str.split("(", 1)[0]
                    tc_id = f"txt_{self.turn_count}_{i}"
                    doing_act, done_act = describe_tool_action(tname, tool_str)
                    yield {
                        "type": "tool_start",
                        "id": tc_id,
                        "name": tname,
                        "args": tool_str,
                        "action": doing_act,
                        "summary": done_act,
                    }
                    tool_result = self.siyaq.compress_tool_output(tname, tool_result)
                    max_rtxt = self._max_tool_result_chars(tname)
                    rtxt = tool_result[:max_rtxt] + ("..." if len(tool_result) > max_rtxt else "")
                    yield {
                        "type": "tool_result",
                        "id": tc_id,
                        "name": tname,
                        "result": rtxt,
                        "hooks": hook_results,
                        "duration": 0.0,
                        "summary": done_act,
                    }
                    combined += f"\n<tool_{i+1}> {tool_str}\n{rtxt}\n</tool_{i+1}>"
                    if hook_results:
                        combined += f"\n<hooks_{i+1}>\n" + "\n".join(hook_results) + "\n</hooks_{i+1}>"
                self.msg.append({"role": "assistant", "content": resp})
                self.msg.append({"role": "user", "content": combined.strip()})
                self._maybe_compact(turn)
                continue

            # 4. No tool calls — natural completion for chat & Q&A
            self.msg.append({"role": "assistant", "content": resp})
            yield {"type": "done", "content": resp, "model": self.model,
                   "provider": self.provider, "cost": self.cost.summary()}
            return

        yield {"type": "done", "content": f"Max turns reached.\n{self.cost.summary()}",
               "model": self.model, "provider": self.provider, "cost": self.cost.summary()}

    def _max_tool_result_chars(self, tname: str) -> int:
        """Per-tool output budget scaled to the active model's context window."""
        win = self.context_window()
        tight = bool(win and win <= 8192)
        if tname == "deep_research":
            return 4000 if tight else 8000
        if tname in ("web_fetch", "fetch", "read", "use_skill"):
            return 2500 if tight else 6000
        return 1500 if tight else 2500

    def _call_llm_stream(self, stop_event=None, allow_tools: bool = True):
        """Stream LLM tokens live with native tools, falling back cleanly for local models."""
        kwargs = {
            "model": self.model,
            "messages": self.msg,
            "temperature": self.cfg.get("temperature", 0.3),
            "max_tokens": 4096,
            "timeout": 120,
            "stream": True,
        }
        if self._use_native_tools and allow_tools:
            tools = self.tools.get_openai_tools()
            if tools:
                kwargs["tools"] = tools
        if getattr(self, "_stream_usage", True):
            kwargs["stream_options"] = {"include_usage": True}

        try:
            try:
                stream = self.client.chat.completions.create(**kwargs)
            except Exception as e0:
                msg0 = str(e0).lower()
                named = "stream_options" in msg0 or "include_usage" in msg0
                if "stream_options" not in kwargs or not (named or "400" in msg0 or "422" in msg0):
                    raise
                if named:
                    self._stream_usage = False  # this server does not take it
                kwargs.pop("stream_options")
                stream = self.client.chat.completions.create(**kwargs)
        except Exception as e:
            kwargs.pop("stream_options", None)
            err_l = str(e).lower()
            has_multimodal = any(isinstance(m.get("content"), list) for m in self.msg)
            if has_multimodal and any(k in err_l for k in ("image", "vision", "multimodal", "content", "400", "422", "unsupported")):
                for m in self.msg:
                    if isinstance(m.get("content"), list):
                        m["content"] = _content_text(m["content"])
                kwargs["messages"] = self.msg
                stream = self.client.chat.completions.create(**kwargs)
            elif self._use_native_tools and ("tool" in err_l or "400" in err_l or "422" in err_l or "unsupported" in err_l):
                self._use_native_tools = False
                kwargs.pop("tools", None)
                stream = self.client.chat.completions.create(**kwargs)
            else:
                kwargs["stream"] = False
                r = self.client.chat.completions.create(**kwargs)
                msg = r.choices[0].message
                if hasattr(r, "usage") and r.usage:
                    self.cost.add_usage(r.usage.prompt_tokens or 0, r.usage.completion_tokens or 0)
                tcalls = []
                if getattr(msg, "tool_calls", None):
                    for tc in msg.tool_calls:
                        tcalls.append({
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                        })
                content = msg.content or ""
                if content:
                    yield ("token", content)
                yield ("final", content, tcalls)
                return

        full_text = ""
        tc_acc: dict[int, dict] = {}
        for chunk in stream:
            if stop_event is not None and stop_event.is_set():
                break
            if hasattr(chunk, "usage") and chunk.usage:
                self.cost.add_usage(chunk.usage.prompt_tokens or 0, chunk.usage.completion_tokens or 0)
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if getattr(delta, "content", None):
                full_text += delta.content
                yield ("token", delta.content)
            if getattr(delta, "tool_calls", None):
                for tc in delta.tool_calls:
                    idx = getattr(tc, "index", 0) or 0
                    entry = tc_acc.setdefault(idx, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                    if getattr(tc, "id", None):
                        entry["id"] = tc.id
                    if getattr(tc, "function", None):
                        if getattr(tc.function, "name", None):
                            entry["function"]["name"] += tc.function.name
                        if getattr(tc.function, "arguments", None):
                            entry["function"]["arguments"] += tc.function.arguments

        tcalls = [tc_acc[i] for i in sorted(tc_acc.keys())]
        yield ("final", full_text, tcalls)

    def _extract_xml_tool_calls(self, resp: str) -> list[tuple[str, dict]]:
        """Parse <tool_call>{"name": ..., "arguments": {...}}</tool_call> emitted by local models."""
        calls = []
        for m in re.finditer(r'<tool_call>\s*(\{[\s\S]*?\})\s*</tool_call>', resp):
            try:
                obj = json.loads(m.group(1))
                name = str(obj.get("name", "")).strip()
                args = obj.get("arguments", {})
                if isinstance(args, str):
                    args = json.loads(args)
                if name:
                    calls.append((name, args if isinstance(args, dict) else {}))
            except Exception:
                continue
        return calls

    def _run_tool_streaming(self, fn, tc_id: str, tname: str, stop_event=None):
        """Run a tool in a worker thread and yield live ('progress', event) lines followed by ('result', str)."""
        import queue
        import threading

        q: queue.Queue = queue.Queue()
        done_marker = object()
        result_holder = [""]

        def _on_out(name: str, line: str):
            q.put({"type": "tool_progress", "id": tc_id, "name": name or tname, "line": line})

        prev_out = getattr(self.tools, "on_output", None)
        prev_stop = getattr(self.tools, "stop_event", None)
        self.tools.on_output = _on_out
        self.tools.stop_event = stop_event

        def _worker():
            try:
                result_holder[0] = fn()
            except Exception as exc:
                result_holder[0] = f"Tool error ({tname}): {exc}"
            finally:
                q.put(done_marker)

        t = threading.Thread(target=_worker, daemon=True)
        t.start()
        try:
            while True:
                item = q.get()
                if item is done_marker:
                    break
                yield ("progress", item)
            t.join(timeout=1.0)
        finally:
            self.tools.on_output = prev_out
            self.tools.stop_event = prev_stop
        yield ("result", result_holder[0])

    def _call_tool_kwargs(self, name: str, kwargs: dict) -> str:
        """Execute a registered tool using keyword arguments from JSON schemas."""
        tool_map = self.tools.get_tool_map()
        fn = tool_map.get(name)
        if not fn:
            return f"Unknown tool: {name}"
        clip_len = 8000 if name == "deep_research" else 3000
        try:
            res = fn(**kwargs)
            return str(res) if not isinstance(res, str) else res[:clip_len]
        except TypeError:
            # Fallback to positional values if parameter names differed
            try:
                res = fn(*list(kwargs.values()))
                return str(res) if not isinstance(res, str) else res[:clip_len]
            except Exception as e:
                return f"Tool error ({name}): {e}"
        except Exception as e:
            return f"Tool error ({name}): {e}"

    def _maybe_compact(self, turn: int):
        total_chars = sum(_content_char_est(m.get("content")) for m in self.msg)
        is_local = self.is_local()
        default_thresh = 24000 if is_local or self.provider == "hayula_saif" else 60000
        threshold = int(self.cfg.get("compact_threshold", default_thresh))
        if is_local and threshold == 60000:
            threshold = 24000
        # First try lossless/low-loss Siyaq compression of older tool outputs before dropping messages
        if total_chars > threshold * 0.75 and self.siyaq.enabled:
            saved = self.siyaq.compress_history_messages(self.msg, keep_recent=6)
            if saved > 0:
                total_chars = sum(_content_char_est(m.get("content")) for m in self.msg)
        win = self.context_window()
        if win and len(self.msg) > 6 and self.context_tokens() > win * 0.85:
            self._smart_compact()
        elif total_chars > threshold * 1.5:
            self._smart_compact()
        elif total_chars > threshold and turn > 3 and turn % 4 == 0:
            self._smart_compact()

    def _handle_special_commands(self, task: str) -> str | None:
        """Handle /commands that should be intercepted before the agent loop."""
        task_stripped = task.strip()

        if task_stripped.startswith("/research ") or task_stripped.startswith("/deep-research "):
            topic = task_stripped.split(maxsplit=1)[1].strip()
            return self.tools.deep_research(topic=topic, depth="standard", save_report=True)

        if task_stripped == "/siyaq" or task_stripped.startswith("/siyaq "):
            arg = task_stripped[6:].strip().lower()
            if arg in ("on", "enable", "true"):
                self.siyaq.enabled = True
                return f"✅ {self.siyaq.summary()}"
            if arg in ("off", "disable", "false"):
                self.siyaq.enabled = False
                return f"⏸ {self.siyaq.summary()}"
            if arg == "compress":
                saved = self.siyaq.compress_history_messages(self.msg, keep_recent=4)
                return f"🗜️ Compressed context history: saved {saved:,} chars.\n{self.siyaq.summary()}"
            return self.siyaq.summary()

        if task_stripped.startswith("/plan "):
            goal = task_stripped[6:]
            # Ask the model to generate steps
            prompt = f"Generate a plan with numbered steps for this goal:\n{goal}\n\nOutput step-by-step numbered steps (1. 2. 3. ...)."
            try:
                r = self.client.chat.completions.create(
                    model=self.model, messages=[{"role": "user", "content": prompt}],
                    temperature=0.3, max_tokens=2048, timeout=30)
                plan_text = r.choices[0].message.content or ""
                return self.planner.generate_plan(goal, plan_text)
            except Exception as e:
                return f"Plan generation error: {e}"

        if task_stripped == "/execute":
            step = self.planner.next_step()
            if "Complete!" in step or "No active" in step:
                return step
            return step + "\n\nProceed to execute this step. When done, say DONE."

        if task_stripped == "/plan_status":
            return self.planner.status()

        if task_stripped.startswith("/plan_save "):
            name = task_stripped[11:].strip()
            return self._save_plan(name)

        if task_stripped.startswith("/plan_load "):
            name = task_stripped[11:].strip()
            return self.planner.load_plan(name)

        if task_stripped == "/plan_list":
            return self.planner.list_plans()

        if task_stripped == "/cost":
            extra = f"\n{self.siyaq.summary()}" if self.siyaq.chars_saved > 0 else ""
            return f"**Cost summary:**\n{self.cost.summary()}{extra}"

        if task_stripped == "/tools":
            return f"**Available tools:**\n{self.tools.list_tools()}"

        if task_stripped.startswith("/diff "):
            from diff_viewer import show_diff
            arg = task_stripped[6:].strip()
            return show_diff(self.cwd, arg)

        if task_stripped == "/diff":
            from diff_viewer import show_diff
            return show_diff(self.cwd)

        if task_stripped.startswith("/diff_history "):
            from diff_viewer import file_history
            arg = task_stripped[14:].strip()
            fp = Path(arg)
            if not fp.is_absolute():
                fp = self.cwd / fp
            return file_history(fp)

        if task_stripped.startswith("/memory note:"):
            note_text = task_stripped[13:].strip()
            return self.memory.note(note_text)

        if task_stripped.startswith("/memory note "):
            note_text = task_stripped[12:].strip()
            return self.memory.note(note_text)

        if task_stripped == "/memory today":
            return self.memory.today()

        if task_stripped == "/memory recent":
            return self.memory.recent()

        if task_stripped.startswith("/config "):
            parts = task_stripped[8:].split(maxsplit=1)
            if len(parts) == 2:
                key, val = parts
                self.cfg.set(key, val)
                self.cfg.save_global()
                return f"✅ Set config {key} = {val}"
            return "Usage: /config <key> <value>"

        return None  # Not a special command

    def _save_plan(self, name: str) -> str:
        """Save the current plan with a given name."""
        if not self.planner._current:
            return "No active plan to save."
        p = PLANS_DIR / f"{name}.json"
        p.write_text(json.dumps(self.planner._current.to_dict(), indent=2))
        return f"Saved plan as '{name}'"

    def _do_tools(self, resp: str):
        """Find ALL tool calls in the response, execute them in order with hooks."""
        tool_pattern = re.compile(
            r'TOOL:\s*(\w+)\(([\s\S]*?)\)\s*(?=$|\nTOOL:)',
            re.IGNORECASE | re.MULTILINE
        )

        matches = list(tool_pattern.finditer(resp))
        if not matches:
            return []

        results = []
        for m in matches:
            name = m.group(1).lower()
            args_str = m.group(2).strip()
            parsed = self._parse_args(args_str)

            tool_str = f"{name}({', '.join(p[:60] for p in parsed)})"

            # Extract path for hooks
            file_path = parsed[0] if parsed and name in ("read", "write", "edit", "grep", "glob") else None

            # Run pre-hooks (Crush protocol: deny/halt/rewrite)
            verdict = self.hooks.pre(name, file_path)
            hook_results = list(verdict.messages)

            if not verdict.allow or verdict.halt:
                reason = verdict.deny_reason or verdict.halt_reason or "blocked by hook"
                results.append((tool_str, f"[BLOCKED by hook] {reason}", hook_results))
                continue

            # Execute the tool
            result = self._call_tool(name, parsed, args_str)

            # Run post-hooks (may replace output)
            post_v, result = self.hooks.post(name, file_path, result)
            hook_results.extend(post_v.messages)

            results.append((tool_str, result, hook_results))

        return results

    def _call_tool(self, name: str, parsed: list, raw_args: str) -> str:
        tool_map = self.tools.get_tool_map()
        fn = tool_map.get(name)
        if not fn:
            return f"Unknown tool: {name}"

        try:
            # Handle each tool's argument pattern
            if name in ("bash",):
                result = fn(parsed[0] if parsed else raw_args)
            elif name in ("read",):
                path = parsed[0] if parsed else ""
                offset = int(parsed[1]) if len(parsed) > 1 and parsed[1] else 0
                limit = int(parsed[2]) if len(parsed) > 2 and parsed[2] else 0
                result = fn(path, offset, limit)
            elif name in ("write",):
                result = fn(parsed[0], parsed[1] if len(parsed) > 1 else "")
            elif name in ("edit",):
                result = fn(*parsed[:3])
            elif name in ("grep",):
                result = fn(parsed[0], parsed[1] if len(parsed) > 1 else ".")
            elif name in ("glob",):
                result = fn(parsed[0] if parsed else raw_args)
            elif name in ("web_search", "web_fetch", "search", "fetch"):
                result = fn(parsed[0] if parsed else raw_args)
            elif name in ("git_status", "git_diff", "git_log"):
                if name == "git_log":
                    result = fn(int(parsed[0]) if parsed else 10)
                else:
                    result = fn()
            elif name in ("git_commit",):
                result = fn(*parsed[:2])  # message, add_all
            elif name in ("git_push_pr",):
                result = fn(*parsed[:4])  # title, body, branch, base
            elif name in ("mcp_list", "mcp_add", "mcp_remove", "mcp_call"):
                if name == "mcp_list":
                    result = fn()
                elif name == "mcp_add":
                    result = fn(parsed[0], *parsed[1:])
                elif name == "mcp_remove":
                    result = fn(parsed[0])
                elif name == "mcp_call":
                    result = fn(*parsed)  # server_name, tool_name, **kwargs
                else:
                    result = fn()
            elif name in ("lsp_diagnostics",):
                result = fn(parsed[0] if parsed else ".")
            elif name in ("schedule_add",):
                result = fn(parsed[0], parsed[1], parsed[2] if len(parsed) > 2 else "")
            elif name in ("schedule_list", "schedule_remove"):
                result = fn(parsed[0]) if parsed else fn()
            else:
                result = fn(*parsed) if parsed else fn()

            clip_len = 8000 if name == "deep_research" else 3000
            return str(result) if not isinstance(result, str) else result[:clip_len]
        except Exception as e:
            return f"Tool error ({name}): {e}"

    def _parse_args(self, s: str):
        args = []
        i = 0
        cur = ""
        in_q = None
        triple = False
        while i < len(s):
            c = s[i]
            if in_q:
                if triple and c == in_q and i+2 < len(s) and s[i+1] == in_q and s[i+2] == in_q:
                    args.append(cur)
                    cur = ""
                    in_q = None
                    triple = False
                    i += 2
                elif not triple and c == in_q:
                    args.append(cur)
                    cur = ""
                    in_q = None
                elif c == '\\' and i+1 < len(s) and not triple:
                    nxt = s[i+1]
                    if nxt in ('n', 't', 'r', '0', '"', "'", '\\'):
                        cur += '\\' + nxt
                        i += 1
                    else:
                        cur += c
                else:
                    cur += c
            elif c in ('"', "'"):
                if i+2 < len(s) and s[i+1] == c and s[i+2] == c:
                    in_q = c
                    triple = True
                    i += 2
                else:
                    in_q = c
                    triple = False
            elif c == ',':
                if cur.strip():
                    args.append(cur.strip())
                cur = ""
                while i+1 < len(s) and s[i+1] in (' ', '\t'):
                    i += 1
            else:
                cur += c
            i += 1
        if cur.strip():
            args.append(cur.strip())

        # Decode escape sequences
        result = []
        for a in args:
            if '\\' in a:
                try:
                    decoded = a.encode('utf-8').decode('unicode_escape')
                    result.append(decoded)
                except Exception:
                    result.append(a)
            else:
                result.append(a)
        return result

    def _smart_compact(self):
        """Compress message history using hayula-siyaq and summarize evicted messages."""
        self._compact_count += 1
        self.cost.last_prompt = 0  # the old count no longer describes the context

        evicted = self.msg[2:-16] if len(self.msg) > 18 else self.msg[2:]
        key_actions = []
        raw_snippets = []
        for m in evicted:
            c = _content_text(m.get("content", ""))
            if m["role"] == "assistant":
                tools_used = re.findall(r'TOOL:\s*(\w+)', c, re.IGNORECASE)
                for tc in m.get("tool_calls") or []:
                    fn_name = (tc.get("function") or {}).get("name")
                    if fn_name:
                        tools_used.append(fn_name)
                if tools_used:
                    key_actions.append(f"[used: {', '.join(tools_used[:3])}]")
                done_m = re.search(r'DONE[:\\.]?\s*(.*)', c, re.IGNORECASE | re.DOTALL)
                if done_m:
                    key_actions.append(f"[summary: {done_m.group(1).strip()[:100]}]")
                elif c.strip():
                    raw_snippets.append(c.strip()[:240])
            elif m["role"] == "tool":
                if c.strip():
                    raw_snippets.append(c.strip()[:240])
            elif m["role"] == "user":
                tool_count = len(re.findall(r'<tool_\d+>', c))
                if tool_count:
                    key_actions.append(f"[{tool_count} tool results]")
                if c.strip():
                    raw_snippets.append(c.strip()[:240])

        summary = "; ".join(key_actions[-8:]) if key_actions else "continued working"
        digest = ""
        if raw_snippets and self.siyaq.enabled:
            joined = "\n".join(raw_snippets[-6:])
            compressed_digest = self.siyaq.compress_text(joined, preserve_newlines=False, force=True)
            digest = f" Digest: {compressed_digest[:600]}"

        # Keep: system, user task, last 8 exchanges
        kept = self.msg[:2] + self.msg[-16:]
        kept.insert(1, {
            "role": "system",
            "content": (
                f"(Compacted {max(0, len(self.msg) - 18)} messages. Compact #{self._compact_count}. "
                f"Summary: {summary}.{digest})"
            ),
        })
        self.msg = kept
