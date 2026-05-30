use tauri::State;
use serde::{Deserialize, Serialize};
use crate::AppState;

/// Info about a loaded plugin (returned to frontend)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PluginEntry {
    pub name: String,
    pub version: String,
    pub author: String,
    pub description: String,
    pub tools: Vec<crate::plugin_host::PluginTool>,
}

/// List all loaded plugins
#[tauri::command]
pub fn get_plugins(state: State<AppState>) -> Result<Vec<PluginEntry>, String> {
    let host = state.plugin_host.lock().map_err(|e| e.to_string())?;
    let plugins = host.list_plugins();
    Ok(plugins.into_iter().map(|(info, tools)| PluginEntry {
        name: info.name.clone(),
        version: info.version.clone(),
        author: info.author.clone(),
        description: info.description.clone(),
        tools: tools.clone(),
    }).collect())
}

#[tauri::command]
pub fn greet(name: &str) -> String {
    format!("Hello, {}! Welcome to Uta v7.", name)
}

#[tauri::command]
pub fn get_backend_url(state: State<AppState>) -> String {
    state.backend_url.clone()
}

#[tauri::command]
pub fn load_plugin(state: State<AppState>) -> Result<String, String> {
    let mut host = state.plugin_host.lock().map_err(|e| e.to_string())?;
    host.reload();
    Ok("Plugins reloaded".to_string())
}

#[tauri::command]
pub fn list_plugins(state: State<AppState>) -> Result<Vec<PluginEntry>, String> {
    get_plugins(state)
}

#[tauri::command]
pub fn call_plugin(state: State<AppState>, plugin_name: String, tool_name: String, args: String) -> Result<String, String> {
    let host = state.plugin_host.lock().map_err(|e| e.to_string())?;
    host.call_tool(&plugin_name, &tool_name, &args).map_err(|e| e.to_string())
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PermissionProfile {
    pub name: String,
}

#[tauri::command]
pub fn set_permission_profile(profile: String) -> Result<(), String> {
    println!("Permission profile set to: {}", profile);
    Ok(())
}

#[tauri::command]
pub fn get_permission_profile() -> Result<PermissionProfile, String> {
    Ok(PermissionProfile { name: "full_trust".into() })
}

// ─── MCP Commands ─────────────────────────────────────────

#[tauri::command]
pub fn list_mcp_servers(state: State<AppState>) -> Result<Vec<crate::mcp_client::McpServer>, String> {
    let manager = state.mcp_manager.lock().map_err(|e| e.to_string())?;
    Ok(manager.list_servers())
}

#[tauri::command]
pub fn add_mcp_server(state: State<AppState>, server: crate::mcp_client::McpServer) -> Result<(), String> {
    let mut manager = state.mcp_manager.lock().map_err(|e| e.to_string())?;
    manager.add_server(server);
    Ok(())
}

#[tauri::command]
pub fn remove_mcp_server(state: State<AppState>, name: String) -> Result<(), String> {
    let mut manager = state.mcp_manager.lock().map_err(|e| e.to_string())?;
    manager.remove_server(&name);
    Ok(())
}

#[tauri::command]
pub fn list_mcp_tools(state: State<AppState>) -> Result<Vec<(String, crate::mcp_client::McpTool)>, String> {
    let manager = state.mcp_manager.lock().map_err(|e| e.to_string())?;
    Ok(manager.all_tools())
}

// ─── Memory Commands ──────────────────────────────────────

#[tauri::command]
pub fn memory_create_session(state: State<AppState>, id: String, title: String, project: String, model: String) -> Result<(), String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.create_session(&id, &title, &project, &model).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn memory_add_message(state: State<AppState>, session_id: String, role: String, content: String) -> Result<i64, String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.add_message(&session_id, &role, &content).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn memory_list_sessions(state: State<AppState>, project: String, limit: i64, offset: i64) -> Result<Vec<crate::memory::Session>, String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.list_sessions(&project, limit, offset).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn memory_search(state: State<AppState>, query: String, project: String, limit: i64) -> Result<Vec<crate::memory::SearchResult>, String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.search_messages(&query, &project, limit).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn memory_get_messages(state: State<AppState>, session_id: String, limit: i64, offset: i64) -> Result<Vec<crate::memory::Message>, String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.get_session_messages(&session_id, limit, offset).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn memory_delete_session(state: State<AppState>, session_id: String) -> Result<(), String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.delete_session(&session_id).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn memory_kv_set(state: State<AppState>, key: String, value: String, project: String) -> Result<(), String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.kv_set(&key, &value, &project).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn memory_kv_get(state: State<AppState>, key: String, project: String) -> Result<Option<String>, String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.kv_get(&key, &project).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn memory_doc_save(state: State<AppState>, title: String, content: String, project: String, tags: String) -> Result<i64, String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.doc_save(&title, &content, &project, &tags).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn memory_search_docs(state: State<AppState>, query: String, project: String, limit: i64) -> Result<Vec<serde_json::Value>, String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.search_docs(&query, &project, limit).map_err(|e| e.to_string())
}

#[tauri::command]
pub fn memory_stats(state: State<AppState>) -> Result<serde_json::Value, String> {
    let memory = state.memory.lock().map_err(|e| e.to_string())?;
    memory.stats().map_err(|e| e.to_string())
}
