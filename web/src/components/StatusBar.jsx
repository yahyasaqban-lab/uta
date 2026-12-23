import React from 'react'

export default function StatusBar({
  status,
  currentFile,
  cursorPosition,
  languages,
  branch,
  onBranchClick,
  onPull,
  onModelClick,
  connectionStatus,
}) {
  return (
    <div className="status-bar">
      <span className="status-item status-clickable" onClick={onBranchClick} title="Click to switch branch">
        ⎇ {branch || status.branch || 'main'}
      </span>
      <span className="status-sep">|</span>
      <span className="status-item status-clickable status-hide-mobile" onClick={onPull} title="Git Pull">
        ↓ Pull
      </span>
      <span className="status-sep status-hide-mobile">|</span>
      <span
        className="status-item status-clickable status-model-item"
        onClick={onModelClick}
        title="Click to configure model & settings"
      >
        {status.model || 'auto'}
      </span>
      <span className="status-sep">|</span>
      <span className="status-item" style={{
        color: connectionStatus === 'connected' ? 'var(--accent-green)' : 'var(--accent-red)',
      }}>
        {connectionStatus === 'connected' ? '● Live' : '○ Offline'}
      </span>
      <span className="status-spacer" />
      {currentFile && (
        <>
          <span className="status-item status-hide-mobile">
            {currentFile.split('/').pop()}
          </span>
          <span className="status-sep status-hide-mobile">|</span>
        </>
      )}
      <span className="status-item status-hide-mobile">
        Ln {cursorPosition?.lineNumber || 1}, Col {cursorPosition?.column || 1}
      </span>
      <span className="status-sep status-hide-mobile">|</span>
      <span className="status-item status-hide-mobile">
        {currentFile ? languages || 'Plain Text' : '—'}
      </span>
      <span className="status-sep status-hide-mobile">|</span>
      <span className="status-item status-hide-mobile">UTF-8</span>
      <span className="status-sep status-hide-mobile">|</span>
      <span className="status-item status-hide-mobile">Spaces: 2</span>
    </div>
  )
}
