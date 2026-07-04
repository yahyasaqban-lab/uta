#!/usr/bin/env python3
"""
Hayula Skills MCP Server — يربط Hayula Skills مع UTA عبر MCP Protocol
الـ 4 مهارات: Security Audit, Exploit PoC, Code Review, Arabic
يعمل كـ stdin/stdout MCP server قياسي
"""
import json
import sys
import subprocess
import os
import urllib.request

# ----- Configuration -----
HAYULA_GATEWAY = os.environ.get("HAYULA_GATEWAY", "http://localhost:3456/v1")
SAIF_API = os.environ.get("SAIF_API", "http://localhost:8443/v1/completions")
MODEL = os.environ.get("HAYULA_MODEL", "BinSaqban/Averroes-Q-Instruct")

def ask_gateway(prompt, system_prompt=None, max_tokens=2048):
    """Send prompt to Hayula Gateway (OpenAI-compatible)"""
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    
    data = json.dumps({
        "model": MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.3,
    }).encode()
    
    try:
        req = urllib.request.Request(
            f"{HAYULA_GATEWAY}/chat/completions",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read())
            return result["choices"][0]["message"]["content"]
    except Exception as e:
        return f"⚠️ Error contacting Hayula Gateway: {e}"

# ----- Tool Implementations -----

def security_audit(code: str, language: str = "auto") -> dict:
    """🔍 Security Audit: تحليل أمني للكود"""
    system = """You are a security code audit expert. Analyze the code for:
1. Injection vulnerabilities (SQL, XSS, Command, LDAP)
2. Authentication/Authorization flaws
3. Sensitive data exposure
4. Security misconfigurations
5. Known vulnerable patterns (CVEs)
Output in clear sections: VULNERABILITY | SEVERITY | LINE | FIX"""
    
    prompt = f"Language: {language}\n\n```\n{code}\n```\n\nPerform a security audit. List every vulnerability with severity."
    result = ask_gateway(prompt, system)
    return {"tool": "security_audit", "language": language, "findings": result}

def exploit_poc(vulnerability: str, context: str = "") -> dict:
    """💥 Exploit PoC: توليد برهان استغلال للثغرات"""
    system = """You are an exploit development expert. Generate proof-of-concept exploits that are:
1. Educational — show how the vulnerability works
2. Minimal — only what's needed to demonstrate
3. Safe — no actual damage, just PoC
4. Well-documented with comments explaining each step"""
    
    prompt = f"Vulnerability: {vulnerability}\nContext: {context}\n\nGenerate a proof-of-concept exploit."
    result = ask_gateway(prompt, system)
    return {"tool": "exploit_poc", "vulnerability": vulnerability, "poc": result}

def code_review(code: str, language: str = "auto", focus: str = "general") -> dict:
    """📝 Code Review: مراجعة كود شاملة"""
    system = f"""You are a senior code reviewer. Focus on:
1. Code quality & best practices
2. Performance issues
3. Security concerns
4. Maintainability
5. Edge cases & error handling
Review focus: {focus}

Output format:
- 🟢 GOOD: what's done well
- 🟡 WARN: potential issues
- 🔴 CRITICAL: must-fix bugs
- 💡 SUGGEST: improvements"""
    
    prompt = f"Language: {language}\n\n```\n{code}\n```\n\nReview this code thoroughly."
    result = ask_gateway(prompt, system)
    return {"tool": "code_review", "language": language, "focus": focus, "review": result}

def arabic(text: str, mode: str = "translate") -> dict:
    """🌐 Arabic: خدمات اللغة العربية (ترجمة، شرح، كتابة)"""
    modes = {
        "translate": "Translate the following text between Arabic and English naturally",
        "explain": "Explain this technical concept in Arabic with clear terminology",
        "write": "Write professional Arabic content",
        "summarize": "Summarize this text in Arabic",
    }
    system = modes.get(mode, modes["translate"])
    
    prompt = f"Mode: {mode}\n\n{text}\n\nProcess this text according to the mode above."
    result = ask_gateway(prompt, system)
    return {"tool": "arabic", "mode": mode, "result": result}

# ----- MCP Protocol Implementation -----

TOOLS = {
    "hayula_security_audit": {
        "description": "🔍 Security Audit — تحليل أمني متقدم للكود، يكشف الثغرات مثل SQLi, XSS, RCE",
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "الكود المراد تحليله"},
                "language": {"type": "string", "description": "لغة البرمجة (auto, python, javascript, etc)", "default": "auto"}
            },
            "required": ["code"]
        },
        "handler": lambda args: security_audit(args["code"], args.get("language", "auto"))
    },
    "hayula_exploit_poc": {
        "description": "💥 Exploit PoC — توليد Proof-of-Concept للثغرات الأمنية لأغراض تعليمية",
        "input_schema": {
            "type": "object",
            "properties": {
                "vulnerability": {"type": "string", "description": "نوع الثغرة (مثال: SQL injection, XSS, RCE)"},
                "context": {"type": "string", "description": "سياق إضافي للتطبيق المستهدف"}
            },
            "required": ["vulnerability"]
        },
        "handler": lambda args: exploit_poc(args["vulnerability"], args.get("context", ""))
    },
    "hayula_code_review": {
        "description": "📝 Code Review — مراجعة كود احترافية مع تصنيف (أخضر/أصفر/أحمر/اقتراح)",
        "input_schema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "الكود للمراجعة"},
                "language": {"type": "string", "description": "لغة البرمجة"},
                "focus": {"type": "string", "description": "مجال التركيز (general, security, performance, style)"}
            },
            "required": ["code"]
        },
        "handler": lambda args: code_review(args["code"], args.get("language", "auto"), args.get("focus", "general"))
    },
    "hayula_arabic": {
        "description": "🌐 Arabic — خدمات اللغة العربية: ترجمة، شرح تقني، كتابة محتوى، تلخيص",
        "input_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "النص المراد معالجته"},
                "mode": {"type": "string", "description": "الوضع: translate, explain, write, summarize", "enum": ["translate", "explain", "write", "summarize"]}
            },
            "required": ["text"]
        },
        "handler": lambda args: arabic(args["text"], args.get("mode", "translate"))
    }
}

def send_message(msg):
    """Send JSON message over stdout (MCP protocol)"""
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()

def handle_request(request):
    """Handle MCP request"""
    req_id = request.get("id")
    method = request.get("method")
    params = request.get("params", {})
    
    if method == "initialize":
        send_message({
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {
                    "tools": {}
                },
                "serverInfo": {
                    "name": "hayula-skills",
                    "version": "1.0.0"
                }
            }
        })
    elif method == "notifications/initialized":
        pass  # No response needed
    elif method == "tools/list":
        tool_list = []
        for name, info in TOOLS.items():
            tool_list.append({
                "name": name,
                "description": info["description"],
                "inputSchema": info["input_schema"]
            })
        send_message({
            "id": req_id,
            "result": {"tools": tool_list}
        })
    elif method == "tools/call":
        tool_name = params.get("name")
        tool_args = params.get("arguments", {})
        
        if tool_name in TOOLS:
            try:
                result = TOOLS[tool_name]["handler"](tool_args)
                send_message({
                    "id": req_id,
                    "result": {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(result, ensure_ascii=False, indent=2)
                            }
                        ]
                    }
                })
            except Exception as e:
                send_message({
                    "id": req_id,
                    "result": {
                        "isError": True,
                        "content": [{"type": "text", "text": f"Error: {e}"}]
                    }
                })
        else:
            send_message({
                "id": req_id,
                "result": {
                    "isError": True,
                    "content": [{"type": "text", "text": f"Unknown tool: {tool_name}"}]
                }
            })
    else:
        send_message({
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"}
        })

# ----- Main Loop -----
def main():
    """Run MCP server — reads JSON-RPC from stdin, writes to stdout"""
    send_message({
        "jsonrpc": "2.0",
        "method": "log",
        "params": {"message": "🐉 Hayula Skills MCP Server started"}
    })
    
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
            handle_request(request)
        except json.JSONDecodeError:
            continue
        except Exception as e:
            send_message({
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {e}"}
            })

if __name__ == "__main__":
    main()
