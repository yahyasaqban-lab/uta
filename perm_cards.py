"""Uta — permission "cards": structured approval prompts (OpenCode-derived).

Adapted from sst/opencode's permission presentation layer (MIT) — see
THIRD_PARTY_LICENSES.md. Renders each approval as a labelled card with
icon, title, risk lines, and the offending command/diff, instead of a raw
one-line prompt.

Public API:
    from perm_cards import render_card, Approval
    card = render_card(Approval(tool="bash", level="dangerous", command=cmd,
                                reason=..., file=...))
    print(card)   # pretty, ANSI-aware block for terminal display
"""

from __future__ import annotations

ICONS = {
    "safe": "🟢",
    "medium": "🟡",
    "dangerous": "🔴",
}
TOOL_TAGS = {
    "bash": "🖥  shell",
    "write": "✍️  write file",
    "edit": "📝 edit file",
    "read": "📖 read file",
    "git": "🌿 git",
    "web": "🌐 network",
}

RISK_LINES = {
    "safe": ["No side effects expected."],
    "medium": ["Modifies local files or settings."],
    "dangerous": ["Needs approval: may modify system, install, or use network."],
}

_ANSI_RESET = "\033[0m"
_ANSI_DIM = "\033[2m"
_ANSI_BOLD = "\033[1m"
_ANSI_RED = "\033[31m"
_ANSI_YELLOW = "\033[33m"
_ANSI_GREEN = "\033[32m"
_LEVEL_COLOR = {"safe": _ANSI_GREEN, "medium": _ANSI_YELLOW, "dangerous": _ANSI_RED}


class Approval:
    """One approval request,Render-ready."""

    def __init__(self, tool: str = "bash", level: str = "medium",
                 command: str = "", reason: str = "", file: str | None = None):
        self.tool = tool
        self.level = level if level in ICONS else "medium"
        self.command = command
        self.reason = reason
        self.file = file

    @property
    def title(self) -> str:
        tag = TOOL_TAGS.get(self.tool, self.tool)
        label = "review" if self.level == "dangerous" else self.level
        return f"{tag} · {label}"

    @property
    def icon(self) -> str:
        return ICONS[self.level]


def _colorize(text: str, level: str) -> str:
    if not sys_stdout_is_tty():
        return text  # keep pipes/logs clean
    c = _LEVEL_COLOR.get(level, "")
    return f"{c}{text}{_ANSI_RESET}" if c else text


def sys_stdout_is_tty() -> bool:
    import sys
    return bool(getattr(sys.stdout, "isatty", lambda: False)())


def render_card(a: Approval) -> str:
    """Return a multi-line card string for terminal display."""
    bar = "─" * 56
    lines = [
        _colorize(f"┌{bar}┐", a.level),
        _colorize(f"│ {a.icon} APPROVAL · {a.title:<38}│", a.level),
        _colorize(f"├{bar}┤", a.level),
    ]
    # risk lines
    for r in RISK_LINES.get(a.level, []):
        lines.append(f"│  • {r:<51}│")
    # target
    if a.file:
        lines.append(f"│  file:  {a.file[:47]:<47}│")
    if a.command:
        cmd = a.command.replace("\n", " ")
        lines.append(f"│  cmd:   {cmd[:47]:<47}│")
        if len(a.command) > 47:
            lines.append(f"│        {a.command[47:94]:<47}│")
    if a.reason:
        lines.append(_colorize(f"│  why:   {a.reason[:47]:<47}│", a.level))
    lines.append(_colorize(f"└{bar}┘", a.level))
    lines.append("  [y] yes  [A] always this  [!] auto-approve all  [n] no  [N] never this")
    return "\n".join(lines)


def prompt(a: Approval, stdin=None) -> str:
    """Render card then read a decision. Returns one of:
    'allow' | 'always' | 'auto' | 'deny' | 'deny_always' | 'skip'."""
    import sys
    print(render_card(a))
    reader = stdin or sys.stdin
    try:
        c = input("  → ").strip().lower()
    except EOFError:
        return "skip"
    return {
        "": "allow", "y": "allow", "a": "allow", "A": "always", "!": "auto",
        "n": "deny", "d": "deny", "N": "deny_always", "D": "deny_always", "s": "skip",
    }.get(c, "skip")