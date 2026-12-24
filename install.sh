#!/usr/bin/env bash
# Uta One-Line Installer
# Usage: curl -fsSL https://raw.githubusercontent.com/yahyasaqban-lab/uta/main/install.sh | bash

set -euo pipefail

IS_TERMUX=0
if [[ -n "${TERMUX_VERSION:-}" ]] || [[ "${PREFIX:-}" == *"com.termux"* ]]; then
  IS_TERMUX=1
fi

REPO_URL="${UTA_REPO_URL:-https://github.com/yahyasaqban-lab/uta.git}"
UTA_HOME="${UTA_HOME:-$HOME/.uta}"
APP_DIR="$UTA_HOME/app"
VENV_DIR="$UTA_HOME/venv"
if [[ "$IS_TERMUX" -eq 1 && -n "${PREFIX:-}" ]]; then
  BIN_DIR="$PREFIX/bin"
else
  BIN_DIR="$HOME/.local/bin"
fi

echo "🐉 Installing Uta..."

if [[ "$IS_TERMUX" -eq 1 ]]; then
  echo "📱 Termux detected — ensuring python, curl, and unzip are installed..."
  pkg install -y python curl unzip >/dev/null 2>&1 || true
fi

mkdir -p "$UTA_HOME" "$BIN_DIR"

# Detect if running from a local uta checkout (even when invoked from ~)
SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/uta.py" ]]; then
  APP_DIR="$SCRIPT_DIR"
elif [[ -f "./uta.py" ]]; then
  APP_DIR="$(pwd)"
elif command -v git >/dev/null 2>&1; then
  if [[ -d "$APP_DIR/.git" ]]; then
    git -C "$APP_DIR" pull --ff-only
  else
    git clone --depth 1 "$REPO_URL" "$APP_DIR"
  fi
else
  # No git — fall back to HTTPS zip download
  echo "git not found — downloading source archive over HTTPS instead (no git needed)..."
  OWNER="yahyasaqban-lab"; REPO="uta"; BRANCH="main"
  if [[ -n "${UTA_REPO_URL:-}" ]] && [[ "$UTA_REPO_URL" =~ github\.com/([^/]+)/([^/.]+) ]]; then
    OWNER="${BASH_REMATCH[1]}"; REPO="${BASH_REMATCH[2]}"
  fi
  ZIP_URL="https://codeload.github.com/$OWNER/$REPO/zip/refs/heads/$BRANCH"
  TMP_ZIP="$(mktemp /tmp/uta-src.XXXXXX.zip)"
  TMP_DIR="$(mktemp -d /tmp/uta-src.XXXXXX)"
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL -o "$TMP_ZIP" "$ZIP_URL"
  elif command -v wget >/dev/null 2>&1; then
    wget -q -O "$TMP_ZIP" "$ZIP_URL"
  else
    rm -f "$TMP_ZIP"; rm -rf "$TMP_DIR"
    echo "❌ Neither curl nor wget found — install one, or install git and retry." >&2
    exit 1
  fi
  if [[ ! -d "$APP_DIR/.git" ]]; then
    if command -v unzip >/dev/null 2>&1; then
      unzip -q "$TMP_ZIP" -d "$TMP_DIR"
    else
      python3 -m zipfile -e "$TMP_ZIP" "$TMP_DIR"
    fi
    EXTRACTED="$(find "$TMP_DIR" -mindepth 1 -maxdepth 1 -type d | head -1)"
    rm -rf "$APP_DIR"
    mv "$EXTRACTED" "$APP_DIR"
  fi
  rm -f "$TMP_ZIP"; rm -rf "$TMP_DIR"
  echo "Source downloaded (HTTPS fallback)."
fi

# Create isolated venv (clean up stale/partial venvs and bootstrap pip without sudo if ensurepip is missing)
if [[ -d "$VENV_DIR" && ! -x "$VENV_DIR/bin/pip" ]]; then
  echo "⚠️  Incomplete virtualenv detected at $VENV_DIR — recreating cleanly..."
  rm -rf "$VENV_DIR"
fi

if [[ ! -d "$VENV_DIR" ]]; then
  if ! python3 -m venv "$VENV_DIR"; then
    echo "⚠️  ensurepip/python3-venv unavailable — bootstrapping pip without sudo..."
    rm -rf "$VENV_DIR"
    python3 -m venv --without-pip "$VENV_DIR"
    TMP_PIP="$(mktemp /tmp/get-pip.XXXXXX.py)"
    if command -v curl >/dev/null 2>&1; then
      curl -fsSL -o "$TMP_PIP" https://bootstrap.pypa.io/get-pip.py
    else
      wget -q -O "$TMP_PIP" https://bootstrap.pypa.io/get-pip.py
    fi
    "$VENV_DIR/bin/python3" "$TMP_PIP" --quiet
    rm -f "$TMP_PIP"
  fi
fi

"$VENV_DIR/bin/pip" install --upgrade pip -q
if [[ "$IS_TERMUX" -eq 1 ]]; then
  "$VENV_DIR/bin/pip" install fastapi uvicorn openai pydantic pyyaml requests -q
else
  "$VENV_DIR/bin/pip" install fastapi "uvicorn[standard]" openai pydantic pyyaml requests -q
fi

# Create clean CLI wrappers in ~/.local/bin
cat > "$BIN_DIR/uta" << EOF
#!/usr/bin/env bash
exec "$VENV_DIR/bin/python3" "$APP_DIR/uta.py" "\$@"
EOF

cat > "$BIN_DIR/uta-api" << EOF
#!/usr/bin/env bash
exec "$VENV_DIR/bin/python3" "$APP_DIR/server/api.py" "\$@"
EOF

cat > "$BIN_DIR/uta-mcp" << EOF
#!/usr/bin/env bash
exec "$VENV_DIR/bin/python3" "$APP_DIR/mcp_server.py" "\$@"
EOF

cat > "$BIN_DIR/uta-ar" << EOF
#!/usr/bin/env bash
exec "$VENV_DIR/bin/python3" "$APP_DIR/arabic_terminal.py" "\$@"
EOF

chmod +x "$BIN_DIR/uta" "$BIN_DIR/uta-api" "$BIN_DIR/uta-mcp" "$BIN_DIR/uta-ar"

# Ensure ~/.local/bin is in PATH for zsh/bash
for rc in "$HOME/.zshrc" "$HOME/.bashrc"; do
  if [[ -f "$rc" ]] && ! grep -q '.local/bin' "$rc"; then
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$rc"
  fi
done

echo "✅ Uta installed from: $APP_DIR"
if [[ "$IS_TERMUX" -eq 1 ]]; then
  echo "📱 Termux Arabic shaping & BiDi is enabled automatically in Uta (use /arabic or uta-ar)."
  echo "   Just type: uta"
else
  echo "   Run: export PATH=\"\$HOME/.local/bin:\$PATH\""
  echo "   Then just type: uta"
fi
