#!/usr/bin/env bash
# Uta One-Line Installer
# Usage: curl -fsSL https://raw.githubusercontent.com/yahyasaqban-lab/uta/main/install.sh | bash

set -euo pipefail

REPO_URL="${UTA_REPO_URL:-https://github.com/yahyasaqban-lab/uta.git}"
UTA_HOME="${UTA_HOME:-$HOME/.uta}"
APP_DIR="$UTA_HOME/app"
VENV_DIR="$UTA_HOME/venv"
BIN_DIR="$HOME/.local/bin"

echo "🐉 Installing Uta..."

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
else
  if [[ -d "$APP_DIR/.git" ]]; then
    git -C "$APP_DIR" pull --ff-only
  else
    git clone --depth 1 "$REPO_URL" "$APP_DIR"
  fi
fi

# Create isolated venv and install runtime dependencies
if [[ ! -d "$VENV_DIR" ]]; then
  python3 -m venv "$VENV_DIR"
fi

"$VENV_DIR/bin/pip" install --upgrade pip -q
"$VENV_DIR/bin/pip" install fastapi "uvicorn[standard]" openai pydantic pyyaml requests -q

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

chmod +x "$BIN_DIR/uta" "$BIN_DIR/uta-api" "$BIN_DIR/uta-mcp"

# Ensure ~/.local/bin is in PATH for zsh/bash
for rc in "$HOME/.zshrc" "$HOME/.bashrc"; do
  if [[ -f "$rc" ]] && ! grep -q '.local/bin' "$rc"; then
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$rc"
  fi
done

echo "✅ Uta installed from: $APP_DIR"
echo "   Run: export PATH=\"\$HOME/.local/bin:\$PATH\""
echo "   Then just type: uta"
