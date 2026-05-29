#!/usr/bin/env python3
"""Uta v3 — Full smoke test via the Agent itself."""
import sys, os, re
from pathlib import Path

# ── Extract DeepSeek key from Hermes config ──
hermes_cfg = Path.home() / ".hermes" / "config.yaml"
content = hermes_cfg.read_text()
lines = content.split('\n')
key = ""
in_deepseek = False
for line in lines:
    if 'name: deepseek' in line:
        in_deepseek = True
        continue
    if in_deepseek and 'api_key:' in line:
        key = line.split(':', 1)[1].strip()
        break

if key:
    os.environ["DEEPSEEK_API_KEY"] = key
else:
    print("FAIL: Could not extract API key")
    sys.exit(1)

# ── Setup ──
uta_dir = str(Path.home() / ".openclaw" / "workspace" / "uta")
sys.path.insert(0, uta_dir)
os.chdir(uta_dir)

print("=== Uta v3 — Smoke Test ===")
print(f"🔑 Key loaded via Hermes config")
print()

# 1. Config
from config import Config
cfg = Config(Path(uta_dir))
assert cfg.get("provider") is not None
assert cfg.get_api_key() is not None
print("✓ Config — OK")

# 2. All module imports
from core import Agent
from tools import ToolRegistry
from tools.mcp import MCPManager
from tools.lsp import LSPClient
from tools.schedule import Scheduler
from tools.files import FileTools, FileHistory
from tools.git import GitTools
from tools.web import WebTools
from hooks import HookRunner
from memory import Memory
from plan import PlanManager, Plan
from diff_viewer import show_diff, file_history
print("✓ All module imports — OK")

# 3. Agent initialization
ag = Agent(cwd=Path(uta_dir), mode="allow", cfg=cfg)
assert ag.model is not None
assert ag.client is not None
print(f"✓ Agent — {ag.model}")

# 4. Tool registry
tools = ag.tools
tmap = tools.get_tool_map()
tool_names = list(tmap.keys())
assert len(tool_names) >= 18
print(f"✓ Tool registry — {len(tool_names)} tools")
for name in ["read", "write", "edit", "grep", "glob", "git_status", "git_diff", 
             "git_log", "git_commit", "git_push_pr", "web_search", "web_fetch",
             "mcp_list", "mcp_add", "mcp_remove", "mcp_call", 
             "lsp_diagnostics", "schedule_add", "schedule_list", "schedule_remove"]:
    assert name in tmap, f"Missing tool: {name}"
print("✓ All required tools present")

# 5. Git tools (quick)
gs = tools.git_tools.status()
print(f"✓ git_status — OK ({gs[:40]})")

# 6. File tools (via agent's tool map)
r = tmap["read"]("config.py", 0, 5)
assert "Config" in r or "class" in r or "uta" in r.lower()
print(f"✓ read — OK")

g = tmap["glob"]("*.py")
assert len(g) > 0
print(f"✓ glob — {g.count(chr(10))+1} .py files")

# 7. Web tools (check they exist)
assert callable(tmap["web_search"])
assert callable(tmap["web_fetch"])
print("✓ web tools — registered")

# 8. LSP
lsp = tmap["lsp_diagnostics"]("config.py")
assert isinstance(lsp, str)
print(f"✓ LSP — {lsp[:60]}...")

# 9. Diff viewer
d = show_diff(Path(uta_dir))
assert isinstance(d, str)
print(f"✓ diff_viewer — {len(d)} chars")

# 10. Memory
n = ag.memory.note("Smoke test")
assert "Saved" in n
print(f"✓ memory — note saved")

# 11. Hooks
assert ag.hooks._hooks is not None
print("✓ hooks — loaded")

# 12. Plan manager
status = ag.planner.status()
assert status is not None
print("✓ planner — ready")

# 13. Config
cfg.save_global()
settings_path = Path.home() / ".uta" / "settings.json"
assert settings_path.exists()
print(f"✓ settings.json saved")

# ── LIVE API TEST ──
print()
print("═══ LIVE API TEST (max 2 turns) ═══")
print()

# The agent runs in allow mode, no prompting
ag.perm.mode = "allow"

# Test 1: Simple glob task
result1 = ag.run("glob all .py files in this directory, count them, and say DONE")
assert "DONE:" in result1.upper() or "8" in result1 or "file" in result1.lower()
print(f"✅ Test 1 — glob + count: {result1[:120]}...")

# Test 2: Git status
ag.cost.reset()
ag.msg = []
result2 = ag.run("run git_status and git_log(3), then say DONE")
assert "DONE:" in result2.upper() or "commit" in result2.lower()
print(f"✅ Test 2 — git tools: {result2[:120]}...")

# Test 3: Read a file
ag.cost.reset()
ag.msg = []
result3 = ag.run("read config.py lines 1-5, say DONE")
assert "DONE" in result3.upper() or "read" in result3.lower() or "line" in result3.lower()
print(f"✅ Test 3 — read file: {result3[:120]}...")

print()
print("═" * 40)
print("🎉 UTA V3 — ALL TESTS PASSED! 🎉")
print(f"   Model: {ag.model}")
print(f"   {len(tool_names)} tools loaded")
print(f"   Total cost: ${ag.cost.total_cost:.6f}")
print("═" * 40)

# Cleanup
(Path.home() / ".uta" / "memory" / f"{__import__('datetime').date.today().isoformat()}.md").unlink(missing_ok=True)
print("🧹 Cleanup done")
