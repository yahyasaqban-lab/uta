/**
 * Uta VS Code Extension
 * Chat with AI, explain code, refactor, generate tests
 */
const vscode = require('vscode')

const API_URL = 'http://localhost:8765/api'

function activate(context) {
  console.log('🐉 Uta AI extension activated')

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
    
    const resp = await askUta(`Explain this code:\n\`\`\`\n${selection}\n\`\`\``)
    showResponse('Code Explanation', resp)
  })

  // Refactor
  const refactorCode = vscode.commands.registerCommand('uta.refactorCode', async () => {
    const editor = vscode.window.activeTextEditor
    if (!editor) return
    const selection = editor.document.getText(editor.selection)
    if (!selection) return
    
    const resp = await askUta(`Refactor this code to be cleaner and more maintainable:\n\`\`\`\n${selection}\n\`\`\``)
    showResponse('Refactored Code', resp)
  })

  // Generate tests
  const generateTests = vscode.commands.registerCommand('uta.generateTests', async () => {
    const editor = vscode.window.activeTextEditor
    if (!editor) return
    const selection = editor.document.getText(editor.selection)
    if (!selection) return
    
    const resp = await askUta(`Generate unit tests for this code:\n\`\`\`\n${selection}\n\`\`\``)
    showResponse('Generated Tests', resp)
  })

  context.subscriptions.push(openChat, explainCode, refactorCode, generateTests)
}

async function askUta(message) {
  try {
    const res = await fetch(API_URL + '/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message }),
    })
    const data = await res.json()
    return data.response || 'No response'
  } catch (e) {
    return `Error: Make sure Uta server is running (port 8765)\n${e.message}`
  }
}

function showResponse(title, content) {
  const panel = vscode.window.createWebviewPanel('utaResponse', title, vscode.ViewColumn.Beside, {})
  panel.webview.html = `<!DOCTYPE html>
<html><head><style>
body { font-family: monospace; padding: 16px; background: #1e1e2e; color: #cdd6f4; }
pre { white-space: pre-wrap; word-wrap: break-word; }
</style></head><body><pre>${escapeHtml(content)}</pre></body></html>`
}

function getChatHtml() {
  return `<!DOCTYPE html>
<html><head><style>
body { font-family: sans-serif; padding: 16px; background: #1e1e2e; color: #cdd6f4; }
input { width: 100%; padding: 8px; margin: 8px 0; background: #313244; border: 1px solid #45475a; color: #cdd6f4; border-radius: 4px; }
button { padding: 8px 16px; background: #89b4fa; color: #1e1e2e; border: none; border-radius: 4px; cursor: pointer; }
#chat { height: 300px; overflow-y: auto; margin-bottom: 8px; }
.msg { margin: 8px 0; }
.user { color: #a6e3a1; }
.ai { color: #89b4fa; }
</style></head><body>
<h2>🐉 Uta AI</h2>
<div id="chat"></div>
<input id="input" placeholder="Ask about code..." />
<button onclick="send()">Send</button>
<script>
const chat = document.getElementById('chat')
const input = document.getElementById('input')
const API = 'http://localhost:8765/api'
async function send() {
  const text = input.value; input.value = ''
  chat.innerHTML += '<div class="msg user"><strong>You:</strong> ' + escapeHtml(text) + '</div>'
  try {
    const r = await fetch(API + '/chat', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({message:text}) })
    const d = await r.json()
    chat.innerHTML += '<div class="msg ai"><strong>Uta:</strong> ' + escapeHtml(d.response||'') + '</div>'
  } catch(e) { chat.innerHTML += '<div class="msg" style="color:#f38ba8"><strong>Error:</strong> Server not running</div>' }
  chat.scrollTop = chat.scrollHeight
}
function escapeHtml(t) { return t.replace(/&/g,'&amp;').replace(/</g,'&lt;') }
input.onkeydown = e => { if(e.key==='Enter') send() }
</script></body></html>`
}

function escapeHtml(text) {
  return text.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
}

module.exports = { activate }
