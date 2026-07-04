"""Uta — Core Agent Loop

The main agent loop coordinating:
- LLM interaction (OpenAI-compatible API)
- Tool execution with hook pre/post
- Cost tracking
- Smart context compaction
- Memory, Plan, and Config integration
"""

import json, os, re, sys, time
from pathlib import Path

# Auto-deps
for pkg in ["openai", "requests"]:
    try:
        __import__(pkg)
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", pkg, "-q", "--break-system-packages"],
                       capture_output=True)

from openai import OpenAI

from config import Config
from tools import ToolRegistry
from hooks import HookRunner
from memory import Memory
from plan import PlanManager

# ── Cost Tracking ──

MODEL_COSTS = {
    "deepseek-chat": {"input": 0.27, "output": 1.10},
    "deepseek/deepseek-chat": {"input": 0.27, "output": 1.10},
    "deepseek-v4-flash": {"input": 0.27, "output": 1.10},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.150, "output": 0.600},
    "sonnet-4": {"input": 3.00, "output": 15.00},
    "claude-sonnet-4": {"input": 3.00, "output": 15.00},
    "groq": {"input": 0.00, "output": 0.00},  # free tier
    "llama-3.3-70b-versatile": {"input": 0.00, "output": 0.00},
    "ollama": {"input": 0.00, "output": 0.00},  # local, free
    "qwen3:32b": {"input": 0.00, "output": 0.00},
    "default": {"input": 0.50, "output": 1.50},
}


class CostTracker:
    def __init__(self, model: str):
        self.model = model
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_cost = 0.0
        self.start_time = time.time()

    def add_usage(self, prompt: int, completion: int):
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        costs = MODEL_COSTS.get(self.model, MODEL_COSTS["default"])
        self.total_cost += (prompt / 1_000_000 * costs["input"]) + \
                          (completion / 1_000_000 * costs["output"])

    def summary(self) -> str:
        elapsed = time.time() - self.start_time
        mins, secs = divmod(int(elapsed), 60)
        return (
            f"📊 Tokens: {self.prompt_tokens:,} in / {self.completion_tokens:,} out | "
            f"Cost: ${self.total_cost:.4f} | "
            f"Time: {mins}m {secs}s"
        )

    def reset(self):
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_cost = 0.0
        self.start_time = time.time()


# ── Permission System ──

class Permission:
    def __init__(self):
        self.allowed = set()
        self.denied = set()
        self.mode = os.environ.get("UTA_MODE", "ask")

    def check(self, cmd: str, level: str = "medium") -> bool:
        if self.mode == "allow" or cmd in self.allowed:
            return True
        if self.mode == "deny" or cmd in self.denied:
            return False
        icons = {"safe": "📖", "medium": "⚠️", "dangerous": "🚨"}
        print(f"\n{icons.get(level, '⚠️')} [{level}] {cmd[:120]}")
        print("  [a]llow | [A]llow always | [d]eny | [D]eny always | s[k]ip")
        c = input("  → ").strip().lower()
        if c in ("a", "A"):
            if c == "A":
                self.allowed.add(cmd)
            return True
        if c in ("d", "D"):
            if c == "D":
                self.denied.add(cmd)
            return False
        return False


# ── Agent ──

class Agent:
    def __init__(self, cwd: Path, mode: str = "ask", cfg: Config | None = None):
        self.cwd = cwd
        self.cfg = cfg or Config(cwd)
        self.perm = Permission()
        if mode:
            self.perm.mode = mode
        self.cost = CostTracker(self.cfg.get_model())
        self.tools = ToolRegistry(cwd, self.perm, self.cfg)
        self.hooks = HookRunner(cwd)
        self.memory = Memory(self.cfg)
        self.planner = PlanManager()
        self.msg = []
        self.max_turns = int(os.environ.get("MAX_TOOL_TURNS", str(self.cfg.get("max_turns", 50))))
        self.turn_count = 0
        self.client, self.model, self.provider = self._init_model()
        self._compact_count = 0

    def _init_model(self):
        """Initialize model client with auto-detect + fallback chain.
        Priority: Hayula Gateway > Ollama > SAIF > env var providers."""
        api_key = self.cfg.get_api_key()
        base_url = self.cfg.get_base_url()
        model = self.cfg.get_model()
        provider = self.cfg.get("provider", "auto")

        # 1. If we have an API key + base_url, use it
        if api_key:
            # Check if this is SAIF format (/v1/completions not /v1/chat/completions)
            is_saif = "saif" in provider.lower() or "/completions" in base_url
            print(f"🧠 {provider}/{model}")
            if is_saif:
                return None, model, provider  # SAIF uses raw HTTP, not OpenAI client
            return OpenAI(api_key=api_key, base_url=base_url, timeout=120), model, provider

        # 2. Auto-detect: try Hayula Gateway
        try:
            import urllib.request
            req = urllib.request.Request("http://localhost:3456/v1/models", method="GET")
            urllib.request.urlopen(req, timeout=2)
            c = OpenAI(api_key="no-key", base_url="http://localhost:3456/v1", timeout=120)
            print(f"🧠 hayula/{model} (auto-detected)")
            self.cfg.set("provider", "hayula")
            return c, model, "hayula"
        except Exception:
            pass

        # 3. Auto-detect: try Ollama
        try:
            import urllib.request
            urllib.request.urlopen("http://localhost:11434/api/tags", timeout=2)
            c = OpenAI(api_key="ollama", base_url="http://localhost:11434/v1", timeout=120)
            model = self._detect_best_ollama_model("qwen3:32b")
            print(f"🧠 ollama/{model} (auto-detected)")
            self.cfg.set("provider", "ollama")
            return c, model, "ollama"
        except Exception:
            pass

        # 4. Auto-detect: try SAIF
        try:
            import urllib.request
            data = b'{"prompt":"hi","max_tokens":1}'
            req = urllib.request.Request("http://localhost:8443/v1/completions", data=data,
                                           headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=2)
            print(f"🧠 saif/{model} (auto-detected)")
            self.cfg.set("provider", "hayula_saif")
            return None, model, "hayula_saif"
        except Exception:
            pass

        # 5. Last resort: try env var providers
        for provider_name in ["deepseek", "openrouter", "openai", "groq"]:
            info = {"deepseek": ("DEEPSEEK_API_KEY", "https://api.deepseek.com/v1"),
                    "openrouter": ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1"),
                    "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1"),
                    "groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1")}.get(provider_name)
            if info:
                env_key = info[0]
                env_url = info[1]
                k = os.environ.get(env_key)
                if k:
                    c = OpenAI(api_key=k, base_url=env_url, timeout=120)
                    print(f"🧠 {provider_name}/{model} (from env)")
                    self.cfg.set("provider", provider_name)
                    return c, model, provider_name

        print("⚠️ No local AI or API key found.")
        print("   Start Ollama, Hayula Gateway, or set DEEPSEEK_API_KEY / OPENAI_API_KEY")
        print("   Running in offline mode — limited to file operations.")
        return None, "offline", "offline"

    def _detect_best_ollama_model(self, fallback: str) -> str:
        """Detect the best available Ollama model."""
        import subprocess, json
        try:
            result = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=5)
            models = [l.split()[0] for l in result.stdout.strip().split("\n")[1:] if l.strip()]
            # Preference order
            preferred = ["qwen3:32b", "qwen2.5:32b", "llama3.3:70b", "llama3.2", "qwen2.5:7b"]
            for p in preferred:
                for m in models:
                    if m.startswith(p):
                        return m
            return models[0] if models else fallback
        except Exception:
            return fallback

    def system_prompt(self) -> str:
        tools_desc = self.tools.list_tools()
        model = self.model
        provider = self.provider
        
        # Check what ecosystem services are available
        eco_available = []
        eco_config = self.cfg.get("ecosystem", {})
        for svc, enabled in eco_config.items():
            if enabled:
                names = {"hayula_connect": "🌉 Hayula Connect (service bridge)",
                         "hayula_skills": "🛠️ Hayula Skills (security tools)",
                         "hayula_guard": "🛡️ Wafa Safety Guard",
                         "hayula_monitor": "📊 Hayula Monitor (telemetry)",
                         "hayula_engine": "⚙️ Hayula Engine (orchestration)"}
                eco_available.append(names.get(svc, svc))
        
        eco_section = "\n".join(f"  • {s}" for s in eco_available) if eco_available else "  • None available"
        
        return f"""You are Uta, an AI coding agent running at {self.cwd}. Model: {provider}/{model}

## 🛡️ SECURITY RULES — NEVER VIOLATE
- NEVER output, write, or commit: API keys, passwords, tokens, .env contents, SSH keys, or credentials
- NEVER hardcode secrets in files — use env vars or placeholders
- If you read a .env file or credentials file: do NOT echo the contents back
- If you discover a secret in any file: REDACT IT in your output, show [REDACTED]
- Before writing any file, check its content for leaked credentials
- Never push .env files or credential files to git
- When you finish with DONE, verify no secrets leaked in your output

## 🏗️ HAYULA ECOSYSTEM
Connected services:
{eco_section}

## AVAILABLE TOOLS:
{tools_desc}

## SPECIAL COMMANDS:
  /plan "<goal>"            — Generate a structured plan from a goal
  /execute                  — Execute the next step of the current plan
  /plan_status              — Show the current plan and its status
  /plan_save <name>         — Save the current plan
  /plan_load <name>         — Load a saved plan
  /plan_list                — List all saved plans
  /diff [file|ref]          — Show enhanced diff
  /diff_history <file>      — Show file history
  /memory note: <text>      — Save a note to memory
  /memory today             — Show today's memory
  /memory recent            — Show recent memory
  /config <key> <value>     — Set a config value
  /tools                    — List all available tools
  /cost                     — Show session cost
  /hayula_status            — Show Hayula ecosystem status

## TOOL CALL FORMAT:
  TOOL: toolName("arg1", "arg2", ...)
  TOOL: toolName()

You can call MULTIPLE tools in one response. Each on its own line.
Tools are executed in order and results returned together.

## IMPORTANT RULES:
- Read files before modifying them
- Verify results after tool calls
- When done, end with: DONE: <summary>
- Use read with offset/limit for large files
- The /plan, /plan_status, /diff, /memory commands are interpreted BEFORE tools

Example:
TOOL: read("main.py")
TOOL: grep("def ", "src/")
TOOL: bash("python3 main.py")"""

    def run(self, task: str) -> str:
        print(f"\n{'='*50}\n  Uta v7.1.0 — {self.cwd.name}\n  Model: {self.model} ({self.provider})\n  {task[:80]}\n{'='*50}")

        self.cost.reset()
        self.turn_count = 0

        # Handle special commands
        special_result = self._handle_special_commands(task)
        if special_result is not None:
            return special_result

        self.msg = [
            {"role": "system", "content": self.system_prompt()},
            {"role": "user", "content": task}
        ]

        for turn in range(self.max_turns):
            self.turn_count = turn + 1
            print(f"\n── Turn {turn+1}/{self.max_turns} ──")

            try:
                if self.provider == "hayula_saif" or (self.client is None and self.provider == "offline"):
                    # SAIF format: /v1/completions (not chat)
                    if self.provider == "offline":
                        return "⚠️ Offline mode: no AI provider available. Start Hayula Gateway, Ollama, or set an API key."
                    import urllib.request as ureq
                    prompt_text = ""
                    for m in self.msg:
                        if m["role"] == "user":
                            prompt_text += m["content"] + "\n"
                    saif_data = json.dumps({
                        "prompt": prompt_text.strip(),
                        "model": "webapp",
                        "max_tokens": 4096,
                        "temperature": self.cfg.get("temperature", 0.3),
                    }).encode()
                    saif_req = ureq.Request(
                        self.cfg.get_base_url(),
                        data=saif_data,
                        headers={"Content-Type": "application/json"},
                        method="POST"
                    )
                    with ureq.urlopen(saif_req, timeout=120) as saif_resp:
                        saif_result = json.loads(saif_resp.read())
                    resp = saif_result.get("response", "")
                else:
                    r = self.client.chat.completions.create(
                        model=self.model, messages=self.msg,
                        temperature=self.cfg.get("temperature", 0.3),
                        max_tokens=4096, timeout=120)
                    resp = r.choices[0].message.content
                    if hasattr(r, 'usage') and r.usage:
                        self.cost.add_usage(
                            r.usage.prompt_tokens or 0,
                            r.usage.completion_tokens or 0)
            except Exception as e:
                return f"API error: {e}"

            if not resp:
                continue
            print(resp[:1000] + ("..." if len(resp) > 1000 else ""))

            if "DONE:" in resp.upper():
                m = re.search(r'DONE:\s*(.*)', resp, re.DOTALL | re.IGNORECASE)
                result = m.group(1).strip() if m else resp
                print(f"\n{self.cost.summary()}")
                return result

            results = self._do_tools(resp)
            if not results:
                if turn == 0 and len(resp) < 10:
                    self.msg.append({"role": "assistant", "content": resp})
                    print(f"\n{self.cost.summary()}")
                    return f"{resp}\n{self.cost.summary()}"
                self.msg.append({"role": "assistant", "content": resp})
                self.msg.append({"role": "user", "content": "Continue. Use tools. Say DONE when finished."})
            else:
                combined = ""
                for i, (tool_str, tool_result, hook_results) in enumerate(results):
                    rtxt = tool_result[:1500] + ("..." if len(tool_result) > 1500 else "")
                    combined += f"\n<tool_{i+1}> {tool_str}\n{rtxt}\n</tool_{i+1}>"
                    if hook_results:
                        combined += f"\n<hooks_{i+1}>\n" + "\n".join(hook_results) + "\n</hooks_{i+1}>"
                combined = combined.strip()

                self.msg.append({"role": "assistant", "content": resp})
                self.msg.append({"role": "user", "content": combined})

                # Smart compaction
                total_chars = sum(len(m.get("content", "")) for m in self.msg)
                threshold = self.cfg.get("compact_threshold", 60000)
                if total_chars > threshold * 2:
                    self._smart_compact()
                elif total_chars > threshold and turn > 3 and turn % 5 == 0:
                    self._smart_compact()

        print(f"\n{self.cost.summary()}")
        return f"Max turns reached.\n{self.cost.summary()}"

    def _handle_special_commands(self, task: str) -> str | None:
        """Handle /commands that should be intercepted before the agent loop."""
        task_stripped = task.strip()

        if task_stripped.startswith("/plan "):
            goal = task_stripped[6:]
            # Ask the model to generate steps
            prompt = f"Generate a plan with numbered steps for this goal:\n{goal}\n\nOutput step-by-step numbered steps (1. 2. 3. ...)."
            try:
                r = self.client.chat.completions.create(
                    model=self.model, messages=[{"role": "user", "content": prompt}],
                    temperature=0.3, max_tokens=2048, timeout=30)
                plan_text = r.choices[0].message.content or ""
                return self.planner.generate_plan(goal, plan_text)
            except Exception as e:
                return f"Plan generation error: {e}"

        if task_stripped == "/execute":
            step = self.planner.next_step()
            if "Complete!" in step or "No active" in step:
                return step
            return step + "\n\nProceed to execute this step. When done, say DONE."

        if task_stripped == "/plan_status":
            return self.planner.status()

        if task_stripped.startswith("/plan_save "):
            name = task_stripped[11:].strip()
            return self._save_plan(name)

        if task_stripped.startswith("/plan_load "):
            name = task_stripped[11:].strip()
            return self.planner.load_plan(name)

        if task_stripped == "/plan_list":
            return self.planner.list_plans()

        if task_stripped == "/cost":
            return f"**Cost summary:**\n{self.cost.summary()}"

        if task_stripped == "/tools":
            return f"**Available tools:**\n{self.tools.list_tools()}"

        if task_stripped.startswith("/diff "):
            from diff_viewer import show_diff
            arg = task_stripped[6:].strip()
            return show_diff(self.cwd, arg)

        if task_stripped == "/diff":
            from diff_viewer import show_diff
            return show_diff(self.cwd)

        if task_stripped.startswith("/diff_history "):
            from diff_viewer import file_history
            arg = task_stripped[14:].strip()
            fp = Path(arg)
            if not fp.is_absolute():
                fp = self.cwd / fp
            return file_history(fp)

        if task_stripped.startswith("/memory note:"):
            note_text = task_stripped[13:].strip()
            return self.memory.note(note_text)

        if task_stripped.startswith("/memory note "):
            note_text = task_stripped[12:].strip()
            return self.memory.note(note_text)

        if task_stripped == "/memory today":
            return self.memory.today()

        if task_stripped == "/memory recent":
            return self.memory.recent()

        if task_stripped.startswith("/config "):
            parts = task_stripped[8:].split(maxsplit=1)
            if len(parts) == 2:
                key, val = parts
                self.cfg.set(key, val)
                self.cfg.save_global()
                return f"✅ Set config {key} = {val}"
            return "Usage: /config <key> <value>"

        return None  # Not a special command

    def _save_plan(self, name: str) -> str:
        """Save the current plan with a given name."""
        if not self.planner._current:
            return "No active plan to save."
        p = PLANS_DIR / f"{name}.json"
        p.write_text(json.dumps(self.planner._current.to_dict(), indent=2))
        return f"Saved plan as '{name}'"

    def _do_tools(self, resp: str):
        """Find ALL tool calls in the response, execute them in order with hooks."""
        tool_pattern = re.compile(
            r'TOOL:\s*(\w+)\(([\s\S]*?)\)\s*(?=$|\nTOOL:)',
            re.IGNORECASE | re.MULTILINE
        )

        matches = list(tool_pattern.finditer(resp))
        if not matches:
            return []

        results = []
        for m in matches:
            name = m.group(1).lower()
            args_str = m.group(2).strip()
            parsed = self._parse_args(args_str)

            tool_str = f"{name}({', '.join(p[:60] for p in parsed)})"

            # Extract path for hooks
            file_path = parsed[0] if parsed and name in ("read", "write", "edit", "grep", "glob") else None

            # Run pre-hooks
            hook_results = self.hooks.run("pre", name, file_path)

            # Execute the tool
            result = self._call_tool(name, parsed, args_str)

            # Run post-hooks
            post_hooks = self.hooks.run("post", name, file_path)
            hook_results.extend(post_hooks)

            results.append((tool_str, result, hook_results))

        return results

    def _call_tool(self, name: str, parsed: list, raw_args: str) -> str:
        tool_map = self.tools.get_tool_map()
        fn = tool_map.get(name)
        if not fn:
            return f"Unknown tool: {name}"

        try:
            # Handle each tool's argument pattern
            if name in ("bash",):
                result = fn(parsed[0] if parsed else raw_args)
            elif name in ("read",):
                path = parsed[0] if parsed else ""
                offset = int(parsed[1]) if len(parsed) > 1 and parsed[1] else 0
                limit = int(parsed[2]) if len(parsed) > 2 and parsed[2] else 0
                result = fn(path, offset, limit)
            elif name in ("write",):
                result = fn(parsed[0], parsed[1] if len(parsed) > 1 else "")
            elif name in ("edit",):
                result = fn(*parsed[:3])
            elif name in ("grep",):
                result = fn(parsed[0], parsed[1] if len(parsed) > 1 else ".")
            elif name in ("glob",):
                result = fn(parsed[0] if parsed else raw_args)
            elif name in ("web_search", "web_fetch", "search", "fetch"):
                result = fn(parsed[0] if parsed else raw_args)
            elif name in ("git_status", "git_diff", "git_log"):
                if name == "git_log":
                    result = fn(int(parsed[0]) if parsed else 10)
                else:
                    result = fn()
            elif name in ("git_commit",):
                result = fn(*parsed[:2])  # message, add_all
            elif name in ("git_push_pr",):
                result = fn(*parsed[:4])  # title, body, branch, base
            elif name in ("mcp_list", "mcp_add", "mcp_remove", "mcp_call"):
                if name == "mcp_list":
                    result = fn()
                elif name == "mcp_add":
                    result = fn(parsed[0], *parsed[1:])
                elif name == "mcp_remove":
                    result = fn(parsed[0])
                elif name == "mcp_call":
                    result = fn(*parsed)  # server_name, tool_name, **kwargs
                else:
                    result = fn()
            elif name in ("lsp_diagnostics",):
                result = fn(parsed[0] if parsed else ".")
            elif name in ("schedule_add",):
                result = fn(parsed[0], parsed[1], parsed[2] if len(parsed) > 2 else "")
            elif name in ("schedule_list", "schedule_remove"):
                result = fn(parsed[0]) if parsed else fn()
            else:
                result = fn(*parsed) if parsed else fn()

            return str(result) if not isinstance(result, str) else result[:3000]
        except Exception as e:
            return f"Tool error ({name}): {e}"

    def _parse_args(self, s: str):
        args = []
        i = 0
        cur = ""
        in_q = None
        triple = False
        while i < len(s):
            c = s[i]
            if in_q:
                if triple and c == in_q and i+2 < len(s) and s[i+1] == in_q and s[i+2] == in_q:
                    args.append(cur)
                    cur = ""
                    in_q = None
                    triple = False
                    i += 2
                elif not triple and c == in_q:
                    args.append(cur)
                    cur = ""
                    in_q = None
                elif c == '\\' and i+1 < len(s) and not triple:
                    nxt = s[i+1]
                    if nxt in ('n', 't', 'r', '0', '"', "'", '\\'):
                        cur += '\\' + nxt
                        i += 1
                    else:
                        cur += c
                else:
                    cur += c
            elif c in ('"', "'"):
                if i+2 < len(s) and s[i+1] == c and s[i+2] == c:
                    in_q = c
                    triple = True
                    i += 2
                else:
                    in_q = c
                    triple = False
            elif c == ',':
                if cur.strip():
                    args.append(cur.strip())
                cur = ""
                while i+1 < len(s) and s[i+1] in (' ', '\t'):
                    i += 1
            else:
                cur += c
            i += 1
        if cur.strip():
            args.append(cur.strip())

        # Decode escape sequences
        result = []
        for a in args:
            if '\\' in a:
                try:
                    decoded = a.encode('utf-8').decode('unicode_escape')
                    result.append(decoded)
                except Exception:
                    result.append(a)
            else:
                result.append(a)
        return result

    def _smart_compact(self):
        """Compress message history by summarizing old messages."""
        self._compact_count += 1

        key_actions = []
        for m in self.msg[2:]:
            c = m.get("content", "")
            if m["role"] == "assistant":
                tools_used = re.findall(r'TOOL:\s*(\w+)', c, re.IGNORECASE)
                if tools_used:
                    key_actions.append(f"[used: {', '.join(tools_used[:3])}]")
                done_m = re.search(r'DONE[:\\.]?\s*(.*)', c, re.IGNORECASE | re.DOTALL)
                if done_m:
                    key_actions.append(f"[summary: {done_m.group(1).strip()[:100]}]")
            elif m["role"] == "user":
                tool_count = len(re.findall(r'<tool_\d+>', c))
                if tool_count:
                    key_actions.append(f"[{tool_count} tool results]")

        summary = "; ".join(key_actions[-8:]) if key_actions else "continued working"

        # Keep: system, user task, last 8 exchanges
        kept = self.msg[:2] + self.msg[-16:]
        kept.insert(1, {
            "role": "system",
            "content": f"(Compacted {len(self.msg) - 18} messages. Compact #{self._compact_count}. Summary: {summary})"
        })
        self.msg = kept
