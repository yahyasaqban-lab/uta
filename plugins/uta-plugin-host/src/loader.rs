use crate::{PluginInfo, ToolDef};
use libloading::Library;
use std::ffi::{CStr, CString};
use std::path::Path;

/// Raw C structs matching uta_plugin.h

#[repr(C)]
pub struct PluginInfoRaw {
    pub name: *const std::ffi::c_char,
    pub version: *const std::ffi::c_char,
    pub description: *const std::ffi::c_char,
    pub author: *const std::ffi::c_char,
    pub abi_version: u32,
}

#[repr(C)]
pub struct ToolRaw {
    pub name: *const std::ffi::c_char,
    pub description: *const std::ffi::c_char,
    pub execute: Option<
        unsafe extern "C" fn(
            *const std::ffi::c_char,
            *mut *mut std::ffi::c_char,
        ) -> i32,
    >,
}

#[repr(C)]
pub struct ContextRaw {
    pub data_dir: *const std::ffi::c_char,
    pub _internal: *mut std::ffi::c_void,
}

/// Load a plugin from a dynamic library path
pub unsafe fn load_plugin_from_path(
    path: &Path,
    plugins_dir: &Path,
) -> Result<PluginInfo, String> {
    let lib = Library::new(path)
        .map_err(|e| format!("Cannot open {}: {}", path.display(), e))?;

    // Check ABI version
    let abi_fn: libloading::Symbol<extern "C" fn() -> *const std::ffi::c_char> =
        lib.get(b"uta_plugin_abi_version")
            .map_err(|e| format!("Missing uta_plugin_abi_version: {}", e))?;
    let ver_cstr = CStr::from_ptr(abi_fn());
    let ver = ver_cstr.to_str().map_err(|_| "Invalid ABI version")?;
    if ver != "1" {
        return Err(format!("Unsupported ABI version: {} (expected 1)", ver));
    }

    // Get plugin info
    let info_fn: libloading::Symbol<extern "C" fn() -> *mut PluginInfoRaw> =
        lib.get(b"uta_plugin_info")
            .map_err(|e| format!("Missing uta_plugin_info: {}", e))?;
    let raw = info_fn();

    let name = CStr::from_ptr((*raw).name)
        .to_str()
        .map_err(|_| "Invalid name")?
        .to_string();
    let version = CStr::from_ptr((*raw).version)
        .to_str()
        .map_err(|_| "Invalid version")?
        .to_string();
    let description = if (*raw).description.is_null() {
        String::new()
    } else {
        CStr::from_ptr((*raw).description)
            .to_str()
            .unwrap_or("")
            .to_string()
    };
    let author = if (*raw).author.is_null() {
        String::new()
    } else {
        CStr::from_ptr((*raw).author)
            .to_str()
            .unwrap_or("")
            .to_string()
    };

    let mut info = PluginInfo {
        name: name.clone(),
        version,
        description,
        author,
        abi_version: (*raw).abi_version,
        path: path.to_string_lossy().to_string(),
        tools: vec![],
    };

    // Init
    let init_fn: libloading::Symbol<extern "C" fn(*const ContextRaw) -> i32> =
        lib.get(b"uta_plugin_init")
            .map_err(|e| format!("Missing uta_plugin_init: {}", e))?;

    let data_dir_str = CString::new(
        plugins_dir
            .join("data")
            .join(&name)
            .to_string_lossy()
            .as_ref(),
    )
    .unwrap();
    let ctx = ContextRaw {
        data_dir: data_dir_str.as_ptr(),
        _internal: std::ptr::null_mut(),
    };
    let status = init_fn(&ctx);
    if status != 0 {
        return Err(format!("Plugin '{}' init failed with status {}", name, status));
    }

    // Get tools
    let tools_fn: libloading::Symbol<extern "C" fn() -> *mut *mut ToolRaw> =
        lib.get(b"uta_plugin_tools")
            .map_err(|e| format!("Missing uta_plugin_tools: {}", e))?;
    let tools_ptr = tools_fn();

    let mut tools = vec![];
    let mut i = 0;
    loop {
        let ptr = *tools_ptr.add(i);
        if ptr.is_null() {
            break;
        }
        let tname = CStr::from_ptr((*ptr).name)
            .to_str()
            .unwrap_or("unknown")
            .to_string();
        let tdesc = if (*ptr).description.is_null() {
            String::new()
        } else {
            CStr::from_ptr((*ptr).description)
                .to_str()
                .unwrap_or("")
                .to_string()
        };
        tools.push(ToolDef {
            plugin: name.clone(),
            name: tname,
            description: tdesc,
        });
        i += 1;
    }

    info.tools = tools;

    // Keep the library alive — leaked intentionally (loaded once, lives for process lifetime)
    std::mem::forget(lib);

    Ok(info)
}
