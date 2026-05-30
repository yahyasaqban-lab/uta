use std::env;

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        eprintln!("🔌 Uta Plugin Host v7");
        eprintln!();
        eprintln!("Usage:");
        eprintln!("  uta-plugin list                    List loaded plugins");
        eprintln!("  uta-plugin tools                   List all available tools");
        eprintln!("  uta-plugin call plugin/tool <json>  Execute a plugin tool");
        eprintln!();
        eprintln!("Plugins directory: ~/.local/share/uta/plugins/");
        std::process::exit(1);
    }

    match uta_plugin_host::registry::run(&args[1..]) {
        Ok(output) => {
            print!("{}", output);
        }
        Err(e) => {
            eprintln!("❌ {}", e);
            std::process::exit(1);
        }
    }
}
