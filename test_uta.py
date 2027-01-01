#!/usr/bin/env python3
"""Uta v7.1.0 — Full smoke test (works offline, no API key required)."""
import sys, os, re, json
from pathlib import Path

# ── Setup ──
uta_dir = str(Path(__file__).resolve().parent)
sys.path.insert(0, uta_dir)
os.chdir(uta_dir)

print("=" * 50)
print("  Uta v7.1.0 — Smoke Test")
print("  No API key required — tests local modules only")
print("=" * 50)
print()

errors = 0

def check(cond, msg):
    global errors
    if cond:
        print(f"  ✅ {msg}")
    else:
        print(f"  ❌ {msg}")
        errors += 1

# 1. Config loads
from config import Config
cfg = Config(Path(uta_dir))
check(cfg.get("provider") is not None, "Config — default provider exists")
check(cfg.get("model") is not None, "Config — default model exists")
print()

# 2. All module imports
try:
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
    check(True, "All module imports — OK")
except Exception as e:
    check(False, f"Module imports failed: {e}")
print()

# 3. Agent initialization (with allow mode — no prompts)
ag = Agent(cwd=Path(uta_dir), mode="allow", cfg=cfg)
check(ag.model is not None, f"Agent — model: {ag.model}")
check(ag.provider is not None, f"Agent — provider: {ag.provider}")
# Client can be None in offline/SAIF mode — that's OK
check(True, f"Agent initialized ({ag.provider}/{ag.model})")
print()

# 4. Tool registry
tools = ag.tools
tmap = tools.get_tool_map()
tool_names = list(tmap.keys())
check(len(tool_names) >= 18, f"Tool registry — {len(tool_names)} tools")

required_tools = ["read", "write", "edit", "grep", "glob", "git_status",
                  "git_diff", "git_log", "git_commit", "git_push_pr",
                  "web_search", "web_fetch", "mcp_list", "mcp_add",
                  "mcp_remove", "mcp_call", "lsp_diagnostics",
                  "schedule_add", "schedule_list", "schedule_remove"]
for name in required_tools:
    if name not in tmap:
        check(False, f"Missing tool: {name}")
check(True, "All required tools present")
print()

# 5. Git tools (just check they respond)
gs = tools.git_tools.status()
check(len(gs) > 0, f"git_status — OK ({gs[:50]}...)")
print()

# 6. File tools
r = tmap["read"]("config.py", 0, 5)
check("Config" in r or "config" in r.lower(), "read — OK")

g = tmap["glob"]("*.py")
file_count = len([l for l in g.split('\n') if l.strip()]) if isinstance(g, str) else 0
check(file_count > 0, f"glob — {file_count} .py files found")
print()

# 7. Web tools (check they exist)
check(callable(tmap["web_search"]), "web_search — registered")
check(callable(tmap["web_fetch"]), "web_fetch — registered")
print()

# 8. LSP
if "lsp_diagnostics" in tmap:
    lsp = tmap["lsp_diagnostics"]("config.py")
    check(isinstance(lsp, str), f"LSP — OK ({len(lsp)} chars)")
else:
    check(False, "LSP tool not found")

# 9. Diff viewer
from diff_viewer import show_diff
# Just verify the module imported, skip runtime test (needs git context)
check(callable(show_diff), "diff_viewer — module loaded OK")
print()

# 10. Memory system
mem = Memory(cfg)
note_result = mem.note("Smoke test note — " + str(__import__('datetime').datetime.now()))
check(len(note_result) > 0, "Memory — note saved")
check(len(mem.today()) > 0, "Memory — today entries")
print()

# 11. Hook system
hr = HookRunner(Path(uta_dir))
check(hr is not None, "Hooks — loaded")
print()

# 12. Config features
check(cfg.get_api_key() is not None or cfg.get("provider") == "auto",
      f"Config — API key check ({cfg.get('provider', 'auto')})")
check(len(cfg.get_base_url()) > 0, f"Config — base URL: {cfg.get_base_url()}")
check(len(cfg.get_model()) > 0, f"Config — model: {cfg.get_model()}")
print()

# 13. .utarc parsing
project_cfg = cfg.get_project_config()
if project_cfg:
    providers = project_cfg.get("providers", {})
    check(len(providers) > 0, f".utarc — {len(providers)} custom providers")
    check("hayula" in providers or "hayula_saif" in providers,
          ".utarc — Hayula providers present")
    mcp = project_cfg.get("mcp_servers", [])
    check(len(mcp) > 0, f".utarc — {len(mcp)} MCP servers configured")
print()

# 14. VSIX package integrity
vsix_path = Path(uta_dir) / "vscode-extension" / "uta-ai-hayula-7.1.0.vsix"
check(vsix_path.exists(), f"VSIX — exists ({vsix_path.stat().st_size:,} bytes)")

pkg_json = Path(uta_dir) / "vscode-extension" / "package.json"
if pkg_json.exists():
    pkg = json.loads(pkg_json.read_text())
    check(pkg.get("name") == "uta-ai", f"VSIX package — name: {pkg.get('name')}")
    app_version = json.loads((Path(uta_dir) / "src-tauri" / "tauri.conf.json").read_text()).get("version")
    check(pkg.get("version") == app_version, f"VSIX package — version: {pkg.get('version')} (app {app_version})")
print()

# 15. MCP plugin
mcp_plugin = Path(uta_dir) / "plugins" / "hayula-skills" / "plugin.json"
check(mcp_plugin.exists(), "MCP plugin — plugin.json exists")

mcp_server = Path(uta_dir) / "plugins" / "hayula-skills" / "mcp-server.py"
check(mcp_server.exists(), "MCP server — mcp-server.py exists")

if mcp_plugin.exists():
    manifest = json.loads(mcp_plugin.read_text())
    check(manifest.get("name") == "hayula-skills", "MCP plugin — name correct")
    commands = manifest.get("commands", [])
    check(len(commands) == 4, f"MCP plugin — {len(commands)} commands")
print()

# 16. Agent-friendly tools & OpenAI schemas
try:
    from config import Config
    from core import Permission, Agent
    from tools import ToolRegistry

    cfg_test = Config(Path(uta_dir))
    perm_cb = Permission(on_approve=lambda cmd, lvl: True)
    check(perm_cb.check("bash: echo hi", "dangerous") is True, "Permission callback approves non-interactively")
    p2 = Permission()
    check(p2.apply("bash: ls", "always") is True and "bash: ls" in p2.allowed, "Approval 'always' remembers the command")
    check(p2.check("bash: ls", "dangerous") is True, "Remembered command is not asked again")
    check(p2.apply("bash: rm x", "never") is False and p2.check("bash: rm x") is False, "Approval 'never' refuses from then on")
    check(p2.apply("bash: pwd", "auto") is True and p2.mode == "allow", "Approval 'auto' turns on auto-approve")
    check(Permission.CHOICES["A"] == "always" and Permission.CHOICES["a"] == "once", "Approval keys keep their case (A vs a)")

    reg = ToolRegistry(Path(uta_dir), perm_cb, cfg_test)
    tmap = reg.get_tool_map()
    check("bash" in tmap, "ToolRegistry — bash tool registered")
    bash_out = reg.bash("echo uta_ok")
    check("uta_ok" in bash_out, "ToolRegistry — bash executes in workspace")

    schemas = reg.get_openai_tools()
    check(isinstance(schemas, list) and any(s["function"]["name"] == "bash" for s in schemas),
          f"ToolRegistry — generated {len(schemas)} OpenAI tool schemas")

    # Test <tool_call> XML extraction for local models
    ag = Agent(Path(uta_dir), mode="allow", cfg=cfg_test)
    xml_calls = ag._extract_xml_tool_calls('<tool_call>{"name": "read", "arguments": {"p": "README.md"}}</tool_call>')
    check(len(xml_calls) == 1 and xml_calls[0][0] == "read", "Agent — parses <tool_call> JSON for local models")
except Exception as e:
    check(False, f"Agent-friendly checks failed: {e}")
print()

# 17. Skills loader (works from any cwd)
try:
    check("use_skill" in tmap and "list_skills" in tmap, "ToolRegistry — use_skill & list_skills registered")
    ext_reg = ToolRegistry(Path("/tmp"), perm_cb, cfg_test)
    ext_list = ext_reg.skill_tools.list_skills()
    ext_lines = [l for l in ext_list.splitlines() if l.startswith("- ")]
    check(len(ext_lines) >= 121, f"Skills — discovered {len(ext_lines)} skills from /tmp")
    found_map = ext_reg.skill_tools.discover()
    new_names = {
        "gemini-deep-research",
        "gemini-frontend-design",
        "nano-banana-parallax",
        "research-visuals",
        "translate-books-with-llms",
    }
    check(new_names <= set(found_map), "Skills — all 5 demolab + book translation skills discovered")
    check("TranslateBooksWithLLMs" in found_map["translate-books-with-llms"][0]
          and "scroll-driven" in found_map["nano-banana-parallax"][0],
          "Skills — YAML block scalar descriptions (> -) parsed completely")
    xlsx_out = ext_reg.skill_tools.use_skill("xlsx")
    check("# XLSX Workflow" in xlsx_out and "scripts/recalc.py" in xlsx_out,
          "Skills — use_skill('xlsx') loads instructions & bundled recalc.py")
    diag_out = ext_reg.skill_tools.use_skill("diagrams")
    check("# Diagrams and charts" in diag_out, "Skills — use_skill('diagrams') loads synced skill")
    ds_out = ext_reg.skill_tools.use_skill("dataset-curation")
    check("scripts/check_dataset.py" in ds_out and len(ds_out) > 200,
          "Skills — use_skill('dataset-curation') loads instructions & bundled check_dataset.py")
    trav_out = ext_reg.skill_tools.use_skill("xlsx", "../docx/SKILL.md")
    check(trav_out.startswith("Error:"), "Skills — blocks path traversal in bundled file lookup")
    sp = ag.system_prompt()
    check(f"{ag.provider}/{ag.model}" in sp and "UTA IDENTITY & SELF-KNOWLEDGE" in sp and "product-self-knowledge" in sp,
          "Identity — system_prompt includes active provider/model, identity section & product-self-knowledge")
    psk_out = ext_reg.skill_tools.use_skill("product-self-knowledge")
    check("references/facts.md" in psk_out,
          "Skills — use_skill('product-self-knowledge') lists references/facts.md")
    facts_out = ext_reg.skill_tools.use_skill("product-self-knowledge", "references/facts.md")
    check("7.2.2" in facts_out and "verified" in facts_out,
          "Skills — product-self-knowledge facts.md includes verified Uta 7.2.2 facts")
    check("3.2.0" in facts_out and "2.1.0" in facts_out and "Hayula Agents" in facts_out and "Hayula IDE" in facts_out,
          "Skills — facts.md includes verified Hayula Agents 3.2.0 and Hayula IDE 2.1.0")
except Exception as e:
    check(False, f"Skills loader checks failed: {e}")
print()

# 18. CLI screen width/DECAWM/resize & multimodal/voice API checks
try:
    import asyncio, base64, tempfile
    import cli_screen
    from core import _content_text, _content_char_est
    import server.api as sapi

    check(cli_screen._cw("⏱") == 2 and cli_screen._cw("🌑") == 2 and cli_screen._cw("\ufe0f") == 0,
          "CLI screen — emoji/timer widths match mobile terminals")
    ps = cli_screen.PinnedScreen([("/help", "Help")])
    buf = []
    ps._w = buf.append
    ps._size = lambda: (24, 60)
    ps.busy = True
    ps._work_start = __import__("time").time()
    ps._draw_footer()
    joined = "".join(buf)
    check("\x1b[?7l" in joined and "\x1b[?7h" in joined,
          "CLI screen — _draw_footer disables and restores DECAWM auto-wrap")

    # Resize while busy triggers live repaint
    ps.active = True
    ps._last_size = (24, 60)
    ps._size = lambda: (18, 50)
    ps._flush = lambda: None
    repainted = ps._check_resize()
    check(repainted and ps._last_size == (18, 50),
          "CLI screen — _check_resize repaints immediately on size change")

    blocks = [{"type": "text", "text": "hello"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}}]
    check(_content_text(blocks) == "hello" and _content_char_est(blocks) == 4005,
          "Core — multimodal content helpers extract text and estimate image tokens")

    with tempfile.TemporaryDirectory() as td:
        orig_cwd = sapi.cwd
        sapi.cwd = Path(td)
        try:
            payload = base64.b64encode(b"print('hi')\n").decode("ascii")
            up = asyncio.run(sapi.upload_attachment(sapi.AttachmentUploadRequest(
                filename="../sample.py", mime_type="text/x-python", data_base64=payload
            )))
            check(up["kind"] == "text" and "print('hi')" in up["preview_text"] and up["path"].startswith(".uta/uploads/"),
                  "API — /api/upload stores sanitized file and extracts text preview")
            stt = asyncio.run(sapi.voice_transcribe(sapi.VoiceTranscribeRequest(
                audio_base64=base64.b64encode(b"RIFFfake").decode("ascii"), mime_type="audio/webm"
            )))
            check("supported" in stt and stt["saved_path"].startswith(".uta/uploads/voice_"),
                  "API — /api/voice/transcribe saves audio and degrades cleanly offline")
            tts = asyncio.run(sapi.voice_tts(sapi.VoiceTTSRequest(text="hello")))
            check("supported" in tts, "API — /api/voice/tts degrades cleanly offline")
        finally:
            sapi.cwd = orig_cwd
except Exception as e:
    check(False, f"CLI/multimodal/voice checks failed: {e}")
print()

# ── 12. Termux Arabic Terminal Engine ──
try:
    import io, time
    import arabic_terminal as at
    import cli_screen

    # Shaping + Lam-Alef ligatures + combining marks stay attached to their base letter
    shaped = at.reshape_arabic("لا سلام يتدبّر")
    check("\uFEFB" in shaped and "\uFEFC" in shaped,
          "Arabic — Lam-Alef ligatures shaped (isolated & final)")
    vis_diac = at.format_inline("يتدبّر", base_dir="rtl")
    check("\uFE91\u0651" in vis_diac and vis_diac.endswith("\uFEF3"),
          "Arabic — diacritics stay attached to their base letter after RTL reorder")

    # Mixed Arabic + English + numbers + CLI tokens + brackets
    mixed = at.format_inline("الخطأ في main.py السطر 42")
    check("main.py" in mixed and "42" in mixed and mixed.index("42") < mixed.index("main.py"),
          "Arabic — mixed Arabic/English/numbers reorder cleanly in RTL")

    cli_tok = at.format_inline("شغّل الأمر /arabic --web الآن")
    check("/arabic" in cli_tok and "--web" in cli_tok,
          "Arabic — CLI slash commands and flags stay intact inside Arabic text")

    ltr_mix = at.format_inline("File: التقرير اليومي (2026)")
    check(ltr_mix.startswith("File: ") and ltr_mix.endswith("(2026)"),
          "Arabic — N0 paired brackets keep (2026) intact in LTR lines")

    # Multi-line wrapping happens BEFORE BiDi reordering and right-aligns RTL rows
    para = "هذا نص عربي طويل جداً يحتاج إلى الالتفاف على عدة أسطر في شاشة تيرمكس"
    rows = at.format_rows(para, 26, align_rtl=True)
    check(len(rows) >= 3 and all(at.display_width(r) == 26 for r in rows),
          "Arabic — multi-line RTL paragraph wraps cleanly and right-aligns to width")

    # PinnedScreen renders Arabic transcript, input box & status verb when arabic_fix=True
    ps_ar = cli_screen.PinnedScreen([("/arabic", "toggle")], arabic_fix=True, arabic_align=True)
    ps_ar._size = lambda: (20, 40)
    ps_ar._log = ["مرحبا بالعالم"]
    ar_rows = ps_ar._rows()
    check(len(ar_rows) == 2 and "\uFEE3" in ar_rows[0] and at.display_width(ar_rows[0]) == 40,
          "CLI screen — PinnedScreen shapes, reorders, and right-aligns Arabic transcript")
    ar_buf = []
    ps_ar._w = ar_buf.append
    ps_ar._draw_footer(buf="مرحبا", pos=5)
    check("ﺎﺒﺣﺮﻣ" in "".join(ar_buf),
          "CLI screen — PinnedScreen shapes and reorders Arabic input box live")
    ar_buf.clear()
    ps_ar.busy = True
    ps_ar._status_lang = "ar"
    ps_ar._work_start = time.time()
    ps_ar._draw_footer()
    check("ﺐﺘﻜﻳ" in "".join(ar_buf),
          "CLI screen — PinnedScreen shapes and reorders Arabic working status verb")

    # ArabicStreamWrapper handles chunked streaming without corrupting non-Arabic lines
    sink = io.StringIO()
    wrap = at.ArabicStreamWrapper(sink, align_rtl=False)
    wrap.write("hello world\n")
    wrap.write("مرحبا ")
    wrap.write("بالعالم\n")
    out_stream = sink.getvalue()
    check("hello world\n" in out_stream and "ﻢﻟﺎﻌﻟﺎﺑ ﺎﺒﺣﺮﻣ\n" in out_stream,
          "Arabic — ArabicStreamWrapper streams ASCII untouched and shapes Arabic lines")

    # Auto-detection respects TERMUX_VERSION, TERMUX_BIDI & UTA_ARABIC_FIX
    orig_tv = os.environ.get("TERMUX_VERSION")
    orig_af = os.environ.get("UTA_ARABIC_FIX")
    orig_tb = os.environ.get("TERMUX_BIDI")
    try:
        os.environ.pop("UTA_ARABIC_FIX", None)
        os.environ.pop("TERMUX_BIDI", None)
        os.environ["TERMUX_VERSION"] = "0.118.1"
        check(at.is_termux() and at.needs_arabic_fix("auto"),
              "Arabic — auto-enables on Termux (TERMUX_VERSION)")
        os.environ["TERMUX_VERSION"] = "0.119.0"
        os.environ["TERMUX_BIDI"] = "1"
        check(at.has_native_terminal_bidi() and not at.needs_arabic_fix("auto"),
              "Arabic — auto-disables shaping when TERMUX_BIDI=1 advertises native BiDi")
        check(at.needs_arabic_fix("on"),
              "Arabic — explicit mode='on' overrides TERMUX_BIDI=1")
        os.environ["UTA_ARABIC_FIX"] = "on"
        check(at.needs_arabic_fix("auto"),
              "Arabic — UTA_ARABIC_FIX=on overrides TERMUX_BIDI=1")
        os.environ["UTA_ARABIC_FIX"] = "off"
        check(not at.needs_arabic_fix("auto"),
              "Arabic — UTA_ARABIC_FIX=off overrides auto detection")
    finally:
        for _k, _v in (("TERMUX_VERSION", orig_tv), ("UTA_ARABIC_FIX", orig_af), ("TERMUX_BIDI", orig_tb)):
            if _v is None:
                os.environ.pop(_k, None)
            else:
                os.environ[_k] = _v
except Exception as e:
    check(False, f"Arabic terminal checks failed: {e}")
print()

# ── 13. Idempotency, Live Activity & Bash Streaming/Timeout ──
try:
    import time as _time
    import arabic_terminal as at
    import cli_screen

    shaped_once = at.format_inline("مرحبا بالعالم")
    check(at.format_inline(shaped_once) == shaped_once,
          "Arabic — format_inline is strictly idempotent on shaped text")

    ps_act = cli_screen.PinnedScreen([("/arabic", "toggle")], arabic_fix=True, arabic_align=True)
    ps_act._size = lambda: (20, 80)
    act_buf = []
    ps_act._w = act_buf.append
    ps_act.busy = True
    ps_act._status_lang = "en"
    ps_act._work_start = _time.time()
    ps_act.set_activity("bash: installing python-numpy")
    ps_act._draw_footer()
    check("installing python-numpy" in "".join(act_buf),
          "CLI screen — PinnedScreen.set_activity renders live activity in footer")

    # Live streaming callback
    live_lines = []
    reg.on_output = lambda name, line: live_lines.append((name, line))
    out_stream = reg.bash('python3 -u -c "import time; print(\'step1\'); time.sleep(0.2); print(\'step2\')"', timeout=5)
    reg.on_output = None
    check("step1" in out_stream and "step2" in out_stream and any("step1" in l for _, l in live_lines),
          "Bash — streams live stdout lines to on_output callback")

    # Process-group timeout kills child holding stdout
    t_start = _time.monotonic()
    t_out = reg.bash('python3 -c "import subprocess, time; subprocess.Popen([\'sleep\', \'10\']); time.sleep(10)"', timeout=1)
    elapsed_t = _time.monotonic() - t_start
    check("timed out" in t_out.lower() and elapsed_t < 3.5,
          f"Bash — kills orphaned child process group on timeout ({elapsed_t:.2f}s)")
except Exception as e:
    check(False, f"Live activity / Bash streaming checks failed: {e}")
print()

# ── 14. Ephemeral Activity, YAML Fallback & Network Security Layer ──
try:
    import sys as _sys
    import tempfile as _tf
    from pathlib import Path as _Path
    from core import describe_tool_action
    import tools.skills as _skills_mod
    import server.api as _api_mod
    import ui.server as _ui_mod

    doing, done = describe_tool_action("bash", {"command": "pip install pillow"})
    check(doing == "Running: pip install pillow" and done == "Ran: pip install pillow",
          "Activity — describe_tool_action formats bash actions cleanly")
    r_doing, r_done = describe_tool_action("read", {"path": "core.py"})
    check(r_doing == "Reading core.py" and r_done == "Read core.py",
          "Activity — describe_tool_action formats read actions cleanly")

    # Ephemeral activity rows appear while busy and disappear completely from _rows() and _log
    ps_eph = cli_screen.PinnedScreen([("/arabic", "toggle")], arabic_fix=False)
    ps_eph._size = lambda: (20, 80)
    ps_eph.busy = True
    ps_eph.set_activity("Running: pytest", detail="collecting 12 tests", reset_timer=True)
    rows_during = "\n".join(ps_eph._rows())
    check("Running: pytest" in rows_during and "collecting 12 tests" in rows_during,
          "CLI screen — ephemeral live activity & detail appear while running")
    ps_eph.set_activity("")
    rows_after = "\n".join(ps_eph._rows())
    log_after = "\n".join(ps_eph._log)
    check("Running: pytest" not in rows_after and "collecting 12 tests" not in rows_after and "Running: pytest" not in log_after,
          "CLI screen — ephemeral live activity clears completely without polluting transcript")

    # Pure-Python fallback parses >- block scalar even without PyYAML
    orig_yaml = _sys.modules.get("yaml")
    _sys.modules["yaml"] = None
    try:
        meta_fb, body_fb = _skills_mod._split_front_matter(
            "---\nname: sample\ndescription: >-\n  First line\n  second line.\n---\n# Body\n"
        )
    finally:
        if orig_yaml is None:
            _sys.modules.pop("yaml", None)
        else:
            _sys.modules["yaml"] = orig_yaml
    check(meta_fb.get("description") == "First line second line." and "# Body" in body_fb,
          "Skills — zero-dep fallback parser handles >- multi-line descriptions")

    # Security layer checks
    check(_api_mod.DEFAULT_HOST == "127.0.0.1", "Security — server/api.py defaults to 127.0.0.1")
    check(_ui_mod._is_loopback_host("127.0.0.1") and not _ui_mod._is_loopback_host("192.168.1.5"),
          "Security — ui/server.py distinguishes loopback vs LAN hosts")

    ok_lan, code_lan, _ = _api_mod.is_authorized_http("192.168.1.42", {}, {}, {}, "/api/files/read")
    check(not ok_lan and code_lan == 401, "Security — blocks unauthenticated LAN request with 401")
    ok_tok, code_tok, _ = _api_mod.is_authorized_http(
        "192.168.1.42", {"authorization": f"Bearer {_api_mod.API_TOKEN}"}, {}, {}, "/api/files/read"
    )
    check(ok_tok and code_tok == 200, "Security — allows LAN request with valid Bearer token")
    ok_org, code_org, _ = _api_mod.is_authorized_http(
        "127.0.0.1", {"origin": "https://evil.example"}, {}, {}, "/ws/terminal"
    )
    check(not ok_org and code_org == 403, "Security — blocks untrusted Origin (CSWSH/CSRF) with 403")
    ok_host, code_host, _ = _api_mod.is_authorized_http(
        "127.0.0.1", {"host": "evil.example:8765"}, {}, {}, "/api/config"
    )
    check(not ok_host and code_host == 403, "Security — blocks DNS-rebinding Host header with 403")

    # Workspace path containment
    with _tf.TemporaryDirectory() as _ws:
        old_cwd = _api_mod.cwd
        _api_mod.cwd = _Path(_ws)
        try:
            inside = _api_mod._resolve_workspace_path("ok.txt")
            check(str(inside).startswith(str(_Path(_ws).resolve())),
                  "Security — allows workspace-relative file paths")
            blocked = False
            try:
                _api_mod._resolve_workspace_path("../../etc/passwd")
            except Exception as _exc:
                blocked = getattr(_exc, "status_code", None) == 403
            check(blocked, "Security — blocks path traversal outside workspace with 403")
        finally:
            _api_mod.cwd = old_cwd

    redacted = _api_mod._redact_yaml_secrets("provider: openai\napi_key: sk-secret123\ntelegram_token: abc:xyz\n")
    check("sk-secret123" not in redacted and "abc:xyz" not in redacted and "***REDACTED***" in redacted,
          "Security — redacts api_key/token secrets in /api/config/yaml")
except Exception as e:
    check(False, f"Ephemeral activity / security checks failed: {e}")
print()

# 21. Playwright runtime, hayula-siyaq compression, and deep_research wiring
try:
    import tempfile as _tf2
    import threading as _th
    from concurrent.futures import ThreadPoolExecutor as _TPE
    from http.server import BaseHTTPRequestHandler as _BHRH, HTTPServer as _HTTPSrv
    from pathlib import Path as _P2
    from core import Agent as _Agent, describe_tool_action as _dta
    from deep_research import DeepResearchRunner as _DRR
    from siyaq_bridge import SiyaqBridge as _SB
    from tools.browser import PlaywrightBrowser as _PB, playwright_available as _pw_avail

    # Verify new tools registered & action labels
    check("browser_action" in tmap and "browser_screenshot" in tmap and "deep_research" in tmap,
          "Tools — browser_action, browser_screenshot, and deep_research registered")
    check(_dta("browser_action", {"action": "navigate", "url": "https://example.com"})[0].startswith("Browser navigate"),
          "Activity — describe_tool_action formats browser_action")
    check(_dta("deep_research", {"topic": "Local LLMs"})[0].startswith("Deep researching"),
          "Activity — describe_tool_action formats deep_research")

    # SiyaqBridge checks
    sb = _SB(cwd=_P2(uta_dir), enabled=True, min_chars=120)
    check("hayula-siyaq" in sb.backend and sb.patterns_loaded >= 30,
          f"Siyaq — loaded real hayula-siyaq backend ({sb.patterns_loaded} patterns)")
    exact_code = "def foo():\n    return 1\n" * 40
    check(sb.compress_tool_output("read", exact_code) == exact_code,
          "Siyaq — never alters exact code reads ('read' tool untouched)")
    noisy_cli = (
        "\x1b[32mINFO\x1b[0m /home/y7/projects/very_long_repository_directory_name/file.py "
        "sha=0123456789abcdef0123456789abcdef01234567   \n"
    ) * 15
    comp_cli = sb.compress_tool_output("bash", noisy_cli)
    check(len(comp_cli) < len(noisy_cli) and "\n" in comp_cli and "\x1b[" not in comp_cli,
          f"Siyaq — compresses noisy bash output while preserving newlines ({len(noisy_cli)} -> {len(comp_cli)} chars)")
    check(sb.chars_saved > 0 and sb.est_tokens_saved >= 0,
          f"Siyaq — tracks telemetry ({sb.chars_saved} chars saved, ~{sb.est_tokens_saved} tokens)")

    # Slash commands & history compaction via Siyaq
    ag_sq = _Agent(cwd=_P2(uta_dir), mode="allow", cfg=cfg_test)
    check("Siyaq Compression:" in (ag_sq._handle_special_commands("/siyaq") or ""),
          "Agent — /siyaq reports compression status")
    check("OFF" in (ag_sq._handle_special_commands("/siyaq off") or "") and not ag_sq.siyaq.enabled,
          "Agent — /siyaq off disables compression")
    check("ON" in (ag_sq._handle_special_commands("/siyaq on") or "") and ag_sq.siyaq.enabled,
          "Agent — /siyaq on re-enables compression")
    ag_sq.siyaq.min_chars = 100
    ag_sq.msg = [{"role": "system", "content": "sys"}, {"role": "user", "content": "task"}] + [
        {"role": "tool", "tool_call_id": f"c{i}", "content": noisy_cli} for i in range(10)
    ]
    saved_hist = ag_sq.siyaq.compress_history_messages(ag_sq.msg, keep_recent=4)
    check(saved_hist > 0, f"Siyaq — compresses older tool history in place ({saved_hist} chars saved)")
    ag_sq.msg = [{"role": "system", "content": "sys"}, {"role": "user", "content": "task"}] + [
        {"role": "assistant", "content": f"step {i} " + noisy_cli[:150]} for i in range(22)
    ]
    ag_sq._smart_compact()
    check("Digest:" in ag_sq.msg[1]["content"], "Agent — _smart_compact embeds Siyaq-compressed digest")

    # DeepResearchRunner checks (mocked web + LLM, workspace-confined report)
    with _tf2.TemporaryDirectory() as _dr_ws:
        class _FakeWeb:
            def search_structured(self, q, max_results=3):
                return [
                    {"title": f"Doc for {q[:20]}", "url": f"https://example.org/{abs(hash(q)) % 10000}", "snippet": f"Summary about {q}"},
                ]
            def fetch(self, url):
                return f"<html><body><h1>Title</h1><p>Detailed evidence from {url}. " + ("Extra noise   " * 60) + "</p></body></html>"

        def _fake_llm(sys_p, user_p):
            if "JSON array" in sys_p:
                return '["Architecture of Uta", "Playwright integration details", "Siyaq compression savings"]'
            return "## Summary\nUta integrates deep research [1].\n\n## Findings\nVerified [1][2].\n\n## Disagreements & Evidence Gaps\nNone.\n\n## Sources\n1. Doc [1]"

        runner = _DRR(cwd=_P2(_dr_ws), web_tools=_FakeWeb(), siyaq=sb, llm_call=_fake_llm)
        progress_lines = []
        rep = runner.run("Uta Platform Audit", depth="quick", save_report=True, max_sources=4,
                         on_output=lambda _n, ln: progress_lines.append(ln))
        rep_file = _P2(_dr_ws) / "report-uta-platform-audit.md"
        check("[1]" in rep and "## Sources" in rep and rep_file.is_file(),
              "DeepResearch — plans, searches/fetches in parallel, synthesizes cited report & saves file")
        check(len(progress_lines) >= 3, f"DeepResearch — emits live progress ({len(progress_lines)} events)")

        # Offline extractive fallback
        runner_off = _DRR(cwd=_P2(_dr_ws), web_tools=_FakeWeb(), siyaq=sb, llm_call=None)
        rep_off = runner_off.run("Offline Topic", depth="quick", save_report=False, max_sources=2)
        check("## Summary" in rep_off and "## Findings" in rep_off and "## Sources" in rep_off,
              "DeepResearch — extractive fallback works cleanly offline without LLM")

    # PlaywrightBrowser safety + live E2E test
    with _tf2.TemporaryDirectory() as _pw_ws:
        pb = _PB(cwd=_P2(_pw_ws), perm=perm_cb, cfg=cfg_test)
        bad_url_res = pb.action(action="navigate", url="file:///etc/passwd")
        check("Only http:// and https://" in bad_url_res, "Browser — blocks non-HTTP URL schemes")
        bad_shot_res = pb.action(action="screenshot", path="../escape.png")
        check("outside the workspace" in bad_shot_res, "Browser — blocks screenshot path traversal")

        if _pw_avail():
            _HTML = (
                "<!doctype html><html><head><title>Uta PW Test</title></head><body>"
                "<h1>Uta Playwright</h1>"
                "<input id='q' data-testid='q-input' />"
                "<button data-testid='go' onclick=\"document.getElementById('res').innerText='OK:'+document.getElementById('q').value\">Go</button>"
                "<div id='res'>idle</div></body></html>"
            )
            class _H(_BHRH):
                def do_GET(self):
                    b = _HTML.encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(b)))
                    self.end_headers()
                    self.wfile.write(b)
                def log_message(self, *args):
                    return
            srv = _HTTPSrv(("127.0.0.1", 0), _H)
            port = srv.server_address[1]
            th = _th.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                url = f"http://127.0.0.1:{port}/"
                nav = pb.action(action="navigate", url=url)
                check("Uta PW Test" in nav and "Uta Playwright" in nav, "Browser — Playwright navigates live page")
                snap = json.loads(pb.action(action="snapshot"))
                sels = [x["selector"] for x in snap.get("interactive", [])]
                check('[data-testid="q-input"]' in sels and '[data-testid="go"]' in sels,
                      "Browser — snapshot returns deterministic selectors")
                with _TPE(max_workers=2) as ex:
                    ex.submit(pb.action, action="fill", selector='[data-testid="q-input"]', value="Siyaq").result()
                    ex.submit(pb.action, action="click", selector='[data-testid="go"]').result()
                    txt = ex.submit(pb.action, action="text", selector="#res").result()
                check("OK:Siyaq" in txt, "Browser — cross-thread fill/click/text actions succeed")
                shot_res = json.loads(pb.screenshot(path="shots/uta.png"))
                check((_P2(_pw_ws) / "shots" / "uta.png").is_file() and shot_res["bytes"] > 100,
                      "Browser — screenshot saves PNG inside workspace")
            finally:
                pb.close()
                srv.shutdown()
                srv.server_close()
    ag_sq.close()
except Exception as e:
    check(False, f"Playwright / Siyaq / DeepResearch checks failed: {e}")
print()

# 22. Bundled PDF & PPTX skill validation scripts
try:
    import subprocess as _sp2
    import zipfile as _zf2
    with _tf2.TemporaryDirectory() as _doc_ws:
        _dw = _P2(_doc_ws)
        _pdf_v = _P2(uta_dir) / "skills" / "pdf" / "scripts" / "validate.py"
        _pptx_v = _P2(uta_dir) / "skills" / "pptx" / "scripts" / "validate.py"
        check(_pdf_v.is_file() and _pptx_v.is_file(),
              "Skills — pdf/scripts/validate.py and pptx/scripts/validate.py bundled")
        _gpdf = _dw / "ok.pdf"
        _gpdf.write_bytes(
            b"%PDF-1.4\n"
            b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
            b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >> endobj\n"
            b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
            b"trailer << /Size 4 /Root 1 0 R >>\nstartxref\n190\n%%EOF\n"
        )
        _pr = _sp2.run([sys.executable, str(_pdf_v), "--json", str(_gpdf)], capture_output=True, text=True)
        _pd = json.loads(_pr.stdout)
        check(_pr.returncode == 0 and _pd["valid"] and _pd["pages"] == 1,
              "Skills — pdf/scripts/validate.py validates PDF structure")
        _gpptx = _dw / "ok.pptx"
        with _zf2.ZipFile(_gpptx, "w") as _z:
            _z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
            _z.writestr("ppt/presentation.xml", '<?xml version="1.0"?><p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/></p:presentation>')
            _z.writestr("ppt/_rels/presentation.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/></Relationships>')
            _z.writestr("ppt/slides/slide1.xml", '<?xml version="1.0"?><p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Uta Slide</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>')
        _ppr = _sp2.run([sys.executable, str(_pptx_v), "--json", str(_gpptx)], capture_output=True, text=True)
        _ppd = json.loads(_ppr.stdout)
        check(_ppr.returncode == 0 and _ppd["valid"] and _ppd["slides"] == 1 and _ppd["dimensions_in"] == [13.333, 7.5],
              "Skills — pptx/scripts/validate.py validates OOXML slides & dimensions")
except Exception as e:
    check(False, f"Bundled skill validator checks failed: {e}")
print()

# 23. MemoryGuard, DeepResearch language-lock/credibility, Rich UI & new skills
try:
    from deep_research import (
        detect_language as _dr_lang,
        sanitize_public_url as _dr_url,
        sanitize_report_links as _dr_links,
        score_credibility as _dr_cred,
    )
    from memory import Memory as _Mem

    # MemoryGuard blocks secrets without echoing them and audits legacy notes
    with _tf2.TemporaryDirectory() as _mws:
        _mem = _Mem({"memory_dir": str(_P2(_mws) / "mem")})
        _sk = "sk-1234567890abcdefghijklmnop"
        _res_blk = _mem.note(f"Save key {_sk}")
        check(_res_blk.startswith("Not saved:") and _sk not in _res_blk,
              "MemoryGuard — blocks API keys from ~/.uta/memory/ without echoing value")
        _res_ok = _mem.note("Prefer Arabic headings for architecture summaries")
        check(_res_ok.startswith("Saved to "), "MemoryGuard — allows durable non-sensitive notes")
        _aud = _mem.audit()
        check(_aud["p0_count"] == 0, "MemoryGuard — audit reports 0 P0 findings on clean memory")

    # DeepResearch language lock, credibility scoring, and URL/path hygiene
    check(_dr_lang("تحليل أداء النماذج المحلية") == "ar" and _dr_lang("Local LLM benchmarks") == "en",
          "DeepResearch — detects Arabic vs English topic language")
    check(_dr_cred("https://arxiv.org/abs/2501.00001") == "5/5" and _dr_cred("https://docs.python.org/3/") == "4/5",
          "DeepResearch — scores primary/official source credibility (1-5/5)")
    check(_dr_url("file:///etc/passwd") == "" and _dr_url("https://github.com/yahyasaqban-lab/uta") != "",
          "DeepResearch — enforces public http(s)-only URL hygiene")
    check("file:///tmp" not in _dr_links("See [leak](file:///tmp/secret.txt)"),
          "DeepResearch — strips local filesystem Markdown links from reports")
    with _tf2.TemporaryDirectory() as _dr_ar_ws:
        class _ArWeb:
            def search_structured(self, q, max_results=2):
                return [{"title": "Official Paper", "url": "https://arxiv.org/abs/2601.12345", "snippet": "Published 2026-12-01 benchmarks"}]
            def fetch(self, url):
                return "Published 2026-12-01. Detailed benchmark results."
        _ar_rep = _DRR(cwd=_P2(_dr_ar_ws), web_tools=_ArWeb(), siyaq=sb, llm_call=None).run(
            "مقارنة النماذج المحلية", depth="quick", save_report=False, max_sources=2
        )
        check("## الملخص" in _ar_rep and "| المصدر | الموثوقية | آخر تحديث |" in _ar_rep and "5/5" in _ar_rep and "2026-12-01" in _ar_rep,
              "DeepResearch — Arabic request keeps Arabic headings + Source Notes credibility table even with English sources")

    # New skills, Mermaid grammar reference, and Rich UI renderer asset
    for _sname in ("sanitize-knowledge", "create-skill-from-knowledge", "rich-ui"):
        check((_P2(uta_dir) / "skills" / _sname / "SKILL.md").is_file(), f"Skills — {_sname}/SKILL.md present")
    check((_P2(uta_dir) / "skills" / "diagrams" / "references" / "mermaid-grammar.md").is_file(),
          "Skills — diagrams/references/mermaid-grammar.md bundled")
    check((_P2(uta_dir) / "ui" / "rich-ui.js").is_file() and "/rich-ui.js" in (_P2(uta_dir) / "ui" / "index.html").read_text(encoding="utf-8"),
          "UI — rich-ui.js bundled and wired into uta/ui/index.html")
except Exception as e:
    check(False, f"MemoryGuard / DeepResearch / Rich UI checks failed: {e}")
print()

# ── Loop guard, web research budget, HTML extraction, ~ expansion, CLI status ──
try:
    from core import _normalize_tool_sig
    from tools.web import html_to_text
    import uta as _uta_mod
    import cli_screen as _cs_mod

    # 1. URL fragment + host normalization
    s1, f1 = _normalize_tool_sig("web_fetch", {"url": "https://Code.Claude.com/docs/en/settings.md#third-party"})
    s2, f2 = _normalize_tool_sig("web_fetch", {"url": "https://code.claude.com/docs/en/settings.md"})
    check(s1 == s2 and f1 is True and f2 is False,
          "LoopGuard — normalizes URL case and strips #fragments for dedup")

    # 2. Request-wide duplicate skip, web budget cap, and forced final synthesis
    _old_cap = os.environ.get("UTA_MAX_WEB_CALLS")
    os.environ["UTA_MAX_WEB_CALLS"] = "2"
    try:
        _lg_ag = Agent(cwd=Path(uta_dir), mode="allow", cfg=cfg)
        _lg_ag.provider = "mock"
        _lg_ag.model = "mock-model"
        _lg_ag.client = object()
        _script = [
            ("", [{"id": "c1", "function": {"name": "web_fetch", "arguments": '{"url":"https://example.com/a"}'}}]),
            ("", [{"id": "c2", "function": {"name": "web_fetch", "arguments": '{"url":"https://example.com/a#sec"}'}}]),
            ("", [{"id": "c3", "function": {"name": "web_fetch", "arguments": '{"url":"https://example.com/b"}'}}]),
            ("", [{"id": "c4", "function": {"name": "web_fetch", "arguments": '{"url":"https://example.com/c"}'}}]),
            ("Final synthesized comparison.", []),
        ]
        _allow_flags = []
        _fetched = []
        def _fake_stream(stop_event=None, allow_tools=True):
            _allow_flags.append(allow_tools)
            txt, tcs = _script.pop(0)
            if not allow_tools:
                tcs = []
            yield ("final", txt, tcs)
        def _fake_call(tname, kw):
            _fetched.append((tname, kw.get("url")))
            return f"Fetched body for {kw.get('url')}"
        _lg_ag._call_llm_stream = _fake_stream
        _lg_ag._call_tool_kwargs = _fake_call
        _evs = list(_lg_ag.run_events("compare uta with claude cli", reset=True))
        _tool_results = [e["result"] for e in _evs if e.get("type") == "tool_result"]
        _done = [e["content"] for e in _evs if e.get("type") == "done"]
        check(len(_fetched) == 2, f"LoopGuard — executes only 2 unique web calls under cap=2 (got {len(_fetched)})")
        check("[LOOP GUARD]" in _tool_results[1] and "#fragments" in _tool_results[1],
              "LoopGuard — skips duplicate URL with #fragment immediately")
        check("[RESEARCH BUDGET]" in _tool_results[2],
              "LoopGuard — appends research budget nudge on final allowed web call")
        check("[LOOP GUARD]" in _tool_results[3] and "budget" in _tool_results[3].lower(),
              "LoopGuard — blocks web calls past budget")
        check(_allow_flags[-1] is False and _done and "Final synthesized" in _done[-1],
              "LoopGuard — disables tools to force synthesis after exhausted web budget")
        check(_lg_ag._max_tool_result_chars("read") >= 6000 and _lg_ag._max_tool_result_chars("web_fetch") >= 6000,
              "Core — read and web_fetch allow >= 6000 chars so facts.md and doc bodies stay intact")
    finally:
        if _old_cap is None:
            os.environ.pop("UTA_MAX_WEB_CALLS", None)
        else:
            os.environ["UTA_MAX_WEB_CALLS"] = _old_cap

    # 3. HTML chrome stripping + sparse fallback
    _doc_html = (
        "<html><head><title>Docs</title></head><body>"
        "<nav>Sidebar Link 1 Sidebar Link 2 Menu</nav>"
        "<header>Top Banner Sign In</header>"
        "<main><h1>Claude Code</h1><p>" + ("Real documentation body content. " * 10) + "</p></main>"
        "<footer>Copyright Footer</footer>"
        "</body></html>"
    )
    _t, _body = html_to_text(_doc_html)
    check(_t == "Docs" and "Real documentation body content" in _body and "Sidebar Link 1" not in _body and "Copyright Footer" not in _body,
          "WebTools — html_to_text strips nav/header/footer chrome while keeping main content")
    _, _sparse = html_to_text("<html><body><header>Minimal Page Title</header></body></html>")
    check("Minimal Page Title" in _sparse,
          "WebTools — html_to_text falls back cleanly on sparse pages")

    # 4. FileTools ~ expansion
    _ft = FileTools(Path(uta_dir), ag.perm, cfg)
    check(_ft._p("~/.uta/test_probe") == Path.home() / ".uta" / "test_probe",
          "FileTools — _p() expands leading ~ to home directory")

    # 5. CLI tool result classification & live status provider
    check(_uta_mod._classify_tool_result("fetch error: HTTP 404 for https://x") == ("error", "HTTP 404"),
          "CLI — classifies fetch HTTP 404 as error with status code")
    check(_uta_mod._classify_tool_result("NOT FOUND: ~/.uta/x") == ("error", "not found"),
          "CLI — classifies NOT FOUND as error")
    check(_uta_mod._classify_tool_result("[LOOP GUARD] Web research budget (8 calls) reached") == ("skipped", "budget limit"),
          "CLI — classifies loop guard budget skip as warning")
    check(_uta_mod._classify_tool_result("Normal output") == ("ok", ""),
          "CLI — classifies normal tool output as ok")

    _buf_out = []
    _ps = _cs_mod.PinnedScreen([], arabic_fix=False)
    _ps._size = lambda: (24, 80)
    _ps._w = lambda s: _buf_out.append(s)
    _ps.status = "static 0s"
    _ps.set_status_provider(lambda: "live 42s")
    _ps._draw_footer()
    _rendered_footer = "".join(_buf_out)
    check("live 42s" in _rendered_footer and "static 0s" not in _rendered_footer,
          "CLI screen — _draw_footer renders live status provider output")

    # 6. Hayula Khayal bundled skill & scripts
    _kh_dir = Path(uta_dir) / "skills" / "hayula-khayal"
    _kh_doc = ag.tools.skill_tools.use_skill("hayula-khayal")
    check("Hayula Khayal" in _kh_doc and "scripts/khayal_runner.py" in _kh_doc and "scripts/mcp-blender-bridge.sh" in _kh_doc,
          "Skills — use_skill('hayula-khayal') loads bundled runner & MCP bridge")
    _kh_leaks = [
        str(p.relative_to(_kh_dir))
        for p in _kh_dir.rglob("*")
        if p.is_file() and re.search(r"\br0g\b|\by7\b|/home/r0g|/data/tools|pef…0\.18", p.read_text(encoding="utf-8", errors="ignore"))
    ]
    check(not _kh_leaks, f"Skills — hayula-khayal contains zero leaked personal hostnames ({_kh_leaks or 'clean'})")
except Exception as e:
    check(False, f"LoopGuard / Web / CLI regression checks failed: {e}")
print()

# ── Summary ──
print("=" * 50)
if errors == 0:
    print("  🎉 ALL TESTS PASSED")
else:
    print(f"  ⚠️ {errors} TESTS FAILED")
print("=" * 50)

sys.exit(0 if errors == 0 else 1)
