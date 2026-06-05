import React, { useMemo } from 'react'

interface StatusBarProps {
  fileName: string | null
  wordCount: number
  tokenCount: number
  charCount: number
  lineCount: number
  isAiPanelOpen: boolean
  onAiPanelToggle: () => void
  provider: string
  onProviderChange?: (provider: string) => void
  providers: string[]
}

export default function StatusBar({
  fileName,
  wordCount,
  tokenCount,
  charCount,
  lineCount,
  isAiPanelOpen,
  onAiPanelToggle,
  provider,
  onProviderChange,
  providers,
}: StatusBarProps) {
  const displayName = useMemo(() => {
    if (!fileName) return 'No file open'
    const parts = fileName.split('/')
    return parts[parts.length - 1] || fileName
  }, [fileName])

  const fileExtension = useMemo(() => {
    if (!fileName) return ''
    const parts = fileName.split('.')
    return parts.length > 1 ? parts[parts.length - 1].toUpperCase() : ''
  }, [fileName])

  return (
    <div className="status-bar">
      {/* Left section: file info */}
      <div className="status-left">
        {fileName ? (
          <>
            <span className="status-item status-file-name" title={fileName}>
              <span className="status-file-icon">📄</span>
              {displayName}
            </span>
            {fileExtension && (
              <span className="status-item status-lang">{fileExtension}</span>
            )}
            <span className="status-separator">|</span>
            <span className="status-item status-line">Ln {lineCount}</span>
          </>
        ) : (
          <span className="status-item status-muted">No file open</span>
        )}
      </div>

      {/* Center section: counts */}
      <div className="status-center">
        {fileName && (
          <>
            <span className="status-item" title="Words">{wordCount} words</span>
            <span className="status-item status-counts-sep">·</span>
            <span className="status-item" title="Characters">{charCount} chars</span>
            <span className="status-item status-counts-sep">·</span>
            <span className="status-item" title="Approximate tokens">~{tokenCount} tokens</span>
          </>
        )}
      </div>

      {/* Right section: controls */}
      <div className="status-right">
        {/* Provider selector */}
        {providers.length > 0 && (
          <div className="status-provider-selector">
            <span className="status-item status-provider-label">AI:</span>
            <select
              className="status-provider-select"
              value={provider}
              onChange={e => onProviderChange?.(e.target.value)}
              title="Select AI provider"
            >
              {providers.map(p => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </div>
        )}

        <span className="status-separator">|</span>

        {/* AI Panel Toggle */}
        <button
          className={`status-btn ${isAiPanelOpen ? 'status-btn-active' : ''}`}
          onClick={onAiPanelToggle}
          title={isAiPanelOpen ? 'Close AI panel' : 'Open AI panel'}
        >
          <span className="status-btn-icon">🤖</span>
          <span className="status-btn-text">AI</span>
        </button>

        {/* Dragon icon */}
        <span className="status-dragon" title="DragonPad v7">🐉</span>
      </div>
    </div>
  )
}
