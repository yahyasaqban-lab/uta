import React, { useState, useEffect, useRef, useCallback } from 'react'
import Editor from '@monaco-editor/react'
import FileTree from './components/FileTree.jsx'
import ChatPanel from './components/ChatPanel.jsx'
import TerminalPanel from './components/TerminalPanel.jsx'
import BottomPanel from './components/BottomPanel.jsx'
import StatusBar from './components/StatusBar.jsx'

const ACTIVITIES = [
  { id: 'files', icon: '📁', label: 'Explorer' },
  { id: 'search', icon: '🔍', label: 'Search' },
  { id: 'chat', icon: '💬', label: 'Chat' },
  { id: 'git', icon: '⎇', label: 'Source Control' },
]

const FILE_ICONS = {
  py: '🐍', js: '📜', jsx: '⚛️', ts: '📘', tsx: '⚛️',
  html: '🌐', css: '🎨', json: '📋', md: '📝', rs: '🦀',
  go: '🔷', java: '☕', sh: '💻', yaml: '⚙️', yml: '⚙️',
  toml: '📦', xml: '📄', sql: '🗃️', rb: '💎', php: '🐘',
  swift: '🍎', kt: '🏗️', dart: '🎯', txt: '📄', env: '🔒',
}

const UTA_LOGO = `
██╗   ██╗████████╗ █████╗ 
██║   ██║╚══██╔══╝██╔══██╗
██║   ██║   ██║   ███████║
██║   ██║   ██║   ██╔══██║
╚██████╔╝   ██║   ██║  ██║
 ╚═════╝    ╚═╝   ╚═╝  ╚═╝
`

export default function App() {
  const [activity, setActivity] = useState('files')
  const [files, setFiles] = useState([])
  const [currentFile, setCurrentFile] = useState(null)
  const [editorContent, setEditorContent] = useState('')
  const [ws, setWs] = useState(null)
  const [status, setStatus] = useState({ model: 'deepseek-chat' })
  const [bottomTab, setBottomTab] = useState('terminal')
  const [terminalLines, setTerminalLines] = useState([
    '🐉 Uta Terminal v7.0',
    'Type commands or use /chat for AI assistance.',
    '',
  ])
  const [chatMessages, setChatMessages] = useState([
    { sender: 'assistant', text: 'Welcome to Uta v7! How can I help you?' },
  ])
  const [connected, setConnected] = useState(false)

  // Connect WebSocket
  useEffect(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}/ws/chat`
    const socket = new WebSocket(wsUrl)
    socket.onopen = () => { setConnected(true); setStatus(s => ({ ...s, ws: 'connected' })) }
    socket.onclose = () => { setConnected(false); setStatus(s => ({ ...s, ws: 'disconnected' })) }
    socket.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data)
        if (data.type === 'response') {
          setChatMessages(prev => [...prev, { sender: 'assistant', text: data.content }])
        }
      } catch {}
    }
    setWs(socket)
    return () => socket.close()
  }, [])

  // Load file tree
  useEffect(() => {
    fetch('/api/files/tree?path=.')
      .then(r => r.json())
      .then(d => setFiles(d.tree || []))
      .catch(() => {})
    fetch('/api/health')
      .then(r => r.json())
      .then(d => setStatus(s => ({ ...s, cwd: d.cwd })))
      .catch(() => {})
  }, [])

  const openFile = useCallback(async (path) => {
    try {
      const res = await fetch('/api/files/read', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path }),
      })
      const data = await res.json()
      setCurrentFile(path)
      setEditorContent(data.content)
    } catch {}
  }, [])

  const sendMessage = useCallback((text) => {
    if (!text.trim() || !ws) return
    setChatMessages(prev => [...prev, { sender: 'user', text }])
    ws.send(JSON.stringify({ message: text }))
  }, [ws])

  const executeCommand = useCallback(async (cmd) => {
    setTerminalLines(prev => [...prev, `$ ${cmd}`])
    try {
      const res = await fetch('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: `Run terminal command and return output: ${cmd}`, model: 'auto' }),
      })
      const data = await res.json()
      setTerminalLines(prev => [...prev, data.response || '✔ Done', ''])
    } catch (e) {
      setTerminalLines(prev => [...prev, `❌ Error: ${e.message}`, ''])
    }
  }, [])

  return (
    <div className="app-layout">
      {/* Activity Bar */}
      <div className="activity-bar">
        {ACTIVITIES.map(a => (
          <div
            key={a.id}
            className={`activity-icon ${activity === a.id ? 'active' : ''}`}
            onClick={() => setActivity(a.id)}
            title={a.label}
          >
            {a.icon}
          </div>
        ))}
        <div className="activity-spacer" />
        <div className="activity-icon" title="Settings">⚙️</div>
      </div>

      {/* Sidebar */}
      <div className="sidebar">
        <div className="sidebar-header">EXPLORER</div>
        <div className="sidebar-content">
          <FileTree files={files} onSelect={openFile} currentFile={currentFile} icons={FILE_ICONS} />
        </div>
      </div>

      {/* Main */}
      <div className="main-area">
        {/* Tab Bar */}
        <div className="tab-bar">
          <div className="tab active">
            <span>{currentFile ? getIcon(currentFile, FILE_ICONS) : '📄'}</span>
            {currentFile ? currentFile.split('/').pop() : 'Welcome'}
          </div>
        </div>

        {/* Editor / Welcome */}
        <div className="editor-container">
          {currentFile ? (
            <Editor
              theme="vs-dark"
              language={getLang(currentFile)}
              value={editorContent}
              onChange={setEditorContent}
              options={{
                fontSize: 14,
                fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
                minimap: { enabled: true },
                scrollBeyondLastLine: false,
                lineNumbers: 'on',
                renderWhitespace: 'selection',
                tabSize: 2,
                automaticLayout: true,
              }}
            />
          ) : (
            <div className="welcome">
              <pre className="welcome-logo">{UTA_LOGO}</pre>
              <div className="welcome-title">Uta v7 — AI Coding Environment</div>
              <div className="welcome-subtitle">Open a file from the explorer or ask the AI for help</div>
              <div className="welcome-shortcuts">
                {[
                  { key: 'Ctrl+P', label: 'Quick Open' },
                  { key: 'Ctrl+Shift+P', label: 'Command Palette' },
                  { key: 'Ctrl+`', label: 'Toggle Terminal' },
                  { key: 'Ctrl+B', label: 'Toggle Sidebar' },
                ].map(s => (
                  <div key={s.key} className="shortcut">
                    <div className="shortcut-key">{s.key}</div>
                    <div className="shortcut-label">{s.label}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Bottom Panel */}
        <BottomPanel
          tab={bottomTab}
          onTabChange={setBottomTab}
          terminalLines={terminalLines}
          chatMessages={chatMessages}
          onSendMessage={sendMessage}
          onExecuteCommand={executeCommand}
        />
      </div>

      {/* Status Bar */}
      <StatusBar status={status} currentFile={currentFile} />
    </div>
  )
}

function getIcon(path, icons) {
  const ext = path.split('.').pop()
  return icons[ext] || '📄'
}

function getLang(path) {
  const map = {
    py: 'python', js: 'javascript', jsx: 'javascript', ts: 'typescript',
    tsx: 'typescript', html: 'html', css: 'css', json: 'json',
    md: 'markdown', rs: 'rust', go: 'go', java: 'java',
    sh: 'shell', yaml: 'yaml', yml: 'yaml', xml: 'xml',
    sql: 'sql', rb: 'ruby', php: 'php', swift: 'swift',
    kt: 'kotlin', dart: 'dart', c: 'c', cpp: 'cpp',
  }
  return map[path.split('.').pop()] || 'plaintext'
}
