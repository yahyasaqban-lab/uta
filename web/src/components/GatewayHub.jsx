import React, { useState, useEffect, useCallback } from 'react'
import {
  fetchDoctor,
  fetchGateways,
  updateGateways,
  addMcpServer,
  removeMcpServer,
  fetchSoul,
  saveSoul,
  fetchConfigYaml,
  saveConfigYaml,
  integrateHayula,
} from '../utils.js'

export default function GatewayHub({ onConfigUpdated }) {
  const [tab, setTab] = useState('gateways') // gateways | soul | yaml | doctor
  const [msg, setMsg] = useState('')
  const [gwData, setGwData] = useState(null)
  const [doctor, setDoctor] = useState(null)

  // Gateway inputs
  const [tgEnabled, setTgEnabled] = useState(false)
  const [tgToken, setTgToken] = useState('')
  const [dcEnabled, setDcEnabled] = useState(false)
  const [dcToken, setDcToken] = useState('')

  // MCP inputs
  const [mcpName, setMcpName] = useState('')
  const [mcpCmd, setMcpCmd] = useState('')
  const [mcpArgs, setMcpArgs] = useState('')

  // Soul & YAML editors
  const [soulText, setSoulText] = useState('')
  const [soulPath, setSoulPath] = useState('')
  const [yamlText, setYamlText] = useState('')
  const [yamlPath, setYamlPath] = useState('')

  const reloadAll = useCallback(async () => {
    try {
      const [g, d, s, y] = await Promise.all([
        fetchGateways(),
        fetchDoctor(),
        fetchSoul(),
        fetchConfigYaml(),
      ])
      setGwData(g)
      setDoctor(d)
      setTgEnabled(Boolean(g?.gateways?.telegram?.enabled))
      setDcEnabled(Boolean(g?.gateways?.discord?.enabled))
      setSoulText(s?.content || '')
      setSoulPath(s?.path || '~/.uta/SOUL.md')
      setYamlText(y?.content || '')
      setYamlPath(y?.path || '~/.uta/config.yaml')
    } catch (e) {
      setMsg(`❌ ${e.message}`)
    }
  }, [])

  useEffect(() => {
    reloadAll()
  }, [reloadAll])

  const handleSaveGateways = async () => {
    setMsg('Saving gateways...')
    try {
      const res = await updateGateways({
        telegram_enabled: tgEnabled,
        telegram_token: tgToken || undefined,
        discord_enabled: dcEnabled,
        discord_token: dcToken || undefined,
      })
      setGwData(res)
      setTgToken('')
      setDcToken('')
      setMsg('✅ Gateways saved (tokens stored in secrets.env 0600)')
    } catch (e) {
      setMsg(`❌ ${e.message}`)
    }
  }

  const handleAddMcp = async () => {
    if (!mcpName.trim() || !mcpCmd.trim()) return
    try {
      const args = mcpArgs.trim() ? mcpArgs.trim().split(/\s+/) : []
      await addMcpServer({ name: mcpName.trim(), command: mcpCmd.trim(), args })
      setMcpName('')
      setMcpCmd('')
      setMcpArgs('')
      await reloadAll()
      setMsg('✅ MCP server added')
    } catch (e) {
      setMsg(`❌ ${e.message}`)
    }
  }

  const handleRemoveMcp = async (name) => {
    try {
      await removeMcpServer(name)
      await reloadAll()
      setMsg(`Removed MCP server: ${name}`)
    } catch (e) {
      setMsg(`❌ ${e.message}`)
    }
  }

  const handleLinkHayula = async () => {
    try {
      const r = await integrateHayula()
      await reloadAll()
      setMsg(`✅ Linked Uta 22 MCP tools → ${r.path}`)
    } catch (e) {
      setMsg(`❌ ${e.message}`)
    }
  }

  const handleSaveSoul = async () => {
    try {
      const r = await saveSoul(soulText)
      setMsg(`✅ Saved SOUL.md (${r.path})`)
    } catch (e) {
      setMsg(`❌ ${e.message}`)
    }
  }

  const handleSaveYaml = async () => {
    try {
      const r = await saveConfigYaml(yamlText)
      if (onConfigUpdated) onConfigUpdated(r)
      await reloadAll()
      setMsg(`✅ Saved config.yaml (${r.provider}/${r.model})`)
    } catch (e) {
      setMsg(`❌ ${e.message}`)
    }
  }

  const tabBtnStyle = (id) => ({
    flex: 1,
    padding: '5px 4px',
    fontSize: 11,
    fontWeight: tab === id ? 700 : 500,
    background: tab === id ? '#1e293b' : 'transparent',
    color: tab === id ? '#38bdf8' : '#94a3b8',
    border: '1px solid #334155',
    borderRadius: 5,
    cursor: 'pointer',
  })

  const mcpServers = gwData?.mcp_servers || {}
  const hayulaInfo = gwData?.hayula || {}

  return (
    <div className="settings-panel">
      <div className="sidebar-header">🌐 GATEWAY HUB &amp; IDENTITY</div>
      <div className="settings-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', gap: 4 }}>
          <button type="button" style={tabBtnStyle('gateways')} onClick={() => setTab('gateways')}>Gateways</button>
          <button type="button" style={tabBtnStyle('soul')} onClick={() => setTab('soul')}>SOUL.md</button>
          <button type="button" style={tabBtnStyle('yaml')} onClick={() => setTab('yaml')}>YAML</button>
          <button type="button" style={tabBtnStyle('doctor')} onClick={() => { setTab('doctor'); reloadAll() }}>Doctor</button>
        </div>

        {msg && <div style={{ fontSize: 11, color: '#38bdf8', wordBreak: 'break-word' }}>{msg}</div>}

        {tab === 'gateways' && (
          <>
            <div className="settings-group">
              <label className="settings-label" style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>📱 Telegram Bot</span>
                <span style={{ color: gwData?.gateways?.telegram?.has_token ? '#4ade80' : '#94a3b8' }}>
                  {gwData?.gateways?.telegram?.has_token ? '🔑 token set' : 'no token'}
                </span>
              </label>
              <label style={{ fontSize: 12, display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                <input type="checkbox" checked={tgEnabled} onChange={e => setTgEnabled(e.target.checked)} />
                Enable Telegram Gateway
              </label>
              <input
                type="password"
                className="settings-select"
                value={tgToken}
                onChange={e => setTgToken(e.target.value)}
                placeholder="TELEGRAM_BOT_TOKEN (optional update)"
              />
            </div>

            <div className="settings-group">
              <label className="settings-label" style={{ display: 'flex', justifyContent: 'space-between' }}>
                <span>💬 Discord Bot</span>
                <span style={{ color: gwData?.gateways?.discord?.has_token ? '#4ade80' : '#94a3b8' }}>
                  {gwData?.gateways?.discord?.has_token ? '🔑 token set' : 'no token'}
                </span>
              </label>
              <label style={{ fontSize: 12, display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                <input type="checkbox" checked={dcEnabled} onChange={e => setDcEnabled(e.target.checked)} />
                Enable Discord Gateway
              </label>
              <input
                type="password"
                className="settings-select"
                value={dcToken}
                onChange={e => setDcToken(e.target.value)}
                placeholder="DISCORD_BOT_TOKEN (optional update)"
              />
            </div>

            <button
              type="button"
              className="btn-approve-all"
              style={{ padding: '6px 10px', borderRadius: 6, border: 'none', cursor: 'pointer', fontWeight: 600 }}
              onClick={handleSaveGateways}
            >
              Save Messaging Gateways
            </button>

            <div className="settings-group" style={{ marginTop: 6 }}>
              <label className="settings-label">🐉 Hayula Agents Bridge</label>
              <div style={{ fontSize: 11, color: '#94a3b8', marginBottom: 6 }}>
                CLI: {hayulaInfo.cli_found ? '✅' : '—'} · Shared Secrets: {hayulaInfo.secrets_shared ? '✅' : '—'} · MCP: {hayulaInfo.mcp_linked ? '✅ linked' : 'not linked'}
              </div>
              <button
                type="button"
                className="code-action-btn"
                style={{ width: '100%', padding: '5px 8px' }}
                onClick={handleLinkHayula}
              >
                {hayulaInfo.mcp_linked ? '↻ Re-sync Uta MCP → Hayula' : '⚡ One-Click Link Uta → Hayula'}
              </button>
            </div>

            <div className="settings-group" style={{ marginTop: 6 }}>
              <label className="settings-label">🧩 MCP Servers ({Object.keys(mcpServers).length})</label>
              {Object.entries(mcpServers).map(([name, spec]) => (
                <div key={name} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 11, padding: '4px 6px', background: '#0f172a', borderRadius: 4, marginBottom: 4 }}>
                  <span title={`${spec.command} ${(spec.args || []).join(' ')}`}>
                    <strong>{name}</strong> · <span style={{ color: '#94a3b8' }}>{spec.command}</span>
                  </span>
                  <button type="button" className="code-action-btn" onClick={() => handleRemoveMcp(name)}>✕</button>
                </div>
              ))}
              <input
                className="settings-select"
                style={{ marginBottom: 4 }}
                value={mcpName}
                onChange={e => setMcpName(e.target.value)}
                placeholder="Server name (e.g. filesystem)"
              />
              <input
                className="settings-select"
                style={{ marginBottom: 4 }}
                value={mcpCmd}
                onChange={e => setMcpCmd(e.target.value)}
                placeholder="Command (e.g. npx)"
              />
              <input
                className="settings-select"
                style={{ marginBottom: 4 }}
                value={mcpArgs}
                onChange={e => setMcpArgs(e.target.value)}
                placeholder="Args (e.g. -y @modelcontextprotocol/server-filesystem .)"
              />
              <button type="button" className="code-action-btn" style={{ width: '100%', padding: '5px 8px' }} onClick={handleAddMcp}>
                + Add MCP Server
              </button>
            </div>
          </>
        )}

        {tab === 'soul' && (
          <div className="settings-group">
            <label className="settings-label">🧬 Persona ({soulPath})</label>
            <textarea
              className="settings-select"
              style={{ minHeight: 260, fontFamily: 'monospace', fontSize: 12, resize: 'vertical' }}
              value={soulText}
              onChange={e => setSoulText(e.target.value)}
            />
            <button
              type="button"
              className="btn-approve-all"
              style={{ marginTop: 6, width: '100%', padding: '6px 10px', borderRadius: 6, border: 'none', cursor: 'pointer', fontWeight: 600 }}
              onClick={handleSaveSoul}
            >
              Save SOUL.md
            </button>
          </div>
        )}

        {tab === 'yaml' && (
          <div className="settings-group">
            <label className="settings-label">📄 Config ({yamlPath})</label>
            <textarea
              className="settings-select"
              style={{ minHeight: 260, fontFamily: 'monospace', fontSize: 12, resize: 'vertical' }}
              value={yamlText}
              onChange={e => setYamlText(e.target.value)}
            />
            <button
              type="button"
              className="btn-approve-all"
              style={{ marginTop: 6, width: '100%', padding: '6px 10px', borderRadius: 6, border: 'none', cursor: 'pointer', fontWeight: 600 }}
              onClick={handleSaveYaml}
            >
              Save &amp; Reload config.yaml
            </button>
          </div>
        )}

        {tab === 'doctor' && doctor && (
          <div style={{ fontSize: 11, display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div className="settings-group">
              <label className="settings-label">Active Engine</label>
              <div><strong>{doctor.active_provider}/{doctor.active_model}</strong> ({doctor.mode})</div>
              <div style={{ color: '#94a3b8', wordBreak: 'break-all' }}>{doctor.base_url}</div>
              <div>Key Ready: {doctor.has_active_key ? '🟢 Yes' : '🟡 Offline / No key'}</div>
              <div>Daemon: {doctor.daemon_running ? '🟢 Running' : '⚪ Stopped'} · Cron: {doctor.schedules_count}</div>
            </div>

            <div className="settings-group">
              <label className="settings-label">Local LLM Endpoints</label>
              {Object.entries(doctor.local_endpoints || {}).map(([k, ok]) => (
                <div key={k} style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span>{k}</span>
                  <span style={{ color: ok ? '#4ade80' : '#64748b' }}>{ok ? '● online' : '○ offline'}</span>
                </div>
              ))}
            </div>

            <div className="settings-group">
              <label className="settings-label">Cloud Keys Detected</label>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {Object.entries(doctor.cloud_keys || {}).map(([k, ok]) => (
                  <span key={k} style={{ padding: '2px 6px', borderRadius: 4, background: '#0f172a', color: ok ? '#4ade80' : '#64748b' }}>
                    {k} {ok ? '✓' : '·'}
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
