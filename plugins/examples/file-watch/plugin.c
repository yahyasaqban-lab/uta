/* Uta C Plugin Example: `file-info`
 * 
 * Build: gcc -shared -fPIC -o ~/.local/share/uta/plugins/file-info.so plugin.c
 *
 * A C plugin that provides file system tools to Uta.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#include "../../uta-plugin-sdk/include/uta_plugin.h"

/* ─── Tool: file_stat ─── */

static uta_status_t execute_file_stat(const char* json_args, char** json_output) {
    /* Parse: {"path": "/home/user/file.txt"} */
    /* We'll do basic parsing without a JSON library */
    const char* path_marker = strstr(json_args, "\"path\"");
    if (!path_marker) {
        *json_output = strdup("{\"error\": \"Missing 'path' argument\"}");
        return UTA_ERR_INVALID_ARGS;
    }
    
    /* Find the path value (very basic) */
    const char* val_start = strchr(path_marker, ':');
    if (!val_start) {
        *json_output = strdup("{\"error\": \"Invalid JSON format\"}");
        return UTA_ERR_INVALID_ARGS;
    }
    val_start++;
    while (*val_start == ' ' || *val_start == '"') val_start++;
    
    /* Find end of value */
    const char* val_end = val_start;
    while (*val_end && *val_end != '"') val_end++;
    
    /* Extract path */
    size_t path_len = val_end - val_start;
    char* path = (char*)malloc(path_len + 1);
    strncpy(path, val_start, path_len);
    path[path_len] = '\0';
    
    struct stat st;
    if (stat(path, &st) != 0) {
        free(path);
        *json_output = (char*)malloc(256);
        snprintf(*json_output, 256, "{\"error\": \"Cannot stat '%s'\"}", path);
        return UTA_ERR_NOT_FOUND;
    }
    
    char result[1024];
    snprintf(result, sizeof(result),
        "{"
        "\"path\": \"%s\","
        "\"size\": %lld,"
        "\"is_dir\": %s,"
        "\"is_file\": %s,"
        "\"permissions\": \"%o\","
        "\"plugin\": \"file-info\","
        "\"tool\": \"file_stat\""
        "}",
        path,
        (long long)st.st_size,
        S_ISDIR(st.st_mode) ? "true" : "false",
        S_ISREG(st.st_mode) ? "true" : "false",
        st.st_mode & 0777
    );
    
    free(path);
    *json_output = strdup(result);
    return UTA_OK;
}

/* ─── Tool: file_exists ─── */

static uta_status_t execute_file_exists(const char* json_args, char** json_output) {
    const char* path_marker = strstr(json_args, "\"path\"");
    if (!path_marker) {
        *json_output = strdup("{\"error\": \"Missing 'path' argument\"}");
        return UTA_ERR_INVALID_ARGS;
    }
    
    const char* val_start = strchr(path_marker, ':');
    if (!val_start) { *json_output = strdup("{\"error\": \"Bad JSON\"}"); return UTA_ERR_INVALID_ARGS; }
    val_start++;
    while (*val_start == ' ' || *val_start == '"') val_start++;
    const char* val_end = val_start;
    while (*val_end && *val_end != '"') val_end++;
    
    size_t path_len = val_end - val_start;
    char* path = (char*)malloc(path_len + 1);
    strncpy(path, val_start, path_len);
    path[path_len] = '\0';
    
    struct stat st;
    int exists = (stat(path, &st) == 0);
    free(path);
    
    char result[256];
    snprintf(result, sizeof(result),
        "{\"exists\": %s, \"path\": \"%.*s\"}",
        exists ? "true" : "false",
        (int)path_len, val_start
    );
    *json_output = strdup(result);
    return UTA_OK;
}

/* ─── Plugin registration ─── */

static uta_tool_t tools[] = {
    {
        "file_stat",
        "Get file information (size, type, permissions). Args: {\"path\": \"str\"}",
        execute_file_stat
    },
    {
        "file_exists",
        "Check if a file exists. Args: {\"path\": \"str\"}",
        execute_file_exists
    },
};

static uta_tool_t* tool_ptrs[] = { &tools[0], &tools[1], NULL };

const char* uta_plugin_abi_version(void) { return "1"; }

uta_plugin_info_t PLUGIN_INFO = {
    .name = "file-info",
    .version = "1.0.0",
    .description = "C plugin — file system utilities (stat, exists)",
    .author = "Uta",
    .abi_version = 1,
};

uta_plugin_info_t* uta_plugin_info(void) { return &PLUGIN_INFO; }

uta_status_t uta_plugin_init(uta_context_t* ctx) { return UTA_OK; }

uta_tool_t** uta_plugin_tools(void) { return tool_ptrs; }

void uta_plugin_cleanup(void) {}
