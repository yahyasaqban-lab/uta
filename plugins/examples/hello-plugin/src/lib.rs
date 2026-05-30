use std::ffi::CString;
use std::os::raw::c_char;
use std::sync::OnceLock;

/// ── C ABI structs ──
#[repr(C)]
pub struct PluginInfo {
    pub name: *const c_char,
    pub version: *const c_char,
    pub description: *const c_char,
    pub author: *const c_char,
    pub abi_version: u32,
}

#[repr(C)]
pub struct Tool {
    pub name: *const c_char,
    pub description: *const c_char,
    pub execute: Option<unsafe extern "C" fn(*const c_char, *mut *mut c_char) -> i32>,
}

#[repr(C)]
pub struct Context {
    pub data_dir: *const c_char,
    pub _internal: *mut std::ffi::c_void,
}

/// ── Wrapper for raw pointers to make them Sync ──
#[repr(transparent)]
struct PtrWrap<T>(*mut T);
unsafe impl<T> Sync for PtrWrap<T> {}
unsafe impl<T> Send for PtrWrap<T> {}

/// ── Plugin data (once-initialized, leaked) ──
static INIT: OnceLock<()> = OnceLock::new();
static mut PLUGIN_INFO: Option<PluginInfo> = None;
static mut TOOL: Option<Tool> = None;
static mut TOOLS: Option<[*mut Tool; 2]> = None;

static NAME: OnceLock<CString> = OnceLock::new();
static VERSION: OnceLock<CString> = OnceLock::new();
static DESC: OnceLock<CString> = OnceLock::new();
static AUTHOR: OnceLock<CString> = OnceLock::new();
static TOOL_NAME: OnceLock<CString> = OnceLock::new();
static TOOL_DESC: OnceLock<CString> = OnceLock::new();
static ABI_VER: OnceLock<CString> = OnceLock::new();

fn ensure_init() {
    INIT.get_or_init(|| {
        NAME.set(CString::new("hello").unwrap()).ok();
        VERSION.set(CString::new("1.0.0").unwrap()).ok();
        DESC.set(CString::new("Example plugin — greets users and tests the plugin system").unwrap()).ok();
        AUTHOR.set(CString::new("Uta").unwrap()).ok();
        TOOL_NAME.set(CString::new("greet").unwrap()).ok();
        TOOL_DESC.set(CString::new("Greet a user by name. Args: {\"name\": \"str\"}").unwrap()).ok();
        ABI_VER.set(CString::new("1").unwrap()).ok();
    });
}

/// ── Exported symbols ──

#[no_mangle]
pub extern "C" fn uta_plugin_abi_version() -> *const c_char {
    ensure_init();
    ABI_VER.get().unwrap().as_ptr()
}

#[no_mangle]
pub extern "C" fn uta_plugin_info() -> *mut PluginInfo {
    ensure_init();
    unsafe {
        if PLUGIN_INFO.is_none() {
            PLUGIN_INFO = Some(PluginInfo {
                name: NAME.get().unwrap().as_ptr(),
                version: VERSION.get().unwrap().as_ptr(),
                description: DESC.get().unwrap().as_ptr(),
                author: AUTHOR.get().unwrap().as_ptr(),
                abi_version: 1,
            });
        }
        PLUGIN_INFO.as_mut().unwrap() as *mut PluginInfo
    }
}

#[no_mangle]
pub extern "C" fn uta_plugin_init(_ctx: *const Context) -> i32 {
    0
}

/// ── Tool: greet ──

unsafe extern "C" fn execute_greet(
    json_args: *const c_char,
    json_output: *mut *mut c_char,
) -> i32 {
    let args_str = if json_args.is_null() {
        "{}".to_string()
    } else {
        match std::ffi::CStr::from_ptr(json_args).to_str() {
            Ok(s) => s.to_string(),
            Err(_) => return -1,
        }
    };

    let name = serde_json::from_str::<serde_json::Value>(&args_str)
        .ok()
        .and_then(|v| v.get("name").and_then(|n| n.as_str().map(|s| s.to_string())))
        .unwrap_or_else(|| "World".to_string());

    let result = serde_json::json!({
        "greeting": format!("Hello, {}! 👋 Welcome to Uta's native plugin system!", name),
        "plugin": "hello",
        "version": "1.0.0"
    });

    let output = CString::new(result.to_string()).unwrap();
    *json_output = output.into_raw();
    0
}

#[no_mangle]
pub extern "C" fn uta_plugin_tools() -> *mut *mut Tool {
    ensure_init();
    unsafe {
        if TOOL.is_none() {
            TOOL = Some(Tool {
                name: TOOL_NAME.get().unwrap().as_ptr(),
                description: TOOL_DESC.get().unwrap().as_ptr(),
                execute: Some(execute_greet),
            });
        }
        if TOOLS.is_none() {
            let t: *mut Tool = TOOL.as_mut().unwrap() as *mut Tool;
            TOOLS = Some([t, std::ptr::null_mut()]);
        }
        TOOLS.as_mut().unwrap().as_mut_ptr()
    }
}

#[no_mangle]
pub extern "C" fn uta_plugin_cleanup() {}
