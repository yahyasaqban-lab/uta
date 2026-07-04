# 🐉 UTA + Hayula IDE — التكامل الكامل

## شنو سوينا؟

### 1️⃣ Hayula IDE يحصل UTA VSIX
- حزمنا `uta-ai-hayula-7.1.0.vsix` — امتداد VS Code يجيب الـ 4 أوامر لـ Hayula IDE
- يدعم **مزودين**:
  - 🟢 **Uta API** (`:8765`) — للـ DeepSeek/Gemini
  - 🔵 **Hayula Gateway** (`:3456`) — للـ SAIF/Averroes/Ollama
- اختصار: `Cmd+Alt+U` يفتح Chat، `Cmd+Alt+E` يشرح كود
- في IDE: `Uta: Switch AI Provider` عشان تبدل بينهم

### 2️⃣ UTA يشبك Hayula Gateway
- ملف `.utarc` محدث — يضم مزود `hayula` يشاور على Gateway (:3456)
- ويضم مزود `hayula_saif` للـ SAIF API (:8443)
- **النظام الافتراضي:** Hayula Gateway

### 3️⃣ Hayula Skills MCP Bridge
- سيرفر MCP: `plugins/hayula-skills/mcp-server.py`
- 4 أدوات MCP جاهزة:
  | الأداة | الوصف |
  |--------|-------|
  | 🐉 `hayula_security_audit` | تحليل أمني للكود |
  | 🐉 `hayula_exploit_poc` | توليد PoC للثغرات |
  | 🐉 `hayula_code_review` | مراجعة كود احترافية |
  | 🐉 `hayula_arabic` | خدمات عربية (ترجمة/شرح/كتابة) |
- أوامر UTA: `/hayula-audit`, `/hayula-review`, `/hayula-exploit`, `/hayula-arabic`

## التثبيت

### في Hayula IDE:
```bash
# من CLI (على M2):
code --install-extension /path/to/uta-ai-hayula-7.1.0.vsix
```

### في UTA:
```bash
# MCP server يشتغل تلقائياً من config
uta --mcp-start hayula-skills

# أو تشغيل يدوي:
python3 plugins/hayula-skills/mcp-server.py

# الأوامر:
/hayula-audit "SELECT * FROM users WHERE id = " + user_input
/hayula-review "def foo(x): return x*2"
/hayula-exploit SQLi --context "login form with POST"
/hayula-arabic "machine learning" --mode explain
```

## الهندسة

```ascii
                    ┌─────────────────────────┐
                    │     Hayula IDE           │
                    │  (VS Code Fork)          │
                    │  + Twinny FIM            │
                    │  + UTA VSIX              │
                    └──────┬──────────────────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
     ┌────────────┐ ┌────────────┐ ┌────────────┐
     │ UTA API    │ │ Hayula     │ │ Hayula     │
     │ :8765      │ │ Gateway    │ │ Skills MCP │
     │ DeepSeek   │ │ :3456      │ │ Bridge     │
     │ Gemini     │ │ SAIF       │ │ 🐉 4 tools │
     └────────────┘ │ Averroes   │ └────────────┘
                    │ Ollama     │
                    └────────────┘
```

## الملفات

| الملف | الموقع |
|-------|--------|
| UTA VSIX | `uta/vscode-extension/uta-ai-hayula-7.1.0.vsix` |
| MCP Server | `uta/plugins/hayula-skills/mcp-server.py` |
| Plugin Manifest | `uta/plugins/hayula-skills/plugin.json` |
| UTA Config | `uta/.utarc` |
