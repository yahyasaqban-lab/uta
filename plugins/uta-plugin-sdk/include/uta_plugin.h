#ifndef UTA_PLUGIN_H
#define UTA_PLUGIN_H

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ── Version ── */
#define UTA_PLUGIN_ABI_VERSION 1

/* ── Status codes ── */
typedef enum {
    UTA_OK = 0,
    UTA_ERR_GENERIC = -1,
    UTA_ERR_INVALID_ARGS = -2,
    UTA_ERR_NOT_FOUND = -3,
    UTA_ERR_TIMEOUT = -4,
    UTA_ERR_PERMISSION = -5,
} uta_status_t;

/* ── Plugin info ── */
typedef struct {
    const char* name;          /* Plugin name (e.g. "hello") */
    const char* version;       /* Semver (e.g. "1.0.0") */
    const char* description;   /* Human-readable description */
    const char* author;        /* Author name */
    uint32_t abi_version;      /* Must equal UTA_PLUGIN_ABI_VERSION */
} uta_plugin_info_t;

/* ── Tool definition ── */
typedef struct uta_tool {
    const char* name;           /* Tool name (e.g. "greet") */
    const char* description;    /* Tool description */
    /* Execute with JSON args string, returns JSON output (caller frees) */
    uta_status_t (*execute)(const char* json_args, char** json_output);
} uta_tool_t;

/* ── Plugin context (passed to init) ── */
typedef struct {
    const char* data_dir;      /* Writable directory for plugin storage */
    void* _internal;           /* Reserved */
} uta_context_t;

/* ══════════════════════════════════════════════
   Every plugin MUST export these symbols
   ══════════════════════════════════════════════ */

/* Get ABI version string (for compatibility checking).
   Returns a static string like "1.0.0". */
const char* uta_plugin_abi_version(void);

/* Get plugin metadata.
   Returns a pointer to a static uta_plugin_info_t. */
uta_plugin_info_t* uta_plugin_info(void);

/* Initialize plugin with context.
   Called once when plugin is loaded.
   Return UTA_OK on success. */
uta_status_t uta_plugin_init(uta_context_t* ctx);

/* Get list of tools (NULL-terminated array).
   Returns a pointer to a static array of tool pointers. */
uta_tool_t** uta_plugin_tools(void);

/* Cleanup — called when plugin is unloaded. */
void uta_plugin_cleanup(void);

#ifdef __cplusplus
}
#endif

#endif /* UTA_PLUGIN_H */
