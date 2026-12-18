# 🐉 UTA × Hayula Agents & Hayula IDE — التكامل الكامل

يعمل **Uta** و **[Hayula Agents](https://github.com/yahyasaqban-lab/hayula-agents)** كلٌّ منهما بشكل مستقل تماماً، وعند وجودهما معاً يتكاملان تلقائياً بدون إعدادات معقدة.

---

## 1️⃣ التكامل الثنائي مع `hayula-agents`

### أ) ربط أدوات Uta (22 أداة برمجية) داخل Hayula عبر MCP
أمر واحد يسجّل سيرفر MCP الخاص بـ Uta داخل `~/hayula-agents/config.yaml`:

```bash
uta integrate
# أو من داخل محادثة Uta التفاعلية:
/integrate
```

بذلك يحصل `hayula` فوراً على أدوات Uta الكاملة (`read`, `write`, `edit`, `bash`, `grep`, `glob`, `git_status`, `git_diff`, `lsp_diagnostics`, …).

### ب) استخدام Uta كمزوّد ذكاء اصطناعي لـ Hayula (`--provider uta`)
شغّل سيرفر Uta المحلي (`uta api` أو `uta web` على المنفذ `:8765`) ثم وجّه Hayula إليه:

```bash
uta api
hayula --provider uta "افحص المشروع وأصلح الأخطاء البرمجية"
```
كما يظهر خيار **`uta`** مباشرة في `hayula setup` ولوحة التحكم `hayula dashboard`.

### ج) تفويض المهام من Uta إلى Hayula (`hayula_run` و `/hayula`)
يستطيع Uta استدعاء `hayula-agents` لتنفيذ مهام البحث المتوازي (`--plan`) والمهام العربية والويب:

```text
❯ /hayula ابحث عن أحدث مكتبات بايثون لتحليل البيانات واكتب مقارنة
```
أو تلقائياً عبر أداة الوكيل المدمجة `hayula_run(task, plan=True)`.

### د) مشاركة مفاتيح API تلقائياً
يقرأ Uta المفاتيح المحفوظة في `~/hayula-agents/secrets.env` (أو `$HAYULA_HOME/secrets.env`) كخيار احتياطي تلقائي بدون الحاجة لإدخال المفاتيح مرتين.

---

## 2️⃣ تكامل Hayula IDE + امتداد VS Code / Chrome

- **امتداد VS Code (`vscode-extension/uta-ai-hayula-7.1.0.vsix`)**: بث حي عبر WebSocket (`ws://localhost:8765/ws/chat-enhanced`)، بطاقات الأدوات والموافقات، وزر **Apply** لتطبيق التعديلات مباشرة في المحرر.
  ```bash
  code --install-extension vscode-extension/uta-ai-hayula-7.1.0.vsix
  ```
- **امتداد Chrome (`extension/`)**: لوحة جانبية متصلة بنفس محرك Uta المحلي.
- **Hayula Gateway (`:3456`)**: مدعوم كمزوّد أصلي (`hayula`) داخل Uta لتشغيل نماذج Averroes / SAIF / Ollama.

---

## الهندسة المعمارية

```ascii
         ┌──────────────────────┐        MCP (22 tools)       ┌──────────────────────┐
         │      Uta Engine      │ ◄────────────────────────── │    Hayula Agents     │
         │  CLI · TUI · Web IDE │ ──────────────────────────► │  Arabic-first Agent  │
         │  VS Code · Chrome    │   hayula_run / /hayula      │  Plan Sub-Agents     │
         │  http://:8765/v1     │ ◄────────────────────────── │  --provider uta      │
         └──────────┬───────────┘      OpenAI /v1 proxy       └──────────┬───────────┘
                    │                                                    │
                    └──────────────────► secrets.env ◄───────────────────┘
                                  (Ollama / Cloud / Hayula :3456)
```
