/**
 * Uta Desktop Bridge — connects the web GUI to the Tauri backend
 * Falls back gracefully when running in the browser (standalone mode)
 */

let tauriApi = null

// Try to load Tauri API (graceful fallback if in browser)
try {
  tauriApi = window.__TAURI__
} catch (e) {
  // Running in browser
}

const isTauri = !!(window.__TAURI__)

/**
 * Invoke a Tauri command, or fall back to REST API
 */
export async function invoke(cmd, args = {}) {
  if (isTauri) {
    try {
      return await tauriApi.core.invoke(cmd, args)
    } catch (e) {
      console.warn(`Tauri invoke('${cmd}') failed:`, e)
      return null
    }
  }
  return null
}

/**
 * List all loaded native plugins
 */
export async function getPlugins() {
  return await invoke('get_plugins')
}

/**
 * Call a plugin tool
 */
export async function callPlugin(plugin, tool, args = {}) {
  return await invoke('call_plugin', {
    plugin,
    tool,
    args: JSON.stringify(args)
  })
}

/**
 * Run a terminal command
 */
export async function runTerminal(command) {
  if (isTauri) {
    return await invoke('run_terminal_command', { command })
  }
  // Fallback: use API backend
  const resp = await fetch('/api/terminal', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ command })
  })
  const data = await resp.json()
  return data.output || data.error
}

/**
 * Get app info
 */
export async function getAppInfo() {
  return await invoke('get_app_info')
}

/**
 * Open file dialog
 */
export async function openFileDialog() {
  if (isTauri && tauriApi.dialog) {
    return await tauriApi.dialog.open({
      multiple: true,
      filters: [{ name: 'All', extensions: ['*'] }]
    })
  }
  return null
}

/**
 * Check if running in desktop mode
 */
export function isDesktop() {
  return isTauri
}

export default { isTauri, invoke, getPlugins, callPlugin, runTerminal, getAppInfo, openFileDialog, isDesktop }
