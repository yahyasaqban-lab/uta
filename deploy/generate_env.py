#!/usr/bin/env python3
"""Generate ~/.uta/env from Hermes config."""
import os
from pathlib import Path

hermes_cfg = Path.home() / ".hermes" / "config.yaml"
uta_env = Path.home() / ".uta" / "env"

# Read Hermes config and extract keys
content = hermes_cfg.read_text()
keys_found = []

in_section = ""
for line in content.split('\n'):
    line_stripped = line.strip()
    if 'name:' in line_stripped and ':' in line_stripped:
        in_section = line.split(':')[1].strip()
    if 'api_key:' in line_stripped and in_section:
        key = line_stripped.split(':', 1)[1].strip()
        env_var = in_section.upper() + "_API_KEY"
        keys_found.append((env_var, key))

# Also check for Telegram token from existing env
telegram_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")

# Write env file
uta_env.parent.mkdir(parents=True, exist_ok=True)
with open(uta_env, 'w') as f:
    f.write("# Uta environment — auto-generated from Hermes config\n\n")
    for env_var, key in keys_found:
        f.write(f'{env_var}="{key}"\n')
    if telegram_token:
        f.write(f'TELEGRAM_BOT_TOKEN="{telegram_token}"\n')
    f.write('\nUTA_MODE=allow\n')

print(f"✅ Created {uta_env}")
for env_var, _ in keys_found:
    print(f"   {env_var}=***")
if telegram_token:
    print(f"   TELEGRAM_BOT_TOKEN=***")
