#!/usr/bin/env python3
"""Launcher for Uta API server — reads Hermes API keys before starting uvicorn."""

import os, sys, yaml
from pathlib import Path

# Ensure the Uta root is in sys.path
UTA_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(UTA_ROOT))

# Load API keys from Hermes config into environment BEFORE importing server
hermes_config = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes"))) / "config.yaml"
if hermes_config.exists():
    with open(hermes_config) as f:
        hc = yaml.safe_load(f) or {}
    providers = hc.get("providers", {})
    key_map = {
        "deepseek": "DEEPSEEK_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
    }
    for prov_name, prov_cfg in providers.items():
        if not isinstance(prov_cfg, dict):
            continue
        api_key = prov_cfg.get("api_key", "")
        if api_key and prov_name in key_map:
            env_var = key_map[prov_name]
            os.environ[env_var] = api_key
            print(f"  ✓ Loaded {env_var} from Hermes config ({prov_name})")

# Now import and run
from server.api import main
main()
