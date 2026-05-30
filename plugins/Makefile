.PHONY: all host hello clean install uninstall

HOST_DIR   := uta-plugin-host
EXAMPLE_DIR := examples/hello-plugin
INSTALL_DIR := $(HOME)/.local/share/uta/plugins
BIN_DIR    := $(HOME)/.local/bin

# Auto-detect extension
UNAME_S := $(shell uname -s)
ifeq ($(UNAME_S),Darwin)
  EXT := dylib
else ifeq ($(UNAME_S),Linux)
  EXT := so
else
  EXT := dll
endif

all: host hello

# Build the plugin host (CLI binary)
host:
	cd $(HOST_DIR) && cargo build --release

# Build the example hello plugin
hello:
	cd $(EXAMPLE_DIR) && cargo build --release

# Copy plugin to system location
install: all
	mkdir -p $(INSTALL_DIR) $(BIN_DIR)
	cp $(HOST_DIR)/target/release/uta-plugin $(BIN_DIR)/uta-plugin
	cp $(EXAMPLE_DIR)/target/release/libuta_plugin_hello.$(EXT) $(INSTALL_DIR)/hello.$(EXT)
	@echo "✅ Installed uta-plugin and hello plugin"

# Check what's installed
status:
	@echo "🔌 Uta Plugin System"
	@echo "  Binary: $(BIN_DIR)/uta-plugin"
	@ls -la $(BIN_DIR)/uta-plugin 2>/dev/null || echo "  ⚠ Not installed"
	@echo "  Plugins: $(INSTALL_DIR)/"
	@ls $(INSTALL_DIR)/*.$(EXT) 2>/dev/null || echo "  (no plugins)"
	@echo ""
	@echo "Running: uta-plugin list"
	@$(BIN_DIR)/uta-plugin list 2>/dev/null || echo "  ⚠ Not built"

# Uninstall
uninstall:
	rm -f $(BIN_DIR)/uta-plugin
	rm -rf $(INSTALL_DIR)
	@echo "🗑 Uninstalled"

# Cross-compile for all platforms (requires toolchains)
cross:
	cargo build --release --target x86_64-unknown-linux-gnu
	cargo build --release --target x86_64-apple-darwin
	cargo build --release --target x86_64-pc-windows-gnu

# Clean all build artifacts
clean:
	cd $(HOST_DIR) && cargo clean
	cd $(EXAMPLE_DIR) && cargo clean
