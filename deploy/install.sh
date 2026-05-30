#!/bin/bash
# Uta — Systemd Install Script
# Installs systemd services so Uta starts on boot
#
# Usage:
#   ./install.sh                    # Install daemon only
#   ./install.sh --telegram         # Install daemon + Telegram bot
#   ./install.sh --uninstall        # Remove services

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SERVICE_DIR="$SCRIPT_DIR"

echo "=== Uta Systemd Setup ==="
echo

# ── Check if systemd is available ──
if [ ! -d /etc/systemd/system ]; then
    echo "❌ systemd not found. This script is for Linux with systemd."
    exit 1
fi

# ── Uninstall ──
if [ "$1" = "--uninstall" ]; then
    echo "🔄 Uninstalling Uta services..."
    for svc in uta-daemon uta-daemon-telegram; do
        if systemctl is-active --quiet "$svc" 2>/dev/null; then
            sudo systemctl stop "$svc"
            echo "  Stopped $svc"
        fi
        if systemctl is-enabled --quiet "$svc" 2>/dev/null; then
            sudo systemctl disable "$svc"
            echo "  Disabled $svc"
        fi
        sudo rm -f "/etc/systemd/system/${svc}.service"
        echo "  Removed $svc.service"
    done
    sudo systemctl daemon-reload
    echo "✅ Uta services uninstalled"
    exit 0
fi

# ── Check env file ──
ENV_FILE="/home/y7/.uta/env"
if [ ! -f "$ENV_FILE" ]; then
    echo "⚠️ No env file found at $ENV_FILE"
    echo "   Creating template..."
    mkdir -p "$(dirname "$ENV_FILE")"
    cat > "$ENV_FILE" << 'EOF'
# Uta environment variables
# Set your API key(s) here:
DEEPSEEK_API_KEY="your-key-here"
# OPENROUTER_API_KEY="your-key-here"
# OPENAI_API_KEY="your-key-here"
# ANTHROPIC_API_KEY="your-key-here"

# Telegram bot (optional — needed for --telegram mode)
# TELEGRAM_BOT_TOKEN="your-bot-token-here"

# Uta mode (allow = no prompts)
UTA_MODE=allow
EOF
    echo "✅ Template created at $ENV_FILE"
    echo "   Edit it with: nano $ENV_FILE"
    echo
fi

# ── Install service ──
if [ "$1" = "--telegram" ]; then
    SERVICE_NAME="uta-daemon-telegram"
    echo "🔄 Installing Uta daemon + Telegram bot service..."
else
    SERVICE_NAME="uta-daemon"
    echo "🔄 Installing Uta daemon service..."
fi

sudo cp "${SERVICE_DIR}/${SERVICE_NAME}.service" /etc/systemd/system/
sudo chmod 644 "/etc/systemd/system/${SERVICE_NAME}.service"

sudo systemctl daemon-reload
sudo systemctl enable "$SERVICE_NAME"
sudo systemctl restart "$SERVICE_NAME"

echo
echo "✅ Service '$SERVICE_NAME' installed and started!"
echo
systemctl status "$SERVICE_NAME" --no-pager | head -10
echo

echo "─── Management ───"
echo "  Status:  systemctl status $SERVICE_NAME"
echo "  Logs:    journalctl -u $SERVICE_NAME -f"
echo "  Restart: systemctl restart $SERVICE_NAME"
echo "  Stop:    systemctl stop $SERVICE_NAME"
echo "  Disable: $0 --uninstall"
