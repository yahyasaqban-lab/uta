import React, { useEffect, useRef } from 'react'

const ACTIONS = [
  { id: 'explain', label: 'Explain', icon: '💡' },
  { id: 'refactor', label: 'Refactor', icon: '🔧' },
  { id: 'fix', label: 'Fix', icon: '🔨' },
  { id: 'optimize', label: 'Optimize', icon: '⚡' },
]

export default function ContextMenu({ x, y, visible, selectedText, onAction, onClose }) {
  const ref = useRef(null)

  useEffect(() => {
    if (!visible) return
    const handleClick = (e) => {
      if (ref.current && !ref.current.contains(e.target)) {
        onClose()
      }
    }
    const handleEscape = (e) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('mousedown', handleClick)
    document.addEventListener('keydown', handleEscape)
    return () => {
      document.removeEventListener('mousedown', handleClick)
      document.removeEventListener('keydown', handleEscape)
    }
  }, [visible, onClose])

  if (!visible) return null

  return (
    <div
      ref={ref}
      className="context-menu"
      style={{
        left: x,
        top: y,
        position: 'fixed',
      }}
    >
      <div className="context-menu-header">
        AI Actions {selectedText ? '(selected text)' : '(no selection)'}
      </div>
      {ACTIONS.map(action => (
        <div
          key={action.id}
          className="context-menu-item"
          onClick={() => {
            onAction(action.id, selectedText)
            onClose()
          }}
        >
          <span className="context-menu-icon">{action.icon}</span>
          <span>{action.label}</span>
        </div>
      ))}
    </div>
  )
}
