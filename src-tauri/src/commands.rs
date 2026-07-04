use tauri::State;
use serde::{Deserialize, Serialize};
use crate::AppState;
use crate::hooks;
use crate::command_loader;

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
        "version": "7.1.0",
        "platforms": ["TUI", "Web", "Desktop", "CLI"],
        "plugin_api": "C ABI v1.0 + Manifest v1.0",
        "features": ["native_plugins", "manifest_plugins", "hooks", "commands", "memory", "security"]
    })
}

/// Get the backend URL for API calls
#[tauri::command]
pub fn get_backend_url(state: State<AppState>) -> String {
    state.backend_url.clone()
}

// ═══════════════════════════════════════════
// Hook System Commands
// ═══════════════════════════════════════════

/// Get info about registered hooks
#[tauri::command]
pub fn get_hooks_info(state: State<AppState>) -> Result<hooks::HookSystemInfo, String> {
    let registry = state.hook_registry.lock().map_err(|e| e.to_string())?;
    Ok(registry.get_info())
}

/// Get hooks for a specific event
#[derive(Debug, Clone, Serialize, Deserialize)]
#[allow(dead_code)]
pub struct HookFilter {
    pub event: String,
    pub tool_name: String,
    pub tool_args: String,
}

#[tauri::command]
pub fn execute_hook(
    state: State<AppState>,
    event: String,
    tool_name: String,
    tool_args: String,
) -> Result<hooks::HookResult, String> {
    let registry = state.hook_registry.lock().map_err(|e| e.to_string())?;
    if let Some(hook_event) = hooks::HookEvent::from_str(&event) {
        let context = hooks::HookContext::new();
        Ok(registry.execute(&hook_event, &tool_name, &tool_args, &context))
    } else {
        Err(format!("Unknown hook event: {}", event))
    }
}

// ═══════════════════════════════════════════
// Command System Commands
// ═══════════════════════════════════════════

/// Get info about all available commands
#[tauri::command]
pub fn get_commands_info(state: State<AppState>) -> Result<command_loader::CommandSystemInfo, String> {
    let registry = state.command_registry.lock().map_err(|e| e.to_string())?;
    Ok(registry.get_info())
}

/// Run a command by name (returns the processed body content)
#[tauri::command]
pub fn run_command(
    state: State<AppState>,
    name: String,
) -> Result<String, String> {
    let registry = state.command_registry.lock().map_err(|e| e.to_string())?;
    let cmd = registry
        .get(&name)
        .ok_or_else(|| format!("Command '{}' not found", name))?;
    Ok(cmd.body.clone())
}

/// Search commands by prefix
#[tauri::command]
pub fn search_commands(
    state: State<AppState>,
    prefix: String,
) -> Result<Vec<command_loader::CommandInfo>, String> {
    let registry = state.command_registry.lock().map_err(|e| e.to_string())?;
    let results = registry.search(&prefix);
    Ok(results
        .into_iter()
        .map(|c| command_loader::CommandInfo {
            name: c.name.clone(),
            title: c.title.clone(),
            description: c.description.clone(),
            argument_hint: c.argument_hint.clone(),
            allowed_tools: c.allowed_tools.clone(),
            source: c.source.clone(),
        })
        .collect())
}

/// Reload commands from disk
#[tauri::command]
pub fn reload_commands(state: State<AppState>) -> Result<String, String> {
    let mut registry = state.command_registry.lock().map_err(|e| e.to_string())?;
    registry.reload();
    let info = registry.get_info();
    Ok(format!("Reloaded {} commands", info.total_commands))
}

/// Reload hooks from disk
#[tauri::command]
pub fn reload_hooks(state: State<AppState>) -> Result<String, String> {
    let mut registry = state.hook_registry.lock().map_err(|e| e.to_string())?;
    registry.scan_directory();
    let info = registry.get_info();
    Ok(format!("Reloaded {} hooks", info.total_hooks))
}

/// Reload all plugins
#[tauri::command]
pub fn reload_plugins(state: State<AppState>) -> Result<String, String> {
    let mut host = state.plugin_host.lock().map_err(|e| e.to_string())?;
    host.reload();
    Ok(format!("Reloaded {} plugins", host.list_plugins().len()))
}
