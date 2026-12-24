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
import GatewayHub from './components/GatewayHub.jsx'
import {
  fetchFileTree, readFile, writeFile, getIcon, getLang,
  fetchHealth, fetchConfig, updateConfig, fetchModels, resetChat,
  fetchGitStatus, fetchGitBranches, gitPull,
  aiCodeAction, UTA_LOGO, aiComplete, aiInlineEdit, getApiToken,
} from './utils.js'

export default function App() {
  // Layout state
  const [activity, setActivity] = useState('files')
  const [sidebarVisible, setSidebarVisible] = useState(true)
  const [bottomPanelHeight, setBottomPanelHeight] = useState(200)
  const [sidebarWidth, setSidebarWidth] = useState(280)
  const [rightPanelVisible, setRightPanelVisible] = useState(true)
  const [rightPanelWidth, setRightPanelWidth] = useState(360)
  const [bottomTab, setBottomTab] = useState('terminal')
  const [resizing, setResizing] = useState(null)
  const [isCompact, setIsCompact] = useState(() => (typeof window !== 'undefined' ? window.innerWidth <= 900 : false))
  const [mobileView, setMobileView] = useState('chat')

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
  const [status, setStatus] = useState({ model: 'auto', ws: 'disconnected', cwd: '' })
  const chatWsRef = useRef(null)
  const terminalWsRef = useRef(null)
  const editorRef = useRef(null)
  const monacoRef = useRef(null)

  // Chat & Agent state
  const [chatMessages, setChatMessages] = useState([
    { sender: 'assistant', text: 'Welcome to Uta v7! Ask me to read files, edit code, run tests, or inspect git.' },
  ])
  const [streamingText, setStreamingText] = useState('')
  const streamingTextRef = useRef('')
  const [activeTools, setActiveTools] = useState([])
  const activeToolsRef = useRef([])
  const [liveActivity, setLiveActivity] = useState(null)
  const [pendingApproval, setPendingApproval] = useState(null)
  const [isStreaming, setIsStreaming] = useState(false)
  const [chatModel, setChatModel] = useState('auto')
  const [chatProvider, setChatProvider] = useState('auto')
  const [availableModels, setAvailableModels] = useState([])
  const [permMode, setPermMode] = useState('ask')
  const [temperature, setTemperature] = useState(0.3)
  const [baseUrl, setBaseUrl] = useState('http://localhost:11434/v1')
  const [apiKeyInput, setApiKeyInput] = useState('')
  const [settingsMsg, setSettingsMsg] = useState('')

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
    fetchHealth().then(d => {
      setStatus(s => ({ ...s, cwd: d.cwd || '', model: d.model || s.model }))
      if (d.model) setChatModel(d.model)
      if (d.provider) setChatProvider(d.provider)
      setConnected(true)
    }).catch(() => setConnected(false))

    fetchConfig().then(d => {
      if (d.model) {
        setStatus(s => ({ ...s, model: d.model }))
        setChatModel(d.model)
      }
      if (d.provider) setChatProvider(d.provider)
      if (d.base_url) setBaseUrl(d.base_url)
      if (d.mode) setPermMode(d.mode)
      if (typeof d.temperature === 'number') setTemperature(d.temperature)
    }).catch(() => {})

    fetchModels().then(d => {
      setAvailableModels(d.models || [])
    }).catch(() => {})

    fetchFileTree('.').then(d => setFiles(d.tree || [])).catch(() => {})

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
    const wsToken = getApiToken()
    const tokQs = wsToken ? `?token=${encodeURIComponent(wsToken)}` : ''
    const wsUrl = `${protocol}//${window.location.host}/ws/chat-enhanced${tokQs}`
    const socket = new WebSocket(wsUrl)
    socket.onopen = () => {
      setStatus(s => ({ ...s, ws: 'connected' }))
      setConnected(true)
    }
    socket.onclose = () => setStatus(s => ({ ...s, ws: 'disconnected' }))
    socket.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data)
        if (data.type === 'status') {
          if (data.phase === 'streaming') {
            setLiveActivity(null)
          } else if (data.text) {
            setIsStreaming(true)
            setLiveActivity({ text: data.text, detail: '', startedAt: Date.now() })
          }
        } else if (data.type === 'stream' || data.type === 'token') {
          setIsStreaming(true)
          setLiveActivity(null)
          const chunk = data.content || ''
          streamingTextRef.current += chunk
          setStreamingText(streamingTextRef.current)
        } else if (data.type === 'tool_start') {
          setIsStreaming(true)
          setLiveActivity({
            text: data.action || `Running ${data.name}`,
            detail: '',
            startedAt: Date.now(),
          })
          const next = [...activeToolsRef.current, { id: data.id, name: data.name, args: data.args, status: 'running', lastLine: '', liveLines: [] }]
          activeToolsRef.current = next
          setActiveTools(next)
        } else if (data.type === 'tool_progress') {
          setLiveActivity(prev => (
            prev
              ? { ...prev, detail: data.line || prev.detail }
              : { text: `Running ${data.name}`, detail: data.line || '', startedAt: Date.now() }
          ))
          const next = activeToolsRef.current.map(t =>
            t.id === data.id
              ? { ...t, lastLine: data.line || '', liveLines: [...(t.liveLines || []).slice(-11), data.line].filter(Boolean) }
              : t
          )
          activeToolsRef.current = next
          setActiveTools(next)
        } else if (data.type === 'tool_result') {
          const next = activeToolsRef.current.map(t =>
            t.id === data.id ? { ...t, result: data.result, status: 'done' } : t
          )
          activeToolsRef.current = next
          setActiveTools(next)
          setLiveActivity({ text: 'Analyzing results…', detail: '', startedAt: Date.now() })
        } else if (data.type === 'approval_required') {
          setPendingApproval({ id: data.id, command: data.command, level: data.level })
        } else if (data.type === 'response' || data.type === 'done') {
          setIsStreaming(false)
          setLiveActivity(null)
          setPendingApproval(null)
          const finalText = data.content || data.full_content || streamingTextRef.current || '(done)'
          const finishedTools = activeToolsRef.current
          setChatMessages(prev => [...prev, { sender: 'assistant', text: finalText, tools: finishedTools }])
          streamingTextRef.current = ''
          activeToolsRef.current = []
          setStreamingText('')
          setActiveTools([])
        } else if (data.type === 'error') {
          setIsStreaming(false)
          setLiveActivity(null)
          setPendingApproval(null)
          streamingTextRef.current = ''
          activeToolsRef.current = []
          setStreamingText('')
          setActiveTools([])
          setChatMessages(prev => [...prev, { sender: 'assistant', text: `❌ Error: ${data.message || data.content}` }])
        }
      } catch {
        if (typeof e.data === 'string') {
          setIsStreaming(true)
          setLiveActivity(null)
          streamingTextRef.current += e.data
          setStreamingText(streamingTextRef.current)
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
    const wsToken = getApiToken()
    const tokQs = wsToken ? `?token=${encodeURIComponent(wsToken)}` : ''
    const wsUrl = `${protocol}//${window.location.host}/ws/terminal${tokQs}`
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
      setMobileView('editor')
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
  const sendMessage = useCallback((text, attachments = []) => {
    const cleanText = String(text || '').trim()
    const readyAtts = Array.isArray(attachments) ? attachments : []
    if ((!cleanText && readyAtts.length === 0) || !chatWsRef.current) return
    const ws = chatWsRef.current
    if (ws.readyState !== WebSocket.OPEN) {
      setChatMessages(prev => [...prev, { sender: 'assistant', text: '⚠ Not connected to chat server.' }])
      return
    }

    const images = readyAtts.filter(a => a.kind === 'image' && a.dataUrl).map(a => a.dataUrl)
    const contextNotes = readyAtts.map(a => {
      if (a.preview_text) {
        return `[Attached file: ${a.path || a.name}]\n\`\`\`\n${a.preview_text}\n\`\`\``
      }
      if (a.path) {
        return `[Attached ${a.kind || 'file'}: ${a.path}]`
      }
      return `[Attached ${a.kind || 'file'}: ${a.name}]`
    })
    const agentMessage = [cleanText, ...contextNotes].filter(Boolean).join('\n\n')
    const displayAtts = readyAtts.map(({ name, kind, size, dataUrl, path }) => ({ name, kind, size, dataUrl, path }))

    setChatMessages(prev => [...prev, {
      sender: 'user',
      text: cleanText || (readyAtts.length > 0 ? `Attached ${readyAtts.length} item(s).` : ''),
      attachments: displayAtts,
    }])
    setIsStreaming(true)
    streamingTextRef.current = ''
    activeToolsRef.current = []
    setStreamingText('')
    setActiveTools([])
    ws.send(JSON.stringify({
      type: 'chat',
      message: agentMessage,
      images,
      model: chatModel,
      provider: chatProvider,
    }))
  }, [chatModel, chatProvider])

  const stopChat = useCallback(() => {
    if (chatWsRef.current && chatWsRef.current.readyState === WebSocket.OPEN) {
      chatWsRef.current.send(JSON.stringify({ type: 'stop' }))
    }
  }, [])

  const handleApprovalResponse = useCallback((id, approved, always = false) => {
    if (chatWsRef.current && chatWsRef.current.readyState === WebSocket.OPEN) {
      chatWsRef.current.send(JSON.stringify({ type: 'approval_response', id, approved, always }))
    }
    if (approved && always) setPermMode('allow')
    setPendingApproval(null)
  }, [])

  const handleModelChange = useCallback(async (newModel, newProvider) => {
    setChatModel(newModel)
    if (newProvider) setChatProvider(newProvider)
    setStatus(s => ({ ...s, model: newModel }))
    try {
      const res = await updateConfig({ model: newModel, provider: newProvider || undefined })
      if (res.model) setChatModel(res.model)
      if (res.provider) setChatProvider(res.provider)
    } catch {}
  }, [])

  const handleSaveSettings = useCallback(async (nextMode, nextTemp) => {
    setPermMode(nextMode)
    setTemperature(nextTemp)
    try {
      await updateConfig({ mode: nextMode, temperature: nextTemp })
    } catch {}
  }, [])

  const newChat = useCallback(() => {
    if (chatWsRef.current && chatWsRef.current.readyState === WebSocket.OPEN) {
      chatWsRef.current.send(JSON.stringify({ type: 'reset' }))
    } else {
      resetChat().catch(() => {})
    }
    setChatMessages([{ sender: 'assistant', text: 'New conversation started. How can I help?' }])
    streamingTextRef.current = ''
    activeToolsRef.current = []
    setStreamingText('')
    setActiveTools([])
    setPendingApproval(null)
    setIsStreaming(false)
  }, [])

  const handleApplyCode = useCallback((codeText) => {
    if (!currentFile) return
    setEditorContent(codeText)
    setOpenTabs(prev => prev.map(t =>
      t.path === currentFile ? { ...t, dirty: true } : t
    ))
  }, [currentFile])

  // ===== KEYBOARD SHORTCUTS =====
  useEffect(() => {
    const handler = (e) => {
      // Ctrl+S - Save
      if (e.ctrlKey && e.key === 's') {
        e.preventDefault()
        saveFile()
        return
      }
      // Ctrl+L - Toggle right Agent Chat panel
      if (e.ctrlKey && e.key.toLowerCase() === 'l') {
        e.preventDefault()
        setRightPanelVisible(v => !v)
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
      case 'hub':
        return (
          <GatewayHub
            onConfigUpdated={(res) => {
              if (res?.provider) setChatProvider(res.provider)
              if (res?.model) {
                setChatModel(res.model)
                setStatus(s => ({ ...s, model: res.model }))
              }
            }}
          />
        )
      case 'chat':
        return (
          <ChatPanel
            messages={chatMessages}
            onSend={sendMessage}
            onStop={stopChat}
            streamingText={streamingText}
            activeTools={activeTools}
            pendingApproval={pendingApproval}
            onApprovalResponse={handleApprovalResponse}
            isStreaming={isStreaming}
            onNewChat={newChat}
            model={chatModel}
            provider={chatProvider}
            availableModels={availableModels}
            onModelChange={handleModelChange}
            currentFile={currentFile}
          />
        )
      case 'settings': {
        const PROVIDER_DEFAULTS = {
          auto:       { url: '', model: 'auto' },
          ollama:     { url: 'http://localhost:11434/v1', model: 'qwen3:32b' },
          lmstudio:   { url: 'http://localhost:1234/v1', model: 'local-model' },
          vllm:       { url: 'http://localhost:8000/v1', model: 'auto' },
          llamacpp:   { url: 'http://localhost:8080/v1', model: 'auto' },
          hayula:     { url: 'http://localhost:3456/v1', model: 'BinSaqban/Averroes-Q-Instruct' },
          anthropic:  { url: 'https://api.anthropic.com/v1', model: 'claude-sonnet-4-20250514' },
          gemini:     { url: 'https://generativelanguage.googleapis.com/v1beta/openai', model: 'gemini-2.5-flash' },
          openai:     { url: 'https://api.openai.com/v1', model: 'gpt-4o' },
          deepseek:   { url: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
          mistral:    { url: 'https://api.mistral.ai/v1', model: 'mistral-large-latest' },
          groq:       { url: 'https://api.groq.com/openai/v1', model: 'llama-3.3-70b-versatile' },
          openrouter: { url: 'https://openrouter.ai/api/v1', model: 'anthropic/claude-sonnet-4' },
          xai:        { url: 'https://api.x.ai/v1', model: 'grok-3' },
          together:   { url: 'https://api.together.xyz/v1', model: 'meta-llama/Llama-3.3-70B-Instruct-Turbo' },
          fireworks:  { url: 'https://api.fireworks.ai/inference/v1', model: 'accounts/fireworks/models/deepseek-v3' },
          dashscope:  { url: 'https://dashscope-intl.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
          custom:     { url: baseUrl || 'http://localhost:11434/v1', model: chatModel || 'auto' },
        }
        return (
          <div className="settings-panel">
            <div className="sidebar-header">API &amp; MODEL SETTINGS</div>
            <div className="settings-body">
              <div className="settings-group">
                <label className="settings-label">Active Connection</label>
                <div className="settings-value">{chatProvider} / {chatModel}</div>
              </div>

              <div className="settings-group">
                <label className="settings-label">Provider</label>
                <select
                  className="settings-select"
                  value={chatProvider}
                  onChange={e => {
                    const p = e.target.value
                    setChatProvider(p)
                    const def = PROVIDER_DEFAULTS[p]
                    if (def) {
                      if (def.url) setBaseUrl(def.url)
                      if (def.model) setChatModel(def.model)
                    }
                  }}
                >
                  <option value="auto">Auto-detect (Local First)</option>
                  <optgroup label="Local LLMs">
                    <option value="ollama">Ollama (Local :11434)</option>
                    <option value="lmstudio">LM Studio (Local :1234)</option>
                    <option value="vllm">vLLM (Local :8000)</option>
                    <option value="llamacpp">llama.cpp (Local :8080)</option>
                    <option value="hayula">Hayula Gateway (:3456)</option>
                  </optgroup>
                  <optgroup label="Cloud APIs">
                    <option value="anthropic">Claude (Anthropic)</option>
                    <option value="gemini">Gemini (Google)</option>
                    <option value="openai">OpenAI (GPT-4o / o3)</option>
                    <option value="deepseek">DeepSeek</option>
                    <option value="mistral">Mistral / Codestral</option>
                    <option value="groq">Groq (Fast Inference)</option>
                    <option value="openrouter">OpenRouter (All Models)</option>
                    <option value="xai">xAI (Grok)</option>
                    <option value="together">Together AI</option>
                    <option value="fireworks">Fireworks AI</option>
                    <option value="dashscope">Qwen (DashScope)</option>
                  </optgroup>
                  <option value="custom">Custom OpenAI-Compatible</option>
                </select>
              </div>

              <div className="settings-group">
                <label className="settings-label">Base URL</label>
                <input
                  className="settings-select"
                  value={baseUrl}
                  onChange={e => setBaseUrl(e.target.value)}
                  placeholder="http://localhost:11434/v1"
                />
              </div>

              <div className="settings-group">
                <label className="settings-label">Model Name</label>
                <input
                  className="settings-select"
                  value={chatModel}
                  onChange={e => setChatModel(e.target.value)}
                  placeholder="qwen3:32b / gpt-4o / auto"
                />
              </div>

              <div className="settings-group">
                <label className="settings-label">API Key (optional for local)</label>
                <input
                  type="password"
                  className="settings-select"
                  value={apiKeyInput}
                  onChange={e => setApiKeyInput(e.target.value)}
                  placeholder="sk-... (leave blank if local)"
                />
              </div>

              <div style={{ display: 'flex', gap: 6 }}>
                <button
                  type="button"
                  className="btn-approve-all"
                  style={{ flex: 1, padding: '6px 10px', borderRadius: 6, border: 'none', cursor: 'pointer', fontWeight: 600 }}
                  onClick={async () => {
                    setSettingsMsg('Connecting...')
                    try {
                      const res = await updateConfig({
                        provider: chatProvider,
                        model: chatModel,
                        base_url: baseUrl,
                        api_key: apiKeyInput || undefined,
                        temperature,
                        mode: permMode,
                      })
                      setChatProvider(res.provider)
                      setChatModel(res.model)
                      setStatus(s => ({ ...s, model: res.model }))
                      const m = await fetchModels()
                      setAvailableModels(m.models || [])
                      setSettingsMsg(`✅ Connected: ${res.provider}/${res.model}`)
                    } catch (err) {
                      setSettingsMsg(`❌ ${err.message}`)
                    }
                  }}
                >
                  Save &amp; Connect
                </button>
                <button
                  type="button"
                  className="code-action-btn"
                  onClick={async () => {
                    try {
                      const m = await fetchModels()
                      setAvailableModels(m.models || [])
                      setSettingsMsg(`Found ${(m.models || []).length} models`)
                    } catch {}
                  }}
                  title="Refresh local & cloud models"
                >
                  ↺
                </button>
              </div>

              {settingsMsg && <div style={{ fontSize: 11, color: '#94a3b8' }}>{settingsMsg}</div>}

              <div className="settings-group">
                <label className="settings-label">Permission Mode</label>
                <select
                  className="settings-select"
                  value={permMode}
                  onChange={e => handleSaveSettings(e.target.value, temperature)}
                >
                  <option value="ask">Ask before running commands</option>
                  <option value="allow">Auto-allow all tools</option>
                  <option value="deny">Read-only (deny writes/bash)</option>
                </select>
              </div>

              <div className="settings-group">
                <label className="settings-label">Temperature ({temperature})</label>
                <input
                  type="range"
                  min="0"
                  max="1.5"
                  step="0.1"
                  value={temperature}
                  onChange={e => handleSaveSettings(permMode, parseFloat(e.target.value))}
                />
              </div>

              <div className="settings-group">
                <label className="settings-label">Uta OpenAI-Compatible API</label>
                <code className="settings-code">http://{window.location.host}/v1</code>
              </div>
            </div>
          </div>
        )
      }
      default:
        return null
    }
  }, [activity, files, currentFile, openFile, handleShowDiff, chatMessages, sendMessage, stopChat, streamingText, activeTools, pendingApproval, handleApprovalResponse, isStreaming, newChat, chatModel, chatProvider, availableModels, handleModelChange, permMode, temperature, handleSaveSettings, baseUrl, apiKeyInput, settingsMsg])

  // ===== RESIZING & RESPONSIVE LAYOUT =====
  useEffect(() => {
    const onResize = () => {
      const vw = window.innerWidth
      const vh = window.innerHeight
      setIsCompact(vw <= 900)
      setSidebarWidth(w => Math.max(180, Math.min(w, Math.max(220, vw - 360))))
      setRightPanelWidth(w => Math.max(260, Math.min(w, Math.max(280, vw - 300))))
      setBottomPanelHeight(h => Math.max(100, Math.min(h, Math.max(140, vh - 220))))
    }
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  const handlePointerMove = useCallback((e) => {
    if (!resizing) return
    const pt = e.touches ? e.touches[0] : e
    if (!pt) return
    if (resizing === 'sidebar') {
      setSidebarWidth(Math.max(180, Math.min(520, pt.clientX - 48)))
    } else if (resizing === 'right') {
      setRightPanelWidth(Math.max(260, Math.min(Math.max(320, window.innerWidth - 260), window.innerWidth - pt.clientX)))
    } else if (resizing === 'bottom') {
      setBottomPanelHeight(Math.max(100, Math.min(Math.max(160, window.innerHeight - 200), window.innerHeight - pt.clientY)))
    }
  }, [resizing])

  const handlePointerUp = useCallback(() => setResizing(null), [])

  useEffect(() => {
    if (resizing) {
      document.addEventListener('mousemove', handlePointerMove)
      document.addEventListener('mouseup', handlePointerUp)
      document.addEventListener('touchmove', handlePointerMove, { passive: true })
      document.addEventListener('touchend', handlePointerUp)
      document.body.style.cursor = (resizing === 'sidebar' || resizing === 'right') ? 'ew-resize' : 'ns-resize'
      document.body.style.userSelect = 'none'
      return () => {
        document.removeEventListener('mousemove', handlePointerMove)
        document.removeEventListener('mouseup', handlePointerUp)
        document.removeEventListener('touchmove', handlePointerMove)
        document.removeEventListener('touchend', handlePointerUp)
        document.body.style.cursor = ''
        document.body.style.userSelect = ''
      }
    }
  }, [resizing, handlePointerMove, handlePointerUp])

  const handleActivityChange = useCallback((nextAct) => {
    if (isCompact) {
      setMobileView(nextAct)
      if (nextAct !== 'chat') setActivity(nextAct)
      return
    }
    if (nextAct === 'chat') {
      setRightPanelVisible(v => !v)
      return
    }
    setActivity(nextAct)
    setSidebarVisible(true)
  }, [isCompact])

  const handleMobileNav = useCallback((viewId) => {
    setMobileView(viewId)
    if (viewId === 'files' || viewId === 'search' || viewId === 'git' || viewId === 'hub' || viewId === 'settings') {
      setActivity(viewId)
    } else if (viewId === 'terminal') {
      setBottomTab('terminal')
    }
  }, [])

  // ===== RENDER =====
  const currentLang = currentFile ? getLang(currentFile) : 'plaintext'
  const showDesktopSidebar = !isCompact && sidebarVisible
  const showMobileSidebar = isCompact && ['files', 'search', 'git', 'hub', 'settings'].includes(mobileView)
  const showMainArea = !isCompact || mobileView === 'editor' || mobileView === 'terminal'
  const showRightChat = (!isCompact && rightPanelVisible) || (isCompact && mobileView === 'chat')
  const showEditorPane = !isCompact || mobileView === 'editor'
  const showBottomPane = !isCompact || mobileView === 'terminal'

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

      {/* Mobile Navigation Bar (visible <= 900px) */}
      <nav id="mobile-nav-bar" className="mobile-nav-bar" aria-label="Workspace views">
        {[
          { id: 'chat', label: 'Chat' },
          { id: 'files', label: 'Files' },
          { id: 'editor', label: 'Editor' },
          { id: 'git', label: 'Git' },
          { id: 'terminal', label: 'Term' },
          { id: 'settings', label: 'Settings' },
        ].map(item => (
          <button
            key={item.id}
            id={`mobile-nav-${item.id}`}
            type="button"
            className={`mobile-nav-btn ${mobileView === item.id ? 'active' : ''}`}
            onClick={() => handleMobileNav(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {/* Workspace Row */}
      <div className="workspace-row">
        {/* Activity Bar */}
        {!isCompact && <ActivityBar active={activity} onActivityChange={handleActivityChange} />}

        {/* Sidebar */}
        {(showDesktopSidebar || showMobileSidebar) && (
          <div className="sidebar" style={isCompact ? undefined : { width: sidebarWidth }}>
            {sidebarContent}
          </div>
        )}

        {/* Sidebar resize handle */}
        {showDesktopSidebar && (
          <div
            className="resize-handle resize-handle-h"
            onMouseDown={() => setResizing('sidebar')}
            onTouchStart={() => setResizing('sidebar')}
          />
        )}

        {/* Main Area */}
        {showMainArea && (
          <div className="main-area">
            {/* Tab Bar */}
            {showEditorPane && (
              <TabBar
                tabs={openTabs}
                activeTab={currentFile}
                onSelectTab={selectTab}
                onCloseTab={closeTab}
              />
            )}

            {/* Editor / Diff / Welcome */}
            {showEditorPane && (
              <div
                className="editor-container"
                style={isCompact ? { height: '100%' } : { height: `calc(100% - ${bottomPanelHeight}px)` }}
              >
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
                      fontSize: isCompact ? 13 : 14,
                      fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
                      minimap: { enabled: !isCompact },
                      scrollBeyondLastLine: false,
                      lineNumbers: 'on',
                      renderWhitespace: 'selection',
                      tabSize: 2,
                      automaticLayout: true,
                      wordWrap: isCompact ? 'on' : 'off',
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
            )}

            {/* Bottom panel resize handle */}
            {!isCompact && (
              <div
                className="resize-handle resize-handle-v"
                onMouseDown={() => setResizing('bottom')}
                onTouchStart={() => setResizing('bottom')}
              />
            )}

            {/* Bottom Panel */}
            {showBottomPane && (
              <div style={isCompact ? { height: '100%', flex: 1 } : { height: bottomPanelHeight, flexShrink: 0 }}>
                <BottomPanel
                  tab={bottomTab}
                  onTabChange={setBottomTab}
                  terminalWs={terminalWsRef.current}
                  terminalConnected={terminalConnected}
                  chatMessages={chatMessages}
                  onSendMessage={sendMessage}
                  onStop={stopChat}
                  streamingText={streamingText}
                  activeTools={activeTools}
                  liveActivity={liveActivity}
                  pendingApproval={pendingApproval}
                  onApprovalResponse={handleApprovalResponse}
                  isStreaming={isStreaming}
                  onNewChat={newChat}
                  model={chatModel}
                  provider={chatProvider}
                  availableModels={availableModels}
                  onModelChange={handleModelChange}
                  currentFile={currentFile}
                  problems={problems}
                  outputText={outputText}
                />
              </div>
            )}
          </div>
        )}

        {/* Right Agent Panel resize handle & panel */}
        {showRightChat && (
          <>
            {!isCompact && (
              <div
                className="resize-handle resize-handle-h"
                onMouseDown={() => setResizing('right')}
                onTouchStart={() => setResizing('right')}
              />
            )}
            <div className="right-panel" style={isCompact ? undefined : { width: rightPanelWidth }}>
              <ChatPanel
                messages={chatMessages}
                onSend={sendMessage}
                onStop={stopChat}
                streamingText={streamingText}
                activeTools={activeTools}
                liveActivity={liveActivity}
                pendingApproval={pendingApproval}
                onApprovalResponse={handleApprovalResponse}
                isStreaming={isStreaming}
                onNewChat={newChat}
                model={chatModel}
                provider={chatProvider}
                availableModels={availableModels}
                onModelChange={handleModelChange}
                currentFile={currentFile}
                onApplyCode={handleApplyCode}
                onClose={isCompact ? null : () => setRightPanelVisible(false)}
              />
            </div>
          </>
        )}
      </div>

      {/* Status Bar */}
      <StatusBar
        status={status}
        currentFile={currentFile}
        cursorPosition={cursorPosition}
        languages={currentLang}
        branch={currentBranch}
        onBranchClick={() => handleMobileNav('git')}
        onPull={() => {
          gitPull()
            .then(() => fetchGitStatus().then(d => setCurrentBranch(d.branch || 'main')))
            .catch(() => {})
        }}
        onModelClick={() => handleMobileNav('settings')}
        connectionStatus={status.ws}
      />
    </div>
  )
}
