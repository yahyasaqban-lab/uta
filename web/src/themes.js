export const THEMES = [
  {
    id: 'uta-dark',
    name: 'Uta Dark',
    preview: '#0d0d0f',
    colors: {
      '--bg-primary': '#0d0d0f',
      '--bg-secondary': '#121214',
      '--bg-tertiary': '#1a1a1e',
      '--bg-surface': '#18181b',
      '--bg-hover': '#222226',
      '--text-primary': '#e4e4e7',
      '--text-secondary': '#a1a1aa',
      '--text-muted': '#71717a',
      '--accent-blue': '#3b82f6',
      '--accent-green': '#22c55e',
      '--accent-red': '#ef4444',
      '--accent-yellow': '#eab308',
      '--border-color': '#27272a',
    }
  },
  {
    id: 'uta-ocean',
    name: 'Ocean',
    preview: '#0a0e1a',
    colors: {
      '--bg-primary': '#0a0e1a',
      '--bg-secondary': '#0f1424',
      '--bg-tertiary': '#1a2240',
      '--bg-surface': '#141c34',
      '--bg-hover': '#1e2a50',
      '--text-primary': '#e0e8ff',
      '--text-secondary': '#94a3b8',
      '--text-muted': '#64748b',
      '--accent-blue': '#38bdf8',
      '--accent-green': '#2dd4bf',
      '--accent-red': '#f87171',
      '--accent-yellow': '#fbbf24',
      '--border-color': '#1e293b',
    }
  },
  {
    id: 'uta-mocha',
    name: 'Mocha',
    preview: '#1e1e2e',
    colors: {
      '--bg-primary': '#1e1e2e',
      '--bg-secondary': '#181825',
      '--bg-tertiary': '#313244',
      '--bg-surface': '#11111b',
      '--bg-hover': '#45475a',
      '--text-primary': '#cdd6f4',
      '--text-secondary': '#a6adc8',
      '--text-muted': '#6c7086',
      '--accent-blue': '#89b4fa',
      '--accent-green': '#a6e3a1',
      '--accent-red': '#f38ba8',
      '--accent-yellow': '#f9e2af',
      '--border-color': '#45475a',
    }
  },
  {
    id: 'uta-matrix',
    name: 'Matrix',
    preview: '#0a0a0a',
    colors: {
      '--bg-primary': '#0a0a0a',
      '--bg-secondary': '#0d0d0d',
      '--bg-tertiary': '#141414',
      '--bg-surface': '#111111',
      '--bg-hover': '#1a1a1a',
      '--text-primary': '#00ff41',
      '--text-secondary': '#00cc33',
      '--text-muted': '#008a22',
      '--accent-blue': '#00ff41',
      '--accent-green': '#00ff41',
      '--accent-red': '#ff4444',
      '--accent-yellow': '#ffff00',
      '--border-color': '#1a1a1a',
    }
  },
  {
    id: 'uta-amber',
    name: 'Amber',
    preview: '#1a1410',
    colors: {
      '--bg-primary': '#1a1410',
      '--bg-secondary': '#221c16',
      '--bg-tertiary': '#2a221c',
      '--bg-surface': '#241e18',
      '--bg-hover': '#332a22',
      '--text-primary': '#f5e6d3',
      '--text-secondary': '#c4a882',
      '--text-muted': '#8a7054',
      '--accent-blue': '#f59e0b',
      '--accent-green': '#84cc16',
      '--accent-red': '#ef4444',
      '--accent-yellow': '#fbbf24',
      '--border-color': '#332a22',
    }
  },
]

export const DEFAULT_THEME = 'uta-dark'

export function applyTheme(themeId) {
  const theme = THEMES.find(t => t.id === themeId)
  if (!theme) return
  const root = document.documentElement
  Object.entries(theme.colors).forEach(([key, val]) => root.style.setProperty(key, val))
  localStorage.setItem('uta-theme', themeId)
}

export function loadTheme() {
  const saved = localStorage.getItem('uta-theme')
  return saved || DEFAULT_THEME
}
