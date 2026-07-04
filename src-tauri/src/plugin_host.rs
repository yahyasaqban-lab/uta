/// Uta Plugin Host — loads native plugins (.so/.dylib/.dll) + manifest-based plugins at runtime
///
/// Supports two plugin types:
/// 1. Native plugins (.so/.dylib/.dll) — C ABI, loaded via libloading
/// 2. Manifest plugins (plugin.json + commands/hooks/skills) — inspired by Claude Code
///
/// Native plugin C ABI:
///   - uta_plugin_info() -> PluginInfo
///   - uta_plugin_tools() -> Tools list
///   - uta_plugin_init() -> bool
///   - uta_plugin_call(tool_name, args_json) -> result_json
///
/// Manifest plugin format (plugin.json):
/// ```json
/// {
///   "name": "my-plugin",
///   "version": "1.0.0",
///   "description": "...",
///   "author": { "name": "...", "email": "..." },
///   "hooks": "hooks/hooks.json",
///   "commands": "commands/",
///   "agents": "agents/",
///   "skills": "skills/"
/// }
/// ```
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::{Path, PathBuf};

/// Metadata about a loaded plugin
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PluginInfo {
    pub name: String,
    pub version: String,
    pub author: String,
    pub description: String,
}

/// Manifest-based plugin metadata (from plugin.json)
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PluginManifest {
    pub name: String,
    #[serde(default)]
    pub version: String,
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    pub author: AuthorInfo,
    #[serde(default)]
    pub homepage: String,
    #[serde(default)]
    pub repository: String,
    #[serde(default)]
    pub license: String,
    #[serde(default)]
    pub keywords: Vec<String>,
    #[serde(default)]
    pub commands: String,   // "commands/" dir
    #[serde(default)]
    pub hooks: String,      // "hooks/hooks.json"
    #[serde(default)]
    pub agents: String,     // "agents/" dir
    #[serde(default)]
    pub skills: String,     // "skills/" dir
    #[serde(default)]
    pub default_enabled: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuthorInfo {
    #[serde(default)]
    pub name: String,
    #[serde(default)]
    pub email: String,
}

impl Default for AuthorInfo {
    fn default() -> Self {
        AuthorInfo {
            name: String::new(),
            email: String::new(),
        }
    }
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
    #[allow(dead_code)]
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

    #[allow(dead_code)]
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

/// The Plugin Host — manages all loaded plugins (native + manifest-based)
pub struct PluginHost {
    plugins: HashMap<String, LoadedPlugin>,
    manifests: HashMap<String, PluginManifest>,
    plugin_dir: String,
}

impl PluginHost {
    /// Create a new PluginHost and scan the given directory
    pub fn new(plugin_dir: &str) -> Self {
        println!("🔌 Uta Plugin Host");
        println!("  Plugin dir: {}", plugin_dir);

        let dir = Path::new(plugin_dir);
        let (native_plugins, manifests) = Self::scan_directory(dir);

        let mut map = HashMap::new();
        for p in native_plugins {
            map.insert(p.info.name.clone(), p);
        }

        println!("  Native plugins: {}", map.len());
        println!("  Manifest plugins: {}", manifests.len());

        PluginHost {
            plugins: map,
            manifests,
            plugin_dir: plugin_dir.to_string(),
        }
    }

    /// Scan directory for native plugins (.so/.dylib/.dll) and manifests (plugin.json)
    fn scan_directory(dir: &Path) -> (Vec<LoadedPlugin>, HashMap<String, PluginManifest>) {
        let native_plugins = if !dir.exists() {
            Vec::new()
        } else {
            Self::scan_native_plugins(dir)
        };

        let manifests = Self::scan_manifests(dir);

        (native_plugins, manifests)
    }

    /// Scan for native .so/.dylib/.dll plugins
    fn scan_native_plugins(dir: &Path) -> Vec<LoadedPlugin> {
        let mut plugins = Vec::new();
        let extensions = &["so", "dylib", "dll"];
        if let Ok(entries) = std::fs::read_dir(dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                if let Some(ext) = path.extension().and_then(|e| e.to_str()) {
                    if extensions.contains(&ext) && path.is_file() {
                        match platform::load_plugin(&path) {
                            Ok(p) => {
                                println!("  ✅ Loaded native plugin: {}", p.info.name);
                                plugins.push(p);
                            }
                            Err(e) => {
                                eprintln!("  ⚠ Failed to load native {:?}: {}", path, e);
                            }
                        }
                    }
                }
            }
        }
        plugins
    }

    /// Scan for plugin.json manifest files
    fn scan_manifests(dir: &Path) -> HashMap<String, PluginManifest> {
        let mut manifests = HashMap::new();
        if !dir.exists() {
            return manifests;
        }

        // Also scan user data dir
        let search_dirs: Vec<PathBuf> = if let Some(data_dir) = dirs::data_dir() {
            let plugin_dirs = data_dir.join("uta").join("plugins");
            vec![dir.to_path_buf(), plugin_dirs]
        } else {
            vec![dir.to_path_buf()]
        };

        for search_dir in &search_dirs {
            if !search_dir.exists() {
                continue;
            }
            if let Ok(entries) = std::fs::read_dir(search_dir) {
                for entry in entries.flatten() {
                    let path = entry.path();
                    if path.is_dir() {
                        let manifest_path = path.join("plugin.json");
                        if manifest_path.exists() {
                            if let Some(manifest) = Self::load_manifest(&manifest_path) {
                                let name = manifest.name.clone();
                                println!("  📦 Loaded manifest plugin: {} v{}", name, manifest.version);
                                // Also check .claude-plugin/ convention
                                manifests.insert(name, manifest);
                            }
                        } else {
                            // Check .claude-plugin/plugin.json (Claude Code compat)
                            let claude_manifest = path.join(".claude-plugin").join("plugin.json");
                            if claude_manifest.exists() {
                                if let Some(manifest) = Self::load_manifest(&claude_manifest) {
                                    let name = manifest.name.clone();
                                    println!("  📦 Loaded CC plugin: {} v{}", name, manifest.version);
                                    manifests.insert(name, manifest);
                                }
                            }
                        }
                    }
                }
            }
        }

        manifests
    }

    /// Load and validate a single plugin.json manifest
    fn load_manifest(path: &Path) -> Option<PluginManifest> {
        let content = std::fs::read_to_string(path).ok()?;
        let manifest: PluginManifest = serde_json::from_str(&content).ok()?;

        if manifest.name.is_empty() {
            eprintln!("  ⚠ Plugin manifest missing 'name' field: {:?}", path);
            return None;
        }

        Some(manifest)
    }

    /// Get info on all loaded plugins (native + manifest)
    pub fn list_plugins(&self) -> Vec<(PluginInfo, Vec<PluginTool>)> {
        let mut all = Vec::new();

        // Native plugins
        for p in self.plugins.values() {
            all.push((p.info.clone(), p.tools.clone()));
        }

        // Manifest plugins (no tools yet, but show as registered)
        for (name, manifest) in &self.manifests {
            all.push((
                PluginInfo {
                    name: name.clone(),
                    version: manifest.version.clone(),
                    author: manifest.author.name.clone(),
                    description: manifest.description.clone(),
                },
                Vec::new(),
            ));
        }

        all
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
        let (plugins, manifests) = Self::scan_directory(dir);

        self.plugins.clear();
        self.manifests.clear();
        for p in plugins {
            self.plugins.insert(p.info.name.clone(), p);
        }
        self.manifests = manifests;
        println!("  Loaded {} native plugins, {} manifest plugins", self.plugins.len(), self.manifests.len());
    }
}
