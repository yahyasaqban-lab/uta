import React from 'react'
import { THEMES, applyTheme } from '../themes.js'

export default function ThemeSelector({ currentTheme, onThemeChange }) {
  const handleSelect = (id) => {
    applyTheme(id)
    onThemeChange(id)
  }

  return (
    <div className="theme-selector">
      <div className="theme-selector-header">🎨 Theme</div>
      <div className="theme-selector-grid">
        {THEMES.map(t => (
          <div
            key={t.id}
            className={'theme-card ' + (currentTheme === t.id ? 'active' : '')}
            onClick={() => handleSelect(t.id)}
          >
            <div className="theme-preview" style={{ background: t.preview }}>
              <span className="theme-preview-dot" style={{ background: t.colors['--accent-blue'] || '#3b82f6' }} />
              <span className="theme-preview-text" style={{ color: t.colors['--text-primary'] || '#e4e4e7' }}>Aa</span>
            </div>
            <div className="theme-name">{t.name}</div>
            {currentTheme === t.id && <div className="theme-check">✓</div>}
          </div>
        ))}
      </div>
    </div>
  )
}
