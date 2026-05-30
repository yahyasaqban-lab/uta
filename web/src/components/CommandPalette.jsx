import React, { useState, useEffect, useRef, useMemo } from 'react'

const COMMANDS = [
  { id: 'open-file', label: 'Open File', keys: 'Ctrl+P' },
  { id: 'git-commit', label: 'Git: Commit', keys: '' },
  { id: 'git-pull', label: 'Git: Pull', keys: '' },
  { id: 'ai-explain', label: 'AI: Explain Selection', keys: '' },
  { id: 'ai-refactor', label: 'AI: Refactor Selection', keys: '' },
  { id: 'ai-fix', label: 'AI: Fix Selection', keys: '' },
  { id: 'ai-optimize', label: 'AI: Optimize Selection', keys: '' },
  { id: 'toggle-terminal', label: 'Toggle Terminal', keys: 'Ctrl+`' },
  { id: 'toggle-sidebar', label: 'Toggle Sidebar', keys: 'Ctrl+B' },
  { id: 'save-file', label: 'Save File', keys: 'Ctrl+S' },
  { id: 'new-chat', label: 'AI: New Chat', keys: '' },
  { id: 'toggle-chat', label: 'Toggle Chat Panel', keys: '' },
  { id: 'format-document', label: 'Format Document', keys: '' },
  { id: 'close-tab', label: 'Close Tab', keys: '' },
]

export default function CommandPalette({ isOpen, onClose, onCommand }) {
  const [query, setQuery] = useState('')
  const [selectedIndex, setSelectedIndex] = useState(0)
  const inputRef = useRef(null)

  const filtered = useMemo(() => {
    if (!query.trim()) return COMMANDS
    const q = query.toLowerCase()
    return COMMANDS.filter(c =>
      c.label.toLowerCase().includes(q) ||
      c.id.toLowerCase().includes(q)
    )
  }, [query])

  useEffect(() => {
    if (isOpen) {
      setQuery('')
      setSelectedIndex(0)
      setTimeout(() => inputRef.current?.focus(), 50)
    }
  }, [isOpen])

  useEffect(() => {
    setSelectedIndex(0)
  }, [query])

  const handleKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setSelectedIndex(i => Math.min(i + 1, filtered.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setSelectedIndex(i => Math.max(i - 1, 0))
    } else if (e.key === 'Enter') {
      if (filtered[selectedIndex]) {
        onCommand(filtered[selectedIndex].id)
        onClose()
      }
    } else if (e.key === 'Escape') {
      onClose()
    }
  }

  if (!isOpen) return null

  return (
    <div className="overlay" onClick={onClose}>
      <div className="command-palette" onClick={e => e.stopPropagation()}>
        <input
          ref={inputRef}
          className="command-palette-input"
          value={query}
          onChange={e => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Type a command..."
        />
        <div className="command-palette-results">
          {filtered.map((cmd, i) => (
            <div
              key={cmd.id}
              className={`command-item ${i === selectedIndex ? 'selected' : ''}`}
              onClick={() => { onCommand(cmd.id); onClose() }}
              onMouseEnter={() => setSelectedIndex(i)}
            >
              <span className="command-label">{cmd.label}</span>
              {cmd.keys && <span className="command-keys">{cmd.keys}</span>}
            </div>
          ))}
          {filtered.length === 0 && (
            <div className="command-empty">No matching commands</div>
          )}
        </div>
      </div>
    </div>
  )
}
