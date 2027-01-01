#!/usr/bin/env bash
# ============================================================================
# Hayula Khayal — GPU Render Node User-Space Installer (No Sudo)
#
# Installs the 3D anime film pipeline tools into isolated venvs under ~/tools.
# Designed for Linux GPU workstations (e.g. RTX 3090 24 GB, Blender 5.x, Py 3.14).
#
# Usage:
#   bash scripts/install-gpu-node.sh
#   bash scripts/install-gpu-node.sh --only Practical-RIFE,kimodo,mcp-for-blender
#   bash scripts/install-gpu-node.sh --tools-dir /mnt/fast/tools --dry-run
# ============================================================================
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOLS="${KHAYAL_GPU_TOOLS:-$HOME/tools}"
TORCH_INDEX="${KHAYAL_TORCH_INDEX:-https://download.pytorch.org/whl/cu132}"
ONLY_FILTER=""
DRY_RUN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tools-dir)
      TOOLS="$2"; shift 2 ;;
    --torch-index)
      TORCH_INDEX="$2"; shift 2 ;;
    --only)
      ONLY_FILTER="$2"; shift 2 ;;
    --dry-run)
      DRY_RUN=1; shift ;;
    -h|--help)
      sed -n '2,12p' "$0"; exit 0 ;;
    *)
      echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

should_install() {
  local name="$1"
  [[ -z "$ONLY_FILTER" ]] && return 0
  [[ ",$ONLY_FILTER," == *",$name,"* ]]
}

run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "  [dry-run] $*"
    return 0
  fi
  "$@"
}

clone_or_update() {
  local url="$1" dir="$2"
  if [[ -d "$dir/.git" ]]; then
    echo "  • Updating $dir"
    run_cmd git -C "$dir" pull --ff-only || true
  else
    echo "  • Cloning $dir"
    run_cmd git clone --depth 1 "$url" "$dir"
  fi
}

ensure_venv() {
  local dir="$1"
  if [[ ! -x "$dir/.venv/bin/python3" ]]; then
    run_cmd python3 -m venv "$dir/.venv"
  fi
  run_cmd "$dir/.venv/bin/pip" install -q --upgrade pip
}

# Resilient per-package install (avoids whole-batch rollback on Python 3.14)
pip_install_each() {
  local pip_bin="$1"; shift
  local pkg
  for pkg in "$@"; do
    run_cmd "$pip_bin" install -q "$pkg" || echo "  ⚠ skipped incompatible wheel: $pkg"
  done
}

detect_blender_mm() {
  if command -v blender >/dev/null 2>&1; then
    blender --version 2>/dev/null | awk 'NR==1 && $2 ~ /^[0-9]+\.[0-9]+/ { split($2, a, "."); print a[1] "." a[2]; exit }'
  fi
}

echo "🐉 Hayula Khayal — GPU Render Node Installer"
echo "   Tools dir:   $TOOLS"
echo "   PyTorch idx: $TORCH_INDEX"
[[ "$DRY_RUN" -eq 1 ]] && echo "   Mode:        DRY RUN"

if command -v nvidia-smi >/dev/null 2>&1; then
  nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv,noheader 2>/dev/null | sed 's/^/   GPU:         /'
else
  echo "   ⚠ nvidia-smi not found (continuing anyway)"
fi
df -h "$HOME" | awk 'NR==2 {print "   Disk free:   " $4 " (" $5 " used)"}'
echo ""

run_cmd mkdir -p "$TOOLS"
[[ "$DRY_RUN" -eq 0 ]] && cd "$TOOLS"

# Make user-installed cmake reachable even when pip build isolation strips PATH
export PATH="$HOME/.local/bin:$PATH"
if ! command -v cmake >/dev/null 2>&1; then
  echo "▸ Installing user-space cmake..."
  run_cmd pip3 install --user --break-system-packages cmake
fi

# Load nvm if present
export NVM_DIR="$HOME/.nvm"
[[ -s "$NVM_DIR/nvm.sh" ]] && . "$NVM_DIR/nvm.sh"

# --- 1. Practical-RIFE (frame interpolation) ---
if should_install "Practical-RIFE"; then
  echo "▸ [1/11] Practical-RIFE"
  clone_or_update "https://github.com/hzwer/Practical-RIFE" "$TOOLS/Practical-RIFE"
  ensure_venv "$TOOLS/Practical-RIFE"
  run_cmd "$TOOLS/Practical-RIFE/.venv/bin/pip" install -q torch torchvision --index-url "$TORCH_INDEX"
  pip_install_each "$TOOLS/Practical-RIFE/.venv/bin/pip" "opencv-python" "numpy>=1.24,<2.3" "tqdm"
fi

# --- 2. TRELLIS.2 (3D asset generation) ---
if should_install "TRELLIS.2"; then
  echo "▸ [2/11] TRELLIS.2"
  clone_or_update "https://github.com/microsoft/TRELLIS.2" "$TOOLS/TRELLIS.2"
  ensure_venv "$TOOLS/TRELLIS.2"
  run_cmd "$TOOLS/TRELLIS.2/.venv/bin/pip" install -q torch torchvision --index-url "$TORCH_INDEX"
  echo "  ℹ Note: full mesh baking needs o-voxel submodule + cumesh/flex_gemm CUDA exts (see docs/PIPELINE.md)."
fi

# --- 3. Kimodo (motion synthesis) — patched for PyTorch 2.16+ ---
if should_install "kimodo"; then
  echo "▸ [3/11] Kimodo"
  clone_or_update "https://github.com/nv-tlabs/kimodo" "$TOOLS/kimodo"
  ensure_venv "$TOOLS/kimodo"
  run_cmd "$TOOLS/kimodo/.venv/bin/pip" install -q --no-build-isolation -e "$TOOLS/kimodo"
  if [[ "$DRY_RUN" -eq 0 ]]; then
    if [[ -f "$SCRIPT_DIR/kimodo-torch216.patch" ]]; then
      git -C "$TOOLS/kimodo" apply --check "$SCRIPT_DIR/kimodo-torch216.patch" 2>/dev/null \
        && git -C "$TOOLS/kimodo" apply "$SCRIPT_DIR/kimodo-torch216.patch" || true
    fi
    python3 - "$TOOLS/kimodo/kimodo/skeleton/kinematics.py" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
if p.is_file():
    txt = p.read_text(encoding="utf-8")
    if "@torch.jit.script" in txt:
        p.write_text(txt.replace("@torch.jit.script\n", ""), encoding="utf-8")
        print("  ✓ Patched @torch.jit.script out of kinematics.py")
PY
  fi
fi

# --- 4. FlowHMR (camera + human motion from video) ---
if should_install "flowhmr"; then
  echo "▸ [4/11] FlowHMR"
  clone_or_update "https://github.com/flowhmr/flowhmr" "$TOOLS/flowhmr"
  ensure_venv "$TOOLS/flowhmr"
  run_cmd "$TOOLS/flowhmr/.venv/bin/pip" install -q torch torchvision --index-url "$TORCH_INDEX"
  pip_install_each "$TOOLS/flowhmr/.venv/bin/pip" \
    "accelerate" "torchdiffeq" "numpy>=1.24,<2.0" "scipy" "transforms3d" \
    "einops" "opencv-python" "matplotlib" "PyYAML"
fi

# --- 5. GPT-SoVITS (voice cloning / TTS) ---
if should_install "GPT-SoVITS"; then
  echo "▸ [5/11] GPT-SoVITS"
  clone_or_update "https://github.com/RVC-Boss/GPT-SoVITS" "$TOOLS/GPT-SoVITS"
  ensure_venv "$TOOLS/GPT-SoVITS"
  run_cmd "$TOOLS/GPT-SoVITS/.venv/bin/pip" install -q torch torchvision torchaudio --index-url "$TORCH_INDEX"
  pip_install_each "$TOOLS/GPT-SoVITS/.venv/bin/pip" \
    "pillow>=10,<12" "scipy" "tensorboard" "librosa==0.10.2" "numba" \
    "pytorch-lightning>=2.4" "ffmpeg-python" "tqdm" \
    "funasr" "pypinyin" "g2p_en" "modelscope" "sentencepiece" \
    "transformers>=4.51,<5" "peft>=0.14,<0.18" "chardet" "PyYAML" "psutil" "cn2an"
  echo "  ℹ Note: gradio<5 is skipped on Py 3.14; use api_v2.py or CLI inference."
fi

# --- 6. SkinTokens (character skinning tokens) ---
if should_install "SkinTokens"; then
  echo "▸ [6/11] SkinTokens"
  clone_or_update "https://github.com/VAST-AI-Research/SkinTokens" "$TOOLS/SkinTokens"
  ensure_venv "$TOOLS/SkinTokens"
  pip_install_each "$TOOLS/SkinTokens/.venv/bin/pip" "transformers>=4.57.0" "diffusers>=0.35.0"
fi

# --- 7. ViMax (agentic video orchestration) ---
if should_install "ViMax"; then
  echo "▸ [7/11] ViMax"
  clone_or_update "https://github.com/HKUDS/ViMax" "$TOOLS/ViMax"
  ensure_venv "$TOOLS/ViMax"
  run_cmd "$TOOLS/ViMax/.venv/bin/pip" install -q -e "$TOOLS/ViMax[mcp]"
fi

# --- 8. OpenMontage (montage assembly) ---
if should_install "OpenMontage"; then
  echo "▸ [8/11] OpenMontage"
  clone_or_update "https://github.com/OpenMontageInc/OpenMontage" "$TOOLS/OpenMontage"
  ensure_venv "$TOOLS/OpenMontage"
  if [[ "$DRY_RUN" -eq 0 && -f "$TOOLS/OpenMontage/requirements.txt" ]]; then
    while IFS= read -r req || [[ -n "$req" ]]; do
      req="${req%%#*}"
      req="${req#"${req%%[![:space:]]*}"}"
      [[ -z "$req" ]] && continue
      "$TOOLS/OpenMontage/.venv/bin/pip" install -q "$req" || echo "  ⚠ skipped OpenMontage dep: $req"
    done < "$TOOLS/OpenMontage/requirements.txt"
  elif [[ "$DRY_RUN" -eq 1 ]]; then
    echo "  [dry-run] install OpenMontage requirements per-package"
  fi
fi

# --- 9. Rhubarb Lip Sync (core CLI only, no Java/Spine) ---
if should_install "rhubarb-lip-sync"; then
  echo "▸ [9/11] Rhubarb Lip Sync"
  clone_or_update "https://github.com/DanielSWolf/rhubarb-lip-sync" "$TOOLS/rhubarb-lip-sync"
  run_cmd cmake -D "CMAKE_C_COMPILER=gcc" -D "CMAKE_CXX_COMPILER=g++" -D "CMAKE_BUILD_TYPE=Release" \
    -S "$TOOLS/rhubarb-lip-sync/rhubarb" \
    -B "$TOOLS/rhubarb-lip-sync/cli-build/rhubarb" \
    -D "RHUBARB_ARTIFACT_DIR=$TOOLS/rhubarb-lip-sync/cli-build/rhubarb"
  run_cmd cmake --build "$TOOLS/rhubarb-lip-sync/cli-build/rhubarb" -j4
fi

# --- 10. ACE-Music-V1-Flash (music generation AppImage) ---
if should_install "ace"; then
  echo "▸ [10/11] ACE-Music-V1-Flash"
  run_cmd mkdir -p "$TOOLS/ace"
  if [[ ! -f "$TOOLS/ace/ACE.AppImage" || "$DRY_RUN" -eq 1 ]]; then
    run_cmd curl -fsSL -o "$TOOLS/ace/ACE.AppImage" \
      "https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/latest/download/ACE-Music-Linux-x86_64.AppImage"
    run_cmd chmod +x "$TOOLS/ace/ACE.AppImage"
  fi
fi

# --- 11. mcp-for-blender (Blender MCP server + addon) ---
if should_install "mcp-for-blender"; then
  echo "▸ [11/11] mcp-for-blender"
  clone_or_update "https://github.com/ahujasid/mcp-for-blender" "$TOOLS/mcp-for-blender"
  ensure_venv "$TOOLS/mcp-for-blender"
  run_cmd "$TOOLS/mcp-for-blender/.venv/bin/pip" install -q -e "$TOOLS/mcp-for-blender"
  BL_VER="$(detect_blender_mm)"
  BL_VER="${BL_VER:-5.0}"
  ADDON_DIR="$HOME/.config/blender/$BL_VER/scripts/addons"
  run_cmd mkdir -p "$ADDON_DIR"
  run_cmd cp "$TOOLS/mcp-for-blender/addon.py" "$ADDON_DIR/addon.py"
  echo "  ✓ Copied Blender MCP addon to $ADDON_DIR/addon.py"
fi

echo ""
echo "=== Hayula Khayal GPU node install complete ==="
echo "Next on your orchestrator:"
echo "  1. Configure ~/.config/khayal/env with KHAYAL_GPU_HOST=<ssh-alias>"
echo "  2. Register MCP bridge in Uta: uta \"mcp_add('khayal-blender', '/path/to/mcp-blender-bridge.sh')\""
echo "  3. Run health check: python3 scripts/khayal_runner.py doctor"
