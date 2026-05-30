import React, { useState, useEffect } from 'react'

export default function McpPanel({ onOpenFile }) {
  const [servers, setServers] = useState([])
  const [expanded, setExpanded] = useState({})
  const [showAdd, setShowAdd] = useState(false)
  const [newServer, setNewServer] = useState({ name: '', command: '', args: '' })

  const fetchServers = async () => {
    try {
      const res = await fetch('/api/mcp/servers')
      const data = await res.json()
      setServers(data.servers || data || [])
    } catch {}
  }

  useEffect(() => { fetchServers() }, [])

  const addServer = async () => {
    if (!newServer.name || !newServer.command) return
    try {
      await fetch('/api/mcp/servers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: newServer.name,
          command: newServer.command,
          args: newServer.args ? newServer.args.split(' ') : [],
          env: {},
          tools: [],
          connected: true,
        }),
      })
      setNewServer({ name: '', command: '', args: '' })
      setShowAdd(false)
      fetchServers()
    } catch (e) { console.error(e) }
  }

  const removeServer = async (name) => {
    try {
      await fetch(`/api/mcp/servers/${encodeURIComponent(name)}`, { method: 'DELETE' })
      fetchServers()
    } catch (e) { console.error(e) }
  }

  const toggleExpand = (name) => setExpanded(p => ({ ...p, [name]: !p[name] }))

  return (
    <div className="mcp-panel">
      <div className="sidebar-header">
        MCP Servers
        <button className="mcp-add-btn" onClick={() => setShowAdd(!showAdd)}>+</button>
      </div>

      {showAdd && (
        <div className="mcp-add-form">
          <input className="mcp-input" placeholder="Name" value={newServer.name}
            onChange={e => setNewServer(p => ({ ...p, name: e.target.value }))} />
          <input className="mcp-input" placeholder="Command (e.g., npx)" value={newServer.command}
            onChange={e => setNewServer(p => ({ ...p, command: e.target.value }))} />
          <input className="mcp-input" placeholder="Args (e.g., -y @modelcontextprotocol/server-filesystem /path)"
            value={newServer.args} onChange={e => setNewServer(p => ({ ...p, args: e.target.value }))} />
          <div className="mcp-form-actions">
            <button className="mcp-btn mcp-btn-primary" onClick={addServer}>Connect</button>
            <button className="mcp-btn mcp-btn-secondary" onClick={() => setShowAdd(false)}>Cancel</button>
          </div>
        </div>
      )}

      <div className="mcp-server-list">
        {servers.length === 0 ? (
          <div className="mcp-empty">
            <div className="mcp-empty-icon">🔌</div>
            <div className="mcp-empty-text">No MCP servers connected</div>
            <div className="mcp-empty-hint">Click + to add an MCP server</div>
          </div>
        ) : servers.map(s => (
          <div key={s.name} className="mcp-server-item">
            <div className="mcp-server-header" onClick={() => toggleExpand(s.name)}>
              <span className={'mcp-status-dot ' + (s.connected ? 'connected' : 'disconnected')} />
              <span className="mcp-server-name">{s.name}</span>
              <span className="mcp-tool-count">{s.tools?.length || 0} tools</span>
              <button className="mcp-remove-btn" onClick={(e) => { e.stopPropagation(); removeServer(s.name) }}>✕</button>
            </div>
            {expanded[s.name] && s.tools?.length > 0 && (
              <div className="mcp-tools-list">
                {s.tools.map(t => (
                  <div key={t.name} className="mcp-tool-item">
                    <span className="mcp-tool-name">⚡ {t.name}</span>
                    <span className="mcp-tool-desc">{t.description?.slice(0, 60)}{t.description?.length > 60 ? '...' : ''}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
