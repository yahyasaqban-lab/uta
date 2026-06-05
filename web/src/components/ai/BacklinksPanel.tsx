import React, { useState, useEffect } from 'react'
import { invoke } from '@tauri-apps/api/core'

interface BacklinkEntry {
  source_path: string
  source_title: string
  context: string
}

interface BacklinksPanelProps {
  notePath: string | null
  onNavigate?: (path: string) => void
}

export default function BacklinksPanel({ notePath, onNavigate }: BacklinksPanelProps) {
  const [backlinks, setBacklinks] = useState<BacklinkEntry[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!notePath) {
      setBacklinks([])
      return
    }
    setIsLoading(true)
    setError(null)

    invoke<BacklinkEntry[]>('get_backlinks', { path: notePath })
      .then(result => setBacklinks(result || []))
      .catch(err => {
        console.error('Failed to load backlinks:', err)
        setError(typeof err === 'string' ? err : 'Failed to load backlinks')
        setBacklinks([])
      })
      .finally(() => setIsLoading(false))
  }, [notePath])

  if (!notePath) {
    return (
      <div className="backlinks-panel">
        <div className="backlinks-header">
          <span className="backlinks-title">🔗 Backlinks</span>
        </div>
        <div className="backlinks-empty">Open a note to see backlinks</div>
      </div>
    )
  }

  return (
    <div className="backlinks-panel">
      <div className="backlinks-header">
        <span className="backlinks-title">🔗 Backlinks</span>
        <span className="backlinks-count">{backlinks.length} link{backlinks.length !== 1 ? 's' : ''}</span>
      </div>

      <div className="backlinks-content">
        {isLoading ? (
          <div className="backlinks-loading">Loading...</div>
        ) : error ? (
          <div className="backlinks-error">⚠ {error}</div>
        ) : backlinks.length === 0 ? (
          <div className="backlinks-empty">No backlinks found</div>
        ) : (
          backlinks.map((link, i) => (
            <div key={i} className="backlinks-item" onClick={() => onNavigate?.(link.source_path)} title={link.source_path}>
              <div className="backlinks-item-title">
                <span className="backlinks-item-icon">📄</span>
                <span className="backlinks-item-name">{link.source_title || link.source_path.split('/').pop()}</span>
              </div>
              {link.context && <div className="backlinks-item-context">"{link.context}"</div>}
            </div>
          ))
        )}
      </div>
    </div>
  )
}
