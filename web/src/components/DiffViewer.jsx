import React, { useState } from 'react'
import Editor from '@monaco-editor/react'

export default function DiffViewer({ original, modified, language, filePath, onClose }) {
  const [sideBySide, setSideBySide] = useState(true)

  if (!original && !modified) {
    return (
      <div className="diff-empty">
        <div className="diff-header">
          <span>Diff: {filePath || 'Unknown'}</span>
          <div className="diff-controls">
            <button
              className="diff-toggle-btn"
              onClick={() => setSideBySide(!sideBySide)}
            >
              {sideBySide ? 'Inline' : 'Side-by-side'}
            </button>
            <button className="diff-close-btn" onClick={onClose}>✕</button>
          </div>
        </div>
        <div className="diff-empty-msg">No diff available</div>
      </div>
    )
  }

  return (
    <div className="diff-viewer">
      <div className="diff-header">
        <span>Diff: {filePath}</span>
        <div className="diff-controls">
          <button
            className="diff-toggle-btn"
            onClick={() => setSideBySide(!sideBySide)}
          >
            {sideBySide ? 'Inline' : 'Side-by-side'}
          </button>
          <button className="diff-close-btn" onClick={onClose}>✕</button>
        </div>
      </div>
      <div className="diff-editor-container">
        <Editor
          theme="vs-dark"
          language={language || 'plaintext'}
          original={original || ''}
          modified={modified || ''}
          options={{
            fontSize: 13,
            fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
            minimap: { enabled: false },
            scrollBeyondLastLine: false,
            lineNumbers: 'on',
            renderSideBySide: sideBySide,
            readOnly: true,
            automaticLayout: true,
            wordWrap: 'off',
            renderWhitespace: 'selection',
            diffWordWrap: 'off',
          }}
        />
      </div>
    </div>
  )
}
