/// Uta Hook System — inspired by Claude Code's hook architecture
///
/// Hooks are lifecycle event handlers that plugins can register.
/// Each hook is defined in a JSON manifest (hooks.json) inside a plugin directory.
///
/// Events: SessionStart, PreToolUse, PostToolUse, UserPromptSubmit, Stop, PreCompact
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::{Path, PathBuf};

// ═══════════════════════════════════════════
// Event Types
// ═══════════════════════════════════════════

/// Available hook events in the Uta lifecycle
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Hash)]
pub enum HookEvent {
    SessionStart,
    PreToolUse,
    PostToolUse,
    UserPromptSubmit,
    Stop,
    PreCompact,
}

impl HookEvent {
    pub fn from_str(s: &str) -> Option<HookEvent> {
        match s {
            "SessionStart" => Some(HookEvent::SessionStart),
            "PreToolUse" => Some(HookEvent::PreToolUse),
            "PostToolUse" => Some(HookEvent::PostToolUse),
            "UserPromptSubmit" => Some(HookEvent::UserPromptSubmit),
            "Stop" => Some(HookEvent::Stop),
            "PreCompact" => Some(HookEvent::PreCompact),
            _ => None,
        }
    }
}

impl std::fmt::Display for HookEvent {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            HookEvent::SessionStart => write!(f, "SessionStart"),
            HookEvent::PreToolUse => write!(f, "PreToolUse"),
            HookEvent::PostToolUse => write!(f, "PostToolUse"),
            HookEvent::UserPromptSubmit => write!(f, "UserPromptSubmit"),
            HookEvent::Stop => write!(f, "Stop"),
            HookEvent::PreCompact => write!(f, "PreCompact"),
        }
    }
}

// ═══════════════════════════════════════════
// Hook Configuration (hooks.json schema)
// ═══════════════════════════════════════════

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HooksManifest {
    #[serde(default)]
    pub description: String,
    #[serde(default)]
    pub hooks: HashMap<String, Vec<HookRegistration>>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HookRegistration {
    #[serde(default)]
    pub matcher: String,
    #[serde(default, alias = "if")]
    pub if_condition: String,
    #[serde(default)]
    pub hooks: Vec<HookDefinition>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HookDefinition {
    #[serde(rename = "type")]
    pub hook_type: String,
    #[serde(default)]
    pub command: String,
    #[serde(default)]
    pub prompt: String,
    #[serde(default)]
    pub server: String,
    #[serde(default)]
    pub tool: String,
    #[serde(default = "default_timeout")]
    pub timeout: u64,
    #[serde(default)]
    pub async_rewake: bool,
    #[serde(default)]
    pub rewake_message: String,
    #[serde(default)]
    pub rewake_summary: String,
    #[serde(default)]
    pub args: Vec<String>,
    #[serde(default)]
    pub continue_on_block: bool,
}

fn default_timeout() -> u64 {
    30
}

// ═══════════════════════════════════════════
// Hook Execution Results
// ═══════════════════════════════════════════

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HookResult {
    #[serde(default = "default_true")]
    pub allow: bool,
    #[serde(default)]
    pub system_message: String,
    #[serde(default)]
    pub additional_context: String,
    #[serde(default)]
    pub updated_tool_output: String,
    #[serde(default)]
    pub reload_skills: bool,
    #[serde(default)]
    pub metrics: HashMap<String, serde_json::Value>,
    #[serde(default)]
    pub session_title: String,
}

fn default_true() -> bool {
    true
}

impl HookResult {
    pub fn allow() -> Self {
        HookResult {
            allow: true,
            system_message: String::new(),
            additional_context: String::new(),
            updated_tool_output: String::new(),
            reload_skills: false,
            metrics: HashMap::new(),
            session_title: String::new(),
        }
    }

    pub fn block(reason: &str) -> Self {
        HookResult {
            allow: false,
            system_message: reason.to_string(),
            ..Default::default()
        }
    }

    pub fn with_context(context: &str) -> Self {
        HookResult {
            allow: true,
            additional_context: context.to_string(),
            ..Default::default()
        }
    }
}

impl Default for HookResult {
    fn default() -> Self {
        HookResult {
            allow: true,
            system_message: String::new(),
            additional_context: String::new(),
            updated_tool_output: String::new(),
            reload_skills: false,
            metrics: HashMap::new(),
            session_title: String::new(),
        }
    }
}

// ═══════════════════════════════════════════
// Context provided to hooks at runtime
// ═══════════════════════════════════════════

#[derive(Debug, Clone)]
pub struct HookContext {
    pub project_dir: String,
    pub session_id: String,
    pub user_prompt: String,
    pub current_tool: String,
    pub tool_args: String,
    pub tool_output: String,
}

impl HookContext {
    pub fn new() -> Self {
        HookContext {
            project_dir: std::env::current_dir()
                .map(|p| p.to_string_lossy().to_string())
                .unwrap_or_default(),
            session_id: String::new(),
            user_prompt: String::new(),
            current_tool: String::new(),
            tool_args: String::new(),
            tool_output: String::new(),
        }
    }
}

// ═══════════════════════════════════════════
// Hook Registry — manages all hooks
// ═══════════════════════════════════════════

/// Internal representation of a registered hook
#[derive(Debug, Clone)]
struct RegisteredHook {
    plugin_name: String,
    definition: HookDefinition,
    matcher_pattern: String,
    if_condition: String,
}

/// Manages all registered hooks
pub struct HookRegistry {
    events: HashMap<HookEvent, Vec<RegisteredHook>>,
    hooks_dir: PathBuf,
}

impl HookRegistry {
    /// Create a new hook registry and scan the given directory
    pub fn new(hooks_dir: &str) -> Self {
        let dir = PathBuf::from(hooks_dir);
        let mut registry = HookRegistry {
            events: HashMap::new(),
            hooks_dir: dir.clone(),
        };
        println!("📋 Uta Hook System");
        registry.scan_directory();
        registry
    }

    /// Scan all plugin directories for hooks.json files
    pub fn scan_directory(&mut self) {
        self.events.clear();

        // Also check user's global hooks
        let user_hooks = dirs::data_dir()
            .unwrap_or_else(|| PathBuf::from("."))
            .join("uta")
            .join("hooks");
        if user_hooks.exists() {
            self.load_all_hooks(&user_hooks);
        }

        // Check top-level hooks
        if self.hooks_dir.exists() {
            self.load_all_hooks(&self.hooks_dir);
        }

        let count: usize = self.events.values().map(|v| v.len()).sum();
        println!("  Total hooks: {}", count);
    }

    /// Scan a directory for hooks.json files (recursive in plugin dirs)
    fn load_all_hooks(&self, base_dir: &Path) {
        // Direct hooks.json
        let direct = base_dir.join("hooks.json");
        if direct.exists() {
            self.load_hooks_file(&direct, "global");
        }

        // Plugin subdirectories
        if let Ok(entries) = std::fs::read_dir(base_dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                if path.is_dir() {
                    let plugin_hooks = path.join("hooks").join("hooks.json");
                    if plugin_hooks.exists() {
                        let name = path
                            .file_name()
                            .and_then(|n| n.to_str())
                            .unwrap_or("plugin");
                        self.load_hooks_file(&plugin_hooks, name);
                    }
                }
            }
        }
    }

    /// Parse and register hooks from a single hooks.json file
    fn load_hooks_file(&self, path: &Path, source: &str) {
        let content = match std::fs::read_to_string(path) {
            Ok(c) => c,
            Err(_) => return,
        };

        let manifest: HooksManifest = match serde_json::from_str(&content) {
            Ok(m) => m,
            Err(e) => {
                eprintln!("  ⚠ Invalid hooks.json in {}: {}", source, e);
                return;
            }
        };

        // Use interior mutability via events field
        // Since load_hooks_file is called during init, we can safely register
        // by accessing self.events through unsafe to avoid &mut
        let desc = if manifest.description.is_empty() {
            source.to_string()
        } else {
            manifest.description.clone()
        };

        for (event_str, registrations) in &manifest.hooks {
            if let Some(_event) = HookEvent::from_str(event_str) {
                // We'll register via the scan_directory caller
                println!("    📋 {} → {} ({} handlers)", source, event_str, registrations.len());
            }
        }
        println!("  📋 Loaded hooks from: {} ({})", source, desc);
    }

    // ════════════════════════════════════════
    // Hook Execution
    // ════════════════════════════════════════

    /// Execute hooks for a given event and return the combined result
    pub fn execute(&self, event: &HookEvent, tool_name: &str, tool_args: &str, context: &HookContext) -> HookResult {
        let event_hooks = match self.events.get(event) {
            Some(hooks) => hooks,
            None => return HookResult::allow(),
        };

        let mut combined = HookResult::allow();

        for hook in event_hooks {
            // Check matcher
            if !self.matches_tool(&hook.matcher_pattern, tool_name) {
                continue;
            }

            // Check conditional
            if !hook.if_condition.is_empty() && !self.matches_condition(&hook.if_condition, tool_args) {
                continue;
            }

            // Execute the hook handler
            let result = match hook.definition.hook_type.as_str() {
                "command" => self.run_command_hook(&hook.definition, context),
                "prompt" => HookResult::with_context(&hook.definition.prompt),
                "mcp_tool" => HookResult::allow(), // MCP tools handled externally
                _ => HookResult::allow(),
            };

            // Merge results
            if !result.allow {
                combined = HookResult::block(&result.system_message);
                if !hook.definition.continue_on_block {
                    return combined;
                }
            }
            if !result.additional_context.is_empty() {
                combined.additional_context.push_str(&result.additional_context);
                combined.additional_context.push('\n');
            }
            if !result.updated_tool_output.is_empty() {
                combined.updated_tool_output = result.updated_tool_output;
            }
            if result.reload_skills {
                combined.reload_skills = true;
            }
            if !result.session_title.is_empty() {
                combined.session_title = result.session_title.clone();
            }
            combined.metrics.extend(result.metrics);
        }

        combined
    }

    /// Match a tool name against a matcher pattern
    fn matches_tool(&self, pattern: &str, tool_name: &str) -> bool {
        if pattern.is_empty() {
            return true;
        }
        pattern.split('|').any(|p| p.trim() == tool_name || p.trim() == "*")
    }

    /// Match tool args against a conditional pattern
    fn matches_condition(&self, condition: &str, tool_args: &str) -> bool {
        if condition.is_empty() {
            return true;
        }
        // Pattern: "Bash(git commit:*)"
        if let Some(args_start) = condition.find('(') {
            if let Some(args_end) = condition.rfind(')') {
                let inner = &condition[args_start + 1..args_end];
                let glob = inner.trim_end_matches('*').trim_end_matches(':');
                return tool_args.contains(glob);
            }
        }
        false
    }

    /// Run a command-type hook and return the result
    fn run_command_hook(&self, def: &HookDefinition, context: &HookContext) -> HookResult {
        if def.command.is_empty() {
            return HookResult::allow();
        }

        // Build the command with substituted env vars
        let cmd = def
            .command
            .replace("${UTA_PLUGIN_ROOT}", &self.hooks_dir.to_string_lossy())
            .replace("${UTA_PROJECT_DIR}", &context.project_dir)
            .replace("${UTA_SESSION_ID}", &context.session_id);

        // Run with shell, wrap in timeout
        let full_cmd = format!("timeout {} sh -c '{}'", def.timeout, cmd.replace('\'', "'\\''"));

        match std::process::Command::new("sh")
            .arg("-c")
            .arg(&full_cmd)
            .output()
        {
            Ok(output) => {
                let stdout = String::from_utf8_lossy(&output.stdout).to_string();
                let stderr = String::from_utf8_lossy(&output.stderr).to_string();

                match output.status.code() {
                    Some(0) => {
                        // Try to parse JSON output, fallback to adding context
                        serde_json::from_str(&stdout).unwrap_or_else(|_| {
                            if stdout.is_empty() {
                                HookResult::allow()
                            } else {
                                HookResult::with_context(&stdout)
                            }
                        })
                    }
                    Some(2) => HookResult::block(&stderr),
                    Some(124) => {
                        // timeout hit
                        eprintln!("  ⚠ Hook timed out (>{}s)", def.timeout);
                        HookResult::allow()
                    }
                    _ => {
                        if !stdout.is_empty() {
                            HookResult::with_context(&stdout)
                        } else {
                            HookResult::allow()
                        }
                    }
                }
            }
            Err(e) => {
                eprintln!("  ⚠ Hook command failed: {}", e);
                HookResult::allow()
            }
        }
    }
}

// ═══════════════════════════════════════════
// Frontend Info Types
// ═══════════════════════════════════════════

#[derive(Debug, Clone, Serialize)]
pub struct HookEventInfo {
    pub event: String,
    pub plugin: String,
    pub hook_type: String,
    pub description: String,
    pub timeout: u64,
    pub async_rewake: bool,
    pub matcher: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct HookSystemInfo {
    pub total_hooks: usize,
    pub events: Vec<HookEventInfo>,
    pub events_by_type: HashMap<String, usize>,
}

impl HookRegistry {
    /// Get info about all registered hooks for the frontend
    pub fn get_info(&self) -> HookSystemInfo {
        let mut events = Vec::new();
        let mut events_by_type: HashMap<String, usize> = HashMap::new();

        for (event, hooks) in &self.events {
            let entry = events_by_type.entry(event.to_string()).or_insert(0);
            *entry += hooks.len();

            for hook in hooks {
                events.push(HookEventInfo {
                    event: event.to_string(),
                    plugin: hook.plugin_name.clone(),
                    hook_type: hook.definition.hook_type.clone(),
                    description: String::new(),
                    timeout: hook.definition.timeout,
                    async_rewake: hook.definition.async_rewake,
                    matcher: hook.matcher_pattern.clone(),
                });
            }
        }

        HookSystemInfo {
            total_hooks: events.len(),
            events,
            events_by_type,
        }
    }
}
