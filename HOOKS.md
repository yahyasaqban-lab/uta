# Hook protocol (Crush-derived)

UTA's hook system follows the exit-code protocol pioneered by
[charmbracelet/crush](https://github.com/charmbracelet/crush) (MIT License).
See `THIRD_PARTY_LICENSES.md` for attribution.

## Events & exit codes

| Exit code | Meaning |
|---|---|
| `0` | Allow. `stdout` may carry a JSON verdict (see below). |
| `2` | **PreToolUse:** deny this tool call (`stderr` = reason shown to agent). PostToolUseFailure: advisory note. |
| `49` | **Halt** — stop the turn/session immediately. |
| other | Hook failure. Policy in `on_error`: `"allow"` (default) or `"deny"`. |

## Config `.uta/hooks.json`

```json
{
  "on_error": "allow",
  "hooks": [
    {"event": "PreToolUse",   "matcher": "write|edit", "command": "./hooks/lint_guard.sh"},
    {"event": "PostToolUse",  "matcher": "bash", "command": "./hooks/snapshot.sh"},
    {"event": "SessionEnd",   "matcher": "*", "command": "date >> .uta/session.log"}
  ]
}
```

- `matcher`: tool name, `*` for any, or `a|b` alternation.
- Legacy `{"pre": {...}, "post": {...}}` form still supported.

## Environment for hook scripts

`UTA_TOOL`, `UTA_PATH`, `UTA_INPUT` (tool input JSON), `UTA_RESULT` (tool output), `UTA_CWD`.

## JSON verdicts on stdout (exit 0)

```json
{"decision": "allow"}          
{"decision": "allow", "rewrite": {"p": "fixed/path.py"}}   // PreToolUse input rewrite
{"decision": "deny", "reason": "don't touch .env"}          // deny with reason
{"output": "sanitized result"}                              // PostToolUse output replace
```

## Security note

Hooks run with your full user permissions and **before** the agent's own
permission layer in v7.x — this is by design ("the agent cannot bypass
hooks"), same as Crush. Only enable hooks in repos you trust.