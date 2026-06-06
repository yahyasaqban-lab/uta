"""Uta — .utarc + settings.json config system"""

import json, os
from pathlib import Path

UTA_DIR = Path.home() / ".uta"
UTA_DIR.mkdir(exist_ok=True)

DEFAULT_SETTINGS = {
    "model": "deepseek-chat",
    "provider": "deepseek",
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


class Config:
    """Layer 1: settings.json (global), Layer 2: .utarc (per-project)."""

    def __init__(self, cwd: Path):
        self.cwd = cwd
        self.settings = dict(DEFAULT_SETTINGS)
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
        # Look for .utarc in cwd and parents
        p = self.cwd / ".utarc"
        if p.exists():
            try:
                with open(p) as f:
                    outer = json.load(f)
                    self.settings.update(outer.get("settings", {}))
                    self._project_config = outer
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

    def get_api_key(self) -> str | None:
        """Return API key from env or config."""
        provider = self.settings.get("provider", "deepseek")
        key_map: dict = {
            "deepseek": ("DEEPSEEK_API_KEY", "deepseek_key"),
            "openrouter": ("OPENROUTER_API_KEY", "openrouter_key"),
            "openai": ("OPENAI_API_KEY", "openai_key"),
            "anthropic": ("ANTHROPIC_API_KEY", "anthropic_key"),
            "groq": ("GROQ_API_KEY", "groq_key"),
            "ollama": (None, None),  # no key needed
        }
        keys = key_map.get(provider, (None, None))
        env_key = keys[0]
        config_key = keys[1]
        if env_key:
            k = os.environ.get(env_key)
            if k:
                return k
        if config_key:
            return str(self.settings.get(config_key, "")) or None
        if provider == "ollama":
            return "ollama"  # dummy key
        # Fallback: check any env
        for env_var in ["DEEPSEEK_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY"]:
            k = os.environ.get(env_var)
            if k:
                return k
        return None

    def get_base_url(self) -> str:
        provider = self.get("provider", "deepseek")
        urls = {
            "deepseek": "https://api.deepseek.com/v1",
            "openrouter": "https://openrouter.ai/api/v1",
            "openai": "https://api.openai.com/v1",
            "anthropic": "https://api.anthropic.com/v1",
            "groq": "https://api.groq.com/openai/v1",
            "ollama": "http://localhost:11434/v1",
        }
        return self.settings.get("base_url") or urls.get(provider, urls["deepseek"])
