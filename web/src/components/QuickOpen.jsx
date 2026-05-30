import React, { useState, useEffect, useRef, useMemo, useCallback } from 'react'
import { searchFiles } from '../utils.js'

export default function QuickOpen({ isOpen, onClose, onSelect }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [loading, setLoading] = useState(false)
  const inputRef = useRef(null)
  const debounceRef = useRef(null)

  useEffect(() => {
    if (!isOpen) return
    setQuery('')
    setResults([])
    setSelectedIndex(0)
    setTimeout(() => inputRef.current?.focus(), 50)
  }, [isOpen])

  const doSearch = useCallback(async (q) => {
    if (!q.trim()) {
      setResults([])
      return
    }
    setLoading(true)
    try {
      const data = await searchFiles(q)
      setResults(data.files || data.results || [])
    } catch {
      // Use local filtering as fallback
      setResults([])
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current)
    debounceRef.current = setTimeout(() => doSearch(query), 200)
    return () => clearTimeout(debounceRef.current)
  }, [query, doSearch])

  useEffect(() => {
    setSelectedIndex(0)
  }, [results])

  const handleKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setSelectedIndex(i => Math.min(i + 1, results.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setSelectedIndex(i => Math.max(i - 1, 0))
    } else if (e.key === 'Enter') {
      if (results[selectedIndex]) {
        const path = typeof results[selectedIndex] === 'string'
          ? results[selectedIndex]
          : results[selectedIndex].path || results[selectedIndex].file
        onSelect(path)
        onClose()
      }
    } else if (e.key === 'Escape') {
      onClose()
    }
  }

  if (!isOpen) return null

  return (
    <div className="overlay" onClick={onClose}>
      <div className="quick-open" onClick={e => e.stopPropagation()}>
        <div className="quick-open-input-wrapper">
          <span className="quick-open-icon">🔍</span>
          <input
            ref={inputRef}
            className="quick-open-input"
            value={query}
            onChange={e => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Search files by name..."
          />
          {loading && <span className="quick-open-loading">...</span>}
        </div>
        <div className="quick-open-results">
          {results.map((file, i) => {
            const path = typeof file === 'string' ? file : file.path || file.file
            const name = path?.split('/').pop() || path
            return (
              <div
                key={path || i}
                className={`quick-open-item ${i === selectedIndex ? 'selected' : ''}`}
                onClick={() => { onSelect(path); onClose() }}
                onMouseEnter={() => setSelectedIndex(i)}
              >
                <span className="quick-open-name">{name}</span>
                <span className="quick-open-path">{path}</span>
              </div>
            )
          })}
          {!loading && query && results.length === 0 && (
            <div className="quick-open-empty">No files found</div>
          )}
        </div>
      </div>
    </div>
  )
}
