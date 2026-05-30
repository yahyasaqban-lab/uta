import React, { useState, useEffect } from 'react'
import { fetchGitStatus, fetchGitBranches, gitCommit, gitCheckout, gitCreateBranch, fetchDiff } from '../utils.js'
import DiffViewer from './DiffViewer.jsx'

export default function GitPanel({ onShowDiff }) {
  const [status, setStatus] = useState(null)
  const [branches, setBranches] = useState([])
  const [currentBranch, setCurrentBranch] = useState('main')
  const [commitMessage, setCommitMessage] = useState('')
  const [newBranchName, setNewBranchName] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [message, setMessage] = useState(null)

  const loadData = async () => {
    try {
      const [s, b] = await Promise.all([fetchGitStatus(), fetchGitBranches()])
      setStatus(s)
      setBranches(b.branches || [])
      setCurrentBranch(b.current || s?.branch || 'main')
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => { loadData() }, [])

  const handleCommit = async () => {
    if (!commitMessage.trim()) return
    setLoading(true)
    setError(null)
    try {
      const result = await gitCommit(commitMessage)
      setMessage(result.message || 'Committed successfully')
      setCommitMessage('')
      loadData()
    } catch (e) {
      setError(e.message)
    }
    setLoading(false)
  }

  const handleCheckout = async (branch) => {
    setLoading(true)
    setError(null)
    try {
      const result = await gitCheckout(branch)
      setMessage(result.message || `Switched to ${branch}`)
      loadData()
    } catch (e) {
      setError(e.message)
    }
    setLoading(false)
  }

  const handleCreateBranch = async () => {
    if (!newBranchName.trim()) return
    setLoading(true)
    setError(null)
    try {
      const result = await gitCreateBranch(newBranchName)
      setMessage(result.message || `Created branch ${newBranchName}`)
      setNewBranchName('')
      loadData()
    } catch (e) {
      setError(e.message)
    }
    setLoading(false)
  }

  const handleFileClick = async (filePath) => {
    try {
      const diff = await fetchDiff(filePath)
      if (onShowDiff) onShowDiff(filePath, diff)
    } catch (e) {
      setError(`Failed to load diff: ${e.message}`)
    }
  }

  const statusTypes = [
    { key: 'modified', label: 'Modified', icon: 'M', color: 'var(--accent-yellow)' },
    { key: 'added', label: 'Added', icon: 'A', color: 'var(--accent-green)' },
    { key: 'deleted', label: 'Deleted', icon: 'D', color: 'var(--accent-red)' },
    { key: 'renamed', label: 'Renamed', icon: 'R', color: 'var(--accent-blue)' },
    { key: 'untracked', label: 'Untracked', icon: 'U', color: 'var(--text-muted)' },
  ]

  return (
    <div className="git-panel">
      <div className="sidebar-header">
        ⎇ SOURCE CONTROL
      </div>
      <div className="git-current-branch">
        <span className="git-branch-icon">⎇</span>
        <span>{currentBranch}</span>
      </div>

      {message && <div className="git-message success" onClick={() => setMessage(null)}>{message}</div>}
      {error && <div className="git-message error" onClick={() => setError(null)}>{error}</div>}

      <div className="git-section">
        <div className="git-section-title">Changes</div>
        {status ? (
          statusTypes.map(({ key, label, icon, color }) => {
            const files = status[key]
            if (!files || files.length === 0) return null
            return (
              <div key={key}>
                <div className="git-status-label" style={{ color }}>
                  <span className="git-status-badge">{icon}</span>
                  {label} ({files.length})
                </div>
                {files.map((file, i) => (
                  <div
                    key={i}
                    className="git-file-item"
                    onClick={() => handleFileClick(typeof file === 'string' ? file : file.path)}
                  >
                    <span className="git-status-badge" style={{ color }}>{icon}</span>
                    <span>{typeof file === 'string' ? file : file.path}</span>
                  </div>
                ))}
              </div>
            )
          })
        ) : (
          <div className="git-loading">Loading...</div>
        )}
      </div>

      <div className="git-commit-area">
        <input
          className="git-commit-input"
          value={commitMessage}
          onChange={e => setCommitMessage(e.target.value)}
          placeholder="Commit message..."
          onKeyDown={e => e.key === 'Enter' && handleCommit()}
        />
        <button
          className="git-commit-btn"
          onClick={handleCommit}
          disabled={!commitMessage.trim() || loading}
        >
          Commit
        </button>
      </div>

      <div className="git-section">
        <div className="git-section-title">Branches</div>
        <div className="git-branch-list">
          {branches.map((b, i) => (
            <div
              key={i}
              className={`git-branch-item ${b.name === currentBranch ? 'active' : ''}`}
              onClick={() => b.name !== currentBranch && handleCheckout(b.name)}
            >
              <span className="git-branch-icon">⎇</span>
              <span>{b.name}</span>
              {b.name === currentBranch && <span className="git-current-label">✓</span>}
            </div>
          ))}
        </div>
        <div className="git-new-branch">
          <input
            className="git-commit-input"
            value={newBranchName}
            onChange={e => setNewBranchName(e.target.value)}
            placeholder="New branch name..."
            onKeyDown={e => e.key === 'Enter' && handleCreateBranch()}
          />
          <button
            className="git-commit-btn"
            onClick={handleCreateBranch}
            disabled={!newBranchName.trim() || loading}
          >
            +
          </button>
        </div>
      </div>
    </div>
  )
}
