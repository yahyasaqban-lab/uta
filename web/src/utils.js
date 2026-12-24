export const FILE_ICONS = {
  py: '🐍', js: '📜', jsx: '⚛️', ts: '📘', tsx: '⚛️',
  html: '🌐', css: '🎨', json: '📋', md: '📝', rs: '🦀',
  go: '🔷', java: '☕', sh: '💻', yaml: '⚙️', yml: '⚙️',
  toml: '📦', xml: '📄', sql: '🗃️', rb: '💎', php: '🐘',
  swift: '🍎', kt: '🏗️', dart: '🎯', txt: '📄', env: '🔒',
  c: '⚙️', cpp: '⚙️', h: '⚙️', hpp: '⚙️', zig: '⚡',
  vue: '💚', svelte: '🧡', dockerfile: '🐳',
}

export const LANG_MAP = {
  py: 'python', js: 'javascript', jsx: 'javascript', ts: 'typescript',
  tsx: 'typescript', html: 'html', css: 'css', json: 'json',
  md: 'markdown', rs: 'rust', go: 'go', java: 'java',
  sh: 'shell', yaml: 'yaml', yml: 'yaml', xml: 'xml',
  sql: 'sql', rb: 'ruby', php: 'php', swift: 'swift',
  kt: 'kotlin', dart: 'dart', c: 'c', cpp: 'cpp',
  h: 'c', hpp: 'cpp', vue: 'html', svelte: 'html',
  zig: 'zig', toml: 'ini', env: 'dotenv', dockerfile: 'dockerfile',
}

export function getIcon(path) {
  const ext = path.split('.').pop()
  return FILE_ICONS[ext] || '📄'
}

export function getLang(path) {
  const ext = path.split('.').pop()
  return LANG_MAP[ext] || 'plaintext'
}

export const UTA_LOGO = `
██╗   ██╗████████╗ █████╗ 
██║   ██║╚══██╔══╝██╔══██╗
██║   ██║   ██║   ███████║
██║   ██║   ██║   ██╔══██║
╚██████╔╝   ██║   ██║  ██║
 ╚═════╝    ╚═╝   ╚═╝  ╚═╝
`

const API_BASE = ''
const TOKEN_STORAGE_KEY = 'uta_api_token'

export function getApiToken() {
  if (typeof window === 'undefined') return ''
  try {
    const hash = window.location.hash || ''
    const hashMatch = hash.match(/[#&]token=([^&]+)/)
    const params = new URLSearchParams(window.location.search || '')
    const queryTok = params.get('token')
    const incoming = hashMatch ? decodeURIComponent(hashMatch[1]) : (queryTok || '')
    if (incoming) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, incoming)
      if (queryTok) params.delete('token')
      const cleanSearch = params.toString()
      const cleanHash = hashMatch ? hash.replace(/[#&]token=[^&]+/, '').replace(/^&/, '#') : hash
      const cleanUrl = `${window.location.pathname}${cleanSearch ? `?${cleanSearch}` : ''}${cleanHash === '#' ? '' : cleanHash}`
      window.history.replaceState(null, '', cleanUrl)
      return incoming
    }
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY) || ''
  } catch {
    return ''
  }
}

async function apiFetch(path, options = {}) {
  const url = `${API_BASE}${path}`
  const token = getApiToken()
  const authHeader = token ? { Authorization: `Bearer ${token}` } : {}
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...authHeader, ...options.headers },
    ...options,
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(`API ${res.status}: ${text.slice(0, 200)}`)
  }
  return res.json()
}

export async function fetchHealth() {
  return apiFetch('/api/health')
}

export async function fetchFileTree(path) {
  return apiFetch(`/api/files/tree?path=${encodeURIComponent(path)}`)
}

export async function readFile(path) {
  return apiFetch('/api/files/read', {
    method: 'POST',
    body: JSON.stringify({ path }),
  })
}

export async function writeFile(path, content) {
  return apiFetch('/api/files/write', {
    method: 'POST',
    body: JSON.stringify({ path, content }),
  })
}

export async function searchFiles(query) {
  return apiFetch(`/api/files/search?q=${encodeURIComponent(query)}`)
}

export async function fetchGitStatus() {
  return apiFetch('/api/git/status')
}

export async function fetchGitBranches() {
  return apiFetch('/api/git/branches')
}

export async function gitCommit(message) {
  return apiFetch('/api/git/commit', {
    method: 'POST',
    body: JSON.stringify({ message }),
  })
}

export async function gitCheckout(branch) {
  return apiFetch('/api/git/checkout', {
    method: 'POST',
    body: JSON.stringify({ branch }),
  })
}

export async function gitCreateBranch(name) {
  return apiFetch('/api/git/create-branch', {
    method: 'POST',
    body: JSON.stringify({ name }),
  })
}

export async function gitPull() {
  return apiFetch('/api/git/pull', { method: 'POST' })
}

export async function fetchDiff(path) {
  return apiFetch('/api/diff', {
    method: 'POST',
    body: JSON.stringify({ path }),
  })
}

export async function aiComplete(context) {
  return apiFetch('/api/ai/complete', {
    method: 'POST',
    body: JSON.stringify(context),
  })
}

export async function aiInlineEdit(context) {
  return apiFetch('/api/ai/inline-edit', {
    method: 'POST',
    body: JSON.stringify(context),
  })
}

export async function aiCodeAction(context) {
  return apiFetch('/api/ai/code-action', {
    method: 'POST',
    body: JSON.stringify(context),
  })
}

export async function fetchConfig() {
  return apiFetch('/api/config')
}

export async function updateConfig(payload) {
  return apiFetch('/api/config', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function fetchModels() {
  return apiFetch('/api/models')
}

export async function resetChat() {
  return apiFetch('/api/chat/reset', { method: 'POST' })
}

export async function fetchTools() {
  return apiFetch('/api/tools')
}

export async function fetchDoctor() {
  return apiFetch('/api/doctor')
}

export async function fetchSoul() {
  return apiFetch('/api/soul')
}

export async function saveSoul(content) {
  return apiFetch('/api/soul', {
    method: 'POST',
    body: JSON.stringify({ content }),
  })
}

export async function fetchConfigYaml() {
  return apiFetch('/api/config/yaml')
}

export async function saveConfigYaml(content) {
  return apiFetch('/api/config/yaml', {
    method: 'POST',
    body: JSON.stringify({ content }),
  })
}

export async function fetchGateways() {
  return apiFetch('/api/gateways')
}

export async function updateGateways(payload) {
  return apiFetch('/api/gateways', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function addMcpServer(payload) {
  return apiFetch('/api/mcp/add', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function removeMcpServer(name) {
  return apiFetch('/api/mcp/remove', {
    method: 'POST',
    body: JSON.stringify({ name }),
  })
}

export async function integrateHayula() {
  return apiFetch('/api/hayula/integrate', { method: 'POST' })
}

export async function uploadAttachment(payload) {
  return apiFetch('/api/upload', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function transcribeVoice(payload) {
  return apiFetch('/api/voice/transcribe', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function synthesizeSpeech(payload) {
  return apiFetch('/api/voice/tts', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}
