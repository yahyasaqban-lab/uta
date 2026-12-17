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
    panel.webview.onDidReceiveMessage(async (msg) => {
      if (msg.type === 'applyCode' && msg.code) {
        const editor = vscode.window.activeTextEditor
        if (!editor) return vscode.window.showWarningMessage('Open a file in the editor to apply code.')
        await editor.edit(editBuilder => {
          if (!editor.selection.isEmpty) {
            editBuilder.replace(editor.selection, msg.code)
          } else {
            editBuilder.insert(editor.selection.active, msg.code)
          }
        })
        vscode.window.showInformationMessage('✅ Applied code from Uta AI')
      }
    })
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

  // Switch provider/model command (live from Uta API)
  const switchProvider = vscode.commands.registerCommand('uta.switchProvider', async () => {
    try {
      const r = await fetch(`${UTA_API}/models`)
      const data = await r.json()
      const items = (data.models || []).map(m => ({
        label: `${m.provider}/${m.id}`,
        description: m.local ? 'Local' : 'Cloud',
        provider: m.provider,
        model: m.id,
      }))
      if (items.length === 0) {
        items.push(
          { label: 'uta (default)', provider: null, model: 'auto' },
          { label: 'hayula/BinSaqban/Averroes-Q-Instruct', provider: 'hayula', model: 'BinSaqban/Averroes-Q-Instruct' },
        )
      }
      const pick = await vscode.window.showQuickPick(items, { placeHolder: 'Select Local or Cloud Model' })
      if (pick) {
        await fetch(`${UTA_API}/config`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ model: pick.model, provider: pick.provider }),
        })
        vscode.window.showInformationMessage(`🔄 Uta switched to ${pick.label}`)
      }
    } catch (e) {
      vscode.window.showErrorMessage(`Could not reach Uta API (:8765): ${e.message}`)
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
<div class="badge">🐉 Uta AI</div>
<pre>${escapeHtml(content)}</pre></body></html>`
}

function getChatHtml() {
  return `<!DOCTYPE html>
<html><head><style>
body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; padding: 12px; background: #181825; color: #cdd6f4; display: flex; flex-direction: column; height: 100vh; box-sizing: border-box; margin: 0; }
.toolbar { display: flex; gap: 8px; margin-bottom: 8px; align-items: center; }
.badge { padding: 4px 10px; background: #89b4fa; color: #1e1e2e; border-radius: 12px; font-size: 11px; font-weight: 700; }
select { flex: 1; padding: 4px 8px; background: #313244; border: 1px solid #45475a; color: #cdd6f4; border-radius: 6px; font-size: 12px; }
button { padding: 6px 12px; background: #89b4fa; color: #1e1e2e; border: none; border-radius: 6px; cursor: pointer; font-weight: 600; font-size: 12px; }
button.stop { background: #f38ba8; }
#chat { flex: 1; overflow-y: auto; margin-bottom: 8px; display: flex; flex-direction: column; gap: 8px; }
.msg { padding: 8px 10px; border-radius: 8px; font-size: 13px; line-height: 1.45; white-space: pre-wrap; word-break: break-word; }
.user { background: #313244; color: #a6e3a1; align-self: flex-end; max-width: 90%; }
.ai { background: #1e1e2e; border-left: 3px solid #89b4fa; color: #cdd6f4; }
.tool { font-size: 11px; background: #11111b; border: 1px solid #45475a; border-radius: 6px; padding: 4px 8px; color: #94e2d5; margin: 4px 0; }
.approval { background: rgba(249,226,175,0.12); border: 1px solid #f9e2af; border-radius: 8px; padding: 8px; font-size: 12px; }
.approval button { margin-right: 6px; margin-top: 6px; }
.code-wrap { position: relative; background: #11111b; border-radius: 6px; padding: 8px; margin: 6px 0; }
.apply-btn { position: absolute; top: 4px; right: 4px; padding: 2px 8px; font-size: 11px; background: #a6e3a1; color: #11111b; }
.composer { display: flex; gap: 6px; }
textarea { flex: 1; padding: 8px; background: #313244; border: 1px solid #45475a; color: #cdd6f4; border-radius: 6px; resize: none; font-family: inherit; font-size: 13px; }
</style></head><body>
<div class="toolbar">
  <span class="badge">🐉 Uta Agent</span>
  <select id="modelSelect"></select>
  <button onclick="resetChat()" title="New Chat">↺</button>
</div>
<div id="chat"><div class="msg ai">Connected to Uta Agent (:8765). Ask me to inspect, edit, or run commands.</div></div>
<div class="composer">
  <textarea id="input" rows="2" placeholder="Ask Uta Agent... (Enter to send)"></textarea>
  <button id="sendBtn" onclick="send()">Send</button>
</div>
<script>
const vscode = acquireVsCodeApi()
const chat = document.getElementById('chat')
const input = document.getElementById('input')
const modelSelect = document.getElementById('modelSelect')
const sendBtn = document.getElementById('sendBtn')
let ws = null, streamingDiv = null, streamingText = '', isStreaming = false

async function loadModels() {
  try {
    const r = await fetch('http://localhost:8765/api/models')
    const d = await r.json()
    modelSelect.innerHTML = ''
    const cur = d.current || {}
    const models = d.models || []
    if (cur.model) {
      const opt = document.createElement('option')
      opt.value = (cur.provider || '') + '::' + cur.model
      opt.textContent = (cur.provider ? cur.provider + '/' : '') + cur.model
      modelSelect.appendChild(opt)
    }
    models.forEach(m => {
      const val = m.provider + '::' + m.id
      if ([...modelSelect.options].some(o => o.value === val)) return
      const opt = document.createElement('option')
      opt.value = val
      opt.textContent = m.provider + '/' + m.id + (m.local ? ' (Local)' : ' (Cloud)')
      modelSelect.appendChild(opt)
    })
  } catch {}
}

function connectWs() {
  ws = new WebSocket('ws://localhost:8765/ws/chat-enhanced')
  ws.onmessage = (e) => {
    const d = JSON.parse(e.data)
    if (d.type === 'stream' || d.type === 'token') {
      if (!streamingDiv) {
        streamingDiv = document.createElement('div')
        streamingDiv.className = 'msg ai'
        chat.appendChild(streamingDiv)
      }
      streamingText += (d.content || '')
      streamingDiv.textContent = streamingText
      chat.scrollTop = chat.scrollHeight
    } else if (d.type === 'tool_start') {
      const t = document.createElement('div')
      t.className = 'tool'
      t.id = 'tool-' + d.id
      t.textContent = '⏳ ' + d.name + '(' + (d.args || '') + ')'
      chat.appendChild(t)
      chat.scrollTop = chat.scrollHeight
    } else if (d.type === 'tool_result') {
      const t = document.getElementById('tool-' + d.id)
      if (t) t.textContent = '✅ ' + d.name + ': ' + (d.result || '').slice(0, 140)
    } else if (d.type === 'approval_required') {
      const box = document.createElement('div')
      box.className = 'approval'
      box.innerHTML = '<div><strong>⚠️ Allow ' + esc(d.level) + ':</strong> ' + esc(d.command) + '</div>'
      const b1 = document.createElement('button'); b1.textContent = 'Allow'; b1.onclick = () => { ws.send(JSON.stringify({type:'approval_response', id:d.id, approved:true})); box.remove() }
      const b2 = document.createElement('button'); b2.textContent = 'Deny'; b2.className='stop'; b2.onclick = () => { ws.send(JSON.stringify({type:'approval_response', id:d.id, approved:false})); box.remove() }
      box.append(b1, b2)
      chat.appendChild(box)
    } else if (d.type === 'done' || d.type === 'error') {
      setStreaming(false)
      if (!streamingDiv) {
        streamingDiv = document.createElement('div')
        streamingDiv.className = 'msg ai'
        chat.appendChild(streamingDiv)
      }
      renderFinal(streamingDiv, d.content || d.message || streamingText)
      streamingDiv = null; streamingText = ''
      chat.scrollTop = chat.scrollHeight
    }
  }
  ws.onclose = () => setTimeout(connectWs, 2000)
}

function renderFinal(el, text) {
  el.innerHTML = ''
  const parts = text.split(/(\`\`\`[\\s\\S]*?\`\`\`)/g)
  parts.forEach(p => {
    if (p.startsWith('\`\`\`')) {
      const code = p.replace(/^\`\`\`[a-zA-Z]*\\n?/, '').replace(/\`\`\`$/, '')
      const wrap = document.createElement('div'); wrap.className = 'code-wrap'
      const btn = document.createElement('button'); btn.className = 'apply-btn'; btn.textContent = 'Apply'
      btn.onclick = () => vscode.postMessage({ type: 'applyCode', code })
      const pre = document.createElement('pre'); pre.style.margin='0'; pre.textContent = code
      wrap.append(btn, pre); el.appendChild(wrap)
    } else if (p) {
      const span = document.createElement('span'); span.textContent = p; el.appendChild(span)
    }
  })
}

function setStreaming(val) {
  isStreaming = val
  sendBtn.textContent = val ? 'Stop' : 'Send'
  sendBtn.className = val ? 'stop' : ''
}

function send() {
  if (isStreaming) {
    ws?.send(JSON.stringify({ type: 'stop' }))
    return
  }
  const text = input.value.trim()
  if (!text || !ws || ws.readyState !== 1) return
  input.value = ''
  const u = document.createElement('div'); u.className = 'msg user'; u.textContent = text
  chat.appendChild(u)
  setStreaming(true)
  streamingDiv = null; streamingText = ''
  const [provider, model] = (modelSelect.value || '').split('::')
  ws.send(JSON.stringify({ type: 'chat', message: text, model: model || undefined, provider: provider || undefined }))
  chat.scrollTop = chat.scrollHeight
}

function resetChat() {
  ws?.send(JSON.stringify({ type: 'reset' }))
  chat.innerHTML = '<div class="msg ai">New conversation started.</div>'
}

function esc(t) { return String(t || '').replace(/&/g,'&amp;').replace(/</g,'&lt;') }
input.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }
loadModels(); connectWs()
</script></body></html>`
}

function escapeHtml(text) {
  return text.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
}

module.exports = { activate }
