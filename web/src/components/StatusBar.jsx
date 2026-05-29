import React from 'react'

export default function StatusBar({ status, currentFile }) {
  return (
    <div className="status-bar">
      <span className="status-item">🐉 Uta v7</span>
      <span className="status-sep">|</span>
      <span className="status-item">⎇ {status.branch || 'main'}</span>
      <span className="status-sep">|</span>
      <span className="status-item">🤖 {status.model}</span>
      <span className="status-sep">|</span>
      <span className="status-item" style={{ color: status.ws === 'connected' ? '#a6e3a1' : '#f38ba8' }}>
        {status.ws === 'connected' ? '● Connected' : '○ Disconnected'}
      </span>
      <span className="status-spacer" />
      <span className="status-item">
        {currentFile ? `📄 ${currentFile.split('/').pop()}` : '—'}
      </span>
      <span className="status-sep">|</span>
      <span className="status-item">Ln 1, Col 1</span>
      <span className="status-sep">|</span>
      <span className="status-item">UTF-8</span>
    </div>
  )
}
