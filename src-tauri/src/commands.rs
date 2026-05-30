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
    Ok(plugins
        .into_iter()
        .map(|(info, tools)| PluginEntry {
            name: info.name,
            version: info.version,
            author: info.author,
            description: info.description,
            tools,
        })
        .collect())
}

/// Call a plugin tool
#[tauri::command]
pub fn call_plugin(
    state: State<AppState>,
    plugin: String,
    tool: String,
    args: String,
) -> Result<String, String> {
    let host = state.plugin_host.lock().map_err(|e| e.to_string())?;
    host.call_tool(&plugin, &tool, &args)
}

/// Run a terminal command and return output
#[tauri::command]
pub async fn run_terminal_command(command: String) -> Result<String, String> {
    let output = tokio::process::Command::new("sh")
        .arg("-c")
        .arg(&command)
        .output()
        .await
        .map_err(|e| format!("Failed to run command: {}", e))?;

    let stdout = String::from_utf8_lossy(&output.stdout).to_string();
    let stderr = String::from_utf8_lossy(&output.stderr).to_string();

    if output.status.success() {
        Ok(stdout)
    } else {
        Err(format!("Exit code: {}\n{}", output.status, stderr))
    }
}

/// Get app version and build info
#[tauri::command]
pub fn get_app_info() -> serde_json::Value {
    serde_json::json!({
        "name": "Uta",
        "version": "7.0.0",
        "platforms": ["TUI", "Web", "Desktop", "CLI"],
        "plugin_api": "C ABI v1.0"
    })
}

/// Get the backend URL for API calls
#[tauri::command]
pub fn get_backend_url(state: State<AppState>) -> String {
    state.backend_url.clone()
}
