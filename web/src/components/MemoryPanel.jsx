import React, { useState, useEffect } from "react";
import { invoke } from "@tauri-apps/api/core";

const MemoryPanel = () => {
  const [tab, setTab] = useState("sessions");
  const [sessions, setSessions] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [stats, setStats] = useState(null);
  const [messages, setMessages] = useState([]);
  const [selectedSession, setSelectedSession] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => { if (tab === "sessions") loadSessions(); if (tab === "stats") loadStats(); }, [tab]);

  const loadSessions = async () => {
    setLoading(true);
    try {
      const res = await invoke("memory_list_sessions", { project: "", limit: 50, offset: 0 });
      setSessions(res);
    } catch (e) { console.error(e); }
    setLoading(false);
  };

  const loadStats = async () => {
    try {
      const s = await invoke("memory_stats");
      setStats(s);
    } catch (e) { console.error(e); }
  };

  const handleSearch = async () => {
    if (!searchQuery.trim()) return;
    setLoading(true);
    try {
      const res = await invoke("memory_search", { query: searchQuery, project: "", limit: 20 });
      setSearchResults(res);
    } catch (e) { console.error(e); }
    setLoading(false);
  };

  const openSession = async (sessionId) => {
    setLoading(true);
    try {
      const msgs = await invoke("memory_get_messages", { sessionId, limit: 100, offset: 0 });
      setMessages(msgs);
      setSelectedSession(sessionId);
    } catch (e) { console.error(e); }
    setLoading(false);
  };

  const deleteSession = async (sessionId) => {
    try {
      await invoke("memory_delete_session", { sessionId });
      loadSessions();
      if (selectedSession === sessionId) { setSelectedSession(null); setMessages([]); }
    } catch (e) { console.error(e); }
  };

  const timeAgo = (ts) => {
    const secs = Math.floor(Date.now() / 1000 - ts);
    if (secs < 60) return "just now";
    if (secs < 3600) return `${Math.floor(secs / 60)}m ago`;
    if (secs < 86400) return `${Math.floor(secs / 3600)}h ago`;
    return `${Math.floor(secs / 86400)}d ago`;
  };

  return (
    <div style={{ height: "100%", display: "flex", flexDirection: "column", background: "#0d0d0d", color: "#ccc" }}>
      {/* Header */}
      <div style={{ padding: "12px 16px", borderBottom: "1px solid #222", display: "flex", gap: "8px", alignItems: "center" }}>
        <span style={{ fontSize: "14px", color: "#888" }}>🧠</span>
        <span style={{ fontWeight: 600, fontSize: "13px", letterSpacing: "0.5px" }}>MEMORY</span>
        <div style={{ marginLeft: "auto", display: "flex", gap: "4px" }}>
          {["sessions", "search", "docs", "stats"].map((t) => (
            <button key={t} onClick={() => setTab(t)}
              style={{
                padding: "3px 10px", fontSize: "11px", border: "1px solid #333",
                borderRadius: "4px", cursor: "pointer",
                background: tab === t ? "#2563eb" : "transparent",
                color: tab === t ? "#fff" : "#888"
              }}
            >{t}</button>
          ))}
        </div>
      </div>

      {/* Content */}
      <div style={{ flex: 1, overflow: "auto", padding: "8px" }}>

        {/* ─── Sessions Tab ─── */}
        {tab === "sessions" && (
          <>
            {loading && <div style={{ textAlign: "center", padding: "20px", color: "#666" }}>Loading...</div>}
            {!loading && sessions.length === 0 && (
              <div style={{ textAlign: "center", padding: "40px 20px", color: "#555" }}>
                <div style={{ fontSize: "32px", marginBottom: "12px" }}>🧠</div>
                <div style={{ fontSize: "13px" }}>No sessions yet</div>
                <div style={{ fontSize: "11px", marginTop: "4px" }}>Start a conversation to create one</div>
              </div>
            )}
            {sessions.map((s) => (
              <div key={s.id} onClick={() => openSession(s.id)}
                style={{
                  padding: "10px 12px", marginBottom: "4px", borderRadius: "6px", cursor: "pointer",
                  background: selectedSession === s.id ? "#1a1a2e" : "transparent",
                  border: selectedSession === s.id ? "1px solid #2563eb" : "1px solid transparent",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <strong style={{ fontSize: "12px", color: "#eee" }}>{s.title}</strong>
                  <span style={{ fontSize: "10px", color: "#666" }}>{timeAgo(s.created_at)}</span>
                </div>
                <div style={{ fontSize: "10px", color: "#666", marginTop: "2px" }}>
                  {s.project || "no project"} · {s.message_count} msgs
                </div>
                {s.summary && <div style={{ fontSize: "11px", color: "#999", marginTop: "4px" }}>{s.summary}</div>}
              </div>
            ))}
          </>
        )}

        {/* ─── Search Tab ─── */}
        {tab === "search" && (
          <>
            <div style={{ display: "flex", gap: "6px", marginBottom: "12px" }}>
              <input value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                placeholder="Search conversations..."
                style={{
                  flex: 1, padding: "8px 12px", borderRadius: "6px", border: "1px solid #333",
                  background: "#1a1a1a", color: "#ccc", fontSize: "13px", outline: "none"
                }}
              />
              <button onClick={handleSearch}
                style={{ padding: "8px 16px", borderRadius: "6px", border: "none", background: "#2563eb", color: "#fff", cursor: "pointer", fontSize: "12px" }}
              >Search</button>
            </div>
            {searchResults.map((r, i) => (
              <div key={i} onClick={() => openSession(r.session_id)}
                style={{ padding: "8px 12px", marginBottom: "4px", borderRadius: "6px", cursor: "pointer", background: "#111" }}
              >
                <div style={{ fontSize: "11px", color: "#2563eb", fontWeight: 600 }}>{r.title}</div>
                <div style={{ fontSize: "11px", color: "#999", marginTop: "2px" }} dangerouslySetInnerHTML={{ __html: r.snippet }} />
                <div style={{ fontSize: "9px", color: "#555", marginTop: "2px" }}>{timeAgo(r.created_at)} · score: {r.score.toFixed(2)}</div>
              </div>
            ))}
            {searchResults.length === 0 && searchQuery && !loading && (
              <div style={{ textAlign: "center", padding: "20px", color: "#555", fontSize: "12px" }}>No results</div>
            )}
          </>
        )}

        {/* ─── Docs Tab ─── */}
        {tab === "docs" && (
          <div style={{ textAlign: "center", padding: "40px", color: "#555" }}>
            <div style={{ fontSize: "32px", marginBottom: "12px" }}>📄</div>
            <div style={{ fontSize: "13px" }}>Document Store</div>
            <div style={{ fontSize: "11px", marginTop: "4px" }}>Coming soon — save reference documents per project</div>
          </div>
        )}

        {/* ─── Stats Tab ─── */}
        {tab === "stats" && stats && (
          <div style={{ padding: "12px" }}>
            <div style={{ background: "#111", borderRadius: "8px", padding: "16px" }}>
              {[
                ["Sessions", stats.sessions],
                ["Messages", stats.messages],
                ["KV Entries", stats.kv_entries],
                ["Documents", stats.documents],
              ].map(([label, value]) => (
                <div key={label} style={{ display: "flex", justifyContent: "space-between", padding: "6px 0", borderBottom: "1px solid #1a1a1a" }}>
                  <span style={{ fontSize: "12px", color: "#888" }}>{label}</span>
                  <span style={{ fontSize: "12px", color: "#eee", fontWeight: 600 }}>{value}</span>
                </div>
              ))}
              <div style={{ display: "flex", justifyContent: "space-between", padding: "6px 0" }}>
                <span style={{ fontSize: "12px", color: "#888" }}>DB Size</span>
                <span style={{ fontSize: "12px", color: "#eee", fontWeight: 600 }}>
                  {(stats.db_size_bytes / 1024).toFixed(1)} KB
                </span>
              </div>
            </div>
            <div style={{ fontSize: "10px", color: "#444", marginTop: "8px", wordBreak: "break-all" }}>
              {stats.db_path}
            </div>
          </div>
        )}
      </div>

      {/* Bottom bar */}
      <div style={{ padding: "8px 12px", borderTop: "1px solid #222", fontSize: "10px", color: "#555" }}>
        {selectedSession && (
          <span onClick={() => { setSelectedSession(null); setMessages([]); }}
            style={{ cursor: "pointer", color: "#2563eb" }}>← Back to sessions</span>
        )}
      </div>
    </div>
  );
};

export default MemoryPanel;
