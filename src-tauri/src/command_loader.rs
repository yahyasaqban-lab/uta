/// Uta Commands-as-Markdown — inspired by Claude Code's command system
///
/// Commands are markdown files with YAML frontmatter. They're auto-loaded
/// from ~/.uta/commands/ and plugin directories. Users can write new
/// commands without coding — just create a .md file.
///
/// Format:
/// ```markdown
/// ---
/// allowed-tools: Bash(git *), Read(*)
/// description: Commit, push, and open a PR
/// argument-hint: "PROMPT [--dry-run]"
/// ---
/// ## Context
/// - Current branch: !`git branch --show-current`
/// - Status: !`git status`
///
/// ## Task
/// Commit all changes, push, and create a PR...
/// ```
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::path::{Path, PathBuf};

// ═══════════════════════════════════════════
// Command Definition
// ═══════════════════════════════════════════

/// A loaded command from a .md file
#[derive(Debug, Clone, Serialize)]
pub struct UtaCommand {
    /// Command name (derived from filename without .md)
    pub name: String,
    /// Display title (from frontmatter name field, or name)
    pub title: String,
    /// Short description shown in /help and autocomplete
    pub description: String,
    /// Allowed tools pattern (comma-separated)
    pub allowed_tools: Vec<String>,
    /// Disallowed tools
    pub disallowed_tools: Vec<String>,
    /// Argument hint for UI
    pub argument_hint: String,
    /// Whether to hide from slash-command tool
    pub hide_from_slash: bool,
    /// The full body content (processed)
    pub body: String,
    /// Source plugin name
    pub source: String,
    /// File path
    pub path: String,
}

// ═══════════════════════════════════════════
// Frontmatter Parser
// ═══════════════════════════════════════════

/// Parsed YAML frontmatter from a command .md file
#[derive(Debug, Deserialize)]
struct CommandFrontmatter {
    #[serde(default)]
    name: Option<String>,
    #[serde(default)]
    description: String,
    #[serde(default)]
    allowed_tools: String,
    #[serde(default)]
    disallowed_tools: String,
    #[serde(default)]
    #[serde(alias = "argument-hint")]
    argument_hint: String,
    #[serde(default)]
    #[serde(alias = "hide-from-slash-command-tool")]
    hide_from_slash: bool,
    #[serde(default)]
    hide_from_slash_command_tool: bool,
    #[allow(dead_code)]
    #[serde(default)]
    effort: String,
}

/// Parse YAML frontmatter from markdown content
fn parse_frontmatter(content: &str) -> (Option<CommandFrontmatter>, &str) {
    if !content.starts_with("---") {
        return (None, content);
    }

    // Find closing ---
    let end_marker = if let Some(end) = content[3..].find("\n---") {
        3 + end + 3
    } else {
        return (None, content);
    };

    let yaml_str = &content[3..end_marker].trim().trim_end_matches('-');
    let body = content[end_marker + 3..].trim_start().trim_start_matches('-').trim();

    // Try to parse YAML manually (avoid yaml crate dependency)
    // We parse simple key: value pairs
    let mut fields = HashMap::new();
    for line in yaml_str.lines() {
        let trimmed = line.trim();
        if let Some(pos) = trimmed.find(':') {
            let key = trimmed[..pos].trim().to_string();
            let value = trimmed[pos + 1..].trim().to_string();
            fields.insert(key, value);
        }
    }

    let frontmatter = CommandFrontmatter {
        name: fields.get("name").cloned().filter(|n| !n.is_empty()),
        description: fields.get("description").cloned().unwrap_or_default(),
        allowed_tools: fields.get("allowed-tools").cloned().unwrap_or_default(),
        disallowed_tools: fields.get("disallowed-tools").cloned().unwrap_or_default(),
        argument_hint: fields.get("argument-hint").cloned().unwrap_or_default(),
        hide_from_slash: fields.get("hide-from-slash-command-tool").map(|v| v == "true").unwrap_or(false),
        hide_from_slash_command_tool: fields.get("hide-from-slash-command-tool").map(|v| v == "true").unwrap_or(false),
        effort: fields.get("effort").cloned().unwrap_or_default(),
    };

    (Some(frontmatter), body)
}

// ═══════════════════════════════════════════
// Shell Injection (!`command`)
// ═══════════════════════════════════════════

/// Process shell injection markers in command body
/// `!`command`` gets replaced with the actual command output
fn process_shell_injections(body: &str) -> String {
    let mut result = String::new();
    let mut remaining = body;

    while let Some(start) = remaining.find("!`") {
        // Add text before the injection
        result.push_str(&remaining[..start]);

        // Find closing backtick
        let after_start = &remaining[start + 2..];
        if let Some(end) = after_start.find('`') {
            let shell_cmd = &after_start[..end];

            // Execute the command
            match std::process::Command::new("sh")
                .arg("-c")
                .arg(shell_cmd)
                .output()
            {
                Ok(output) => {
                    let stdout = String::from_utf8_lossy(&output.stdout).trim().to_string();
                    result.push_str(&stdout);
                }
                Err(_) => {
                    result.push_str(&format!("[ERROR: failed to run `{}`]", shell_cmd));
                }
            }

            remaining = &after_start[end + 1..];
        } else {
            // No closing backtick, add rest as-is
            result.push_str(&remaining[start..]);
            break;
        }
    }

    result.push_str(remaining);
    result
}

// ═══════════════════════════════════════════
// Command Registry
// ═══════════════════════════════════════════

/// Manages all loaded commands
pub struct CommandRegistry {
    commands: HashMap<String, UtaCommand>,
    commands_dir: PathBuf,
}

impl CommandRegistry {
    /// Create a new command registry and scan the given directory
    pub fn new(commands_dir: &str) -> Self {
        let dir = PathBuf::from(commands_dir);
        let mut registry = CommandRegistry {
            commands: HashMap::new(),
            commands_dir: dir.clone(),
        };
        println!("📝 Uta Command Registry");
        registry.scan_directory();
        registry
    }

    /// Scan all directories for .md command files
    pub fn scan_directory(&mut self) {
        self.commands.clear();
        let mut count = 0;

        // User commands: ~/.uta/commands/
        if let Some(data_dir) = dirs::data_dir() {
            let user_cmds = data_dir.join("uta").join("commands");
            if user_cmds.exists() {
                count += self.load_commands_from_dir(&user_cmds, "user");
            }
        }

        // Project commands: .uta/commands/ in current directory
        let project_cmds = PathBuf::from(".uta").join("commands");
        if project_cmds.exists() {
            count += self.load_commands_from_dir(&project_cmds, "project");
        }

        // Plugin commands: scan hook dir for plugin subdirs with commands/
        let plugin_base = self.commands_dir.parent().unwrap_or(Path::new("."));
        if plugin_base.exists() {
            if let Ok(entries) = std::fs::read_dir(plugin_base) {
                for entry in entries.flatten() {
                    let path = entry.path();
                    if path.is_dir() {
                        let cmd_dir = path.join("commands");
                        if cmd_dir.exists() {
                            let name = path
                                .file_name()
                                .and_then(|n| n.to_str())
                                .unwrap_or("plugin");
                            count += self.load_commands_from_dir(&cmd_dir, name);
                        }
                    }
                }
            }
        }

        println!("  Total commands: {}", count);
    }

    /// Load all .md command files from a directory
    fn load_commands_from_dir(&mut self, dir: &Path, source: &str) -> usize {
        let mut count = 0;

        if let Ok(entries) = std::fs::read_dir(dir) {
            for entry in entries.flatten() {
                let path = entry.path();
                if path.extension().and_then(|e| e.to_str()) == Some("md") && path.is_file() {
                    if let Some(cmd) = self.load_command(&path, source) {
                        count += 1;
                        println!(
                            "    /{} — {} ({})",
                            cmd.name, cmd.description, source
                        );
                    }
                }
            }
        }

        count
    }

    /// Load a single command from a .md file
    fn load_command(&self, path: &Path, source: &str) -> Option<UtaCommand> {
        let content = std::fs::read_to_string(path).ok()?;

        let name = path
            .file_stem()
            .and_then(|n| n.to_str())
            .unwrap_or("unnamed")
            .to_string();

        let (frontmatter, body) = parse_frontmatter(&content);
        let fm = frontmatter?; // All commands must have frontmatter

        let processed_body = process_shell_injections(body);

        let title = fm.name.clone().unwrap_or_else(|| name.clone());

        // Parse allowed tools
        let allowed_tools: Vec<String> = fm
            .allowed_tools
            .split(',')
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .collect();

        let disallowed_tools: Vec<String> = fm
            .disallowed_tools
            .split(',')
            .map(|s| s.trim().to_string())
            .filter(|s| !s.is_empty())
            .collect();

        Some(UtaCommand {
            name,
            title,
            description: fm.description,
            allowed_tools,
            disallowed_tools,
            argument_hint: fm.argument_hint,
            hide_from_slash: fm.hide_from_slash || fm.hide_from_slash_command_tool,
            body: processed_body,
            source: source.to_string(),
            path: path.to_string_lossy().to_string(),
        })
    }

    /// Get a command by name
    pub fn get(&self, name: &str) -> Option<&UtaCommand> {
        self.commands.get(name)
    }

    /// List all commands
    pub fn list(&self) -> Vec<&UtaCommand> {
        let mut cmds: Vec<_> = self.commands.values().collect();
        cmds.sort_by(|a, b| a.name.cmp(&b.name));
        cmds
    }

    /// Get commands matching a prefix (for autocomplete)
    pub fn search(&self, prefix: &str) -> Vec<&UtaCommand> {
        self.commands
            .values()
            .filter(|c| c.name.starts_with(prefix) || c.title.starts_with(prefix))
            .collect()
    }

    /// Reload all commands from disk
    pub fn reload(&mut self) {
        println!("🔄 Reloading commands...");
        self.scan_directory();
    }
}

// ═══════════════════════════════════════════
// Frontend Info Types
// ═══════════════════════════════════════════

#[derive(Debug, Clone, Serialize)]
pub struct CommandInfo {
    pub name: String,
    pub title: String,
    pub description: String,
    pub argument_hint: String,
    pub allowed_tools: Vec<String>,
    pub source: String,
}

#[derive(Debug, Clone, Serialize)]
pub struct CommandSystemInfo {
    pub total_commands: usize,
    pub commands: Vec<CommandInfo>,
}

impl CommandRegistry {
    /// Get info for the frontend
    pub fn get_info(&self) -> CommandSystemInfo {
        let commands: Vec<CommandInfo> = self
            .commands
            .values()
            .map(|c| CommandInfo {
                name: c.name.clone(),
                title: c.title.clone(),
                description: c.description.clone(),
                argument_hint: c.argument_hint.clone(),
                allowed_tools: c.allowed_tools.clone(),
                source: c.source.clone(),
            })
            .collect();

        CommandSystemInfo {
            total_commands: commands.len(),
            commands,
        }
    }
}
