import React from 'react'

export default function StatusBar({
  status,
  currentFile,
  cursorPosition,
  languages,
  branch,
  onBranchClick,
  onPull,
  connectionStatus,
}) {
  return (
    <div className="status-bar">
      <span className="status-item status-clickable" onClick={onBranchClick} title="Click to switch branch">
        ⎇ {branch || status.branch || 'main'}
      </span>
      <span className="status-sep">|</span>
      <span className="status-item status-clickable" onClick={onPull} title="Git Pull">
        ↓ Pull
      </span>
      <span className="status-sep">|</span>
      <span className="status-item">🤖 {status.model || 'deepseek-chat'}</span>
      <span className="status-sep">|</span>
      <span className="status-item" style={{
        color: connectionStatus === 'connected' ? 'var(--accent-green)' : 'var(--accent-red)',
      }}>
        {connectionStatus === 'connected' ? '● Connected' : '○ Disconnected'}
      </span>
      <span className="status-spacer" />
      {currentFile && (
        <>
          <span className="status-item">
            📄 {currentFile.split('/').pop()}
          </span>
          <span className="status-sep">|</span>
        </>
      )}
      <span className="status-item">
        Ln {cursorPosition?.lineNumber || 1}, Col {cursorPosition?.column || 1}
      </span>
      <span className="status-sep">|</span>
      <span className="status-item">
        {currentFile ? languages || 'Plain Text' : '—'}
      </span>
      <span className="status-sep">|</span>
      <span className="status-item">UTF-8</span>
      <span className="status-sep">|</span>
      <span className="status-item">Spaces: 2</span>
    </div>
  )
}
