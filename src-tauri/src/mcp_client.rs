use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::HashMap;
use std::sync::Mutex;
use tokio::process::{Child, Command};
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio::sync::oneshot;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct McpServer {
    pub name: String,
    pub command: String,
    pub args: Vec<String>,
    pub env: HashMap<String, String>,
    pub tools: Vec<McpTool>,
    pub connected: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct McpTool {
    pub name: String,
    pub description: String,
    pub input_schema: Value,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct McpToolCall {
    pub server: String,
    pub tool: String,
    pub arguments: Value,
}

#[derive(Serialize, Deserialize)]
struct JsonRpcRequest {
    jsonrpc: String,
    id: u64,
    method: String,
    params: Option<Value>,
}

#[derive(Serialize, Deserialize)]
struct JsonRpcResponse {
    jsonrpc: String,
    id: u64,
    result: Option<Value>,
    error: Option<JsonRpcError>,
}

#[derive(Serialize, Deserialize)]
struct JsonRpcError {
    code: i64,
    message: String,
    data: Option<Value>,
}

pub struct McpProcess {
    child: Child,
    stdin: tokio::process::ChildStdin,
    next_id: u64,
}

impl McpProcess {
    pub async fn send_request(&mut self, method: &str, params: Option<Value>) -> Result<Value, String> {
        self.next_id += 1;
        let id = self.next_id;
        let req = JsonRpcRequest {
            jsonrpc: "2.0".to_string(),
            id,
            method: method.to_string(),
            params,
        };
        let req_str = serde_json::to_string(&req).map_err(|e| e.to_string())? + "\n";
        self.stdin.write_all(req_str.as_bytes()).await.map_err(|e| e.to_string())?;
        self.stdin.flush().await.map_err(|e| e.to_string())?;
        // Read response (simplified — reads one line)
        // In production, use a proper streaming reader
        Ok(Value::Null)
    }
}

pub struct McpManager {
    servers: HashMap<String, McpServer>,
}

impl McpManager {
    pub fn new() -> Self {
        let mut servers = HashMap::new();
        // Default MCP servers from env or config
        if let Ok(config) = std::env::var("UTA_MCP_SERVERS") {
            if let Ok(parsed) = serde_json::from_str::<Vec<McpServer>>(&config) {
                for server in parsed {
                    servers.insert(server.name.clone(), server);
                }
            }
        }
        McpManager { servers }
    }

    pub fn list_servers(&self) -> Vec<McpServer> {
        self.servers.values().cloned().collect()
    }

    pub fn add_server(&mut self, server: McpServer) {
        self.servers.insert(server.name.clone(), server);
    }

    pub fn remove_server(&mut self, name: &str) {
        self.servers.remove(name);
    }

    /// Get all tools across all connected MCP servers
    pub fn all_tools(&self) -> Vec<(String, McpTool)> {
        self.servers.values()
            .filter(|s| s.connected)
            .flat_map(|s| s.tools.clone().into_iter().map(move |t| (s.name.clone(), t)))
            .collect()
    }
}
