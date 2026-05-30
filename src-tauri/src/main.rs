// Prevents additional console window on Windows in release
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

// Mobile entry point — required for Android/iOS
#[cfg(mobile)]
tauri::mobile_entry_point!(super::run);

fn main() {
    uta_lib::run()
}
