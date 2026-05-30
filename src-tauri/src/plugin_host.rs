/// Uta Plugin Host — loads native plugins (.so/.dylib/.dll) at runtime
///
/// Each plugin exports C ABI functions:
///   - uta_plugin_info() -> PluginInfo
///   - uta_plugin_tools() -> Tools list
///   - uta_plugin_init() -> bool
///   - uta_plugin_call(tool_name, args_json) -> result_json
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::Path;

/// Metadata about a loaded plugin
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PluginInfo {
    pub name: String,
    pub version: String,
    pub author: String,
    pub description: String,
}

/// A tool exposed by a plugin
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PluginTool {
    pub name: String,
    pub description: String,
    pub parameters: serde_json::Value,
}

/// A loaded native plugin
pub struct LoadedPlugin {
    #[allow(dead_code)]
    pub info: PluginInfo,
    pub tools: Vec<PluginTool>,
    #[allow(dead_code)]
    lib: std::sync::Arc<Box<dyn PluginHandle>>,
}

/// Trait abstracting the dynamic library handle
trait PluginHandle: Send + Sync {
    fn call(&self, tool: &str, args: &str) -> Result<String, String>;
}

#[cfg(not(any(target_os = "linux", target_os = "macos", target_os = "windows")))]
mod platform {
    use super::*;
    pub fn load_plugin(_path: &Path) -> Result<LoadedPlugin, String> {
        Err("Plugin loading not supported on this platform".to_string())
    }
    pub fn scan_directory(_dir: &Path) -> Vec<LoadedPlugin> {
        Vec::new()
    }
}

#[cfg(any(target_os = "linux", target_os = "macos", target_os = "windows"))]
mod platform {
    use super::*;
    use libloading::Library;
    use std::ffi::{CStr, CString};
    use std::sync::Arc;

    pub fn load_plugin(path: &Path) -> Result<LoadedPlugin, String> {
        let lib_path = path.to_str().ok_or("Invalid plugin path")?;
        let lib;
        unsafe {
            lib = Library::new(lib_path).map_err(|e| format!("Failed to load {}: {}", lib_path, e))?;
        }
        let lib = Box::new(NativePluginHandle { lib: Arc::new(lib) });

        // Read plugin info
        let info = read_plugin_info(&lib)?;
        let tools = read_plugin_tools(&lib)?;

        // Call init
        unsafe {
            let init_fn = (*lib.lib).get::<unsafe extern "C" fn() -> u8>(b"uta_plugin_init\0")
                .map_err(|_| "Plugin missing uta_plugin_init")?;
            let ok = init_fn();
            if ok == 0 {
                return Err(format!("Plugin '{}' failed to initialize", info.name));
            }
        }

        Ok(LoadedPlugin {
            info,
            tools,
            lib: Arc::new(lib),
        })
    }

    pub fn scan_directory(dir: &Path) -> Vec<LoadedPlugin> {
        let mut plugins = Vec::new();
        if !dir.exists() {
            return plugins;
        }
        let extensions = &["so", "dylib", "dll"];
        if let Ok(entries) = std::fs::read_dir(dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                if let Some(ext) = path.extension().and_then(|e| e.to_str()) {
                    if extensions.contains(&ext) && path.is_file() {
                        match load_plugin(&path) {
                            Ok(p) => {
                                println!("  ✅ Loaded plugin: {}", p.info.name);
                                plugins.push(p);
                            }
                            Err(e) => {
                                eprintln!("  ⚠ Failed to load {:?}: {}", path, e);
                            }
                        }
                    }
                }
            }
        }
        plugins
    }

    struct NativePluginHandle {
        lib: Arc<Library>,
    }

    impl PluginHandle for NativePluginHandle {
        fn call(&self, tool: &str, args: &str) -> Result<String, String> {
            unsafe {
                let call_fn = (*self.lib).get::<unsafe extern "C" fn(*const std::ffi::c_char, *const std::ffi::c_char) -> *mut std::ffi::c_char>(
                    b"uta_plugin_call\0",
                )
                .map_err(|_| "Plugin missing uta_plugin_call")?;

                let tool_c = CString::new(tool).map_err(|_| "Invalid tool name")?;
                let args_c = CString::new(args).map_err(|_| "Invalid args")?;

                let result_ptr = call_fn(tool_c.as_ptr(), args_c.as_ptr());
                if result_ptr.is_null() {
                    return Err("Null result from plugin".to_string());
                }
                let result = CStr::from_ptr(result_ptr).to_str().unwrap_or("{}").to_string();
                // Free the string (plugin allocated with CString::into_raw)
                let _ = CString::from_raw(result_ptr);
                Ok(result)
            }
        }
    }

    fn read_plugin_info(handle: &NativePluginHandle) -> Result<PluginInfo, String> {
        unsafe {
            let info_fn = (*handle.lib).get::<unsafe extern "C" fn() -> *mut std::ffi::c_char>(
                b"uta_plugin_info\0",
            )
            .map_err(|_| "Plugin missing uta_plugin_info")?;

            let ptr = info_fn();
            if ptr.is_null() {
                return Err("Null plugin info".to_string());
            }
            let json_str = CStr::from_ptr(ptr).to_str().map_err(|_| "Invalid UTF-8")?.to_string();
            let _ = CString::from_raw(ptr);
            serde_json::from_str(&json_str).map_err(|e| format!("Invalid plugin info: {}", e))
        }
    }

    fn read_plugin_tools(handle: &NativePluginHandle) -> Result<Vec<PluginTool>, String> {
        unsafe {
            let tools_fn = (*handle.lib).get::<unsafe extern "C" fn() -> *mut std::ffi::c_char>(
                b"uta_plugin_tools\0",
            )
            .map_err(|_| "Plugin missing uta_plugin_tools")?;

            let ptr = tools_fn();
            if ptr.is_null() {
                return Ok(Vec::new());
            }
            let json_str = CStr::from_ptr(ptr).to_str().map_err(|_| "Invalid UTF-8")?.to_string();
            let _ = CString::from_raw(ptr);
            serde_json::from_str(&json_str).map_err(|e| format!("Invalid plugin tools: {}", e))
        }
    }
}

/// The Plugin Host — manages all loaded plugins
pub struct PluginHost {
    plugins: HashMap<String, LoadedPlugin>,
    plugin_dir: String,
}

impl PluginHost {
    /// Create a new PluginHost and scan the given directory
    pub fn new(plugin_dir: &str) -> Self {
        println!("🔌 Uta Plugin Host");
        println!("  Plugin dir: {}", plugin_dir);

        let dir = Path::new(plugin_dir);
        let plugins = platform::scan_directory(dir);

        let mut map = HashMap::new();
        for p in plugins {
            map.insert(p.info.name.clone(), p);
        }

        println!("  Total plugins: {}", map.len());

        PluginHost {
            plugins: map,
            plugin_dir: plugin_dir.to_string(),
        }
    }

    /// Get info on all loaded plugins
    pub fn list_plugins(&self) -> Vec<(PluginInfo, Vec<PluginTool>)> {
        self.plugins
            .values()
            .map(|p| (p.info.clone(), p.tools.clone()))
            .collect()
    }

    /// Call a tool on a plugin
    pub fn call_tool(&self, plugin: &str, tool: &str, args: &str) -> Result<String, String> {
        let loaded = self
            .plugins
            .get(plugin)
            .ok_or_else(|| format!("Plugin '{}' not found", plugin))?;

        // Verify tool exists
        if !loaded.tools.iter().any(|t| t.name == tool) {
            return Err(format!(
                "Tool '{}' not found in plugin '{}'. Available: {:?}",
                tool,
                plugin,
                loaded.tools.iter().map(|t| &t.name).collect::<Vec<_>>()
            ));
        }

        loaded.lib.call(tool, args)
    }

    /// Reload all plugins from disk
    pub fn reload(&mut self) {
        println!("🔄 Reloading plugins...");
        let dir = Path::new(&self.plugin_dir);
        let plugins = platform::scan_directory(dir);

        self.plugins.clear();
        for p in plugins {
            self.plugins.insert(p.info.name.clone(), p);
        }
        println!("  Loaded {} plugins", self.plugins.len());
    }
}
