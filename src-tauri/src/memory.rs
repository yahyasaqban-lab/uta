use rusqlite::{Connection, params, Result as SqlResult};
use serde::{Deserialize, Serialize};
use std::sync::Mutex;
use std::path::PathBuf;
use std::time::{SystemTime, UNIX_EPOCH};

/// Uta Memory System — persistent cross-session storage
///
/// Three layers:
///   1. Sessions — conversation history with FTS5 search
///   2. Key-Value — user preferences, project context
///   3. Documents — long-term reference docs per project

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Session {
    pub id: String,
    pub title: String,
    pub project: String,
    pub model: String,
    pub created_at: i64,
    pub updated_at: i64,
    pub message_count: i64,
    pub summary: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MemoryEntry {
    pub id: i64,
    pub key: String,
    pub value: String,
    pub project: String,
    pub created_at: i64,
    pub updated_at: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SearchResult {
    pub session_id: String,
    pub title: String,
    pub snippet: String,
    pub score: f64,
    pub created_at: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Message {
    pub id: i64,
    pub session_id: String,
    pub role: String,
    pub content: String,
    pub created_at: i64,
}

pub struct MemoryStore {
    conn: Connection,
    db_path: PathBuf,
}

impl MemoryStore {
    pub fn new() -> SqlResult<Self> {
        let home = dirs::home_dir().unwrap_or_else(|| PathBuf::from("."));
        let uta_dir = home.join(".uta");
        std::fs::create_dir_all(&uta_dir).ok();
        let db_path = uta_dir.join("memory.db");
        let conn = Connection::open(&db_path)?;
        let store = MemoryStore { conn, db_path };
        store.init_tables()?;
        Ok(store)
    }

    fn init_tables(&self) -> SqlResult<()> {
        self.conn.execute_batch("
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=NORMAL;
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'New Session',
                project TEXT NOT NULL DEFAULT '',
                model TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0,
                summary TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            );
            CREATE TABLE IF NOT EXISTS kv_store (
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                project TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                PRIMARY KEY (key, project)
            );
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                project TEXT NOT NULL DEFAULT '',
                tags TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
                content, session_id, role,
                tokenize='unicode61'
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
                title, content, tags,
                tokenize='unicode61'
            );
        ")?;
        Ok(())
    }

    pub fn create_session(&self, id: &str, title: &str, project: &str, model: &str) -> SqlResult<()> {
        let now = now();
        self.conn.execute(
            "INSERT OR REPLACE INTO sessions (id, title, project, model, created_at, updated_at) VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
            params![id, title, project, model, now, now],
        )?;
        Ok(())
    }

    pub fn add_message(&self, session_id: &str, role: &str, content: &str) -> SqlResult<i64> {
        let now = now();
        self.conn.execute(
            "INSERT INTO messages (session_id, role, content, created_at) VALUES (?1, ?2, ?3, ?4)",
            params![session_id, role, content, now],
        )?;
        let msg_id = self.conn.last_insert_rowid();
        self.conn.execute(
            "UPDATE sessions SET message_count = message_count + 1, updated_at = ?1 WHERE id = ?2",
            params![now, session_id],
        )?;
        self.conn.execute(
            "INSERT INTO messages_fts (rowid, content, session_id, role) VALUES (?1, ?2, ?3, ?4)",
            params![msg_id, content, session_id, role],
        )?;
        Ok(msg_id)
    }

    pub fn list_sessions(&self, project: &str, limit: i64, offset: i64) -> SqlResult<Vec<Session>> {
        let mut stmt = self.conn.prepare(
            "SELECT id, title, project, model, created_at, updated_at, message_count, summary FROM sessions WHERE project = ?1 OR ?1 = '' ORDER BY updated_at DESC LIMIT ?2 OFFSET ?3"
        )?;
        let rows = stmt.query_map(params![project, limit, offset], |row| {
            Ok(Session {
                id: row.get(0)?,
                title: row.get(1)?,
                project: row.get(2)?,
                model: row.get(3)?,
                created_at: row.get(4)?,
                updated_at: row.get(5)?,
                message_count: row.get(6)?,
                summary: row.get(7)?,
            })
        })?;
        rows.collect()
    }

    pub fn search_messages(&self, query: &str, project: &str, limit: i64) -> SqlResult<Vec<SearchResult>> {
        let mut stmt = self.conn.prepare(
            "SELECT m.session_id, s.title, snippet(messages_fts, 0, '<b>', '</b>', '...', 32), rank, s.created_at
             FROM messages_fts f JOIN messages m ON f.rowid = m.id
             JOIN sessions s ON m.session_id = s.id
             WHERE messages_fts MATCH ?1 AND (s.project = ?2 OR ?2 = '')
             ORDER BY rank LIMIT ?3"
        )?;
        let rows = stmt.query_map(params![query, project, limit], |row| {
            Ok(SearchResult {
                session_id: row.get(0)?,
                title: row.get(1)?,
                snippet: row.get(2)?,
                score: row.get(3)?,
                created_at: row.get(4)?,
            })
        })?;
        rows.collect()
    }

    pub fn get_session_messages(&self, session_id: &str, limit: i64, offset: i64) -> SqlResult<Vec<Message>> {
        let mut stmt = self.conn.prepare(
            "SELECT id, session_id, role, content, created_at FROM messages WHERE session_id = ?1 ORDER BY id LIMIT ?2 OFFSET ?3"
        )?;
        let rows = stmt.query_map(params![session_id, limit, offset], |row| {
            Ok(Message {
                id: row.get(0)?,
                session_id: row.get(1)?,
                role: row.get(2)?,
                content: row.get(3)?,
                created_at: row.get(4)?,
            })
        })?;
        rows.collect()
    }

    pub fn delete_session(&self, session_id: &str) -> SqlResult<()> {
        self.conn.execute("DELETE FROM messages_fts WHERE rowid IN (SELECT id FROM messages WHERE session_id = ?1)", params![session_id])?;
        self.conn.execute("DELETE FROM messages WHERE session_id = ?1", params![session_id])?;
        self.conn.execute("DELETE FROM sessions WHERE id = ?1", params![session_id])?;
        Ok(())
    }

    pub fn update_session_summary(&self, session_id: &str, summary: &str) -> SqlResult<()> {
        self.conn.execute(
            "UPDATE sessions SET summary = ?1, updated_at = ?2 WHERE id = ?3",
            params![summary, now(), session_id],
        )?;
        Ok(())
    }

    pub fn kv_set(&self, key: &str, value: &str, project: &str) -> SqlResult<()> {
        let now = now();
        self.conn.execute(
            "INSERT OR REPLACE INTO kv_store (key, value, project, created_at, updated_at) VALUES (?1, ?2, ?3, COALESCE((SELECT created_at FROM kv_store WHERE key=?1 AND project=?3), ?4), ?4)",
            params![key, value, project, now],
        )?;
        Ok(())
    }

    pub fn kv_get(&self, key: &str, project: &str) -> SqlResult<Option<String>> {
        let mut stmt = self.conn.prepare("SELECT value FROM kv_store WHERE key = ?1 AND project = ?2")?;
        let mut rows = stmt.query(params![key, project])?;
        match rows.next()? {
            Some(row) => Ok(Some(row.get(0)?)),
            None => Ok(None),
        }
    }

    pub fn kv_list(&self, project: &str) -> SqlResult<Vec<MemoryEntry>> {
        let mut stmt = self.conn.prepare(
            "SELECT id, key, value, project, created_at, updated_at FROM kv_store WHERE project = ?1 OR ?1 = '' ORDER BY key"
        )?;
        let rows = stmt.query_map(params![project], |row| {
            Ok(MemoryEntry {
                id: row.get(0)?,
                key: row.get(1)?,
                value: row.get(2)?,
                project: row.get(3)?,
                created_at: row.get(4)?,
                updated_at: row.get(5)?,
            })
        })?;
        rows.collect()
    }

    pub fn doc_save(&self, title: &str, content: &str, project: &str, tags: &str) -> SqlResult<i64> {
        let now = now();
        self.conn.execute(
            "INSERT INTO documents (title, content, project, tags, created_at, updated_at) VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
            params![title, content, project, tags, now, now],
        )?;
        let doc_id = self.conn.last_insert_rowid();
        self.conn.execute(
            "INSERT INTO documents_fts (rowid, title, content, tags) VALUES (?1, ?2, ?3, ?4)",
            params![doc_id, title, content, tags],
        )?;
        Ok(doc_id)
    }

    pub fn search_docs(&self, query: &str, project: &str, limit: i64) -> SqlResult<Vec<serde_json::Value>> {
        let mut stmt = self.conn.prepare(
            "SELECT d.id, d.title, snippet(documents_fts, 1, '<b>', '</b>', '...', 48), d.project, d.tags, rank, d.created_at
             FROM documents_fts f JOIN documents d ON f.rowid = d.id
             WHERE documents_fts MATCH ?1 AND (d.project = ?2 OR ?2 = '')
             ORDER BY rank LIMIT ?3"
        )?;
        let rows = stmt.query_map(params![query, project, limit], |row| {
            Ok(serde_json::json!({
                "id": row.get::<_, i64>(0)?,
                "title": row.get::<_, String>(1)?,
                "snippet": row.get::<_, String>(2)?,
                "project": row.get::<_, String>(3)?,
                "tags": row.get::<_, String>(4)?,
                "score": row.get::<_, f64>(5)?,
                "created_at": row.get::<_, i64>(6)?,
            }))
        })?;
        rows.collect()
    }

    pub fn compact(&self, older_than_days: i64) -> SqlResult<i64> {
        let cutoff = now() - older_than_days * 86400;
        let deleted = self.conn.execute("DELETE FROM sessions WHERE updated_at < ?1", params![cutoff])? as i64;
        Ok(deleted)
    }

    pub fn stats(&self) -> SqlResult<serde_json::Value> {
        let session_count: i64 = self.conn.query_row("SELECT COUNT(*) FROM sessions", [], |r| r.get(0))?;
        let message_count: i64 = self.conn.query_row("SELECT COUNT(*) FROM messages", [], |r| r.get(0))?;
        let kv_count: i64 = self.conn.query_row("SELECT COUNT(*) FROM kv_store", [], |r| r.get(0))?;
        let doc_count: i64 = self.conn.query_row("SELECT COUNT(*) FROM documents", [], |r| r.get(0))?;
        let db_size: u64 = std::fs::metadata(&self.db_path).map(|m| m.len()).unwrap_or(0);
        Ok(serde_json::json!({
            "sessions": session_count,
            "messages": message_count,
            "kv_entries": kv_count,
            "documents": doc_count,
            "db_size_bytes": db_size,
            "db_path": self.db_path.to_string_lossy(),
        }))
    }
}

fn now() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs() as i64
}
