import React, { useState, useRef, useCallback } from 'react'
import { searchFiles, readFile } from '../utils.js'

export default function SearchPanel({ onOpenFile }) {
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [loading, setLoading] = useState(false)
  const debounceRef = useRef(null)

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
      setResults([])
    }
    setLoading(false)
  }, [])

  const handleChange = (e) => {
    const val = e.target.value
    setQuery(val)
    if (debounceRef.current) clearTimeout(debounceRef.current)
    debounceRef.current = setTimeout(() => doSearch(val), 300)
  }

  return (
    <div className="search-panel">
      <div className="sidebar-header">SEARCH</div>
      <div className="search-input-wrapper">
        <input
          className="search-input"
          value={query}
          onChange={handleChange}
          placeholder="Search files..."
          autoFocus
        />
      </div>
      <div className="search-results">
        {loading && <div className="search-loading">Searching...</div>}
        {results.map((file, i) => {
          const path = typeof file === 'string' ? file : file.path || file.file
          const name = path?.split('/').pop() || path
          return (
            <div
              key={path || i}
              className="search-result-item"
              onClick={() => onOpenFile(path)}
            >
              <span className="search-result-name">{name}</span>
              <span className="search-result-path">{path}</span>
            </div>
          )
        })}
        {!loading && query && results.length === 0 && (
          <div className="search-empty">No files found</div>
        )}
      </div>
    </div>
  )
}
