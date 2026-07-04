/**
 * Uta VS Code Extension — Hayula Edition
 * Chat with AI, explain code, refactor, generate tests
 * Supports: Uta API (:8765) + Hayula Gateway (:3456)
 */
const vscode = require('vscode')

const UTA_API = 'http://localhost:8765/api'
const HAYULA_GATEWAY = 'http://localhost:3456/v1'

const PROVIDERS = {
  uta: { url: UTA_API + '/chat', format: 'uta' },  
  hayula: { url: HAYULA_GATEWAY + '/chat/completions', format: 'openai', model: 'BinSaqban/Averroes-Q-Instruct' },
}

let currentProvider = 'uta'

function activate(context) {
  console.log('🐉 Uta AI extension activated (Hayula Edition)')

  // Open chat panel
  const openChat = vscode.commands.registerCommand('uta.openChat', () => {
    const panel = vscode.window.createWebviewPanel(
      'utaChat', 'Uta AI', vscode.ViewColumn.Beside,
      { enableScripts: true, retainContextWhenHidden: true }
    )
    panel.webview.html = getChatHtml()
  })

  // Explain code
  const explainCode = vscode.commands.registerCommand('uta.explainCode', async () => {
    const editor = vscode.window.activeTextEditor
    if (!editor) return vscode.window.showWarningMessage('No active editor')
    const selection = editor.document.getText(editor.selection)
    if (!selection) return vscode.window.showWarningMessage('Select some code first')
    const resp = await askAI(`Explain this code:\n\`\`\`\n${selection}\n\`\`\``)
    showResponse('Code Explanation', resp)
  })

  // Refactor
  const refactorCode = vscode.commands.registerCommand('uta.refactorCode', async () => {
    const editor = vscode.window.activeTextEditor
    if (!editor) return
    const selection = editor.document.getText(editor.selection)
    if (!selection) return
    const resp = await askAI(`Refactor this code to be cleaner:\n\`\`\`\n${selection}\n\`\`\``)
    showResponse('Refactored Code', resp)
  })

  // Generate tests
  const generateTests = vscode.commands.registerCommand('uta.generateTests', async () => {
    const editor = vscode.window.activeTextEditor
    if (!editor) return
    const selection = editor.document.getText(editor.selection)
    if (!selection) return
    const resp = await askAI(`Generate unit tests for this code:\n\`\`\`\n${selection}\n\`\`\``)
    showResponse('Generated Tests', resp)
  })

  // Switch provider command
  const switchProvider = vscode.commands.registerCommand('uta.switchProvider', async () => {
    const pick = await vscode.window.showQuickPick(
      ['uta (Uta API :8765)', 'hayula (Hayula Gateway :3456)'],
      { placeHolder: 'Select AI provider' }
    )
    if (pick) {
      currentProvider = pick.startsWith('uta') ? 'uta' : 'hayula'
      vscode.window.showInformationMessage(`🔄 Uta switched to ${currentProvider} provider`)
    }
  })

  context.subscriptions.push(
    openChat, explainCode, refactorCode, generateTests, switchProvider
  )
}

async function askAI(message) {
  const cfg = PROVIDERS[currentProvider]
  try {
    if (cfg.format === 'uta') {
      const res = await fetch(cfg.url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message }),
      })
      const data = await res.json()
      return data.response || 'No response'
    } else {
      // OpenAI-compatible (Hayula Gateway, SAIF, etc.)
      const res = await fetch(cfg.url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model: cfg.model,
          messages: [{ role: 'user', content: message }],
          max_tokens: 2048,
          temperature: 0.3,
        }),
      })
      const data = await res.json()
      return data.choices?.[0]?.message?.content || 'No response'
    }
  } catch (e) {
    return `Error: Make sure provider is running\n${e.message}`
  }
}

function showResponse(title, content) {
  const panel = vscode.window.createWebviewPanel(
    'utaResponse', title, vscode.ViewColumn.Beside, {}
  )
  panel.webview.html = `<!DOCTYPE html>
<html><head><style>
body { font-family: monospace; padding: 16px; background: #1e1e2e; color: #cdd6f4; }
pre { white-space: pre-wrap; word-wrap: break-word; }
code { background: #313244; padding: 2px 6px; border-radius: 3px; }
.badge { display: inline-block; padding: 2px 8px; background: #89b4fa; color: #1e1e2e; border-radius: 10px; font-size: 11px; margin-bottom: 8px; }
</style></head><body>
<div class="badge">🐉 Uta AI · Hayula Edition</div>
<pre>${escapeHtml(content)}</pre></body></html>`
}

function getChatHtml() {
  return `<!DOCTYPE html>
<html><head><style>
body { font-family: sans-serif; padding: 16px; background: #1e1e2e; color: #cdd6f4; }
.toolbar { display: flex; gap: 8px; margin-bottom: 8px; align-items: center; }
.badge { padding: 4px 10px; background: #89b4fa; color: #1e1e2e; border-radius: 12px; font-size: 11px; }
select { padding: 4px; background: #313244; border: 1px solid #45475a; color: #cdd6f4; border-radius: 4px; font-size: 12px; }
input { width: calc(100% - 80px); padding: 8px; margin: 8px 0; background: #313244; border: 1px solid #45475a; color: #cdd6f4; border-radius: 4px; }
button { padding: 8px 16px; background: #89b4fa; color: #1e1e2e; border: none; border-radius: 4px; cursor: pointer; }
#chat { height: 300px; overflow-y: auto; margin-bottom: 8px; }
.msg { margin: 8px 0; padding: 8px; border-radius: 6px; }
.user { background: #313244; color: #a6e3a1; }
.ai { background: #1e1e2e; border-left: 3px solid #89b4fa; color: #cdd6f4; }
</style></head><body>
<div class="toolbar">
  <span class="badge">🐉 Uta AI · Hayula</span>
  <select id="provider" onchange="switchProvider(this.value)">
    <option value="uta">Uta API</option>
    <option value="hayula">Hayula Gateway (SAIF/Averroes)</option>
  </select>
</div>
<div id="chat"><div class="msg ai">Hello! I'm Uta AI connected to Hayula. Ask me about code.</div></div>
<div style="display:flex; gap:4px">
  <input id="input" placeholder="Ask about code..." />
  <button onclick="send()">Send</button>
</div>
<script>
const chat = document.getElementById('chat')
const input = document.getElementById('input')
let provider = 'uta'
function switchProvider(val) { provider = val }
async function send() {
  const text = input.value; input.value = ''
  chat.innerHTML += '<div class="msg user"><strong>You:</strong> ' + esc(text) + '</div>'
  try {
    let resp = ''
    if (provider === 'uta') {
      const r = await fetch('http://localhost:8765/api/chat', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({message:text}) })
      const d = await r.json()
      resp = d.response || ''
    } else {
      const r = await fetch('http://localhost:3456/v1/chat/completions', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({model:'BinSaqban/Averroes-Q-Instruct', messages:[{role:'user',content:text}], max_tokens:2048, temperature:0.3}) })
      const d = await r.json()
      resp = d.choices?.[0]?.message?.content || ''
    }
    chat.innerHTML += '<div class="msg ai"><strong>AI:</strong> ' + esc(resp) + '</div>'
  } catch(e) { chat.innerHTML += '<div class="msg ai" style="color:#f38ba8"><strong>Error:</strong> ' + esc(e.message) + '</div>' }
  chat.scrollTop = chat.scrollHeight
}
function esc(t) { return t.replace(/&/g,'&amp;').replace(/</g,'&lt;') }
input.onkeydown = e => { if(e.key==='Enter') send() }
</script></body></html>`
}

function escapeHtml(text) {
  return text.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
}

module.exports = { activate }
