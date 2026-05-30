import React, { useState, useEffect, useRef, useCallback, useMemo } from 'react'
import Editor from '@monaco-editor/react'
import ActivityBar from './components/ActivityBar.jsx'
import FileTree from './components/FileTree.jsx'
import ChatPanel from './components/ChatPanel.jsx'
import TerminalPanel from './components/TerminalPanel.jsx'
import BottomPanel from './components/BottomPanel.jsx'
import StatusBar from './components/StatusBar.jsx'
import TabBar from './components/TabBar.jsx'
import GitPanel from './components/GitPanel.jsx'
import SearchPanel from './components/SearchPanel.jsx'
import DiffViewer from './components/DiffViewer.jsx'
import CommandPalette from './components/CommandPalette.jsx'
import QuickOpen from './components/QuickOpen.jsx'
import ContextMenu from './components/ContextMenu.jsx'
import {
  fetchFileTree, readFile, writeFile, getIcon, getLang,
  fetchHealth, fetchConfig, fetchGitStatus, fetchGitBranches,
  aiCodeAction, UTA_LOGO, aiComplete, aiInlineEdit,
} from './utils.js'

export default function App() {
  // Layout state
  const [activity, setActivity] = useState('files')
  const [sidebarVisible, setSidebarVisible] = useState(true)
  const [bottomPanelHeight, setBottomPanelHeight] = useState(200)
  const [sidebarWidth, setSidebarWidth] = useState(280)
  const [bottomTab, setBottomTab] = useState('terminal')
  const [resizing, setResizing] = useState(null)

  // File & editor state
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

  // Connection state
  const [connected, setConnected] = useState(false)
  const [status, setStatus] = useState({ model: 'deepseek-chat', ws: 'disconnected', cwd: '' })
  const chatWsRef = useRef(null)
  const terminalWsRef = useRef(null)
  const editorRef = useRef(null)
  const monacoRef = useRef(null)

  // Chat state
  const [chatMessages, setChatMessages] = useState([
    { sender: 'assistant', text: 'Welcome to Uta v7! How can I help you?' },
  ])
  const [streamingText, setStreamingText] = useState('')
  const [isStreaming, setIsStreaming] = useState(false)
  const [chatModel, setChatModel] = useState('deepseek-chat')

  // Git state
  const [currentBranch, setCurrentBranch] = useState('main')
  const [branchList, setBranchList] = useState([])

  // Overlay state
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false)
  const [quickOpenOpen, setQuickOpenOpen] = useState(false)
  const [contextMenu, setContextMenu] = useState({ visible: false, x: 0, y: 0, text: '' })

  // Bottom panel state
  const [problems, setProblems] = useState([])
  const [outputText, setOutputText] = useState('')

  // Inline edit state
  const [ghostText, setGhostText] = useState(null)

  // ===== CONNECTION SETUP =====
  useEffect(() => {
    // Health check
    fetchHealth().then(d => {
      setStatus(s => ({ ...s, cwd: d.cwd || '' }))
      setConnected(true)
    }).catch(() => setConnected(false))

    // Config
    fetchConfig().then(d => {
      if (d.model) setStatus(s => ({ ...s, model: d.model }))
      if (d.chat_model) setChatModel(d.chat_model)
    }).catch(() => {})

    // File tree
    fetchFileTree('.').then(d => setFiles(d.tree || [])).catch(() => {})

    // Git status
    fetchGitStatus().then(d => {
      setCurrentBranch(d.branch || 'main')
    }).catch(() => {})
    fetchGitBranches().then(d => {
      setBranchList(d.branches || [])
      if (d.current) setCurrentBranch(d.current)
    }).catch(() => {})
  }, [])

  // ===== CHAT WS =====
  useEffect(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}/ws/chat-enhanced`
    const socket = new WebSocket(wsUrl)
    socket.onopen = () => {
      setStatus(s => ({ ...s, ws: 'connected' }))
      setConnected(true)
    }
    socket.onclose = () => setStatus(s => ({ ...s, ws: 'disconnected' }))
    socket.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data)
        if (data.type === 'stream') {
          setIsStreaming(true)
          setStreamingText(prev => prev + (data.content || ''))
        } else if (data.type === 'response' || data.type === 'done') {
          setIsStreaming(false)
          setChatMessages(prev => [...prev, { sender: 'assistant', text: data.content || streamingText }])
          setStreamingText('')
        } else if (data.type === 'error') {
          setIsStreaming(false)
          setStreamingText('')
          setChatMessages(prev => [...prev, { sender: 'assistant', text: `❌ Error: ${data.message}` }])
        }
      } catch {
        // Raw text stream
        if (typeof e.data === 'string') {
          setIsStreaming(true)
          setStreamingText(prev => prev + e.data)
        }
      }
    }
    chatWsRef.current = socket
    return () => socket.close()
  }, [])

  // ===== TERMINAL WS =====
  const [terminalConnected, setTerminalConnected] = useState(false)
  useEffect(() => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
    const wsUrl = `${protocol}//${window.location.host}/ws/terminal`
    const socket = new WebSocket(wsUrl)
    socket.onopen = () => setTerminalConnected(true)
    socket.onclose = () => setTerminalConnected(false)
    socket.onerror = () => setTerminalConnected(false)
    terminalWsRef.current = socket
    return () => socket.close()
  }, [])

  // ===== FILE OPERATIONS =====
  const openFile = useCallback(async (path) => {
    try {
      const data = await readFile(path)
      const content = data.content

      // Add to open tabs if not already
      setOpenTabs(prev => {
        if (prev.find(t => t.path === path)) return prev
        const name = path.split('/').pop()
        return [...prev, { path, name, dirty: false }]
      })

      setCurrentFile(path)
      setEditorContent(content)
      setFileContents(prev => ({ ...prev, [path]: content }))
      setOriginalContents(prev => ({ ...prev, [path]: content }))
      setDiffView(null)
      return content
    } catch (e) {
      console.error('Failed to open file:', e)
      return ''
    }
  }, [])

  const saveFile = useCallback(async () => {
    if (!currentFile) return
    try {
      await writeFile(currentFile, editorContent)
      setFileContents(prev => ({ ...prev, [currentFile]: editorContent }))
      setOriginalContents(prev => ({ ...prev, [currentFile]: editorContent }))
      setOpenTabs(prev => prev.map(t =>
        t.path === currentFile ? { ...t, dirty: false } : t
      ))
    } catch (e) {
      console.error('Failed to save:', e)
    }
  }, [currentFile, editorContent])

  const closeTab = useCallback((path) => {
    setOpenTabs(prev => prev.filter(t => t.path !== path))
    if (currentFile === path) {
      const tabs = openTabs.filter(t => t.path !== path)
      if (tabs.length > 0) {
        const lastTab = tabs[tabs.length - 1]
        setCurrentFile(lastTab.path)
        setEditorContent(fileContents[lastTab.path] || '')
      } else {
        setCurrentFile(null)
        setEditorContent('')
      }
    }
  }, [currentFile, openTabs, fileContents])

  const selectTab = useCallback((path) => {
    setCurrentFile(path)
    setEditorContent(fileContents[path] || '')
    setDiffView(null)
  }, [fileContents])

  const handleEditorChange = useCallback((value) => {
    setEditorContent(value)
    if (currentFile && originalContents[currentFile] !== value) {
      setOpenTabs(prev => prev.map(t =>
        t.path === currentFile ? { ...t, dirty: true } : t
      ))
    } else if (currentFile) {
      setOpenTabs(prev => prev.map(t =>
        t.path === currentFile ? { ...t, dirty: false } : t
      ))
    }
  }, [currentFile, originalContents])

  // ===== CHAT =====
  const sendMessage = useCallback((text) => {
    if (!text.trim() || !chatWsRef.current) return
    const ws = chatWsRef.current
    if (ws.readyState !== WebSocket.OPEN) {
      setChatMessages(prev => [...prev, { sender: 'assistant', text: '⚠ Not connected to chat server.' }])
      return
    }
    setChatMessages(prev => [...prev, { sender: 'user', text }])
    setIsStreaming(true)
    setStreamingText('')
    ws.send(JSON.stringify({ message: text, model: chatModel }))
  }, [chatModel])

  const newChat = useCallback(() => {
    setChatMessages([{ sender: 'assistant', text: 'New conversation started. How can I help?' }])
    setStreamingText('')
    setIsStreaming(false)
  }, [])

  // ===== KEYBOARD SHORTCUTS =====
  useEffect(() => {
    const handler = (e) => {
      // Ctrl+S - Save
      if (e.ctrlKey && e.key === 's') {
        e.preventDefault()
        saveFile()
        return
      }
      // Ctrl+P - Quick Open
      if (e.ctrlKey && e.key === 'p') {
        e.preventDefault()
        setQuickOpenOpen(true)
        return
      }
      // Ctrl+Shift+P - Command Palette
      if (e.ctrlKey && e.shiftKey && e.key === 'p') {
        e.preventDefault()
        setCommandPaletteOpen(true)
        return
      }
      // Ctrl+B - Toggle sidebar
      if (e.ctrlKey && e.key === 'b') {
        e.preventDefault()
        setSidebarVisible(v => !v)
        return
      }
      // Ctrl+` - Toggle terminal
      if (e.ctrlKey && e.key === '`') {
        e.preventDefault()
        setBottomTab(prev => prev === 'terminal' ? 'chat' : 'terminal')
        return
      }
      // Ctrl+I - Inline AI edit
      if (e.ctrlKey && e.key === 'i') {
        e.preventDefault()
        handleInlineEdit()
        return
      }
      // Escape - Close overlays
      if (e.key === 'Escape') {
        if (commandPaletteOpen) setCommandPaletteOpen(false)
        else if (quickOpenOpen) setQuickOpenOpen(false)
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [saveFile, commandPaletteOpen, quickOpenOpen])

  // ===== INLINE AI EDIT =====
  const handleInlineEdit = useCallback(async () => {
    const editor = editorRef.current
    if (!editor) return
    const selection = editor.getSelection()
    const model = editor.getModel()
    if (!model) return

    const selectedText = model.getValueInRange(selection)
    const fullText = model.getValue()
    const cursorOffset = model.getOffsetAt(selection.getEndPosition())

    try {
      const result = await aiInlineEdit({
        code: fullText,
        selection: selectedText,
        cursorOffset,
        file: currentFile,
      })
      if (result.suggestion) {
        // Apply at cursor
        editor.executeEdits('ai-inline', [{
          range: selection,
          text: result.suggestion,
        }])
      }
    } catch (e) {
      console.error('Inline edit failed:', e)
    }
  }, [currentFile])

  // ===== AI COMPLETE (Ghost text via InlineCompletionProvider) =====
  const debounceRef = useRef(null)

  const setupAutocomplete = useCallback((editor, monaco) => {
    if (!editor || !monaco) return

    const provider = monaco.languages.registerInlineCompletionsProvider('*', {
      provideInlineCompletions: async (model, position, context) => {
        const textUntilPosition = model.getValueInRange({
          startLineNumber: 1,
          startColumn: 1,
          endLineNumber: position.lineNumber,
          endColumn: position.column,
        })

        if (!textUntilPosition.trim() || textUntilPosition.length < 3) return { items: [] }

        return new Promise((resolve) => {
          if (debounceRef.current) clearTimeout(debounceRef.current)
          debounceRef.current = setTimeout(async () => {
            try {
              const result = await aiComplete({
                prefix: textUntilPosition,
                suffix: model.getValue().slice(textUntilPosition.length),
                language: model.getLanguageId(),
                file: currentFile,
              })
              if (result.completion) {
                resolve({
                  items: [{
                    insertText: result.completion,
                    range: {
                      startLineNumber: position.lineNumber,
                      startColumn: position.column,
                      endLineNumber: position.lineNumber,
                      endColumn: position.column + result.completion.length,
                    },
                  }],
                })
              }
            } catch {
              resolve({ items: [] })
            }
          }, 500)
        })
      },
      handleItemDidShow: () => {},
      freeInlineCompletions: () => {},
    })

    return () => provider.dispose()
  }, [currentFile])

  // ===== CODE ACTIONS =====
  const handleCodeAction = useCallback(async (actionId, text) => {
    if (!text || !currentFile) return
    try {
      const result = await aiCodeAction({
        action: actionId,
        code: text,
        file: currentFile,
      })
      if (result.response) {
        setChatMessages(prev => [...prev, {
          sender: 'assistant',
          text: `**${actionId.toUpperCase()}** on selection:\n\n${result.response}`,
        }])
        setBottomTab('chat')
      }
    } catch (e) {
      setChatMessages(prev => [...prev, {
        sender: 'assistant',
        text: `❌ Code action failed: ${e.message}`,
      }])
    }
  }, [currentFile])

  // ===== COMMAND PALETTE ACTIONS =====
  const handleCommand = useCallback((cmdId) => {
    switch (cmdId) {
      case 'open-file': setQuickOpenOpen(true); break
      case 'git-commit':
        setActivity('git')
        break
      case 'git-pull':
        fetchGitStatus().then(() => {
          setChatMessages(prev => [...prev, { sender: 'assistant', text: '✅ Git pull completed.' }])
        }).catch(e => {
          setChatMessages(prev => [...prev, { sender: 'assistant', text: `❌ Pull failed: ${e.message}` }])
        })
        break
      case 'ai-explain':
      case 'ai-refactor':
      case 'ai-fix':
      case 'ai-optimize': {
        const editor = editorRef.current
        if (editor) {
          const text = editor.getModel()?.getValueInRange(editor.getSelection())
          if (text) handleCodeAction(cmdId.replace('ai-', ''), text)
        }
        break
      }
      case 'toggle-terminal':
        setBottomTab(prev => prev === 'terminal' ? 'chat' : 'terminal')
        break
      case 'toggle-sidebar':
        setSidebarVisible(v => !v)
        break
      case 'save-file': saveFile(); break
      case 'new-chat': newChat(); setBottomTab('chat'); break
      case 'toggle-chat':
        setBottomTab(prev => prev === 'chat' ? 'terminal' : 'chat')
        break
      case 'close-tab':
        if (currentFile) closeTab(currentFile)
        break
      default: break
    }
  }, [saveFile, closeTab, currentFile, newChat, handleCodeAction])

  // ===== DIFF VIEW =====
  const handleShowDiff = useCallback((filePath, diffData) => {
    setDiffView(filePath)
    setDiffOriginal(diffData.original || '')
    setDiffModified(diffData.modified || '')
  }, [])

  const closeDiff = useCallback(() => {
    setDiffView(null)
    setDiffOriginal('')
    setDiffModified('')
  }, [])

  // ===== MONACO MOUNT =====
  const handleEditorDidMount = useCallback((editor, monaco) => {
    editorRef.current = editor
    monacoRef.current = monaco

    // Cursor position tracking
    editor.onDidChangeCursorPosition((e) => {
      setCursorPosition(e.position)
    })

    // Context menu
    editor.onContextMenu((e) => {
      const text = editor.getModel()?.getValueInRange(editor.getSelection())
      setContextMenu({
        visible: true,
        x: e.event.clientX,
        y: e.event.clientY,
        text: text || '',
      })
    })

    // Set up autocomplete
    const dispose = setupAutocomplete(editor, monaco)
    return () => dispose?.()
  }, [setupAutocomplete])

  // ===== ACTIVITY SIDEBAR CONTENT =====
  const sidebarContent = useMemo(() => {
    switch (activity) {
      case 'files':
        return (
          <>
            <div className="sidebar-header">EXPLORER</div>
            <div className="sidebar-content">
              <FileTree
                files={files}
                onSelect={openFile}
                currentFile={currentFile}
              />
            </div>
          </>
        )
      case 'search':
        return <SearchPanel onOpenFile={openFile} />
      case 'git':
        return <GitPanel onShowDiff={handleShowDiff} />
      case 'chat':
        return (
          <ChatPanel
            messages={chatMessages}
            onSend={sendMessage}
            streamingText={streamingText}
            isStreaming={isStreaming}
            onNewChat={newChat}
            model={chatModel}
            onModelChange={setChatModel}
          />
        )
      default:
        return null
    }
  }, [activity, files, currentFile, openFile, handleShowDiff, chatMessages, sendMessage, streamingText, isStreaming, newChat, chatModel])

  // ===== RESIZING =====
  const handleMouseMove = useCallback((e) => {
    if (!resizing) return
    if (resizing === 'sidebar') {
      setSidebarWidth(Math.max(180, Math.min(500, e.clientX - 48)))
    } else if (resizing === 'bottom') {
      setBottomPanelHeight(Math.max(100, Math.min(500, window.innerHeight - e.clientY)))
    }
  }, [resizing])

  const handleMouseUp = useCallback(() => setResizing(null), [])

  useEffect(() => {
    if (resizing) {
      document.addEventListener('mousemove', handleMouseMove)
      document.addEventListener('mouseup', handleMouseUp)
      document.body.style.cursor = resizing === 'sidebar' ? 'ew-resize' : 'ns-resize'
      document.body.style.userSelect = 'none'
      return () => {
        document.removeEventListener('mousemove', handleMouseMove)
        document.removeEventListener('mouseup', handleMouseUp)
        document.body.style.cursor = ''
        document.body.style.userSelect = ''
      }
    }
  }, [resizing, handleMouseMove, handleMouseUp])

  // ===== RENDER =====
  const currentLang = currentFile ? getLang(currentFile) : 'plaintext'

  return (
    <div className="app-layout">
      {/* Overlays */}
      <CommandPalette
        isOpen={commandPaletteOpen}
        onClose={() => setCommandPaletteOpen(false)}
        onCommand={handleCommand}
      />
      <QuickOpen
        isOpen={quickOpenOpen}
        onClose={() => setQuickOpenOpen(false)}
        onSelect={openFile}
      />
      <ContextMenu
        {...contextMenu}
        onClose={() => setContextMenu(v => ({ ...v, visible: false }))}
        onAction={(actionId, text) => handleCodeAction(actionId, text)}
      />

      {/* Activity Bar */}
      <ActivityBar active={activity} onActivityChange={setActivity} />

      {/* Sidebar */}
      {sidebarVisible && (
        <div className="sidebar" style={{ width: sidebarWidth }}>
          {sidebarContent}
        </div>
      )}

      {/* Sidebar resize handle */}
      {sidebarVisible && (
        <div
          className="resize-handle resize-handle-h"
          onMouseDown={() => setResizing('sidebar')}
        />
      )}

      {/* Main Area */}
      <div className="main-area">
        {/* Tab Bar */}
        <TabBar
          tabs={openTabs}
          activeTab={currentFile}
          onSelectTab={selectTab}
          onCloseTab={closeTab}
        />

        {/* Editor / Diff / Welcome */}
        <div className="editor-container" style={{ height: `calc(100% - ${bottomPanelHeight}px)` }}>
          {diffView ? (
            <DiffViewer
              original={diffOriginal}
              modified={diffModified}
              language={getLang(diffView)}
              filePath={diffView}
              onClose={closeDiff}
            />
          ) : currentFile ? (
            <Editor
              theme="vs-dark"
              language={currentLang}
              value={editorContent}
              onChange={handleEditorChange}
              onMount={handleEditorDidMount}
              options={{
                fontSize: 14,
                fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
                minimap: { enabled: true },
                scrollBeyondLastLine: false,
                lineNumbers: 'on',
                renderWhitespace: 'selection',
                tabSize: 2,
                automaticLayout: true,
                wordWrap: 'off',
                cursorBlinking: 'smooth',
                smoothScrolling: true,
                cursorSmoothCaretAnimation: 'on',
                bracketPairColorization: { enabled: true },
                guides: { indentation: true, bracketPairs: true },
                suggest: { showKeywords: true, showSnippets: true },
                inlineSuggest: { enabled: true },
                acceptSuggestionOnCommitCharacter: true,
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
                  { key: 'Ctrl+I', label: 'AI Inline Edit' },
                  { key: 'Ctrl+`', label: 'Toggle Terminal' },
                  { key: 'Ctrl+B', label: 'Toggle Sidebar' },
                  { key: 'Ctrl+S', label: 'Save File' },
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

        {/* Bottom panel resize handle */}
        <div
          className="resize-handle resize-handle-v"
          onMouseDown={() => setResizing('bottom')}
        />

        {/* Bottom Panel */}
        <div style={{ height: bottomPanelHeight, flexShrink: 0 }}>
          <BottomPanel
            tab={bottomTab}
            onTabChange={setBottomTab}
            terminalWs={terminalWsRef.current}
            terminalConnected={terminalConnected}
            chatMessages={chatMessages}
            onSendMessage={sendMessage}
            streamingText={streamingText}
            isStreaming={isStreaming}
            onNewChat={newChat}
            model={chatModel}
            onModelChange={setChatModel}
            problems={problems}
            outputText={outputText}
          />
        </div>
      </div>

      {/* Status Bar */}
      <StatusBar
        status={status}
        currentFile={currentFile}
        cursorPosition={cursorPosition}
        languages={currentLang}
        branch={currentBranch}
        onBranchClick={() => setActivity('git')}
        onPull={() => {
          fetch('/api/git/pull', { method: 'POST' })
            .then(() => fetchGitStatus().then(d => setCurrentBranch(d.branch || 'main')))
            .catch(() => {})
        }}
        connectionStatus={status.ws}
      />
    </div>
  )
}
