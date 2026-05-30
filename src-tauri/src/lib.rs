use std::sync::Mutex;

mod plugin_host;
mod commands;

/// Uta application state shared across all windows
pub struct AppState {
    pub plugin_host: Mutex<plugin_host::PluginHost>,
    pub backend_url: String,
}

/// Build the Tauri application (used by both desktop and mobile)
fn build_app() -> tauri::App {
    // Default backend URL (can be overridden via environment)
    let backend_url = std::env::var("UTA_BACKEND_URL")
        .unwrap_or_else(|_| "http://localhost:8765".to_string());

    // Load plugins from default locations
    let plugin_dir = dirs_or_default();
    let host = plugin_host::PluginHost::new(&plugin_dir);

    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .plugin(tauri_plugin_process::init())
        .manage(AppState {
            plugin_host: Mutex::new(host),
            backend_url,
        })
        .invoke_handler(tauri::generate_handler![
            commands::get_plugins,
            commands::call_plugin,
            commands::run_terminal_command,
            commands::get_app_info,
            commands::get_backend_url,
        ])
        .on_window_event(|_window, event| {
            if let tauri::WindowEvent::CloseRequested { .. } = event {
                // Clean shutdown
                std::process::exit(0);
            }
        })
        .build(tauri::generate_context!())
        .expect("error while building Uta")
}

/// Desktop entry point
#[cfg(not(mobile))]
pub fn run() {
    build_app().run(|_app_handle, _event| {});
}

/// Mobile entry point
#[cfg(mobile)]
#[tauri::mobile_entry_point]
pub fn run() {
    build_app().run(|_app_handle, _event| {});
}

/// Resolve the default plugin directory based on platform
fn dirs_or_default() -> String {
    #[cfg(target_os = "linux")]
    {
        let xdg = std::env::var("XDG_DATA_HOME")
            .unwrap_or_else(|_| format!("{}/.local/share", std::env::var("HOME").unwrap_or_default()));
        format!("{}/uta/plugins", xdg)
    }
    #[cfg(target_os = "macos")]
    {
        format!("{}/Library/Application Support/uta/plugins",
            std::env::var("HOME").unwrap_or_default())
    }
    #[cfg(target_os = "windows")]
    {
        let appdata = std::env::var("APPDATA")
            .unwrap_or_else(|_| "C:\\Users\\Default\\AppData\\Roaming".to_string());
        format!("{}\\uta\\plugins", appdata)
    }
    #[cfg(not(any(target_os = "linux", target_os = "macos", target_os = "windows")))]
    {
        String::new()
    }
}
