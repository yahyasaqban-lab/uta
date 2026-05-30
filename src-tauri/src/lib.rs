use std::sync::Mutex;
use std::sync::Arc;

mod plugin_host;
mod commands;
pub mod mcp_client;
mod memory;

/// Uta application state shared across all windows
pub struct AppState {
    pub plugin_host: Mutex<plugin_host::PluginHost>,
    pub mcp_manager: Mutex<mcp_client::McpManager>,
    pub memory: Mutex<memory::MemoryStore>,
    pub backend_url: String,
}

/// Build the Tauri application (used by both desktop and mobile)
fn build_app() -> tauri::App {
    let backend_url = std::env::var("UTA_BACKEND_URL")
        .unwrap_or_else(|_| "http://localhost:8080".to_string());

    let memory_store = memory::MemoryStore::new()
        .expect("Failed to initialize memory store");

    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_process::init())
        .manage(AppState {
            plugin_host: Mutex::new(plugin_host::PluginHost::new(
        &std::env::var("UTA_PLUGIN_DIR").unwrap_or_else(|_| {
            let home = std::env::var("HOME").unwrap_or_else(|_| ".".to_string());
            format!("{}/.uta/plugins", home)
        })
    )),
            mcp_manager: Mutex::new(mcp_client::McpManager::new()),
            memory: Mutex::new(memory_store),
            backend_url,
        })
        .invoke_handler(tauri::generate_handler![
            commands::greet,
            commands::get_backend_url,
            commands::load_plugin,
            commands::list_plugins,
            commands::call_plugin,
            commands::set_permission_profile,
            commands::get_permission_profile,
            commands::list_mcp_servers,
            commands::add_mcp_server,
            commands::remove_mcp_server,
            commands::list_mcp_tools,
            // Memory commands
            commands::memory_create_session,
            commands::memory_add_message,
            commands::memory_list_sessions,
            commands::memory_search,
            commands::memory_get_messages,
            commands::memory_delete_session,
            commands::memory_kv_set,
            commands::memory_kv_get,
            commands::memory_doc_save,
            commands::memory_search_docs,
            commands::memory_stats,
        ])
        .build(tauri::generate_context!())
        .expect("Error building Uta application")
}

#[cfg(not(mobile))]
pub fn run() {
    build_app().run(|_app_handle, _event| {});
}

#[cfg(mobile)]
pub fn run() {
    build_app().run(|_app_handle, _event| {});
}
