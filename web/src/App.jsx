import React, { useState, useEffect, useRef, useCallback, useMemo } from 'react'
import Editor from '@monaco-editor/react'
import TopToolbar from './components/TopToolbar.jsx'
import FileTree from './components/FileTree.jsx'
import FloatingChat from './components/FloatingChat.jsx'
import TerminalPanel from './components/TerminalPanel.jsx'
import GitPanel from './components/GitPanel.jsx'
import SearchPanel from './components/SearchPanel.jsx'
import DiffViewer from './components/DiffViewer.jsx'
import CommandPalette from './components/CommandPalette.jsx'
import QuickOpen from './components/QuickOpen.jsx'
import ContextMenu from './components/ContextMenu.jsx'
import MemoryPanel from './components/MemoryPanel'
import PermissionModal from './components/PermissionModal.jsx'
import ThemeSelector from './components/ThemeSelector.jsx'
import McpPanel from './components/McpPanel.jsx'
import { loadTheme } from './themes.js'
import { fetchFileTree, readFile, writeFile, getIcon, getLang, fetchHealth, fetchConfig, fetchGitStatus, fetchGitBranches, aiCodeAction, UTA_LOGO, aiComplete, aiInlineEdit } from './utils.js'

export default function App() {
  const [activity, setActivity] = useState('files')
  const [sidebarVisible, setSidebarVisible] = useState(true)
  const [chatOpen, setChatOpen] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const [sidebarWidth, setSidebarWidth] = useState(260)
  const [bottomTab, setBottomTab] = useState('terminal')
  const [bottomHeight, setBottomHeight] = useState(180)
  const [resizing, setResizing] = useState(null)

  const [files, setFiles] = useState([])
  const [openTabs, setOpenTabs] = useState([])
  const [currentFile, setCurrentFile] = useState(null)
  const [editorContent, setEditorContent] = useState('')
  const [fileContents, setFileContents] = useState({})
  const [originalContents, setOriginalContents] = useState({})
  const [cursorPosition, setCursorPosition] = useState({ lineNumber: 1, column: 1 })
  const [diffView, setDiffView] = useState(null)
  const [diffOriginal, setDiffOriginal] = useState('')
  const [diffModified, setDiffModified] = useState('')

  const [connected, setConnected] = useState(false)
  const [status, setStatus] = useState({ model: 'deepseek-chat', ws: 'disconnected', cwd: '' })
  const chatWsRef = useRef(null)
  const terminalWsRef = useRef(null)
  const editorRef = useRef(null)
  const monacoRef = useRef(null)

  const [chatMessages, setChatMessages] = useState([{ sender: 'assistant', text: 'Welcome to Uta v7! How can I help you?' }])
  const [streamingText, setStreamingText] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)
  const [chatModel, setChatModel] = useState('deepseek-chat')

  const [currentBranch, setCurrentBranch] = useState('main')
  const [branchList, setBranchList] = useState([])
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false)
  const [quickOpenOpen, setQuickOpenOpen] = useState(false)
  const [contextMenu, setContextMenu] = useState({ visible: false, x: 0, y: 0, text: '' })
  const [problems, setProblems] = useState([])
  const [outputText, setOutputText] = useState('')
  const [ghostText, setGhostText] = useState(null)

  // Permission & theme state
  const [permissionProfile, setPermissionProfile] = useState('full_trust')
  const [permissionToggles, setPermissionToggles] = useState(null)
  const [permissionModalOpen, setPermissionModalOpen] = useState(false)
  const [currentTheme, setCurrentTheme] = useState(loadTheme())
  const [settingsOpen, setSettingsOpen] = useState(false)

  // Init
  useEffect(() => {
    fetchHealth().then(d => { setStatus(s => ({ ...s, cwd: d.cwd || '' })); setConnected(true) }).catch(() => setConnected(false))
    fetchConfig().then(d => { if (d.model) setStatus(s => ({ ...s, model: d.model })); if (d.chat_model) setChatModel(d.chat_model) }).catch(() => {})
    fetchFileTree('.').then(d => setFiles(d.tree || [])).catch(() => {})
    fetchGitStatus().then(d => { setCurrentBranch(d.branch || 'main') }).catch(() => {})
    fetchGitBranches().then(d => { setBranchList(d.branches || []); if (d.current) setCurrentBranch(d.current) }).catch(() => {})
  }, [])

  // Chat WS
  useEffect(() => {
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(proto + '//' + window.location.host + '/ws/chat-enhanced')
    ws.onopen = () => { setStatus(s => ({ ...s, ws: 'connected' })); setConnected(true) }
    ws.onclose = () => setStatus(s => ({ ...s, ws: 'disconnected' }))
    ws.onmessage = (e) => {
      try {
        const d = JSON.parse(e.data)
        if (d.type === 'stream') { setIsStreaming(true); setStreamingText(prev => prev + (d.content || '')) }
        else if (d.type === 'response' || d.type === 'done') { setIsStreaming(false); setChatMessages(prev => [...prev, { sender: 'assistant', text: d.content || streamingText }]); setStreamingText('') }
        else if (d.type === 'error') { setIsStreaming(false); setStreamingText(''); setChatMessages(prev => [...prev, { sender: 'assistant', text: '❌ Error: ' + d.message }]) }
      } catch { if (typeof e.data === 'string') { setIsStreaming(true); setStreamingText(prev => prev + e.data) } }
    }
    chatWsRef.current = ws
    return () => ws.close()
  }, [])

  // Terminal WS
  const [terminalConnected, setTerminalConnected] = useState(false)
  useEffect(() => {
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(proto + '//' + window.location.host + '/ws/terminal')
    ws.onopen = () => setTerminalConnected(true)
    ws.onclose = () => setTerminalConnected(false)
    ws.onerror = () => setTerminalConnected(false)
    terminalWsRef.current = ws
    return () => ws.close()
  }, [])

  const openFile = useCallback(async (path) => {
    try {
      const data = await readFile(path)
      const content = data.content
      setOpenTabs(prev => prev.find(t => t.path === path) ? prev : [...prev, { path, name: path.split('/').pop(), dirty: false }])
      setCurrentFile(path)
      setEditorContent(content)
      setFileContents(prev => ({ ...prev, [path]: content }))
      setOriginalContents(prev => ({ ...prev, [path]: content }))
      setDiffView(null)
      return content
    } catch { return '' }
  }, [])

  const saveFile = useCallback(async () => {
    if (!currentFile) return
    try {
      await writeFile(currentFile, editorContent)
      setFileContents(prev => ({ ...prev, [currentFile]: editorContent }))
      setOriginalContents(prev => ({ ...prev, [currentFile]: editorContent }))
      setOpenTabs(prev => prev.map(t => t.path === currentFile ? { ...t, dirty: false } : t))
    } catch (e) { console.error('Save failed:', e) }
  }, [currentFile, editorContent])

  const closeTab = useCallback((path) => {
    setOpenTabs(prev => prev.filter(t => t.path !== path))
    if (currentFile === path) {
      const tabs = openTabs.filter(t => t.path !== path)
      if (tabs.length > 0) { const last = tabs[tabs.length - 1]; setCurrentFile(last.path); setEditorContent(fileContents[last.path] || '') }
      else { setCurrentFile(null); setEditorContent('') }
    }
  }, [currentFile, openTabs, fileContents])

  const selectTab = useCallback((path) => { setCurrentFile(path); setEditorContent(fileContents[path] || ''); setDiffView(null) }, [fileContents])

  const handleEditorChange = useCallback((value) => {
    setEditorContent(value)
    if (currentFile && originalContents[currentFile] !== value) setOpenTabs(prev => prev.map(t => t.path === currentFile ? { ...t, dirty: true } : t))
    else if (currentFile) setOpenTabs(prev => prev.map(t => t.path === currentFile ? { ...t, dirty: false } : t))
  }, [currentFile, originalContents])

  const sendMessage = useCallback((text) => {
    if (!text.trim() || !chatWsRef.current) return
    const ws = chatWsRef.current
    if (ws.readyState !== WebSocket.OPEN) { setChatMessages(prev => [...prev, { sender: 'assistant', text: '⚠ Not connected to chat server.' }]); return }
    setChatMessages(prev => [...prev, { sender: 'user', text }])
    setIsStreaming(true)
    setStreamingText('')
    ws.send(JSON.stringify({ message: text, model: chatModel }))
  }, [chatModel])

  const handleProfileChange = useCallback((profile, toggles) => {
    setPermissionProfile(profile)
    setPermissionToggles(toggles)
    fetch('/api/permissions/profile', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ profile, toggles }) }).catch(() => {})
  }, [])

  const handleThemeChange = useCallback((themeId) => {
    setCurrentTheme(themeId)
  }, [])

  const newChat = useCallback(() => {
    setChatMessages([{ sender: 'assistant', text: 'New conversation started. How can I help?' }])
    setStreamingText(''); setIsStreaming(false)
  }, [])

  const handleCommand = useCallback((cmdId) => {
    switch (cmdId) {
      case 'open-file': setQuickOpenOpen(true); break
      case 'git-commit': setActivity('git'); break
      case 'git-pull': fetchGitStatus().then(() => { setChatMessages(prev => [...prev, { sender: 'assistant', text: '✅ Git pull completed.' }]) }).catch(e => { setChatMessages(prev => [...prev, { sender: 'assistant', text: '❌ Pull failed: ' + e.message }]) }); break
      case 'toggle-terminal': setBottomTab(prev => prev === 'terminal' ? 'chat' : 'terminal'); break
      case 'toggle-sidebar': setSidebarVisible(v => !v); break
      case 'toggle-chat': setChatOpen(v => !v); break
      case 'save-file': saveFile(); break
      case 'new-chat': newChat(); setChatOpen(true); break
      case 'close-tab': if (currentFile) closeTab(currentFile); break
      default: break
    }
  }, [saveFile, closeTab, currentFile, newChat])

  // Keyboard shortcuts
  useEffect(() => {
    const handler = (e) => {
      if (e.ctrlKey && e.key === 's') { e.preventDefault(); saveFile(); return }
      if (e.ctrlKey && e.key === 'p') { e.preventDefault(); setQuickOpenOpen(true); return }
      if (e.ctrlKey && e.shiftKey && e.key === 'p') { e.preventDefault(); setCommandPaletteOpen(true); return }
      if (e.ctrlKey && e.key === 'b') { e.preventDefault(); setSidebarVisible(v => !v); return }
      if (e.ctrlKey && e.key === '`') { e.preventDefault(); setBottomTab(prev => prev === 'terminal' ? 'chat' : 'terminal'); return }
      if (e.ctrlKey && e.key === 'i') { e.preventDefault(); handleInlineEdit(); return }
      if (e.key === 'Escape') { if (commandPaletteOpen) setCommandPaletteOpen(false); else if (quickOpenOpen) setQuickOpenOpen(false) }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [saveFile, commandPaletteOpen, quickOpenOpen])

  const handleInlineEdit = useCallback(async () => {
    const editor = editorRef.current; if (!editor) return
    const sel = editor.getSelection(); const model = editor.getModel(); if (!model) return
    const selectedText = model.getValueInRange(sel); const fullText = model.getValue(); const cursorOffset = model.getOffsetAt(sel.getEndPosition())
    try {
      const result = await aiInlineEdit({ code: fullText, selection: selectedText, cursorOffset, file: currentFile })
      if (result.suggestion) editor.executeEdits('ai-inline', [{ range: sel, text: result.suggestion }])
    } catch (e) { console.error('Inline edit failed:', e) }
  }, [currentFile])

  const debounceRef = useRef(null)
  const setupAutocomplete = useCallback((editor, monaco) => {
    if (!editor || !monaco) return
    const provider = monaco.languages.registerInlineCompletionsProvider('*', {
      provideInlineCompletions: async (model, position) => {
        const textUntilPosition = model.getValueInRange({ startLineNumber: 1, startColumn: 1, endLineNumber: position.lineNumber, endColumn: position.column })
        if (!textUntilPosition.trim() || textUntilPosition.length < 3) return { items: [] }
        return new Promise((resolve) => {
          if (debounceRef.current) clearTimeout(debounceRef.current)
          debounceRef.current = setTimeout(async () => {
            try {
              const result = await aiComplete({ prefix: textUntilPosition, suffix: model.getValue().slice(textUntilPosition.length), language: model.getLanguageId(), file: currentFile })
              if (result.completion) resolve({ items: [{ insertText: result.completion, range: { startLineNumber: position.lineNumber, startColumn: position.column, endLineNumber: position.lineNumber, endColumn: position.column + result.completion.length } }] })
            } catch { resolve({ items: [] }) }
          }, 500)
        })
      }, handleItemDidShow: () => {}, freeInlineCompletions: () => {}
    })
    return () => provider.dispose()
  }, [currentFile])

  const handleCodeAction = useCallback(async (actionId, text) => {
    if (!text || !currentFile) return
    try {
      const result = await aiCodeAction({ action: actionId, code: text, file: currentFile })
      if (result.response) { setChatMessages(prev => [...prev, { sender: 'assistant', text: '**' + actionId.toUpperCase() + '** on selection:\n\n' + result.response }]); setChatOpen(true) }
    } catch (e) { setChatMessages(prev => [...prev, { sender: 'assistant', text: '❌ Code action failed: ' + e.message }]) }
  }, [currentFile])

  const handleShowDiff = useCallback((filePath, diffData) => { setDiffView(filePath); setDiffOriginal(diffData.original || ''); setDiffModified(diffData.modified || '') }, [])
  const closeDiff = useCallback(() => { setDiffView(null); setDiffOriginal(''); setDiffModified('') }, [])

  const handleEditorDidMount = useCallback((editor, monaco) => {
    editorRef.current = editor; monacoRef.current = monaco
    editor.onDidChangeCursorPosition((e) => setCursorPosition(e.position))
    editor.onContextMenu((e) => { const text = editor.getModel()?.getValueInRange(editor.getSelection()); setContextMenu({ visible: true, x: e.event.clientX, y: e.event.clientY, text: text || '' }) })
    const dispose = setupAutocomplete(editor, monaco)
    return () => dispose?.()
  }, [setupAutocomplete])

  // Resizing
  const handleMouseMove = useCallback((e) => {
    if (!resizing) return
    if (resizing === 'sidebar') setSidebarWidth(Math.max(180, Math.min(500, e.clientX)))
    else if (resizing === 'bottom') setBottomHeight(Math.max(80, Math.min(500, window.innerHeight - e.clientY)))
  }, [resizing])
  const handleMouseUp = useCallback(() => setResizing(null), [])
  useEffect(() => {
    if (resizing) { document.addEventListener('mousemove', handleMouseMove); document.addEventListener('mouseup', handleMouseUp); document.body.style.cursor = resizing === 'sidebar' ? 'ew-resize' : 'ns-resize'; document.body.style.userSelect = 'none'; return () => { document.removeEventListener('mousemove', handleMouseMove); document.removeEventListener('mouseup', handleMouseUp); document.body.style.cursor = ''; document.body.style.userSelect = '' } }
  }, [resizing, handleMouseMove, handleMouseUp])

  const sidebarContent = useMemo(() => {
    switch (activity) {
      case 'files': return <><div className="sidebar-header">EXPLORER</div><div className="sidebar-content"><FileTree files={files} onSelect={openFile} currentFile={currentFile} /></div></>
      case 'search': return <SearchPanel onOpenFile={openFile} />
      case 'git': return <GitPanel onShowDiff={handleShowDiff} />
      case 'memory': return <MemoryPanel />
      case 'mcp': return <McpPanel />
      default: return null
    }
  }, [activity, files, currentFile, openFile, handleShowDiff])

  // Toolbar actions
  const handleViewChange = useCallback((viewId) => {
    if (viewId === 'files' || viewId === 'search' || viewId === 'git' || viewId === 'mcp') setActivity(viewId)
    if (viewId === 'chat') setChatOpen(v => !v)
  }, [])

  const currentLang = currentFile ? getLang(currentFile) : 'plaintext'

  return (
    <div className="app-layout">
      <CommandPalette isOpen={commandPaletteOpen} onClose={() => setCommandPaletteOpen(false)} onCommand={handleCommand} />
      <QuickOpen isOpen={quickOpenOpen} onClose={() => setQuickOpenOpen(false)} onSelect={openFile} />
      <ContextMenu {...contextMenu} onClose={() => setContextMenu(v => ({ ...v, visible: false }))} onAction={(a, t) => handleCodeAction(a, t)} />

      {/* Top Toolbar */}
      <TopToolbar
        activeView={activity}
        onViewChange={handleViewChange}
        searchOpen={searchOpen}
        onSearchToggle={() => { setActivity('search'); setSidebarVisible(true) }}
        chatOpen={chatOpen}
        onChatToggle={() => setChatOpen(v => !v)}
        onSettingsClick={() => setSettingsOpen(v => !v)}
      />

      <div className="app-body">
        {/* Sidebar */}
        {sidebarVisible && (
          <>
            <div className="sidebar" style={{ width: sidebarWidth }}>
              {sidebarContent}
            </div>
            <div className="resize-handle resize-handle-h" onMouseDown={() => setResizing('sidebar')} />
          </>
        )}

        {/* Main Area */}
        <div className="main-area">
          {/* Tab Bar */}
          {openTabs.length > 0 && (
            <div className="tab-bar">
              {openTabs.map(tab => {
                const isActive = currentFile === tab.path
                return (
                  <div key={tab.path} className={'tab ' + (isActive ? 'active ' : '') + (tab.dirty ? 'dirty' : '')} onClick={() => selectTab(tab.path)}>
                    <span className="file-icon-small">{getIcon(tab.path)}</span>
                    <span className="tab-name">{tab.name}</span>
                    {tab.dirty && <span className="tab-dirty-dot">●</span>}
                    <span className="tab-close" onClick={(e) => { e.stopPropagation(); closeTab(tab.path) }}>✕</span>
                  </div>
                )
              })}
            </div>
          )}

          {/* Editor */}
          <div className="editor-container" style={{ height: bottomHeight > 0 ? 'calc(100% - ' + bottomHeight + 'px)' : '100%' }}>
            {diffView ? (
              <DiffViewer original={diffOriginal} modified={diffModified} language={getLang(diffView)} filePath={diffView} onClose={closeDiff} />
            ) : currentFile ? (
              <Editor theme="vs-dark" language={currentLang} value={editorContent} onChange={handleEditorChange} onMount={handleEditorDidMount}
                options={{ fontSize: 14, fontFamily: "'JetBrains Mono', 'Fira Code', monospace", minimap: { enabled: false }, scrollBeyondLastLine: false, lineNumbers: 'on', renderWhitespace: 'selection', tabSize: 2, automaticLayout: true, wordWrap: 'off', cursorBlinking: 'smooth', smoothScrolling: true, cursorSmoothCaretAnimation: 'on', bracketPairColorization: { enabled: true }, guides: { indentation: true, bracketPairs: true }, suggest: { showKeywords: true, showSnippets: true }, inlineSuggest: { enabled: true }, acceptSuggestionOnCommitCharacter: true }}
              />
            ) : (
              <div className="welcome">
                <pre className="welcome-logo">{UTA_LOGO}</pre>
                <div className="welcome-title">Uta v7 — AI Coding Environment</div>
                <div className="welcome-subtitle">Open a file or press Ctrl+P to jump</div>
                <div className="welcome-shortcuts">
                  {[{ key: 'Ctrl+P', label: 'Quick Open' }, { key: 'Ctrl+B', label: 'Toggle Sidebar' }, { key: 'Ctrl+`', label: 'Terminal' }, { key: 'Ctrl+Shift+P', label: 'Command Palette' }, { key: 'Ctrl+I', label: 'AI Inline' }, { key: 'Ctrl+S', label: 'Save' }].map(s => (
                    <div key={s.key} className="shortcut"><div className="shortcut-key">{s.key}</div><div className="shortcut-label">{s.label}</div></div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Bottom panel */}
          {bottomHeight > 0 && (
            <>
              <div className="resize-handle resize-handle-v" onMouseDown={() => setResizing('bottom')} />
              <div className="bottom-panel" style={{ height: bottomHeight }}>
                <div className="bottom-tabs">
                  {[{ id: 'terminal', label: 'Terminal', icon: '▸' }, { id: 'problems', label: 'Problems', icon: '⚠' }, { id: 'output', label: 'Output', icon: '□' }].map(t => (
                    <div key={t.id} className={'bottom-tab ' + (bottomTab === t.id ? 'active' : '')} onClick={() => setBottomTab(t.id)}>
                      {t.icon} {t.label}{t.id === 'problems' && problems.length ? ' (' + problems.length + ')' : ''}
                    </div>
                  ))}
                  <div className="bottom-spacer" />
                  <div className="bottom-tab" onClick={() => setBottomHeight(0)} title="Close panel">✕</div>
                </div>
                <div className="bottom-content">
                  {bottomTab === 'terminal' && <TerminalPanel terminalWs={terminalWsRef.current} isConnected={terminalConnected} />}
                  {bottomTab === 'problems' && (
                    <div className="problems-panel">
                      {problems.length === 0 ? <div className="bottom-content-empty">No problems detected</div> :
                        problems.map((p, i) => <div key={i} className={'problem-item ' + (p.type === 'error' ? 'problem-error' : 'problem-warning')}><span className="problem-icon">{p.type === 'error' ? '✕' : '⚠'}</span><span className="problem-message">{p.message}</span></div>)
                      }
                    </div>
                  )}
                  {bottomTab === 'output' && <div className="output-text">{outputText || ''}</div>}
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Permission Modal */}
      <PermissionModal
        isOpen={permissionModalOpen}
        onClose={() => setPermissionModalOpen(false)}
        currentProfile={permissionProfile}
        onProfileChange={handleProfileChange}
        currentToggles={permissionToggles}
      />

      {/* Settings Dropdown with Theme Selector */}
      {settingsOpen && (
        <div className="settings-dropdown">
          <ThemeSelector currentTheme={currentTheme} onThemeChange={handleThemeChange} />
        </div>
      )}

      {/* Status Bar */}
      <div className="status-bar">
        <span className="status-item status-clickable" onClick={() => setActivity('git')}>⎇ {currentBranch || 'main'}</span>
        <span className="status-sep">|</span>
        <span className="status-item">{status.ws === 'connected' ? '●' : '○'} {status.model}</span>
        <span className="status-spacer" />
        {currentFile && <><span className="status-item">{currentLang}</span><span className="status-sep">|</span><span className="status-item">Ln {cursorPosition.lineNumber}, Col {cursorPosition.column}</span></>}
        <span className="status-sep">|</span>
        <span className="status-item">{status.ws === 'connected' ? 'Connected' : 'Disconnected'}</span>
      </div>

      {/* Floating Chat */}
      <FloatingChat
        isOpen={chatOpen}
        onClose={() => setChatOpen(false)}
        messages={chatMessages}
        onSend={sendMessage}
        streamingText={streamingText}
        isStreaming={isStreaming}
        onNewChat={newChat}
        model={chatModel}
        onModelChange={setChatModel}
      />
    </div>
  )
}
