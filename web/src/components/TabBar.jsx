import React from 'react'
import { getIcon } from '../utils.js'

export default function TabBar({ tabs, activeTab, onSelectTab, onCloseTab, onDrag }) {
  if (!tabs || tabs.length === 0) return null

  return (
    <div className="tab-bar">
      {tabs.map((tab) => {
        const isActive = activeTab === tab.path
        return (
          <div
            key={tab.path}
            className={`tab ${isActive ? 'active' : ''} ${tab.dirty ? 'tab-dirty' : ''}`}
            onClick={() => onSelectTab(tab.path)}
            title={tab.path}
          >
            <span className="file-icon-small">{getIcon(tab.name)}</span>
            <span className="tab-name">{tab.name}</span>
            {tab.dirty && <span className="tab-dirty-dot">●</span>}
            <span
              className="tab-close"
              onClick={(e) => { e.stopPropagation(); onCloseTab(tab.path) }}
            >
              ✕
            </span>
          </div>
        )
      })}
    </div>
  )
}
