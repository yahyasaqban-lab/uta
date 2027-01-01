#!/usr/bin/env python3
"""Hayula Khayal — Hardened resident Blender MCP session keeper.

Run inside Blender on the GPU render node:
  blender --background --python scripts/blender-mcp-session.py

Environment variables:
  KHAYAL_BLENDER_ADDON   Blender addon module name (default: addon)
  KHAYAL_BLENDER_PORT    Expected MCP addon TCP port (default: 9876)
  KHAYAL_BLENDER_PIDFILE PID file path (default: /tmp/khayal-blender-mcp.pid)
"""

from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path


def main() -> int:
    try:
        import bpy  # type: ignore
    except ImportError:
        print("Error: run this script inside Blender: blender --python scripts/blender-mcp-session.py", file=sys.stderr)
        return 1

    addon_mod = os.environ.get("KHAYAL_BLENDER_ADDON", "addon")
    port = os.environ.get("KHAYAL_BLENDER_PORT", "9876")
    pidfile = Path(os.environ.get("KHAYAL_BLENDER_PIDFILE", "/tmp/khayal-blender-mcp.pid"))

    running = True

    def _stop(signum, _frame):
        nonlocal running
        print(f"[khayal-blender] Received signal {signum}, shutting down cleanly...", flush=True)
        running = False

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    try:
        pidfile.write_text(str(os.getpid()), encoding="utf-8")
    except Exception as exc:
        print(f"[khayal-blender] Warning: could not write PID file {pidfile}: {exc}", flush=True)

    try:
        bpy.ops.preferences.addon_enable(module=addon_mod)
        print(f"[khayal-blender] Enabled addon '{addon_mod}' (expected port :{port}, pid={os.getpid()})", flush=True)
    except Exception as exc:
        print(f"[khayal-blender] Failed to enable addon '{addon_mod}': {exc}", file=sys.stderr, flush=True)
        return 2

    # Start the MCP server operator if exposed by the addon
    for attr in ("blendermcp_start_server", "mcp_start_server"):
        op = getattr(getattr(bpy.ops, "blendermcp", None), attr, None)
        if op is not None:
            try:
                op()
                print(f"[khayal-blender] Started operator blendermcp.{attr}", flush=True)
                break
            except Exception as exc:
                print(f"[khayal-blender] Note: operator {attr} returned: {exc}", flush=True)

    try:
        while running:
            time.sleep(2)
    finally:
        try:
            if pidfile.exists() and pidfile.read_text(encoding="utf-8").strip() == str(os.getpid()):
                pidfile.unlink()
        except Exception:
            pass
        print("[khayal-blender] Session stopped.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
