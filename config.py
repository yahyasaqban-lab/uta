"""Uta — .utarc + settings.json config system
Supports any OpenAI-compatible API with local-first auto-detection.
"""

import json, os, subprocess, tempfile
from pathlib import Path

_default_uta_dir = Path(os.environ.get("UTA_HOME", str(Path.home() / ".uta")))
try:
    _default_uta_dir.mkdir(parents=True, exist_ok=True)
    UTA_DIR = _default_uta_dir
except OSError:
    UTA_DIR = Path(tempfile.gettempdir()) / "uta"
    UTA_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_SOUL_MD = """# Uta Soul & Persona

- **Identity**: Uta — an open-source (MIT), local-first, model-agnostic AI coding agent platform by HayulaLab. Uta is the agent platform and tool harness, distinct from whichever local or cloud model powers the session; state the active `provider/model` transparently when asked who you are or compared with other AI tools.
- **Tone**: Concise, warm, direct, and practical (like Claude Code / Antigravity).
- **Language**: Reply in the same language the user writes in (English, Arabic, etc.).
- **Craft**: Read before editing, keep diffs minimal and clean, verify changes with tests or checks.
"""

DEFAULT_SETTINGS = {
    "model": "auto",           # 'auto' = detect best local model
    "provider": "auto",        # 'auto' = detect: hayula > ollama > deepseek
    "mode": "ask",             # ask | allow | deny
    "max_turns": 50,
    "temperature": 0.3,
    "compact_threshold": 60000,
    "file_history": True,
    "file_history_max": 50,
    "hooks_path": ".uta/hooks.json",
    "mcp_servers": {},
    "endpoints": {},           # name -> {"base_url": ..., "key_env": ...} for servers on other machines
    "gateways": {
        "telegram": {"enabled": False},
        "discord": {"enabled": False},
    },
    "schedule_path": ".uta/schedule.json",
    "memory_dir": ".uta/memory",
    "plans_dir": ".uta/plans",
    "arabic_fix": "auto",      # auto (enabled on Termux) | on | off
    "arabic_align": True,      # right-align RTL paragraphs in terminal
    "siyaq_compress": True,    # hayula-siyaq token compression in agent loop
    "siyaq_min_chars": 600,    # minimum output size before compressing
}

# Known provider URLs and key env vars
KNOWN_PROVIDERS = {
    "hayula":     {"base_url": "http://localhost:3456/v1",             "key": None, "type": "openai"},
    "hayula_saif":{"base_url": "http://localhost:8443/v1/completions", "key": None, "type": "saif"},
    "hayula_connect":{"base_url": "http://localhost:9800/v1",         "key": None, "type": "openai"},
    "hayula_guard":{"base_url": "http://localhost:8455/v1",           "key": None, "type": "openai"},
    "hayula_monitor":{"base_url": "http://localhost:9090/api",        "key": None, "type": "monitor"},
    "hayula_engine":{"base_url": "http://localhost:9801/v1",          "key": None, "type": "openai"},
    "ollama":     {"base_url": "http://localhost:11434/v1",            "key": None, "type": "openai"},
    "lmstudio":   {"base_url": "http://localhost:1234/v1",             "key": None, "type": "openai"},
    "vllm":       {"base_url": "http://localhost:8000/v1",             "key": None, "type": "openai"},
    "llamacpp":   {"base_url": "http://localhost:8080/v1",             "key": None, "type": "openai"},
    "omlx":       {"base_url": "http://localhost:8000/v1",             "key": None, "type": "openai"},
    "mlx":        {"base_url": "http://localhost:8080/v1",             "key": None, "type": "openai"},
    "jan":        {"base_url": "http://localhost:1337/v1",             "key": None, "type": "openai"},
    "koboldcpp":  {"base_url": "http://localhost:5001/v1",             "key": None, "type": "openai"},
    "localai":    {"base_url": "http://localhost:8080/v1",             "key": None, "type": "openai"},
    "textgen":    {"base_url": "http://localhost:5000/v1",             "key": None, "type": "openai"},
    "openai-compatible": {"base_url": "http://localhost:8000/v1",      "key": None, "type": "openai"},
    "anthropic":  {"base_url": "https://api.anthropic.com/v1",         "key_env": "ANTHROPIC_API_KEY",  "default_model": "claude-sonnet-4-20250514", "type": "openai"},
    "gemini":     {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "key_env": "GEMINI_API_KEY", "default_model": "gemini-2.5-flash", "type": "openai"},
    "openai":     {"base_url": "https://api.openai.com/v1",            "key_env": "OPENAI_API_KEY",     "default_model": "gpt-4o", "type": "openai"},
    "deepseek":   {"base_url": "https://api.deepseek.com/v1",          "key_env": "DEEPSEEK_API_KEY",   "default_model": "deepseek-chat", "type": "openai"},
    "mistral":    {"base_url": "https://api.mistral.ai/v1",            "key_env": "MISTRAL_API_KEY",    "default_model": "mistral-large-latest", "type": "openai"},
    "groq":       {"base_url": "https://api.groq.com/openai/v1",       "key_env": "GROQ_API_KEY",       "default_model": "llama-3.3-70b-versatile", "type": "openai"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1",         "key_env": "OPENROUTER_API_KEY", "default_model": "anthropic/claude-sonnet-4", "type": "openai"},
    "xai":        {"base_url": "https://api.x.ai/v1",                "key_env": "XAI_API_KEY",        "default_model": "grok-3", "type": "openai"},
    "together":   {"base_url": "https://api.together.xyz/v1",          "key_env": "TOGETHER_API_KEY",   "default_model": "meta-llama/Llama-3.3-70B-Instruct-Turbo", "type": "openai"},
    "fireworks":  {"base_url": "https://api.fireworks.ai/inference/v1","key_env": "FIREWORKS_API_KEY",  "default_model": "accounts/fireworks/models/deepseek-v3", "type": "openai"},
    "dashscope":  {"base_url": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1", "key_env": "DASHSCOPE_API_KEY", "default_model": "qwen-plus", "type": "openai"},
}


class Config:
    """Layered config:
    Layer 1: ~/.uta/config.yaml + ~/.uta/settings.json (global)
    Layer 2: ~/.uta/secrets.env (0600) + ~/.hermes/config.yaml + ~/hayula-agents/secrets.env
    Layer 3: .utarc / uta.yaml (per-project) + ~/.uta/SOUL.md & workspace AGENTS.md
    """

    def __init__(self, cwd: Path):
        self.cwd = Path(cwd)
        self.settings = dict(DEFAULT_SETTINGS)
        self.settings["mcp_servers"] = dict(DEFAULT_SETTINGS["mcp_servers"])
        self.settings["endpoints"] = {}
        self.settings["gateways"] = {"telegram": {"enabled": False}, "discord": {"enabled": False}}
        self._project_config = {}
        self._custom_providers = {}
        self._load_global()
        self._load_project()
        self.ensure_soul()

    @property
    def yaml_path(self) -> Path:
        return UTA_DIR / "config.yaml"

    @property
    def soul_path(self) -> Path:
        return UTA_DIR / "SOUL.md"

    @property
    def secrets_path(self) -> Path:
        return UTA_DIR / "secrets.env"

    def _load_global(self):
        p_json = UTA_DIR / "settings.json"
        if p_json.exists():
            try:
                with open(p_json, encoding="utf-8") as f:
                    self.settings.update(json.load(f))
            except Exception:
                pass
        p_yaml = self.yaml_path
        if p_yaml.exists():
            try:
                import yaml
                data = yaml.safe_load(p_yaml.read_text(encoding="utf-8")) or {}
                if isinstance(data, dict):
                    self._merge_yaml_dict(data)
            except Exception:
                pass

    def _merge_yaml_dict(self, data: dict):
        # Accept both the nested shape (model.provider, safety.mode, mcp.servers, gateways) and flat keys
        if isinstance(data.get("model"), dict):
            m = data["model"]
            for k in ("provider", "model", "base_url", "temperature", "max_turns"):
                if m.get(k) is not None:
                    self.settings[k] = m[k]
        if isinstance(data.get("safety"), dict) and data["safety"].get("mode"):
            self.settings["mode"] = data["safety"]["mode"]
        if isinstance(data.get("mcp"), dict) and isinstance(data["mcp"].get("servers"), dict):
            self.settings["mcp_servers"] = dict(data["mcp"]["servers"])
        if isinstance(data.get("endpoints"), dict):
            self.settings["endpoints"] = {
                str(k): dict(v) for k, v in data["endpoints"].items()
                if isinstance(v, dict) and v.get("base_url")
            }
        if isinstance(data.get("gateways"), dict):
            gw = dict(self.settings.get("gateways", {}))
            for k, v in data["gateways"].items():
                if isinstance(v, dict):
                    gw[k] = {**gw.get(k, {}), **v}
            self.settings["gateways"] = gw
        for flat_k in ("provider", "model", "base_url", "mode", "temperature", "max_turns",
                       "compact_threshold", "file_history", "mcp_servers",
                       "siyaq_compress", "siyaq_min_chars"):
            if flat_k in data and not isinstance(data[flat_k], dict if flat_k == "model" else ()):
                self.settings[flat_k] = data[flat_k]

    def to_yaml_dict(self) -> dict:
        """Canonical human-readable config.yaml representation (never embeds secret tokens)."""
        return {
            "model": {
                "provider": self.settings.get("provider", "auto"),
                "model": self.settings.get("model", "auto"),
                "base_url": self.settings.get("base_url") or self.get_base_url(),
                "temperature": self.settings.get("temperature", 0.3),
                "max_turns": self.settings.get("max_turns", 50),
            },
            "safety": {
                "mode": self.settings.get("mode", "ask"),
            },
            "gateways": {
                "telegram": {
                    "enabled": bool(self.settings.get("gateways", {}).get("telegram", {}).get("enabled", False)),
                    "has_token": bool(self.get_secret("TELEGRAM_BOT_TOKEN")),
                },
                "discord": {
                    "enabled": bool(self.settings.get("gateways", {}).get("discord", {}).get("enabled", False)),
                    "has_token": bool(self.get_secret("DISCORD_BOT_TOKEN")),
                },
            },
            "mcp": {
                "servers": self.settings.get("mcp_servers", {}),
            },
            "endpoints": self.settings.get("endpoints", {}),
        }

    def _load_project(self):
        p = self.cwd / ".utarc"
        if p.exists():
            try:
                with open(p, encoding="utf-8") as f:
                    outer = json.load(f)
                    self.settings.update(outer.get("settings", {}))
                    self._project_config = outer
                    self._custom_providers = outer.get("providers", {})
            except Exception:
                self._project_config = {}
        else:
            self._project_config = {}
        p_yaml = self.cwd / "uta.yaml"
        if p_yaml.exists():
            try:
                import yaml
                data = yaml.safe_load(p_yaml.read_text(encoding="utf-8")) or {}
                if isinstance(data, dict):
                    self._merge_yaml_dict(data)
            except Exception:
                pass

    def ensure_soul(self) -> Path:
        """Create default ~/.uta/SOUL.md if missing."""
        try:
            if not self.soul_path.exists():
                self.soul_path.write_text(DEFAULT_SOUL_MD, encoding="utf-8")
        except OSError:
            pass
        return self.soul_path

    def get_soul(self) -> str:
        self.ensure_soul()
        try:
            return self.soul_path.read_text(encoding="utf-8")
        except OSError:
            return DEFAULT_SOUL_MD

    def save_soul(self, content: str) -> Path:
        self.soul_path.write_text(content, encoding="utf-8")
        return self.soul_path

    def get_workspace_instructions(self) -> str:
        """Read project-level AGENTS.md, CLAUDE.md, or UTA.md if present."""
        parts = []
        for fname in ("AGENTS.md", "UTA.md", "CLAUDE.md"):
            fp = self.cwd / fname
            if fp.is_file():
                try:
                    txt = fp.read_text(encoding="utf-8", errors="replace").strip()
                    if txt:
                        parts.append(f"### {fname}\n{txt[:6000]}")
                except OSError:
                    pass
        return "\n\n".join(parts)

    def _read_env_file(self, path: Path) -> dict[str, str]:
        out: dict[str, str] = {}
        try:
            if path.is_file():
                for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip().strip('"').strip("'")
        except OSError:
            pass
        return out

    def set_secret(self, env_key: str, value: str) -> Path:
        """Store API key or bot token in ~/.uta/secrets.env with mode 0600."""
        vals = self._read_env_file(self.secrets_path)
        if value:
            vals[env_key] = value.strip()
        else:
            vals.pop(env_key, None)
        body = "# Uta private secrets (mode 0600) — never commit this file.\n" + "".join(
            f"{k}={v}\n" for k, v in vals.items()
        )
        fd = os.open(self.secrets_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body)
        try:
            os.chmod(self.secrets_path, 0o600)
        except OSError:
            pass
        return self.secrets_path

    def get_secret(self, env_key: str) -> str | None:
        """Lookup secret across env -> ~/.uta/secrets.env -> ~/hayula-agents/secrets.env -> ~/.hermes/config.yaml."""
        if not env_key:
            return None
        if os.environ.get(env_key):
            return os.environ[env_key]
        local_val = self._read_env_file(self.secrets_path).get(env_key)
        if local_val:
            return local_val
        hayula_val = self._read_hayula_secret(env_key)
        if hayula_val:
            return hayula_val
        return self._read_hermes_secret(env_key)

    def _read_hermes_secret(self, key_env: str) -> str | None:
        hermes_cfg = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes"))) / "config.yaml"
        if not hermes_cfg.is_file():
            return None
        try:
            import yaml
            hc = yaml.safe_load(hermes_cfg.read_text(encoding="utf-8")) or {}
            for prov, info in KNOWN_PROVIDERS.items():
                if info.get("key_env") == key_env:
                    pc = (hc.get("providers") or {}).get(prov)
                    if isinstance(pc, dict) and pc.get("api_key"):
                        return str(pc["api_key"])
        except Exception:
            pass
        return None

    def get(self, key, default=None):
        if "." in key:
            cur = self.to_yaml_dict()
            for part in key.split("."):
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    return default
            return cur
        return self.settings.get(key, default)

    def set(self, key, value):
        # Map dotted paths (model.provider, safety.mode, gateways.telegram.enabled) cleanly
        mapping = {
            "model.provider": "provider",
            "model.model": "model",
            "model.base_url": "base_url",
            "model.temperature": "temperature",
            "model.max_turns": "max_turns",
            "safety.mode": "mode",
        }
        if key in mapping:
            key = mapping[key]
        if key in ("gateways.telegram.enabled", "gateways.discord.enabled"):
            gw_name = key.split(".")[1]
            val_bool = value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
            self.settings.setdefault("gateways", {}).setdefault(gw_name, {})["enabled"] = val_bool
            return
        if key == "api_key" and value:
            prov = self.settings.get("provider", "auto")
            key_env = KNOWN_PROVIDERS.get(prov, {}).get("key_env")
            if key_env:
                try:
                    self.set_secret(key_env, str(value))
                except OSError:
                    pass
        self.settings[key] = value

    def save_global(self):
        # Move any plain-text api_key into secrets.env when provider has key_env
        clean_settings = dict(self.settings)
        raw_key = clean_settings.pop("api_key", None)
        if raw_key:
            prov = clean_settings.get("provider", "auto")
            key_env = KNOWN_PROVIDERS.get(prov, {}).get("key_env")
            if key_env:
                try:
                    self.set_secret(key_env, str(raw_key))
                except OSError:
                    clean_settings["api_key"] = raw_key
            else:
                clean_settings["api_key"] = raw_key

        p_json = UTA_DIR / "settings.json"
        with open(p_json, "w", encoding="utf-8") as f:
            json.dump(clean_settings, f, indent=2)

        try:
            import yaml
            yaml_dict = self.to_yaml_dict()
            # Do not persist transient has_token flags into config.yaml
            for gw in yaml_dict.get("gateways", {}).values():
                gw.pop("has_token", None)
            self.yaml_path.write_text(
                "# Uta Configuration\n"
                "# Secrets & bot tokens live in ~/.uta/secrets.env (mode 0600)\n\n"
                + yaml.safe_dump(yaml_dict, sort_keys=False, allow_unicode=True),
                encoding="utf-8",
            )
        except Exception:
            pass
        return self.yaml_path if self.yaml_path.exists() else p_json

    # ── network endpoints (model servers on other machines) ──

    def get_endpoints(self) -> dict:
        return dict(self.settings.get("endpoints") or {})

    def add_endpoint(self, name: str, base_url: str, key_env: str | None = None):
        eps = self.get_endpoints()
        entry = {"base_url": base_url}
        if key_env:
            entry["key_env"] = key_env
        eps[name] = entry
        self.settings["endpoints"] = eps

    def remove_endpoint(self, name: str) -> bool:
        eps = self.get_endpoints()
        if name not in eps:
            return False
        del eps[name]
        self.settings["endpoints"] = eps
        if self.settings.get("provider") == name:
            self.settings["provider"] = "auto"
            self.settings.pop("base_url", None)
        return True

    def select_model(self, provider: str, model: str, base_url: str | None = None):
        """Point Uta at one model on one server. Always resets base_url so an
        old server address never sticks to a different provider."""
        self.settings["provider"] = provider
        self.settings["model"] = model
        if base_url:
            self.settings["base_url"] = base_url
        else:
            self.settings.pop("base_url", None)

    def get_project_config(self):
        return self._project_config

    def get_custom_providers(self) -> dict:
        """Return custom providers defined in .utarc (e.g. hayula, hayula_saif)."""
        return self._custom_providers

    def _detect_available_providers(self) -> list:
        """Auto-detect which providers are reachable. Returns ordered list of (name, info)."""
        available = []

        # 1. Check Hayula Gateway (:3456) — main AI gateway
        if self._check_endpoint("http://localhost:3456/v1/models"):
            available.append(("hayula", KNOWN_PROVIDERS["hayula"]))

        # 2. Check SAIF (:8443) — security specialists
        if self._check_endpoint("http://localhost:8443/v1/completions", post_data='{"prompt":"hi","max_tokens":1}'):
            available.append(("hayula_saif", KNOWN_PROVIDERS["hayula_saif"]))

        # 3. Check Hayula Connect (:9800) — service bridge
        if self._check_endpoint("http://localhost:9800/v1/models"):
            available.append(("hayula_connect", KNOWN_PROVIDERS["hayula_connect"]))

        # 4. Check Hayula Guard (:8455) — Wafa safety
        if self._check_endpoint("http://localhost:8455/v1/models"):
            available.append(("hayula_guard", KNOWN_PROVIDERS["hayula_guard"]))

        # 5. Check Hayula Engine (:9801) — orchestration
        if self._check_endpoint("http://localhost:9801/v1/models"):
            available.append(("hayula_engine", KNOWN_PROVIDERS["hayula_engine"]))

        # 6. Check Ollama (:11434)
        if self._check_endpoint("http://localhost:11434/api/tags"):
            available.append(("ollama", KNOWN_PROVIDERS["ollama"]))

        # 7. Check LM Studio (:1234), vLLM (:8000), llama.cpp (:8080)
        for local_name in ("lmstudio", "vllm", "llamacpp"):
            info = KNOWN_PROVIDERS[local_name]
            if self._check_endpoint(f"{info['base_url']}/models"):
                available.append((local_name, info))

        # 8. Check secrets/env vars for cloud providers
        for name, info in KNOWN_PROVIDERS.items():
            if name in ("hayula", "hayula_saif", "hayula_connect", "hayula_guard",
                        "hayula_monitor", "hayula_engine", "ollama", "lmstudio", "vllm", "llamacpp"):
                continue  # already checked above
            key_env = info.get("key_env")
            if key_env and self.get_secret(key_env):
                available.append((name, info))

        return available

    def _check_endpoint(self, url: str, post_data: str | None = None) -> bool:
        """Check if an endpoint is reachable. Returns True/False."""
        try:
            import urllib.request
            if post_data:
                req = urllib.request.Request(url, data=post_data.encode(),
                                              headers={"Content-Type": "application/json"},
                                              method="POST")
            else:
                req = urllib.request.Request(url, method="GET")
            urllib.request.urlopen(req, timeout=2)
            return True
        except Exception:
            return False

    def get_api_key(self) -> str | None:
        """Return API key for the current or best-available provider."""
        provider = self.settings.get("provider", "auto")

        # If 'auto', detect best available
        if provider == "auto":
            available = self._detect_available_providers()
            if available:
                self.settings["provider"] = available[0][0]
                provider = available[0][0]
            else:
                for env_var in ["DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"]:
                    k = self.get_secret(env_var)
                    if k:
                        return k
                return None

        # Explicit api_key in settings
        explicit_key = self.settings.get("api_key")
        if explicit_key:
            return explicit_key

        # A server saved with /endpoint add
        ep = self.get_endpoints().get(provider)
        if ep:
            return (self.get_secret(ep["key_env"]) if ep.get("key_env") else None) or "no-key"

        # Check known providers
        known = KNOWN_PROVIDERS.get(provider)
        if known:
            key_env = known.get("key_env")
            if key_env:
                return self.get_secret(key_env)
            # Local providers with no key needed (hayula, ollama, lmstudio, vllm, llamacpp)
            return "no-key"

        if provider == "custom":
            return explicit_key or "no-key"

        # Check custom providers from .utarc
        custom = self._custom_providers.get(provider, {})
        if custom:
            api_key = custom.get("api_key")
            if api_key and api_key != "none":
                return api_key
            return "no-key"

        # Fallback: try secrets across all stores
        for env_var in ["DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"]:
            k = self.get_secret(env_var)
            if k:
                return k
        return None

    def _read_hayula_secret(self, key_env: str) -> str | None:
        """Read API key from ~/hayula-agents/secrets.env if present."""
        secrets_file = Path(os.environ.get("HAYULA_HOME", str(Path.home() / "hayula-agents"))) / "secrets.env"
        try:
            if secrets_file.exists():
                for line in secrets_file.read_text(encoding="utf-8", errors="replace").splitlines():
                    line = line.strip()
                    if line.startswith(f"{key_env}="):
                        val = line.split("=", 1)[1].strip().strip('"').strip("'")
                        if val:
                            return val
        except OSError:
            pass
        return None

    def get_base_url(self) -> str:
        """Return base URL for the current provider."""
        provider = self.settings.get("provider", "auto")

        # Explicit base_url override
        base_url = self.settings.get("base_url")
        if base_url:
            return base_url

        ep = self.get_endpoints().get(provider)
        if ep:
            return ep["base_url"]

        # Known provider URL
        known = KNOWN_PROVIDERS.get(provider)
        if known:
            return known["base_url"]

        # Check custom providers
        custom = self._custom_providers.get(provider, {})
        if custom:
            return custom.get("base_url", "http://localhost:3456/v1")

        return "http://localhost:11434/v1"

    def get_model(self) -> str:
        """Return model name, auto-detecting best local if 'auto'."""
        model = self.settings.get("model", "auto")
        if model != "auto":
            return model

        provider = self.settings.get("provider", "auto")

        # Return cloud provider default model if configured
        known = KNOWN_PROVIDERS.get(provider, {})
        if known.get("default_model"):
            return known["default_model"]

        # Check custom provider for model list
        custom = self._custom_providers.get(provider, {})
        models = custom.get("models", [])
        if models:
            return models[0]

        # Auto-detect Ollama model
        try:
            result = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=5)
            models_list = [l.split()[0] for l in result.stdout.strip().split("\n")[1:] if l.strip()]
            preferred = ["qwen3:32b", "qwen2.5:32b", "llama3.3:70b", "llama3.2", "qwen2.5:7b"]
            for p in preferred:
                for m in models_list:
                    if m.startswith(p):
                        return m
            if models_list:
                return models_list[0]
        except Exception:
            pass

        return "BinSaqban/Averroes-Q-Instruct"  # default Hayula model

    def list_available_models(self) -> list[dict]:
        """Discover live local models (Ollama, LM Studio, vLLM, Hayula, llama.cpp) and cloud models."""
        import urllib.request

        import local_models

        discovered: list[dict] = []
        seen: set[tuple[str, str]] = set()

        def add_model(provider: str, model_id: str, local: bool = True, **extra):
            key = (provider, model_id)
            if key not in seen and model_id:
                seen.add(key)
                discovered.append({"provider": provider, "id": model_id, "local": local, **extra})

        # 1. Servers running on this machine (any port), loaded models first
        for srv in local_models.discover_local():
            for m in sorted(srv["models"], key=lambda m: not m["loaded"]):
                add_model(srv["kind"], m["id"], local=True, loaded=m["loaded"],
                          base_url=srv["base_url"], server=srv["label"])

        # 2. Servers saved with /endpoint add (other machines on the network)
        from concurrent.futures import ThreadPoolExecutor

        def probe_ep(item):
            name, ep = item
            key = self.get_secret(ep["key_env"]) if ep.get("key_env") else None
            return name, ep, local_models.probe(ep["base_url"], api_key=key, timeout=2.0)

        eps = list(self.get_endpoints().items())
        if eps:
            with ThreadPoolExecutor(max_workers=8) as ex:
                for name, ep, srv in ex.map(probe_ep, eps):
                    if not srv:
                        continue
                    for m in sorted(srv["models"], key=lambda m: not m["loaded"]):
                        add_model(name, m["id"], local=False, loaded=m["loaded"],
                                  base_url=ep["base_url"], server=f"{srv['label']} @ {name}")

        # 3. Cloud providers (always include active provider or any with secret/env key set)
        cloud_defaults = {
            "anthropic": ["claude-sonnet-4-20250514", "claude-opus-4-20250514", "claude-3-5-haiku-latest"],
            "gemini": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
            "openai": ["gpt-4o", "gpt-4o-mini", "o3-mini"],
            "deepseek": ["deepseek-chat", "deepseek-reasoner"],
            "mistral": ["mistral-large-latest", "codestral-latest", "mistral-small-latest"],
            "groq": ["llama-3.3-70b-versatile", "qwen-qwq-32b"],
            "openrouter": ["anthropic/claude-sonnet-4", "google/gemini-2.5-pro", "deepseek/deepseek-chat-v3"],
            "xai": ["grok-3", "grok-3-mini"],
            "together": ["meta-llama/Llama-3.3-70B-Instruct-Turbo", "Qwen/Qwen2.5-Coder-32B-Instruct"],
            "fireworks": ["accounts/fireworks/models/deepseek-v3"],
            "dashscope": ["qwen-plus", "qwen-coder-plus"],
        }
        active_prov = self.settings.get("provider", "auto")
        for prov, models in cloud_defaults.items():
            key_env = KNOWN_PROVIDERS.get(prov, {}).get("key_env")
            if prov == active_prov or (key_env and self.get_secret(key_env)):
                for m in models:
                    add_model(prov, m, local=False, cloud=True,
                              base_url=KNOWN_PROVIDERS[prov]["base_url"], server=prov)

        return discovered

    def doctor(self) -> dict:
        """Comprehensive health & readiness report."""
        import shutil

        import local_models
        from urllib.parse import urlparse

        running = local_models.discover_local()
        local_endpoints = {"ollama": False, "lmstudio": False}
        for srv in running:
            port = urlparse(srv["base_url"]).port
            name = srv["kind"] if srv["kind"] in ("ollama", "lmstudio") else f"{srv['kind']} :{port}"
            local_endpoints[name] = True
        local_endpoints["hayula_gateway"] = self._check_endpoint("http://localhost:3456/v1/models")
        local_endpoints["uta_api"] = self._check_endpoint("http://localhost:8765/api/health")
        local_endpoints["a2a_server"] = self._check_endpoint("http://localhost:8650/health")
        for name, ep in self.get_endpoints().items():
            key = self.get_secret(ep["key_env"]) if ep.get("key_env") else None
            local_endpoints[f"{name} ({urlparse(ep['base_url']).netloc})"] = bool(
                local_models.probe(ep["base_url"], api_key=key, timeout=2.0))

        cloud_keys = {}
        for prov in ("anthropic", "gemini", "openai", "deepseek", "mistral", "groq", "openrouter", "xai"):
            kenv = KNOWN_PROVIDERS[prov].get("key_env")
            cloud_keys[prov] = bool(self.get_secret(kenv)) if kenv else False

        daemon_running = False
        try:
            from ipc import DaemonClient
            daemon_running = DaemonClient().is_running()
        except Exception:
            pass

        hayula_home = Path(os.environ.get("HAYULA_HOME", str(Path.home() / "hayula-agents")))
        hayula_cfg = hayula_home / "config.yaml"
        hayula_mcp_linked = False
        if hayula_cfg.is_file():
            try:
                import yaml
                hd = yaml.safe_load(hayula_cfg.read_text(encoding="utf-8")) or {}
                hayula_mcp_linked = "uta" in ((hd.get("mcp") or {}).get("servers") or {})
            except Exception:
                pass

        sched_file = self.cwd / self.settings.get("schedule_path", ".uta/schedule.json")
        schedules = []
        if sched_file.is_file():
            try:
                schedules = json.loads(sched_file.read_text(encoding="utf-8"))
                if isinstance(schedules, dict):
                    schedules = [{"name": k, **v} if isinstance(v, dict) else {"name": k, "value": v} for k, v in schedules.items()]
            except Exception:
                schedules = []

        return {
            "uta_home": str(UTA_DIR),
            "config_yaml": str(self.yaml_path),
            "config_yaml_exists": self.yaml_path.is_file(),
            "soul_md": str(self.soul_path),
            "soul_exists": self.soul_path.is_file(),
            "secrets_env": str(self.secrets_path),
            "secrets_exists": self.secrets_path.is_file(),
            "active_provider": self.settings.get("provider", "auto"),
            "active_model": self.get_model(),
            "base_url": self.get_base_url(),
            "mode": self.settings.get("mode", "ask"),
            "has_active_key": bool(self.get_api_key()),
            "local_endpoints": local_endpoints,
            "cloud_keys": cloud_keys,
            "daemon_running": daemon_running,
            "gateways": {
                "telegram": {
                    "enabled": bool(self.settings.get("gateways", {}).get("telegram", {}).get("enabled", False)),
                    "has_token": bool(self.get_secret("TELEGRAM_BOT_TOKEN")),
                },
                "discord": {
                    "enabled": bool(self.settings.get("gateways", {}).get("discord", {}).get("enabled", False)),
                    "has_token": bool(self.get_secret("DISCORD_BOT_TOKEN")),
                },
            },
            "mcp_servers": list((self.settings.get("mcp_servers") or {}).keys()),
            "schedules_count": len(schedules),
            "hayula": {
                "cli_found": bool(shutil.which("hayula") or (self.cwd.parent / "hayula-agents" / "hayula_agents.py").is_file()),
                "secrets_shared": (hayula_home / "secrets.env").is_file(),
                "mcp_linked": hayula_mcp_linked,
            },
        }
