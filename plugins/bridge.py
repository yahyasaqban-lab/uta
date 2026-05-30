"""
Uta Native Plugin Bridge — calls uta-plugin CLI from Python.

Usage:
    from plugins.bridge import PluginBridge
    pb = PluginBridge()
    pb.list_plugins()    # List all loaded plugins
    pb.list_tools()      # List all available tools
    pb.call("hello", "greet", {"name": "Yahya"})
"""
import json
import subprocess
import shutil
from pathlib import Path


class PluginBridge:
    """Bridge between Uta (Python) and the native plugin system (Rust)."""

    def __init__(self, binary: str | None = None):
        self.binary = binary or shutil.which("uta-plugin") or str(
            Path(__file__).parent.parent / "uta-plugin" / "target" / "release" / "uta-plugin"
        )

    def _run(self, *args: str) -> dict:
        """Run uta-plugin CLI and return parsed output."""
        try:
            r = subprocess.run(
                [self.binary, *args],
                capture_output=True, text=True, timeout=30,
            )
            if r.returncode != 0:
                return {"ok": False, "error": r.stderr.strip() or r.stdout.strip()}
            return {"ok": True, "output": r.stdout.strip()}
        except FileNotFoundError:
            return {"ok": False, "error": "uta-plugin not found. Build with: cd plugins && make"}
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "Plugin call timed out"}

    def list_plugins(self) -> dict:
        """List all loaded plugins."""
        return self._run("list")

    def list_tools(self) -> dict:
        """List all available tools."""
        return self._run("tools")

    def call(self, plugin: str, tool: str, args: dict | None = None) -> dict:
        """Call a plugin tool with JSON arguments."""
        json_args = json.dumps(args or {})
        result = self._run("call", plugin, tool, json_args)
        if result.get("ok") and result.get("output"):
            try:
                result["data"] = json.loads(result["output"])
            except json.JSONDecodeError:
                result["data"] = result["output"]
        return result
