#!/usr/bin/env python3
"""Setup Uta env file + systemd install."""
import os, shutil, subprocess, sys
from pathlib import Path

UTA_DIR = Path.home() / ".openclaw" / "workspace" / "uta"
ENV_FILE = Path.home() / ".uta" / "env"

def setup_env():
    """Create env file with API keys from Hermes config."""
    hermes_cfg = Path.home() / ".hermes" / "config.yaml"
    if not hermes_cfg.exists():
        print("❌ Hermes config not found")
        return False

    content = hermes_cfg.read_text()
    lines = content.split('\n')
    
    deepseek_key = ""
    in_ds = False
    for line in lines:
        if 'name: deepseek' in line:
            in_ds = True
            continue
        if in_ds and 'api_key:' in line:
            deepseek_key = line.split(':', 1)[1].strip()
            break

    ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
    env_content = f"""# Uta environment — auto-generated from Hermes config
DEEPSEEK_API_KEY={deepseek_key}
UTA_MODE=allow
# Add Telegram bot token to enable --telegram:
# TELEGRAM_BOT_TOKEN=***
"""
    ENV_FILE.write_text(env_content)
    ENV_FILE.chmod(0o600)
    print(f"✅ Env file created: {ENV_FILE}")
    print(f"   DeepSeek key: {deepseek_key[:8]}...{deepseek_key[-4:]}")
    return True

def install_systemd(with_telegram=False):
    """Install systemd service."""
    if not shutil.which("systemctl"):
        print("❌ systemd not found")
        return False

    if with_telegram:
        svc_name = "uta-daemon-telegram"
        svc_file = UTA_DIR / "deploy" / "uta-daemon-telegram.service"
    else:
        svc_name = "uta-daemon"
        svc_file = UTA_DIR / "deploy" / "uta-daemon.service"

    if not svc_file.exists():
        print(f"❌ Service file not found: {svc_file}")
        return False

    # Copy to systemd
    subprocess.run(["sudo", "cp", str(svc_file), f"/etc/systemd/system/{svc_name}.service"], check=True)
    subprocess.run(["sudo", "chmod", "644", f"/etc/systemd/system/{svc_name}.service"], check=True)
    subprocess.run(["sudo", "systemctl", "daemon-reload"], check=True)
    subprocess.run(["sudo", "systemctl", "enable", svc_name], check=True)
    subprocess.run(["sudo", "systemctl", "restart", svc_name], check=True)
    
    print(f"✅ Service '{svc_name}' installed and started!")
    subprocess.run(["systemctl", "status", svc_name, "--no-pager"], check=False)
    return True

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "daemon"
    
    print("=== Uta Systemd Setup ===\n")
    setup_env()
    print()
    
    if mode == "telegram":
        install_systemd(with_telegram=True)
    elif mode == "daemon":
        install_systemd(with_telegram=False)
    elif mode == "uninstall":
        for s in ["uta-daemon", "uta-daemon-telegram"]:
            subprocess.run(["sudo", "systemctl", "stop", s], check=False)
            subprocess.run(["sudo", "systemctl", "disable", s], check=False)
            (Path("/etc/systemd/system") / f"{s}.service").unlink(missing_ok=True)
        subprocess.run(["sudo", "systemctl", "daemon-reload"], check=False)
        print("✅ Uta services uninstalled")
    else:
        print(f"Usage: {sys.argv[0]} [daemon|telegram|uninstall]")
