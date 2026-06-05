import React, { useState, useEffect, useCallback, useMemo } from 'react'
import { invoke } from '@tauri-apps/api/core'

// Types matching the Rust backend
interface NoteEntry {
  path: string
  title: string
}

interface SidebarProps {
  currentFile: string | null
  onFileSelect: (path: string) => void
  onNewNote: () => void
  isOpen: boolean
  onToggle: () => void
}

export default function Sidebar({ currentFile, onFileSelect, onNewNote, isOpen, onToggle }: SidebarProps) {
  const [notes, setNotes] = useState<NoteEntry[]>([])
  const [searchQuery, setSearchQuery] = useState('')
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadNotes = useCallback(async () => {
    setIsLoading(true)
    setError(null)
    try {
      const result = await invoke<NoteEntry[]>('get_notes')
      setNotes(result || [])
    } catch (err) {
      console.error('Failed to load notes:', err)
      setError(typeof err === 'string' ? err : 'Failed to load notes')
      setNotes([])
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    if (isOpen) {
      loadNotes()
    }
  }, [isOpen, loadNotes])

  // Filter notes by search
  const filteredNotes = useMemo(() => {
    if (!searchQuery.trim()) return notes
    const q = searchQuery.toLowerCase()
    return notes.filter(n =>
      n.title.toLowerCase().includes(q) ||
      n.path.toLowerCase().includes(q)
    )
  }, [notes, searchQuery])

  // Group by folder
  const { groups, rootNotes } = useMemo(() => {
    const groups: Record<string, NoteEntry[]> = {}
    const rootNotes: NoteEntry[] = []

    filteredNotes.forEach(n => {
      const parts = n.path.split('/')
      if (parts.length > 1) {
        const folder = parts.slice(0, -1).join('/')
        if (!groups[folder]) groups[folder] = []
        groups[folder].push(n)
      } else {
        rootNotes.push(n)
      }
    })

    return { groups, rootNotes }
  }, [filteredNotes])

  const getFileName = (path: string) => {
    const parts = path.split('/')
    return parts[parts.length - 1] || path
  }

  const getFolderLabel = (folderPath: string) => {
    const parts = folderPath.split('/')
    return parts[parts.length - 1] || folderPath
  }

  return (
    <div className={`sidebar ${isOpen ? 'sidebar-open' : 'sidebar-closed'}`}>
      <div className="sidebar-header">
        <div className="sidebar-title-row">
          <span className="sidebar-icon">📂</span>
          <span className="sidebar-title">Notes</span>
          <button className="sidebar-toggle-btn" onClick={onToggle} title="Close sidebar">
            ◀
          </button>
        </div>
      </div>

      <div className="sidebar-actions">
        <button className="sidebar-new-btn" onClick={onNewNote} title="New note (Ctrl+N)">
          + New Note
        </button>
      </div>

      <div className="sidebar-search">
        <input
          type="text"
          className="sidebar-search-input"
          placeholder="Search notes..."
          value={searchQuery}
          onChange={e => setSearchQuery(e.target.value)}
        />
      </div>

      <div className="sidebar-content">
        {isLoading ? (
          <div className="sidebar-loading">Loading...</div>
        ) : error ? (
          <div className="sidebar-error">
            <div className="sidebar-error-icon">⚠️</div>
            <div className="sidebar-error-text">{error}</div>
            <button className="sidebar-retry-btn" onClick={loadNotes}>Retry</button>
          </div>
        ) : filteredNotes.length === 0 ? (
          <div className="sidebar-empty">
            {searchQuery ? 'No matching notes' : 'No notes yet'}
            {!searchQuery && (
              <button className="sidebar-new-btn sidebar-new-btn-sm" onClick={onNewNote}>
                Create your first note
              </button>
            )}
          </div>
        ) : (
          <div className="file-tree">
            {/* Root notes */}
            {rootNotes.map(note => (
              <div
                key={note.path}
                className={`file-item ${currentFile === note.path ? 'file-item-active' : ''}`}
                onClick={() => onFileSelect(note.path)}
                title={note.path}
              >
                <span className="file-item-icon">📄</span>
                <span className="file-item-name">{note.title || getFileName(note.path)}</span>
              </div>
            ))}

            {/* Grouped notes by folder */}
            {Object.entries(groups).map(([folder, folderNotes]) => (
              <FolderGroup
                key={folder}
                label={getFolderLabel(folder)}
                fullPath={folder}
                notes={folderNotes}
                currentFile={currentFile}
                onFileSelect={onFileSelect}
                getFileName={getFileName}
              />
            ))}
          </div>
        )}
      </div>

      <div className="sidebar-footer">
        <span className="sidebar-note-count">{notes.length} note{notes.length !== 1 ? 's' : ''}</span>
      </div>
    </div>
  )
}

interface FolderGroupProps {
  label: string
  fullPath: string
  notes: NoteEntry[]
  currentFile: string | null
  onFileSelect: (path: string) => void
  getFileName: (path: string) => string
}

function FolderGroup({ label, fullPath, notes, currentFile, onFileSelect, getFileName }: FolderGroupProps) {
  const [expanded, setExpanded] = useState(true)

  return (
    <div className="folder-group">
      <div className="folder-header" onClick={() => setExpanded(!expanded)}>
        <span className="folder-chevron">{expanded ? '▼' : '▶'}</span>
        <span className="folder-icon">📁</span>
        <span className="folder-name">{label}</span>
        <span className="folder-count">{notes.length}</span>
      </div>
      {expanded && (
        <div className="folder-children">
          {notes.map(note => (
            <div
              key={note.path}
              className={`file-item file-item-nested ${currentFile === note.path ? 'file-item-active' : ''}`}
              onClick={() => onFileSelect(note.path)}
              title={note.path}
            >
              <span className="file-item-icon">📄</span>
              <span className="file-item-name">{note.title || getFileName(note.path)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
