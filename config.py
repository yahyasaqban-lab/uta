"""Uta — .utarc + settings.json config system
Supports any OpenAI-compatible API with local-first auto-detection.
"""

import json, os, subprocess
from pathlib import Path

UTA_DIR = Path.home() / ".uta"
UTA_DIR.mkdir(exist_ok=True)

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
    "deepseek":   {"base_url": "https://api.deepseek.com/v1",          "key_env": "DEEPSEEK_API_KEY", "type": "openai"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1",        "key_env": "OPENROUTER_API_KEY", "type": "openai"},
    "openai":     {"base_url": "https://api.openai.com/v1",           "key_env": "OPENAI_API_KEY", "type": "openai"},
    "groq":       {"base_url": "https://api.groq.com/openai/v1",      "key_env": "GROQ_API_KEY", "type": "openai"},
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

        # 7. Check env vars for cloud providers
        for name, info in KNOWN_PROVIDERS.items():
            if name in ("hayula", "hayula_saif", "hayula_connect", "hayula_guard",
                        "hayula_monitor", "hayula_engine", "ollama"):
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

        # Check known providers
        known = KNOWN_PROVIDERS.get(provider)
        if known:
            key_env = known.get("key_env")
            if key_env:
                k = os.environ.get(key_env)
                if k:
                    return k
            # Providers with no key needed (hayula, ollama)
            return "no-key"

        # Check custom providers from .utarc
        custom = self._custom_providers.get(provider, {})
        if custom:
            api_key = custom.get("api_key")
            if api_key and api_key != "none":
                return api_key
            return "no-key"

        # Fallback: try env vars
        for env_var in ["DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY"]:
            k = os.environ.get(env_var)
            if k:
                return k
        return None

    def get_base_url(self) -> str:
        """Return base URL for the current provider."""
        provider = self.settings.get("provider", "auto")

        # If auto-detect was triggered, provider is set now
        known = KNOWN_PROVIDERS.get(provider)
        if known:
            return known["base_url"]

        # Check project config for custom base_url
        base_url = self.settings.get("base_url")
        if base_url:
            return base_url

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
