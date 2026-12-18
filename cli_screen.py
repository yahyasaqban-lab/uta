"""Pinned-layout terminal screen for the interactive `uta` CLI.

Header stays at the top, the input box and status line stay at the bottom,
and everything printed in between scrolls inside a terminal scroll region
(DECSTBM). Because ordinary print() output lands in that region, existing
commands need no changes to render correctly.

Set UTA_CLASSIC=1 to fall back to the plain line-by-line prompt.
"""

from __future__ import annotations

import atexit
import codecs
import os
import select
import shutil
import signal
import sys
import unicodedata

BANNER = [
    "  ██╗   ██╗████████╗ █████╗ ",
    "  ██║   ██║╚══██╔══╝██╔══██╗",
    "  ██║   ██║   ██║   ███████║",
    "  ██║   ██║   ██║   ██╔══██║",
    "  ╚██████╔╝   ██║   ██║  ██║",
    "   ╚═════╝    ╚═╝   ╚═╝  ╚═╝",
]

CYAN, DIM, BOLD, RESET = "\x1b[1;36m", "\x1b[90m", "\x1b[1m", "\x1b[0m"
MAX_MENU = 8


def supported() -> bool:
    return (
        sys.stdin.isatty()
        and sys.stdout.isatty()
        and os.name == "posix"
        and not os.environ.get("UTA_CLASSIC")
        and os.environ.get("TERM", "") != "dumb"
    )


def _cw(ch: str) -> int:
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def _sw(s: str) -> int:
    return sum(_cw(c) for c in s)


def _fit(s: str, width: int) -> str:
    out, w = [], 0
    for c in s:
        cw = _cw(c)
        if w + cw > width:
            break
        out.append(c)
        w += cw
    return "".join(out)


class PinnedScreen:
    def __init__(self, slash_cmds: list[tuple[str, str]]):
        self.cmds = slash_cmds
        self.active = False
        self.title = ""
        self.subtitle = ""
        self.status = ""
        self.busy = False
        self.menu: list[tuple[str, str]] = []
        self.history: list[str] = []
        self._pending: list[str] = []
        self._resized = False
        self._fd = sys.stdin.fileno()
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._footer_drawn = 4

    # ── geometry ──────────────────────────────────────────────

    def _size(self) -> tuple[int, int]:
        s = shutil.get_terminal_size((80, 24))
        return max(s.lines, 8), max(s.columns, 20)

    def _header(self) -> list[str]:
        rows, _ = self._size()
        info = f"  {BOLD}Hey! I'm Uta{RESET} {DIM}{self.title}{RESET}"
        if rows >= 22:
            return [f"{CYAN}{b}{RESET}" for b in BANNER] + [info, f"  {DIM}{self.subtitle}{RESET}"]
        return [f"  {CYAN}UTA{RESET} {DIM}·{RESET} {self.title}"]

    def _footer_rows(self) -> int:
        return 4 + len(self.menu)

    def _region(self, footer: int | None = None) -> tuple[int, int]:
        rows, _ = self._size()
        top = len(self._header()) + 2  # header lines + separator
        bottom = rows - (self._footer_rows() if footer is None else footer)
        return top, max(bottom, top)

    # ── low-level output ──────────────────────────────────────

    def _w(self, s: str):
        sys.stdout.write(s)

    def _flush(self):
        sys.stdout.flush()

    # ── lifecycle ─────────────────────────────────────────────

    def start(self, title: str, subtitle: str, status: str):
        self.title, self.subtitle, self.status = title, subtitle, status
        self.active = True
        signal.signal(signal.SIGWINCH, self._on_resize)
        atexit.register(self.stop)
        self._paint_all()

    def stop(self):
        if not self.active:
            return
        self.active = False
        rows, _ = self._size()
        self.menu = []
        top_footer = rows - self._footer_drawn + 1
        self._w("\x1b[r\x1b[?2004l")
        for r in range(top_footer, rows + 1):
            self._w(f"\x1b[{r};1H\x1b[2K")
        self._w(f"\x1b[{top_footer};1H")
        self._flush()

    def _on_resize(self, *_):
        self._resized = True

    def _paint_all(self):
        """Clear and draw header, empty scroll region, footer."""
        top, bottom = self._region()
        self._w("\x1b[r\x1b[2J\x1b[H")
        self._draw_header()
        self._w(f"\x1b[{top};{bottom}r\x1b[{top};1H\x1b7")
        self._draw_footer()
        self._w("\x1b8")
        self._flush()

    def _draw_header(self):
        _, cols = self._size()
        lines = self._header()
        for i, line in enumerate(lines, 1):
            self._w(f"\x1b[{i};1H\x1b[2K{line}")
        self._w(f"\x1b[{len(lines) + 1};1H\x1b[2K{DIM}{'─' * cols}{RESET}")

    def set_title(self, title: str, status: str | None = None):
        self.title = title
        if status is not None:
            self.status = status
        if self.active:
            self._w("\x1b7")
            self._draw_header()
            self._draw_footer()
            self._w("\x1b8")
            self._flush()

    def set_busy(self, busy: bool):
        self.busy = busy
        if self.active:
            self._w("\x1b7")
            self._draw_footer()
            self._w("\x1b8")
            self._flush()

    # ── footer (menu + input box + status) ────────────────────

    def _draw_footer(self, buf: str = "", pos: int = 0, sel: int = 0) -> tuple[int, int] | None:
        rows, cols = self._size()
        first = rows - self._footer_rows() + 1
        r = first
        for i, (cmd, desc) in enumerate(self.menu):
            on = i == sel
            mark = f"{CYAN}▶{RESET}" if on else " "
            hl = "\x1b[36m" if on else DIM
            text = _fit(f"{cmd:<12} {desc}", cols - 6)
            self._w(f"\x1b[{r};1H\x1b[2K  {mark} {hl}{text}{RESET}")
            r += 1

        inner = cols - 4  # "│ " ... " │"
        self._w(f"\x1b[{r};1H\x1b[2K{DIM}╭{'─' * (cols - 2)}╮{RESET}")
        r += 1
        input_row = r
        if self.busy:
            shown = f"{DIM}● working…{RESET}"
            shown_w = _sw("● working…")
            caret_col = None
        else:
            avail = inner - 2  # "❯ "
            before = buf[:pos]
            # horizontal scroll: keep the caret visible
            while _sw(before) > avail - 1 and before:
                before = before[1:]
            start = len(buf[:pos]) - len(before)
            text = _fit(buf[start:], avail)
            shown = f"{CYAN}❯{RESET} {text}" if buf else f"{CYAN}❯{RESET} {DIM}{_fit('Type a message or / for commands', avail)}{RESET}"
            shown_w = 2 + (_sw(text) if buf else _sw(_fit('Type a message or / for commands', avail)))
            caret_col = 3 + 2 + _sw(before)
        pad = max(inner - shown_w, 0)
        self._w(f"\x1b[{r};1H\x1b[2K{DIM}│{RESET} {shown}{' ' * pad} {DIM}│{RESET}")
        r += 1
        self._w(f"\x1b[{r};1H\x1b[2K{DIM}╰{'─' * (cols - 2)}╯{RESET}")
        r += 1
        self._w(f"\x1b[{r};1H\x1b[2K  {DIM}{_fit(self.status, cols - 3)}{RESET}")
        self._footer_drawn = self._footer_rows()
        return (input_row, caret_col) if caret_col else None

    def _resize_footer(self, old: int, new: int):
        """Change the footer height while keeping the scroll region consistent."""
        if old == new:
            return
        rows, _ = self._size()
        top, _ = self._region(old)
        old_bottom = rows - old
        new_bottom = rows - new
        if new > old:
            row, col = self._output_cursor()  # consumes the saved cursor
            if row > new_bottom:
                n = row - new_bottom
                self._w(f"\x1b[{old_bottom};1H\x1b[{n}S")
                row -= n
            self._w(f"\x1b[{row};{col}H\x1b7")  # save it again
        self._w(f"\x1b[{top};{new_bottom}r")
        if new < old:
            for r in range(old_bottom + 1, new_bottom + 1):
                self._w(f"\x1b[{r};1H\x1b[2K")

    def _output_cursor(self) -> tuple[int, int]:
        """Ask the terminal where the saved output cursor is (DSR)."""
        self._w("\x1b8\x1b[6n")
        self._flush()
        resp = ""
        while True:
            r, _, _ = select.select([self._fd], [], [], 0.5)
            if not r:
                break
            resp += self._decoder.decode(os.read(self._fd, 64))
            i = resp.find("\x1b[")
            j = resp.find("R", i + 2) if i >= 0 else -1
            if i >= 0 and j > i:
                body = resp[i + 2:j]
                self._pending.extend(resp[:i] + resp[j + 1:])
                try:
                    a, b = body.split(";")
                    return int(a), int(b)
                except ValueError:
                    break
        self._pending.extend(resp)
        _, bottom = self._region(self._footer_drawn)
        return bottom, 1

    # ── input ─────────────────────────────────────────────────

    def _getch(self, timeout: float | None = None) -> str | None:
        if self._pending:
            return self._pending.pop(0)
        while True:
            r, _, _ = select.select([self._fd], [], [], timeout)
            if not r:
                return None
            s = self._decoder.decode(os.read(self._fd, 1024))
            if s:
                self._pending.extend(s)
                return self._pending.pop(0)

    def _matches(self, buf: str) -> list[tuple[str, str]]:
        if buf.startswith("/") and " " not in buf:
            return [c for c in self.cmds if c[0].startswith(buf.lower())][:MAX_MENU]
        return []

    def read(self) -> str:
        import termios, tty

        old_attrs = termios.tcgetattr(self._fd)
        buf, pos, sel = "", 0, 0
        hist_i = len(self.history)
        self.busy = False
        try:
            tty.setraw(self._fd)
            self._w("\x1b[?2004h")
            self._w("\x1b7")  # save output cursor

            def render():
                nonlocal sel
                new_menu = self._matches(buf)
                if new_menu:
                    sel %= len(new_menu)
                old_h = self._footer_rows()
                self.menu = new_menu
                self._resize_footer(old_h, self._footer_rows())
                caret = self._draw_footer(buf, pos, sel)
                if caret:
                    self._w(f"\x1b[{caret[0]};{caret[1]}H")
                self._flush()

            render()
            while True:
                ch = self._getch(0.2)
                if self._resized:
                    self._resized = False
                    self.menu = []
                    self._paint_all()
                    self._w("\x1b7")
                    render()
                    continue
                if ch is None:
                    continue

                if ch in ("\r", "\n"):
                    if self.menu and buf not in [m[0].strip() for m in self.menu]:
                        buf = self.menu[sel][0]
                        pos = len(buf)
                        if buf.endswith(" "):
                            render()
                            continue
                    break
                elif ch == "\x03":
                    if buf:
                        buf, pos = "", 0
                    else:
                        raise KeyboardInterrupt
                elif ch == "\x04" and not buf:
                    raise EOFError
                elif ch in ("\x7f", "\b"):
                    if pos:
                        buf = buf[:pos - 1] + buf[pos:]
                        pos -= 1
                        sel = 0
                elif ch == "\x01":
                    pos = 0
                elif ch == "\x05":
                    pos = len(buf)
                elif ch == "\x15":
                    buf, pos = buf[pos:], 0
                elif ch == "\x0b":
                    buf = buf[:pos]
                elif ch == "\t":
                    if self.menu:
                        buf = self.menu[sel][0]
                        pos = len(buf)
                        sel = 0
                elif ch == "\x1b":
                    seq = self._read_escape()
                    if seq == "paste":
                        text = self._read_paste().replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
                        buf = buf[:pos] + text + buf[pos:]
                        pos += len(text)
                    elif seq in ("A", "B"):
                        if self.menu:
                            sel = (sel + (-1 if seq == "A" else 1)) % len(self.menu)
                        elif self.history:
                            hist_i = max(0, hist_i - 1) if seq == "A" else min(len(self.history), hist_i + 1)
                            buf = self.history[hist_i] if hist_i < len(self.history) else ""
                            pos = len(buf)
                    elif seq == "C":
                        pos = min(len(buf), pos + 1)
                    elif seq == "D":
                        pos = max(0, pos - 1)
                    elif seq == "H":
                        pos = 0
                    elif seq == "F":
                        pos = len(buf)
                    elif seq == "3~" and pos < len(buf):
                        buf = buf[:pos] + buf[pos + 1:]
                    elif seq == "esc" and self.menu:
                        buf, pos = "", 0
                elif ch >= " ":
                    buf = buf[:pos] + ch + buf[pos:]
                    pos += 1
                    sel = 0
                render()

            # submit: close the menu, echo the line into the output area
            old_h = self._footer_rows()
            self.menu = []
            self._resize_footer(old_h, self._footer_rows())
            self.busy = True
            self._draw_footer()
            self._w("\x1b8")
            self._w(f"\r\n{CYAN}❯{RESET} {buf}\r\n")
            self._flush()
            if buf.strip() and (not self.history or self.history[-1] != buf):
                self.history.append(buf)
            return buf
        finally:
            self._w("\x1b[?2004l")
            self._flush()
            termios.tcsetattr(self._fd, termios.TCSADRAIN, old_attrs)

    def _read_escape(self) -> str:
        c = self._getch(0.05)
        if c is None:
            return "esc"
        if c not in "[O":
            return "alt"
        seq = ""
        while True:
            d = self._getch(0.05)
            if d is None:
                return seq
            seq += d
            if d.isalpha() or d == "~":
                break
        if seq == "200~":
            return "paste"
        if seq in ("1~", "7~"):
            return "H"
        if seq in ("4~", "8~"):
            return "F"
        return seq[-1] if seq[-1].isalpha() else seq

    def _read_paste(self) -> str:
        text = ""
        while True:
            c = self._getch(1.0)
            if c is None:
                return text
            text += c
            if text.endswith("\x1b[201~"):
                return text[:-6]
