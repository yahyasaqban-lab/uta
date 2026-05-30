use crate::{PluginHost, ToolDef};
use std::path::PathBuf;

/// Parse command-line args and run
pub fn run(args: &[String]) -> Result<String, String> {
    if args.is_empty() {
        return Err("Usage: uta-plugin <list|tools|call> [args...]".to_string());
    }

    let plugins_dir = get_plugins_dir();
    let host = PluginHost::new(&plugins_dir);
    host.load_all().ok();

    match args[0].as_str() {
        "list" => cmd_list(&host),
        "tools" => cmd_tools(&host),
        "call" => {
            if args.len() < 2 {
                return Err("Usage: uta-plugin call <plugin_name> <tool_name> [json_args]".to_string());
            }
            let plugin_name = &args[1];
            let tool_name = if args.len() > 2 { &args[2] } else { "default" };
            let json_args = if args.len() > 3 { &args[3] } else { "{}" };
            cmd_call(plugin_name, tool_name, json_args)
        }
        _ => Err(format!("Unknown command: {}. Use: list, tools, call", args[0])),
    }
}

fn get_plugins_dir() -> PathBuf {
    let home = std::env::var("HOME").unwrap_or_else(|_| ".".to_string());
    let xdg = std::env::var("XDG_DATA_HOME")
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from(&home).join(".local").join("share"));
    xdg.join("uta").join("plugins")
}

fn cmd_list(host: &PluginHost) -> Result<String, String> {
    let plugins = host.list_plugins();
    if plugins.is_empty() {
        return Ok("No plugins loaded. Place .so/.dylib/.dll files in ~/.local/share/uta/plugins/".to_string());
    }
    let mut out = String::new();
    for p in &plugins {
        out.push_str(&format!("  📦 {} v{} — {}\n", p.name, p.version, p.description));
        for t in &p.tools {
            out.push_str(&format!("     🔧 {}\n", t.name));
        }
    }
    Ok(out)
}

fn cmd_tools(host: &PluginHost) -> Result<String, String> {
    let tools = host.list_tools();
    if tools.is_empty() {
        return Ok("No tools available. Load plugins first.".to_string());
    }
    let mut out = String::new();
    for t in &tools {
        out.push_str(&format!("  🔧 {}/{} — {}\n", t.plugin, t.name, t.description));
    }
    Ok(out)
}

fn cmd_call(plugin_name: &str, tool_name: &str, json_args: &str) -> Result<String, String> {
    let plugins_dir = get_plugins_dir();
    let ext = if cfg!(target_os = "macos") {
        "dylib"
    } else if cfg!(target_os = "windows") {
        "dll"
    } else {
        "so"
    };

    let lib_path = plugins_dir.join(format!("{}.{}", plugin_name, ext));
    if !lib_path.exists() {
        return Err(format!(
            "Plugin '{}' not found at {}",
            plugin_name,
            lib_path.display()
        ));
    }

    // Load the plugin and call the tool
    let host = PluginHost::new(&plugins_dir);
    host.load_all().ok();

    // Find the matching tool
    let tools = host.list_tools();
    let matching: Vec<&ToolDef> = tools
        .iter()
        .filter(|t| t.plugin == plugin_name && t.name == tool_name)
        .collect();

    if matching.is_empty() {
        return Err(format!("Tool '{}/{}' not found", plugin_name, tool_name));
    }

    // For now, relay the call via dynamic library
    unsafe {
        let lib =
            libloading::Library::new(&lib_path)
                .map_err(|e| format!("Cannot open {}: {}", lib_path.display(), e))?;

        let tools_fn: libloading::Symbol<extern "C" fn() -> *mut *mut crate::loader::ToolRaw> =
            lib.get(b"uta_plugin_tools\0")
                .map_err(|e| format!("Cannot find uta_plugin_tools: {}", e))?;

        let tools_ptr = tools_fn();
        let mut i = 0;
        loop {
            let ptr = *tools_ptr.add(i);
            if ptr.is_null() {
                break;
            }
            let tname = std::ffi::CStr::from_ptr((*ptr).name)
                .to_str()
                .unwrap_or("");
            if tname == tool_name {
                if let Some(exec) = (*ptr).execute {
                    let c_args = std::ffi::CString::new(json_args).unwrap();
                    let mut output: *mut std::ffi::c_char = std::ptr::null_mut();
                    let status = exec(c_args.as_ptr(), &mut output);

                    let result = if !output.is_null() {
                        std::ffi::CStr::from_ptr(output)
                            .to_str()
                            .unwrap_or("{}")
                            .to_string()
                    } else {
                        "{}".to_string()
                    };

                    // Free the output string (allocated by plugin with CString::into_raw)
                    if !output.is_null() {
                        let _ = std::ffi::CString::from_raw(output);
                    }

                    if status == 0 {
                        return Ok(result);
                    } else {
                        return Err(format!("Tool returned status {}", status));
                    }
                }
            }
            i += 1;
        }
        Err(format!("Tool '{}' not found or has no execute function", tool_name))
    }
}
