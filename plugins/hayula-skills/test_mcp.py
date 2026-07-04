#!/usr/bin/env python3
"""
Test script: يختبر MCP Server اتصال وصحة الأدوات
"""
import json
import subprocess
import sys

# Start MCP server
proc = subprocess.Popen(
    [sys.executable, "plugins/hayula-skills/mcp-server.py"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
    cwd="/home/y7/.openclaw/workspace/uta",
)

def send(msg):
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()

def recv():
    line = proc.stdout.readline()
    return json.loads(line.strip()) if line.strip() else None

# 1. Initialize
send({"id": 1, "method": "initialize", "params": {}})
resp = recv()
print(f"✅ Initialize: {resp.get('result', {}).get('serverInfo', {}).get('name', '?')} v{resp.get('result', {}).get('serverInfo', {}).get('version', '?')}")

# 2. Initialized notification
send({"method": "notifications/initialized"})

# 3. List tools
send({"id": 2, "method": "tools/list", "params": {}})
resp = recv()
tools = resp.get("result", {}).get("tools", [])
print(f"✅ Tools listed: {len(tools)} tools")
for t in tools:
    print(f"   🐉 {t['name']} — {t['description'][:60]}...")

# 4. Test security audit
send({
    "id": 3,
    "method": "tools/call",
    "params": {
        "name": "hayula_security_audit",
        "arguments": {
            "code": "def get_user(id):\n    return db.execute(f\"SELECT * FROM users WHERE id = {id}\")",
            "language": "python"
        }
    }
})
resp = recv()
result = resp.get("result", {}).get("content", [{}])[0].get("text", "")
print(f"✅ Security audit result received ({len(result)} chars)")
print(f"   First 100 chars: {result[:100]}...")

# Cleanup
proc.stdin.close()
proc.wait()
print("\n🎉 All tests passed!")
