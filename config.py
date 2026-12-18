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

DEFAULT_SETTINGS = {
    "model": "auto",           # 'auto' = detect best local model
    "provider": "auto",        # 'auto' = detect: hayula > ollama > deepseek
    "max_turns": 50,
    "temperature": 0.3,
    "compact_threshold": 60000,
    "file_history": True,
    "file_history_max": 50,
    "hooks_path": ".uta/hooks.json",
    "mcp_servers": {},
    "schedule_path": ".uta/schedule.json",
    "memory_dir": ".uta/memory",
    "plans_dir": ".uta/plans",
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
    """Layer 1: settings.json (global), Layer 2: .utarc (per-project + custom providers)."""

    def __init__(self, cwd: Path):
        self.cwd = cwd
        self.settings = dict(DEFAULT_SETTINGS)
        self._project_config = {}
        self._custom_providers = {}
        self._load_global()
        self._load_project()

    def _load_global(self):
        p = UTA_DIR / "settings.json"
        if p.exists():
            try:
                with open(p) as f:
                    self.settings.update(json.load(f))
            except Exception:
                pass

    def _load_project(self):
        p = self.cwd / ".utarc"
        if p.exists():
            try:
                with open(p) as f:
                    outer = json.load(f)
                    self.settings.update(outer.get("settings", {}))
                    self._project_config = outer
                    # Load custom providers from .utarc
                    self._custom_providers = outer.get("providers", {})
            except Exception:
                self._project_config = {}
        else:
            self._project_config = {}

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value

    def save_global(self):
        p = UTA_DIR / "settings.json"
        with open(p, "w") as f:
            json.dump(self.settings, f, indent=2)
        return p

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

        # 8. Check env vars for cloud providers
        for name, info in KNOWN_PROVIDERS.items():
            if name in ("hayula", "hayula_saif", "hayula_connect", "hayula_guard",
                        "hayula_monitor", "hayula_engine", "ollama", "lmstudio", "vllm", "llamacpp"):
                continue  # already checked above
            key_env = info.get("key_env")
            if key_env and os.environ.get(key_env):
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
                # Set the first available as current provider
                self.settings["provider"] = available[0][0]
                provider = available[0][0]
            else:
                # Try env vars as last resort
                for env_var in ["DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY"]:
                    k = os.environ.get(env_var)
                    if k:
                        return k
                return None

        # Explicit api_key in settings
        explicit_key = self.settings.get("api_key")
        if explicit_key:
            return explicit_key

        # Check known providers
        known = KNOWN_PROVIDERS.get(provider)
        if known:
            key_env = known.get("key_env")
            if key_env:
                k = os.environ.get(key_env) or self._read_hayula_secret(key_env)
                if k:
                    return k
                return None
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

        # Fallback: try env vars + hayula-agents secrets.env
        for env_var in ["DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"]:
            k = os.environ.get(env_var) or self._read_hayula_secret(env_var)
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

        discovered: list[dict] = []
        seen: set[tuple[str, str]] = set()

        def add_model(provider: str, model_id: str, local: bool = True):
            key = (provider, model_id)
            if key not in seen and model_id:
                seen.add(key)
                discovered.append({"provider": provider, "id": model_id, "local": local})

        # 1. Ollama (/api/tags)
        try:
            with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=1.5) as r:
                data = json.loads(r.read())
                for m in data.get("models", []):
                    add_model("ollama", m.get("name", ""), local=True)
        except Exception:
            pass

        # 2. OpenAI-compatible local servers (/v1/models)
        for prov in ("hayula", "lmstudio", "vllm", "llamacpp"):
            base = KNOWN_PROVIDERS[prov]["base_url"].rstrip("/")
            try:
                with urllib.request.urlopen(f"{base}/models", timeout=1.5) as r:
                    data = json.loads(r.read())
                    for m in data.get("data", []):
                        add_model(prov, m.get("id", ""), local=True)
            except Exception:
                pass

        # 3. Cloud providers (always include active provider or any with env key set)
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
            if prov == active_prov or (key_env and os.environ.get(key_env)):
                for m in models:
                    add_model(prov, m, local=False)

        return discovered
