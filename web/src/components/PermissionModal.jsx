import React, { useState, useEffect } from 'react'

const PROFILES = [
  { id: 'full_trust', label: 'Full Trust', icon: '🛡️', desc: 'All tools unrestricted' },
  { id: 'sandbox', label: 'Sandbox', icon: '🔒', desc: 'File read only, no git/terminal/network' },
  { id: 'developer', label: 'Developer', icon: '👨‍💻', desc: 'Everything except destructive ops' },
  { id: 'review_all', label: 'Review All', icon: '🔍', desc: 'Ask before every tool' },
]

const TOOL_CATEGORIES = [
  { id: 'file_read', label: '📂 File Read' },
  { id: 'file_write', label: '✏️ File Write' },
  { id: 'terminal', label: '💻 Terminal' },
  { id: 'git', label: '⎇ Git' },
  { id: 'network', label: '🌐 Network' },
  { id: 'mcp', label: '🔌 MCP Plugins' },
]

const PRESETS = {
  full_trust: { file_read: true, file_write: true, terminal: true, git: true, network: true, mcp: true },
  sandbox: { file_read: true, file_write: false, terminal: false, git: false, network: false, mcp: false },
  developer: { file_read: true, file_write: true, terminal: true, git: true, network: false, mcp: false },
  review_all: { file_read: true, file_write: true, terminal: true, git: true, network: true, mcp: true },
}

export default function PermissionModal({ isOpen, onClose, currentProfile, onProfileChange, currentToggles }) {
  const [selected, setSelected] = useState(currentProfile)
  const [toggles, setToggles] = useState(currentToggles || PRESETS[currentProfile])
  const [custom, setCustom] = useState(false)

  useEffect(() => {
    if (isOpen) { setSelected(currentProfile); setToggles(currentToggles || PRESETS[currentProfile]); setCustom(false) }
  }, [currentProfile, currentToggles, isOpen])

  const selectProfile = (id) => { setSelected(id); setToggles(PRESETS[id]); setCustom(false) }
  const toggle = (id) => { setToggles(p => { const n = { ...p, [id]: !p[id] }; setCustom(true); return n }) }
  const apply = () => { onProfileChange(selected, toggles); onClose() }

  if (!isOpen) return null

  return (
    <div className="overlay" onClick={onClose}>
      <div className="permission-modal" onClick={e => e.stopPropagation()}>
        <div className="permission-header">
          <h2 className="permission-title">🔐 Permissions</h2>
          <button className="permission-close" onClick={onClose}>✕</button>
        </div>
        <div className="permission-profiles">
          {PROFILES.map(p => (
            <div key={p.id} className={'permission-card ' + (selected === p.id ? 'active' : '')} onClick={() => selectProfile(p.id)}>
              <span className="perm-card-icon">{p.icon}</span>
              <div className="perm-card-info"><div className="perm-card-name">{p.label}</div><div className="perm-card-desc">{p.desc}</div></div>
              {selected === p.id && <span className="perm-card-check">✓</span>}
            </div>
          ))}
        </div>
        <div className="permission-divider" />
        <div className="permission-toggles-label">{custom ? '⚡ Custom permissions' : 'Tool permissions for this profile'}</div>
        <div className="permission-toggles">
          {TOOL_CATEGORIES.map(cat => (
            <div key={cat.id} className="perm-toggle-row">
              <span className="perm-toggle-label">{cat.label}</span>
              <label className="toggle-switch"><input type="checkbox" checked={!!toggles[cat.id]} onChange={() => toggle(cat.id)} /><span className="toggle-slider" /></label>
            </div>
          ))}
        </div>
        <div className="permission-footer">
          <button className="perm-btn perm-btn-secondary" onClick={onClose}>Cancel</button>
          <button className="perm-btn perm-btn-primary" onClick={apply}>Apply</button>
        </div>
      </div>
    </div>
  )
}
