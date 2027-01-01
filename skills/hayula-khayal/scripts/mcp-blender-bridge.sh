#!/usr/bin/env bash
# Hayula Khayal — Configurable Blender MCP stdio bridge
#
# Connects an MCP client (Uta, Hayula Agents, agy) to the mcp-for-blender server
# running on your GPU render node over SSH — or directly locally with `--local`.
#
# Configuration (via environment, ~/.config/khayal/env, or ~/.uta/secrets.env):
#   KHAYAL_GPU_HOST     SSH alias (from ~/.ssh/config) or user@host
#   KHAYAL_GPU_TOOLS    Tools root on the GPU node (default: $HOME/tools)
#   KHAYAL_BLENDER_PORT Blender MCP addon port (default: 9876)

set -euo pipefail

load_env_file() {
  local f="$1"
  [[ -f "$f" ]] || return 0
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line#"${line%%[![:space:]]*}"}"
    [[ -z "$line" || "$line" == \#* ]] && continue
    [[ "$line" == *=* ]] || continue
    local key="${line%%=*}"
    local val="${line#*=}"
    key="${key#export }"
    key="${key//[[:space:]]/}"
    val="${val%\"}" ; val="${val#\"}"
    val="${val%\'}" ; val="${val#\'}"
    case "$key" in
      KHAYAL_GPU_HOST|KHAYAL_GPU_TOOLS|KHAYAL_BLENDER_PORT)
        if [[ -z "${!key:-}" ]]; then
          export "$key=$val"
        fi
        ;;
    esac
  done < "$f"
}

load_env_file "${KHAYAL_ENV_FILE:-$HOME/.config/khayal/env}"
load_env_file "$HOME/.uta/secrets.env"

LOCAL_MODE=0
if [[ "${1:-}" == "--local" ]]; then
  LOCAL_MODE=1
  shift
fi

TOOLS_DIR="${KHAYAL_GPU_TOOLS:-\$HOME/tools}"
BLENDER_PORT="${KHAYAL_BLENDER_PORT:-9876}"

if [[ "$LOCAL_MODE" -eq 1 || "${KHAYAL_GPU_HOST:-}" == "local" || "${KHAYAL_GPU_HOST:-}" == "localhost" ]]; then
  LOCAL_TOOLS="${KHAYAL_GPU_TOOLS:-$HOME/tools}"
  LOCAL_TOOLS="${LOCAL_TOOLS/#\$HOME/$HOME}"
  LOCAL_TOOLS="${LOCAL_TOOLS/#\~/$HOME}"
  exec env BLENDER_PORT="$BLENDER_PORT" \
    "$LOCAL_TOOLS/mcp-for-blender/.venv/bin/python3" \
    "$LOCAL_TOOLS/mcp-for-blender/main.py" "$@"
fi

if [[ -z "${KHAYAL_GPU_HOST:-}" ]]; then
  cat >&2 <<'EOF'
[hayula-khayal] Error: KHAYAL_GPU_HOST is not set.
Configure your GPU render node SSH alias or user@host in ~/.config/khayal/env:
  mkdir -p ~/.config/khayal
  echo 'KHAYAL_GPU_HOST="my-gpu-node"' > ~/.config/khayal/env
  chmod 600 ~/.config/khayal/env
Or run with --local if you are executing directly on the GPU render node.
EOF
  exit 1
fi

REMOTE_CMD="BLENDER_PORT=${BLENDER_PORT} ${TOOLS_DIR}/mcp-for-blender/.venv/bin/python3 ${TOOLS_DIR}/mcp-for-blender/main.py"
exec ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=30 "$KHAYAL_GPU_HOST" "$REMOTE_CMD"
