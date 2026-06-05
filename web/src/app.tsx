import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import { invoke } from '@tauri-apps/api/core'
import { listen } from '@tauri-apps/api/event'
import Editor from './components/Editor'
import Preview from './components/Preview'
import Sidebar from './components/Sidebar'
import StatusBar from './components/StatusBar'
import { AIChatPanel, AIConfigDialog } from './components/ai'

// ─── Types ─────────────────────────────────────────────────
interface NoteEntry {
  path: string
  title: string
}

interface Note {
  path: string
  title: string
  content: string
}

interface AIProvider {
  name: string
  base_url: string
  api_key: string
  model: string
}

// ─── Token Estimation ──────────────────────────────────────
function estimateTokens(text: string): number {
  return Math.ceil(text.length / 4)
}

// ─── App Component ─────────────────────────────────────────
export default function App() {
  // ── Core State ───────────────────────────────────────────
  const [fileList, setFileList] = useState<NoteEntry[]>([])
  const [currentFile, setCurrentFile] = useState<string | null>(null)
  const [fileContent, setFileContent] = useState('')
  const [originalContent, setOriginalContent] = useState('')
  const [isDirty, setIsDirty] = useState(false)
  const [isLoading, setIsLoading] = useState(false)

  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [aiPanelOpen, setAiPanelOpen] = useState(false)
  const [configOpen, setConfigOpen] = useState(false)

  const [providers, setProviders] = useState<string[]>([])
  const [activeProvider, setActiveProvider] = useState('')
  const [providerModels, setProviderModels] = useState<Record<string, string>>({})

  // Split pane resize
  const [splitRatio, setSplitRatio] = useState(0.55)
  const [isResizing, setIsResizing] = useState(false)
  const workspaceRef = useRef<HTMLDivElement>(null)

  // ── Derived State ────────────────────────────────────────
  const wordCount = useMemo(() => {
    if (!fileContent.trim()) return 0
    return fileContent.trim().split(/\s+/).length
  }, [fileContent])

  const charCount = useMemo(() => fileContent.length, [fileContent])
  const tokenCount = useMemo(() => estimateTokens(fileContent), [fileContent])
  const lineCount = useMemo(() => fileContent ? fileContent.split('\n').length : 1, [fileContent])

  const currentFileName = useMemo(() => {
    if (!currentFile) return null
    return currentFile.split('/').pop() || currentFile
  }, [currentFile])

  // ── Initialization ───────────────────────────────────────
  useEffect(() => {
    loadNotes()
    loadProviders()
  }, [])

  // ── Data Loading ─────────────────────────────────────────
  const loadNotes = useCallback(async () => {
    try {
      const notes = await invoke<NoteEntry[]>('get_notes')
      setFileList(notes || [])
    } catch (err) {
      console.error('Failed to load notes:', err)
    }
  }, [])

  const loadProviders = useCallback(async () => {
    try {
      const provs = await invoke<AIProvider[]>('get_providers')
      const names = (provs || []).map(p => p.name)
      const models: Record<string, string> = {}
      ;(provs || []).forEach(p => { models[p.name] = p.model })
      setProviders(names)
      setProviderModels(models)
      if (names.length > 0 && !activeProvider) {
        setActiveProvider(names[0])
      }
    } catch (err) {
      console.error('Failed to load providers:', err)
    }
  }, [activeProvider])

  // ── File Operations ──────────────────────────────────────
  const openFile = useCallback(async (path: string) => {
    setIsLoading(true)
    try {
      const note = await invoke<Note | null>('get_note', { path })
      if (note) {
        setCurrentFile(note.path)
        setFileContent(note.content || '')
        setOriginalContent(note.content || '')
        setIsDirty(false)
      }
    } catch (err) {
      console.error('Failed to open note:', err)
    } finally {
      setIsLoading(false)
    }
  }, [])

  const saveFile = useCallback(async () => {
    if (!currentFile) return
    try {
      const title = currentFileName || currentFile
      const note = await invoke<Note>('save_note', {
        path: currentFile,
        title,
        content: fileContent,
      })
      if (note) {
        setOriginalContent(fileContent)
        setIsDirty(false)
        loadNotes()
      }
    } catch (err) {
      console.error('Failed to save note:', err)
    }
  }, [currentFile, currentFileName, fileContent, loadNotes])

  const newNote = useCallback(async () => {
    const timestamp = Date.now()
    const path = `untitled-${timestamp}.md`
    try {
      const note = await invoke<Note>('save_note', {
        path,
        title: `Untitled ${new Date().toLocaleDateString()}`,
        content: '',
      })
      if (note) {
        setCurrentFile(note.path)
        setFileContent('')
        setOriginalContent('')
        setIsDirty(false)
        loadNotes()
      }
    } catch (err) {
      console.error('Failed to create note:', err)
    }
  }, [loadNotes])

  // ── Editor Change ────────────────────────────────────────
  const handleEditorChange = useCallback((value: string) => {
    setFileContent(value)
    setIsDirty(value !== originalContent)
  }, [originalContent])

  // ── Keyboard Shortcuts ───────────────────────────────────
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 's') {
        e.preventDefault()
        saveFile()
        return
      }
      if ((e.ctrlKey || e.metaKey) && e.key === 'n') {
        e.preventDefault()
        newNote()
        return
      }
      if ((e.ctrlKey || e.metaKey) && e.key === 'b') {
        e.preventDefault()
        setSidebarOpen(v => !v)
        return
      }
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key === 'A') {
        e.preventDefault()
        setAiPanelOpen(v => !v)
        return
      }
      if ((e.ctrlKey || e.metaKey) && e.key === ',') {
        e.preventDefault()
        setConfigOpen(v => !v)
        return
      }
    }

    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [saveFile, newNote])

  // ── Split Resize ─────────────────────────────────────────
  const handleSplitMouseDown = useCallback((e: React.MouseEvent) => {
    e.preventDefault()
    setIsResizing(true)
  }, [])

  useEffect(() => {
    if (!isResizing) return

    const handleMouseMove = (e: MouseEvent) => {
      if (!workspaceRef.current) return
      const rect = workspaceRef.current.getBoundingClientRect()
      const y = e.clientY - rect.top
      setSplitRatio(Math.max(0.2, Math.min(0.8, y / rect.height)))
    }

    const handleMouseUp = () => setIsResizing(false)

    window.addEventListener('mousemove', handleMouseMove)
    window.addEventListener('mouseup', handleMouseUp)
    return () => {
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
    }
  }, [isResizing])

  // ── Render ───────────────────────────────────────────────
  return (
    <div className="app-shell">
      {/* ── Title Bar ──────────────────────────────────────── */}
      <header className="title-bar">
        <div className="title-bar-left">
          <span className="title-bar-icon">🐉</span>
          <span className="title-bar-name">DragonPad</span>
          {currentFile && (
            <>
              <span className="title-bar-separator">/</span>
              <span className="title-bar-file">
                {currentFileName}
                {isDirty && <span className="unsaved-dot" title="Unsaved changes" />}
              </span>
            </>
          )}
        </div>
        <div className="title-bar-actions">
          <button
            className="title-bar-btn"
            onClick={() => setAiPanelOpen(v => !v)}
            title="Toggle AI Panel (Ctrl+Shift+A)"
          >
            🤖 AI
          </button>
          <button
            className="title-bar-btn title-bar-btn-gear"
            onClick={() => setConfigOpen(v => !v)}
            title="AI Provider Settings (Ctrl+,)"
          >
            ⚙️
          </button>
        </div>
      </header>

      {/* ── Body ───────────────────────────────────────────── */}
      <div className="app-body">
        {/* ── Sidebar ────────────────────────────────────── */}
        <Sidebar
          currentFile={currentFile}
          onFileSelect={openFile}
          onNewNote={newNote}
          isOpen={sidebarOpen}
          onToggle={() => setSidebarOpen(v => !v)}
        />

        {/* ── Workspace ──────────────────────────────────── */}
        <div className="workspace" ref={workspaceRef}>
          {currentFile ? (
            <>
              {/* Editor Pane */}
              <div
                className="editor-pane-wrapper"
                style={{ flex: splitRatio }}
              >
                <div className="editor-pane-toolbar">
                  <span className="editor-pane-label">Editor</span>
                  {isDirty && <span className="status-item" style={{ color: 'var(--gold)' }}>● Unsaved</span>}
                </div>
                <Editor
                  value={fileContent}
                  onChange={handleEditorChange}
                  onSave={saveFile}
                />
              </div>

              {/* Resize Handle */}
              <div
                className={`split-resize-handle ${isResizing ? 'split-resize-handle-active' : ''}`}
                onMouseDown={handleSplitMouseDown}
              />

              {/* Preview Pane */}
              <div
                className="preview-pane"
                style={{ flex: 1 - splitRatio }}
              >
                <Preview content={fileContent} isLoading={isLoading} />
              </div>
            </>
          ) : (
            /* Welcome Screen */
            <div className="welcome-screen">
              <div className="welcome-icon">🐉</div>
              <div className="welcome-title">DragonPad</div>
              <div className="welcome-subtitle">AI-Powered Markdown Editor</div>
              <div className="welcome-shortcuts">
                <div className="welcome-shortcut">
                  <span className="welcome-shortcut-key">Ctrl+N</span>
                  <span className="welcome-shortcut-label">New Note</span>
                </div>
                <div className="welcome-shortcut">
                  <span className="welcome-shortcut-key">Ctrl+S</span>
                  <span className="welcome-shortcut-label">Save</span>
                </div>
                <div className="welcome-shortcut">
                  <span className="welcome-shortcut-key">Ctrl+B</span>
                  <span className="welcome-shortcut-label">Toggle Sidebar</span>
                </div>
                <div className="welcome-shortcut">
                  <span className="welcome-shortcut-key">Ctrl+Shift+A</span>
                  <span className="welcome-shortcut-label">Toggle AI</span>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* ── Right Panel (AI Chat) ──────────────────────── */}
        <div className={`right-panel ${aiPanelOpen ? '' : 'right-panel-closed'}`}>
          {aiPanelOpen && (
            <AIChatPanel
              provider={activeProvider || 'default'}
              systemPrompt="You are DragonPad AI, a helpful writing assistant integrated into a markdown note-taking application."
              onClose={() => setAiPanelOpen(false)}
            />
          )}
        </div>
      </div>

      {/* ── Status Bar ──────────────────────────────────── */}
      <StatusBar
        fileName={currentFile}
        wordCount={wordCount}
        tokenCount={tokenCount}
        charCount={charCount}
        lineCount={lineCount}
        isAiPanelOpen={aiPanelOpen}
        onAiPanelToggle={() => setAiPanelOpen(v => !v)}
        provider={activeProvider}
        onProviderChange={setActiveProvider}
        providers={providers}
      />

      {/* ── AI Config Dialog ────────────────────────────── */}
      {configOpen && (
        <AIConfigDialog
          providers={providers}
          providerModels={providerModels}
          onClose={() => setConfigOpen(false)}
          onProvidersChange={() => loadProviders()}
        />
      )}
    </div>
  )
}
