import React from 'react'

const ACTIVITIES = [
  { id: 'files', icon: '📁', label: 'Explorer' },
  { id: 'search', icon: '🔍', label: 'Search' },
  { id: 'git', icon: '⎇', label: 'Source Control' },
  { id: 'hub', icon: '🌐', label: 'Gateway Hub (Bots · MCP · Soul · Doctor)' },
  { id: 'chat', icon: '💬', label: 'Chat' },
]

export default function ActivityBar({ active, onActivityChange }) {
  return (
    <div className="activity-bar">
      {ACTIVITIES.map(a => (
        <div
          key={a.id}
          className={`activity-icon ${active === a.id ? 'active' : ''}`}
          onClick={() => onActivityChange(a.id)}
          title={a.label}
        >
          {a.icon}
        </div>
      ))}
      <div className="activity-spacer" />
      <div
        className={`activity-icon ${active === 'settings' ? 'active' : ''}`}
        onClick={() => onActivityChange('settings')}
        title="Settings & Local Models"
      >
        ⚙️
      </div>
    </div>
  )
}
