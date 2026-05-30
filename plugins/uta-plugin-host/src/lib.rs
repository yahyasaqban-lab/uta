use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

pub mod loader;
pub mod registry;

/// Plugin metadata
#[derive(Debug, Clone)]
pub struct PluginInfo {
    pub name: String,
    pub version: String,
    pub description: String,
    pub author: String,
    pub abi_version: u32,
    pub path: String,
    pub tools: Vec<ToolDef>,
}

/// Tool definition
#[derive(Debug, Clone)]
pub struct ToolDef {
    pub plugin: String,
    pub name: String,
    pub description: String,
}

/// A loaded plugin with its tools
pub struct PluginInstance {
    pub info: PluginInfo,
    pub tools: Vec<ToolDef>,
    pub lib_path: PathBuf,
}

/// Plugin host — manages discovery, loading, and tool execution
pub struct PluginHost {
    plugins_dir: PathBuf,
    plugins: Mutex<HashMap<String, PluginInstance>>,
}

impl PluginHost {
    pub fn new(plugins_dir: impl Into<PathBuf>) -> Self {
        Self {
            plugins_dir: plugins_dir.into(),
            plugins: Mutex::new(HashMap::new()),
        }
    }

    /// Scan the plugins directory and load all found plugins
    pub fn load_all(&self) -> Result<Vec<PluginInfo>, String> {
        let dir = &self.plugins_dir;
        if !dir.exists() {
            std::fs::create_dir_all(dir)
                .map_err(|e| format!("Cannot create {}: {}", dir.display(), e))?;
            return Ok(vec![]);
        }

        let mut loaded = vec![];
        let ext = if cfg!(target_os = "macos") {
            "dylib"
        } else if cfg!(target_os = "windows") {
            "dll"
        } else {
            "so"
        };

        let entries = std::fs::read_dir(dir)
            .map_err(|e| format!("Cannot read {}: {}", dir.display(), e))?;

        for entry in entries.flatten() {
            let path = entry.path();
            if path.extension().map_or(true, |e| e != ext) {
                continue;
            }
            match self.load_plugin(&path) {
                Ok(info) => loaded.push(info),
                Err(e) => {
                    eprintln!("  ⚠  Failed to load {}: {}", path.display(), e);
                }
            }
        }
        Ok(loaded)
    }

    /// Load a single plugin from a .so/.dylib/.dll file
    pub fn load_plugin(&self, path: &Path) -> Result<PluginInfo, String> {
        let info = unsafe { loader::load_plugin_from_path(path, &self.plugins_dir)? };

        let mut plugins = self.plugins.lock().unwrap();
        let tools = info.tools.clone();
        let info_clone = info.clone();
        plugins.insert(
            info.name.clone(),
            PluginInstance {
                info,
                tools,
                lib_path: path.to_path_buf(),
            },
        );

        Ok(info_clone)
    }

    /// List all loaded plugins with their tools
    pub fn list_plugins(&self) -> Vec<PluginInfo> {
        let plugins = self.plugins.lock().unwrap();
        plugins.values().map(|p| p.info.clone()).collect()
    }

    /// List all available tools across all loaded plugins
    pub fn list_tools(&self) -> Vec<ToolDef> {
        let plugins = self.plugins.lock().unwrap();
        let mut all = vec![];
        for p in plugins.values() {
            all.extend(p.tools.clone());
        }
        all
    }
}
