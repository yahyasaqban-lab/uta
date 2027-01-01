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
import queue
import re
import select
import shutil
import signal
import sys
import threading
import time
import unicodedata

import arabic_terminal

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
PICK_ROWS = 12
MAX_LOG_LINES = 5000

_CSI = re.compile(r"\x1b\[([0-9;?]*)([ -/]*)([@-~])")
_OSC = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_SGR = re.compile(r"\x1b\[[0-9;]*m")


def supported() -> bool:
    return (
        sys.stdin.isatty()
        and sys.stdout.isatty()
        and os.name == "posix"
        and not os.environ.get("UTA_CLASSIC")
        and os.environ.get("TERM", "") != "dumb"
    )


def _cw(ch: str) -> int:
    cp = ord(ch)
    if unicodedata.combining(ch) or 0xFE00 <= cp <= 0xFE0F:
        return 0
    if unicodedata.category(ch) in ("Mn", "Me", "Cf"):
        return 0
    if (
        unicodedata.east_asian_width(ch) in ("W", "F")
        or 0x1F300 <= cp <= 0x1FAFF
        or 0x23E9 <= cp <= 0x23FA
        or cp in (0x26A0, 0x26A1)
    ):
        return 2
    return 1


# ── animated "working" status ─────────────────────────────
# Lunar-phase spinner (one phase per frame, 4 frames/s) and a verb that changes
# every 3 s, each verb in its own 256-colour shade. Arabic verbs are used when the
# last prompt was Arabic; UTA_STATUS_LANG=ar|en forces one. NO_COLOR disables colour.
MOON_PHASES = ("🌑", "🌒", "🌓", "🌔", "🌕", "🌖", "🌗", "🌘")
STATUS_VERBS = {
    "en": (("Kindling", 208), ("Breathing", 44), ("Forging", 202),
           ("Scouting", 114), ("Crafting", 141), ("Verifying", 75)),
    "ar": (("يكتب", 75), ("يتدبّر", 141), ("يستنتج", 44), ("يبني", 208), ("يتحقق", 114)),
}
SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
STATUS_FPS = 4
TICK_FPS = 10
VERB_SECONDS = 3
_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")


def _status_lang(text: str) -> str:
    forced = os.environ.get("UTA_STATUS_LANG", "").strip().lower()
    if forced in STATUS_VERBS:
        return forced
    return "ar" if _ARABIC_RE.search(text or "") else "en"


def _status_parts(elapsed_f: float, lang: str) -> tuple[str, str, int]:
    """Return (moon glyph, verb, 256-colour code) for `elapsed_f` seconds of work."""
    verbs = STATUS_VERBS.get(lang) or STATUS_VERBS["en"]
    glyph = MOON_PHASES[int(elapsed_f * STATUS_FPS) % len(MOON_PHASES)]
    verb, color = verbs[int(elapsed_f // VERB_SECONDS) % len(verbs)]
    return glyph, verb, color


def _paint_verb(verb: str, color: int, frame: int, arabic_fix: bool = False) -> str:
    """Colour the verb; Latin verbs get a bright letter sweeping across them.
    Arabic stays one colour run so terminals keep its letters joined."""
    is_ar = bool(_ARABIC_RE.search(verb))
    disp = arabic_terminal.format_inline(verb, base_dir="rtl") if (arabic_fix and is_ar) else verb
    if os.environ.get("NO_COLOR"):
        return f"{DIM}…{disp}{RESET}" if (arabic_fix and is_ar) else f"{DIM}{disp}…{RESET}"
    base = f"\x1b[38;5;{color}m"
    if is_ar:
        return f"{base}…{disp}{RESET}" if arabic_fix else f"{base}{disp}…{RESET}"
    hot = frame % (len(verb) + 4)  # a short pause after each sweep
    out = []
    for i, ch in enumerate(verb):
        out.append(f"\x1b[1;97m{ch}{RESET}{base}" if i == hot else ch)
    return f"{base}{''.join(out)}…{RESET}"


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


def _wrap(line: str, width: int) -> list[str]:
    """Split a line (which may hold SGR colour codes) into rows of `width` cells."""
    rows, cur, w, sgr = [], "", 0, ""
    i = 0
    while i < len(line):
        m = _SGR.match(line, i)
        if m:
            code = m.group(0)
            cur += code
            sgr = "" if code in ("\x1b[0m", "\x1b[m") else sgr + code
            i = m.end()
            continue
        c = line[i]
        cw = _cw(c)
        if w + cw > width:
            rows.append(cur + RESET)
            cur, w = sgr, 0
        cur += c
        w += cw
        i += 1
    rows.append(cur + (RESET if sgr else ""))
    return rows


class _Tee:
    """Stands in for sys.stdout: passes text through and records it for scrollback."""

    def __init__(self, screen: "PinnedScreen", real):
        self._screen = screen
        self._real = real

    def write(self, s):
        with self._screen._lock:  # never interleave with a footer redraw from the key thread
            self._screen._check_resize()
            if self._screen._has_ephemeral() or (
                self._screen.arabic_fix and (
                    arabic_terminal.has_arabic(self._screen._partial)
                    or arabic_terminal.has_arabic(s)
                )
            ):
                self._screen._log_feed(s)
                if self._screen.scroll == 0:
                    self._screen._render_view()
                    self._screen._flush()
                return len(s)
            self._screen._log_feed(s)
            return self._real.write(s)

    def flush(self):
        return self._real.flush()

    def __getattr__(self, name):
        return getattr(self._real, name)


class PinnedScreen:
    def __init__(
        self,
        slash_cmds: list[tuple[str, str]],
        arabic_fix: bool | None = None,
        arabic_align: bool | None = None,
    ):
        self.cmds = slash_cmds
        self.active = False
        self.title = ""
        self.subtitle = ""
        self.status = ""
        self._status_provider = None
        self.busy = False
        self.activity = ""
        self.activity_detail = ""
        self._activity_start: float = 0.0
        self.arabic_fix = arabic_terminal.needs_arabic_fix() if arabic_fix is None else bool(arabic_fix)
        self.arabic_align = arabic_terminal.arabic_align_enabled() if arabic_align is None else bool(arabic_align)
        self.menu: list[tuple[str, str]] = []
        self.history: list[str] = []
        self._pending: list[str] = []
        self._resized = False
        self._last_size: tuple[int, int] = (0, 0)
        self._fd = sys.stdin.fileno()
        self._decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        self._footer_drawn = 4
        self._real = sys.stdout
        self._log: list[str] = []
        self._partial = ""
        self.scroll = 0  # rows scrolled up from the live bottom
        # footer presentation (the model picker changes these while it is open)
        self._prompt = "❯"
        self._placeholder = "Type a message or / for commands"
        self._menu_w = 12
        self._note: str | None = None
        # typing while the agent works: kept out of the output, shown in the input box
        self._lock = threading.RLock()
        self._ahead = ""            # what is typed so far
        self._queued: list[str] = []  # lines sent with Enter while busy, run next
        self._worker: threading.Thread | None = None
        self._stop_keys: threading.Event | None = None
        self._work_attrs = None
        self._work_start: float = 0.0
        self._status_lang = _status_lang("")
        self._keyq: queue.Queue | None = None  # set while an approval waits for one key
        self._asking: str | None = None

    def set_arabic(self, enabled: bool, align: bool | None = None):
        """Toggle Termux/terminal Arabic shaping + BiDi and immediately repaint transcript."""
        self.arabic_fix = bool(enabled)
        if align is not None:
            self.arabic_align = bool(align)
        if self.active:
            with self._lock:
                if getattr(self._real, "isatty", lambda: False)():
                    self._w(
                        arabic_terminal.DECSET_BIDI_DISABLE
                        if self.arabic_fix
                        else arabic_terminal.DECSET_BIDI_ENABLE
                    )
                self._paint_all()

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
        self._real.write(s)

    def _flush(self):
        self._real.flush()

    # ── transcript (for PgUp scrollback and repaint on resize) ─

    def _log_feed(self, s: str):
        s = _OSC.sub("", s)
        i = 0
        while i < len(s):
            c = s[i]
            if c == "\x1b":
                m = _CSI.match(s, i)
                if not m:
                    i += 2
                    continue
                params, _, final = m.groups()
                if final == "m":
                    self._partial += m.group(0)
                elif final == "A":  # cursor up: the caller is about to redraw those lines
                    n = int(params) if params.isdigit() else 1
                    del self._log[max(0, len(self._log) - n):]
                    self._partial = ""
                elif final == "K" and params == "2":
                    self._partial = ""
                i = m.end()
                continue
            if c == "\n":
                self._log.append(self._partial)
                self._partial = ""
            elif c == "\r":
                if s[i + 1:i + 2] != "\n":
                    self._partial = ""
            elif c == "\b":
                self._partial = self._partial[:-1]
            elif c >= " " or c == "\t":
                self._partial += "    " if c == "\t" else c
            i += 1
        if len(self._log) > MAX_LOG_LINES:
            del self._log[: len(self._log) - MAX_LOG_LINES]

    def _has_ephemeral(self) -> bool:
        return bool(self.busy and self.activity)

    def _rows(self) -> list[str]:
        _, cols = self._size()
        out: list[str] = []
        for line in self._log:
            if self.arabic_fix and arabic_terminal.has_arabic(line):
                out.extend(arabic_terminal.format_rows(line, cols, align_rtl=self.arabic_align))
            else:
                out.extend(_wrap(line, cols))
        if self.arabic_fix and arabic_terminal.has_arabic(self._partial):
            out.extend(arabic_terminal.format_rows(self._partial, cols, align_rtl=self.arabic_align))
        else:
            out.extend(_wrap(self._partial, cols))  # last row = where the cursor is
        if self._has_ephemeral():
            spin = SPINNER_FRAMES[int(time.time() * TICK_FPS) % len(SPINNER_FRAMES)]
            step_el = max(0.0, time.monotonic() - (self._activity_start or time.monotonic()))
            shown_act = (
                arabic_terminal.format_inline(self.activity)
                if (self.arabic_fix and arabic_terminal.has_arabic(self.activity))
                else self.activity
            )
            eph1 = f"  {CYAN}{spin}{RESET} {shown_act} {DIM}({step_el:.1f}s){RESET}"
            out.extend(_wrap(eph1, cols))
            if self.activity_detail:
                det_txt = _fit(self.activity_detail, max(cols - 8, 12))
                shown_det = (
                    arabic_terminal.format_inline(det_txt)
                    if (self.arabic_fix and arabic_terminal.has_arabic(det_txt))
                    else det_txt
                )
                eph2 = f"    {DIM}└─ {shown_det}{RESET}"
                out.extend(_wrap(eph2, cols))
        return out

    def _render_view(self):
        """Draw the scroll region from the transcript at the current scroll offset."""
        top, bottom = self._region()
        h = bottom - top + 1
        rows = self._rows()
        self.scroll = max(0, min(self.scroll, len(rows) - h))
        end = len(rows) - self.scroll
        view = rows[max(0, end - h):end]
        buf = ["\x1b[?7l"]
        for k in range(h):
            buf.append(f"\x1b[{top + k};1H\x1b[2K")
            if k < len(view):
                buf.append(view[k] + RESET)
        buf.append("\x1b[?7h")
        if self.scroll == 0:
            last_row = top + len(view) - 1
            col = min(_sw(_SGR.sub("", view[-1])) + 1, self._size()[1]) if view else 1
            buf.append(f"\x1b[{max(last_row, top)};{col}H\x1b7")
        self._w("".join(buf))

    def _scroll_by(self, delta: int):
        self.scroll = max(0, self.scroll + delta)
        self._render_view()

    # ── lifecycle ─────────────────────────────────────────────

    def start(self, title: str, subtitle: str, status: str):
        self.title, self.subtitle, self.status = title, subtitle, status
        self.active = True
        self._real = sys.stdout
        if self.arabic_fix and getattr(self._real, "isatty", lambda: False)():
            self._w(arabic_terminal.DECSET_BIDI_DISABLE)
        sys.stdout = _Tee(self, self._real)
        signal.signal(signal.SIGWINCH, self._on_resize)
        atexit.register(self.stop)
        self._paint_all()

    def stop(self):
        if not self.active:
            return
        self.active = False
        if isinstance(sys.stdout, _Tee):
            sys.stdout = self._real
        if self.scroll:
            self.scroll = 0
            self._render_view()
        rows, _ = self._size()
        self.menu = []
        top_footer = rows - self._footer_drawn + 1
        self._w("\x1b[r\x1b[?2004l")
        if self.arabic_fix and getattr(self._real, "isatty", lambda: False)():
            self._w(arabic_terminal.DECSET_BIDI_ENABLE)
        for r in range(top_footer, rows + 1):
            self._w(f"\x1b[{r};1H\x1b[2K")
        self._w(f"\x1b[{top_footer};1H")
        self._flush()

    def _on_resize(self, *_):
        self._resized = True

    def _check_resize(self) -> bool:
        if not self.active:
            return False
        if self._resized or self._size() != self._last_size:
            self._resized = False
            self._paint_all()
            return True
        return False

    def _paint_all(self):
        """Clear and draw header, conversation (from the transcript), footer."""
        self._last_size = self._size()
        self._resized = False
        top, bottom = self._region()
        self._w("\x1b[r\x1b[2J\x1b[H")
        self._draw_header()
        self._w(f"\x1b[{top};{bottom}r")
        self.scroll = 0
        self._render_view()
        self._draw_footer()
        self._w("\x1b8")
        self._flush()

    def _draw_header(self):
        _, cols = self._size()
        lines = self._header()
        self._w("\x1b[?7l")
        for i, line in enumerate(lines, 1):
            self._w(f"\x1b[{i};1H\x1b[2K{line}")
        self._w(f"\x1b[{len(lines) + 1};1H\x1b[2K{DIM}{'─' * cols}{RESET}")
        self._w("\x1b[?7h")

    def set_title(self, title: str, status: str | None = None):
        self.title = title
        if status is not None:
            self.status = status
        if self.active:
            with self._lock:
                if self._check_resize():
                    return
                self._w("\x1b7")
                self._draw_header()
                self._draw_footer()
                self._w("\x1b8")
                self._flush()

    def set_status_provider(self, fn):
        """Register a fast, non-blocking callable returning the live footer status line."""
        self._status_provider = fn

    def set_busy(self, busy: bool):
        self.busy = busy
        self._redraw_footer()

    def set_activity(self, text: str, detail: str = "", reset_timer: bool = False):
        clean_text = " ".join((text or "").split())
        clean_detail = " ".join((detail or "").split())
        if not clean_text:
            self.activity = ""
            self.activity_detail = ""
            self._activity_start = 0.0
        else:
            if reset_timer or not self.activity or clean_text != self.activity:
                self._activity_start = time.monotonic()
            self.activity = clean_text
            self.activity_detail = clean_detail
        if self.active:
            with self._lock:
                if self._check_resize():
                    return
                if self.scroll == 0:
                    self._render_view()
                self._draw_footer()
                self._w("\x1b8")
                self._flush()

    def _redraw_footer(self):
        if self.active:
            with self._lock:
                if self._check_resize():
                    return
                self._w("\x1b7")
                self._draw_footer()
                self._w("\x1b8")
                self._flush()

    # ── typing while the agent works ──────────────────────────

    def begin_work(self):
        """Agent starts: stop the terminal echoing keys into the output, and
        collect them in the input box instead. Ctrl+C still interrupts."""
        if not self.active or self._worker:
            return
        try:
            import termios
        except ImportError:
            from win_compat import termios
        self.busy = True
        self._work_start = time.time()
        try:
            self._work_attrs = termios.tcgetattr(self._fd)
            quiet = termios.tcgetattr(self._fd)
            quiet[3] &= ~(termios.ECHO | termios.ICANON)  # ISIG stays on
            quiet[6][termios.VMIN], quiet[6][termios.VTIME] = 1, 0
            termios.tcsetattr(self._fd, termios.TCSANOW, quiet)
        except termios.error:
            self._work_attrs = None
        self._stop_keys = threading.Event()
        self._worker = threading.Thread(target=self._key_loop, args=(self._stop_keys,), daemon=True)
        self._worker.start()
        self._redraw_footer()

    def end_work(self):
        had_eph = bool(self.activity or self.activity_detail)
        self.activity = ""
        self.activity_detail = ""
        self._activity_start = 0.0
        if not self._worker:
            if self.active and had_eph:
                with self._lock:
                    if not self._check_resize():
                        if self.scroll == 0:
                            self._render_view()
                        self._draw_footer()
                        self._w("\x1b8")
                        self._flush()
            return
        try:
            import termios
        except ImportError:
            from win_compat import termios
        self._stop_keys.set()
        self._worker.join(1.0)
        self._worker = None
        if self._work_attrs is not None:
            try:
                termios.tcsetattr(self._fd, termios.TCSANOW, self._work_attrs)
            except termios.error:
                pass
        self._work_attrs = None
        if self.active and had_eph:
            with self._lock:
                if not self._check_resize():
                    if self.scroll == 0:
                        self._render_view()
                    self._draw_footer()
                    self._w("\x1b8")
                    self._flush()

    def _key_loop(self, stop: threading.Event):
        esc = ""  # partial escape sequence
        last_tick = int(time.monotonic() * TICK_FPS)
        while not stop.is_set():
            try:
                if self._resized or self._size() != self._last_size:
                    with self._lock:
                        self._check_resize()
                r, _, _ = select.select([self._fd], [], [], 0.05)
                if not r:
                    now_tick = int(time.monotonic() * TICK_FPS)
                    if now_tick != last_tick:
                        last_tick = now_tick
                        if self._has_ephemeral() and self.scroll == 0:
                            with self._lock:
                                if not self._check_resize():
                                    self._render_view()
                                    self._draw_footer()
                                    self._w("\x1b8")
                                    self._flush()
                        else:
                            self._redraw_footer()
                    continue
                data = os.read(self._fd, 1024)
            except (OSError, ValueError):
                return
            text = self._decoder.decode(data)
            for i, ch in enumerate(text):
                if esc:
                    esc += ch
                    if len(esc) == 2 and ch not in "[O":
                        esc = ""  # Alt+key: drop it
                    elif len(esc) > 2 and "@" <= ch <= "~":
                        esc = ""  # end of an arrow/function key: drop it
                    continue
                if ch == "\x1b":
                    if i == len(text) - 1:  # a lone Esc
                        self._key(ch)
                    else:
                        esc = ch
                    continue
                self._key(ch)
            self._redraw_footer()

    def _key(self, ch: str):
        if self._keyq is not None:
            self._keyq.put(ch)
            return
        if ch == "\x1b":
            signal.raise_signal(signal.SIGINT)
            return
        if ch in ("\r", "\n"):
            cmd = self._ahead.strip().lower()
            if cmd in ("/abort", "/stop"):
                self._ahead = ""
                signal.raise_signal(signal.SIGINT)
                return
            if self._ahead.strip():
                self._queued.append(self._ahead)
            self._ahead = ""
        elif ch in ("\x7f", "\b"):
            self._ahead = self._ahead[:-1]
        elif ch == "\x15":
            self._ahead = ""
        elif ch >= " ":
            self._ahead += ch

    def ask_key(self, question: str) -> str:
        """Wait for one key (used by approval prompts). Returns the key, "esc" for Esc."""
        self._asking = question
        self._redraw_footer()
        try:
            if self._worker:
                q = self._keyq = queue.Queue()
                while True:
                    try:
                        ch = q.get(timeout=0.2)
                        break
                    except queue.Empty:
                        continue
            else:
                try:
                    import termios, tty
                except ImportError:
                    from win_compat import termios, tty
                old = termios.tcgetattr(self._fd)
                try:
                    tty.setcbreak(self._fd)
                    ch = self._getch()
                finally:
                    termios.tcsetattr(self._fd, termios.TCSADRAIN, old)
            return "esc" if ch == "\x1b" else ch
        finally:
            self._keyq = None
            self._asking = None
            self._redraw_footer()

    # ── footer (menu + input box + status) ────────────────────

    def _draw_footer(self, buf: str = "", pos: int = 0, sel: int = 0) -> tuple[int, int] | None:
        rows, cols = self._size()
        first = rows - self._footer_rows() + 1
        r = first
        self._w("\x1b[?7l")
        for i, (cmd, desc) in enumerate(self.menu):
            on = i == sel
            mark = f"{CYAN}▶{RESET}" if on else " "
            hl = "\x1b[36m" if on else DIM
            left = _fit(cmd, self._menu_w)
            right = _fit(desc, max(cols - 8 - self._menu_w, 0))
            text = f"{hl}{left}{' ' * (self._menu_w - _sw(left))}{RESET} {DIM}{right}"
            self._w(f"\x1b[{r};1H\x1b[2K  {mark} {text}{RESET}")
            r += 1

        inner = cols - 4  # "│ " ... " │"
        self._w(f"\x1b[{r};1H\x1b[2K{DIM}╭{'─' * (cols - 2)}╮{RESET}")
        r += 1
        input_row = r
        if self._asking:
            q = _fit(self._asking, inner)
            shown = f"\x1b[33m{q}{RESET}"
            shown_w = _sw(q)
            caret_col = None
        elif self.busy:
            elapsed_f = (time.time() - self._work_start) if self._work_start else 0.0
            elapsed = int(elapsed_f)
            glyph, verb, color = _status_parts(elapsed_f, self._status_lang)
            disp_verb = (
                arabic_terminal.format_inline(verb, base_dir="rtl")
                if (self.arabic_fix and arabic_terminal.has_arabic(verb))
                else verb
            )
            tail = f" ({elapsed}s" + (f" · {len(self._queued)} queued" if self._queued else "") + ")"
            label = f"{glyph} {disp_verb}…{tail}"  # plain text, used for width maths
            painted = f"{glyph} {_paint_verb(verb, color, int(elapsed_f * STATUS_FPS), arabic_fix=self.arabic_fix)}{DIM}{tail}{RESET}"
            if self._ahead:
                room = inner - _sw(label) - 4
                typed = self._ahead
                while _sw(typed) > room and typed:
                    typed = typed[1:]  # keep the end of what is typed in view
                shown_typed = (
                    arabic_terminal.format_inline(typed)
                    if (self.arabic_fix and arabic_terminal.has_arabic(typed))
                    else typed
                )
                shown = f"{painted}  {CYAN}❯{RESET} {shown_typed}"
                shown_w = _sw(label) + 4 + _sw(shown_typed)
            elif self.activity:
                step_el = int(max(0.0, time.monotonic() - (self._activity_start or time.monotonic())))
                queue_s = f" · {len(self._queued)} queued" if self._queued else ""
                timer_txt = f" ({step_el}s{queue_s})"
                abort_txt = " · Esc abort"
                lead_txt = f"{glyph} "
                raw_act = f"{self.activity}: {self.activity_detail}" if self.activity_detail else self.activity
                # Prefer full activity text + timer, adding Esc abort hint when room permits
                avail_with_abort = inner - _sw(lead_txt) - _sw(timer_txt) - _sw(abort_txt)
                avail_no_abort = inner - _sw(lead_txt) - _sw(timer_txt)
                if avail_with_abort >= 14:
                    act_txt = _fit(raw_act, avail_with_abort)
                    hint_tail = abort_txt
                else:
                    act_txt = _fit(raw_act, max(avail_no_abort, 0))
                    hint_tail = ""
                if act_txt:
                    shown_act = (
                        arabic_terminal.format_inline(act_txt)
                        if (self.arabic_fix and arabic_terminal.has_arabic(act_txt))
                        else act_txt
                    )
                    shown = f"{lead_txt}{CYAN}{shown_act}{RESET}{DIM}{timer_txt}{hint_tail}{RESET}"
                    shown_w = _sw(lead_txt) + _sw(shown_act) + _sw(timer_txt) + _sw(hint_tail)
                else:
                    shown = f"{lead_txt}{DIM}{timer_txt.strip()}{RESET}"
                    shown_w = _sw(lead_txt) + _sw(timer_txt.strip())
            else:
                hint_txt = "  (Esc/Ctrl+C abort · Enter queues)"
                hint = hint_txt if inner >= _sw(label) + _sw(hint_txt) else ""
                shown = f"{painted}{DIM}{hint}{RESET}"
                shown_w = _sw(label) + _sw(hint)
                if shown_w > inner:
                    clipped = _fit(label + hint, inner)
                    shown = f"{DIM}{clipped}{RESET}"
                    shown_w = _sw(clipped)
            caret_col = None
        else:
            pw = _sw(self._prompt) + 1
            avail = inner - pw
            hint = _fit(self._placeholder, avail)
            if buf and self.arabic_fix and arabic_terminal.has_arabic(buf):
                text, caret_off = arabic_terminal.format_input_line(buf, pos, avail)
                shown = f"{CYAN}{self._prompt}{RESET} " + text
                shown_w = pw + _sw(text)
                caret_col = 3 + pw + caret_off
            else:
                before = buf[:pos]
                # horizontal scroll: keep the caret visible
                while _sw(before) > avail - 1 and before:
                    before = before[1:]
                start = len(buf[:pos]) - len(before)
                text = _fit(buf[start:], avail)
                shown = f"{CYAN}{self._prompt}{RESET} " + (text if buf else f"{DIM}{hint}{RESET}")
                shown_w = pw + (_sw(text) if buf else _sw(hint))
                caret_col = 3 + pw + _sw(before)
        pad = max(inner - shown_w, 0)
        self._w(f"\x1b[{r};1H\x1b[2K{DIM}│{RESET} {shown}{' ' * pad} {DIM}│{RESET}")
        r += 1
        self._w(f"\x1b[{r};1H\x1b[2K{DIM}╰{'─' * (cols - 2)}╯{RESET}")
        r += 1
        if self._note:
            self._w(f"\x1b[{r};1H\x1b[2K  \x1b[36m{_fit(self._note, cols - 3)}{RESET}")
        elif self.scroll:
            note = f"↑ {self.scroll} lines up · PgUp/PgDn scroll · Esc or End to jump back"
            self._w(f"\x1b[{r};1H\x1b[2K  \x1b[33m{_fit(note, cols - 3)}{RESET}")
        else:
            status_txt = self.status
            if self._status_provider is not None:
                try:
                    live = self._status_provider()
                    if live:
                        status_txt = live
                except Exception:
                    pass
            self._w(f"\x1b[{r};1H\x1b[2K  {DIM}{_fit(status_txt, cols - 3)}{RESET}")
        self._w("\x1b[?7h")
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
                self._w(f"\x1b[{old_bottom};1H" + "\n" * n)  # LF at the margin scrolls; works everywhere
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
        try:
            import termios, tty
        except ImportError:
            from win_compat import termios, tty

        self.end_work()
        old_attrs = termios.tcgetattr(self._fd)
        queued = self._queued.pop(0) if self._queued else None
        buf = queued if queued is not None else self._ahead
        if queued is None:
            self._ahead = ""
        pos, sel = len(buf), 0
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
            while queued is None:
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
                if self.scroll and ch != "\x1b":
                    self._scroll_by(-self.scroll)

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
                elif ch == "\x10":  # Ctrl+P: model picker
                    buf, pos = "/model", 6
                    break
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
                    page = max(1, self._region()[1] - self._region()[0])
                    if seq in ("5~", "6~", "shift-A", "shift-B"):
                        step = {"5~": page, "6~": -page, "shift-A": 3, "shift-B": -3}[seq]
                        self._scroll_by(step)
                        render()
                        continue
                    if self.scroll and seq in ("esc", "F"):
                        self._scroll_by(-self.scroll)
                        render()
                        continue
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

            # submit: back to the live view, close the menu, echo the line
            if self._resized or self._size() != self._last_size:
                self._resized = False
                self.menu = []
                self._paint_all()
                self._w("\x1b7")
            if self.scroll:
                self._scroll_by(-self.scroll)
            old_h = self._footer_rows()
            self.menu = []
            self._resize_footer(old_h, self._footer_rows())
            self.busy = True
            self.activity = ""
            self._work_start = time.time()
            self._status_lang = _status_lang(buf)
            self._draw_footer()
            self._w("\x1b8")
            if self.arabic_fix and arabic_terminal.has_arabic(buf):
                self._log_feed(f"\n{CYAN}❯{RESET} {buf}\n")
                self._render_view()
            else:
                self._w(f"\r\n{CYAN}❯{RESET} {buf}\r\n")
                self._log_feed(f"\n{CYAN}❯{RESET} {buf}\n")
            self._flush()
            if buf.strip() and (not self.history or self.history[-1] != buf):
                self.history.append(buf)
            return buf
        finally:
            self._w("\x1b[?2004l")
            self._flush()
            termios.tcsetattr(self._fd, termios.TCSADRAIN, old_attrs)

    def pick(self, title: str, options: list[tuple], current: int = 0,
             placeholder: str = "type to filter", initial: str = ""):
        """Filterable list shown above the input box.

        options: (value, label, detail). Returns the chosen value, or None.
        Typing filters on label + detail; every word must match.
        """
        try:
            import termios, tty
        except ImportError:
            from win_compat import termios, tty

        if not options:
            return None
        old_attrs = termios.tcgetattr(self._fd)
        saved = (self._prompt, self._placeholder, self._menu_w, self._note, self.busy)
        self.busy = False  # the input box shows the filter while the picker is open
        self._prompt = title
        self._placeholder = placeholder
        self._menu_w = min(max([_sw(o[1]) for o in options] + [10]), 42)
        filt, sel, top = initial, max(0, min(current, len(options) - 1)), 0
        result = None
        try:
            tty.setraw(self._fd)
            self._w("\x1b7")
            while True:
                words = filt.lower().split()
                matches = [o for o in options
                           if all(w in f"{o[1]} {o[2]}".lower() for w in words)]
                rows, _ = self._size()
                room = max(3, min(PICK_ROWS, rows - len(self._header()) - 2 - 4 - 3))
                if matches:
                    sel = max(0, min(sel, len(matches) - 1))
                    top = min(max(top, sel - room + 1), sel)
                    top = max(0, min(top, len(matches) - room))
                view = matches[top:top + room]
                old_h = self._footer_rows()
                self.menu = [(o[1], o[2]) for o in view] or [("no match", "Backspace to widen · Esc to cancel")]
                self._resize_footer(old_h, self._footer_rows())
                count = f"{len(matches)} of {len(options)}" if words else f"{len(options)}"
                above = f" · ↑{top} more" if top else ""
                below = f" · ↓{len(matches) - top - len(view)} more" if len(matches) > top + len(view) else ""
                self._note = f"↑↓ move · Enter select · Esc cancel · {count}{above}{below}"
                caret = self._draw_footer(filt, len(filt), (sel - top) if matches else -1)
                if caret:
                    self._w(f"\x1b[{caret[0]};{caret[1]}H")
                self._flush()

                ch = self._getch(0.2)
                if self._resized:
                    self._resized = False
                    self._paint_all()
                    self._w("\x1b7")
                    continue
                if ch is None:
                    continue
                if ch in ("\r", "\n"):
                    if matches:
                        result = matches[sel][0]
                        break
                elif ch in ("\x03", "\x10"):
                    break
                elif ch in ("\x7f", "\b"):
                    filt, sel, top = filt[:-1], 0, 0
                elif ch == "\x15":
                    filt, sel, top = "", 0, 0
                elif ch == "\x1b":
                    seq = self._read_escape()
                    if seq in ("esc", "alt"):
                        break
                    if matches and seq in ("A", "B"):
                        sel = (sel + (-1 if seq == "A" else 1)) % len(matches)
                    elif matches and seq in ("5~", "6~"):
                        sel = max(0, min(len(matches) - 1, sel + (-room if seq == "5~" else room)))
                    elif seq == "paste":
                        filt += self._read_paste().replace("\n", " ")
                elif ch >= " ":
                    filt, sel, top = filt + ch, 0, 0
        finally:
            old_h = self._footer_rows()
            self.menu = []
            self._resize_footer(old_h, self._footer_rows())
            self._prompt, self._placeholder, self._menu_w, self._note, self.busy = saved
            self._draw_footer()
            self._w("\x1b8")
            self._flush()
            termios.tcsetattr(self._fd, termios.TCSADRAIN, old_attrs)
        return result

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
        if seq[-1].isalpha():
            return ("shift-" + seq[-1]) if ";2" in seq else seq[-1]
        return seq

    def _read_paste(self) -> str:
        text = ""
        while True:
            c = self._getch(1.0)
            if c is None:
                return text
            text += c
            if text.endswith("\x1b[201~"):
                return text[:-6]


class LiveSpinner:
    """Ephemeral single-line spinner + step timer for classic/one-shot TTY runs."""

    def __init__(self, stream=None, arabic_fix: bool = False):
        self._stream = stream if stream is not None else sys.stdout
        self._real = getattr(self._stream, "_real", self._stream)
        self._arabic_fix = bool(arabic_fix)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.text = ""
        self.detail = ""
        self._start = 0.0
        self._visible = False

    def start(self, text: str = "Thinking"):
        if not getattr(self._real, "isatty", lambda: False)():
            return
        self.update(text, reset_timer=True)
        if self._thread is None:
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def update(self, text: str, detail: str = "", reset_timer: bool = False):
        clean_text = " ".join((text or "").split())
        clean_detail = " ".join((detail or "").split())
        with self._lock:
            if reset_timer or not self.text or clean_text != self.text:
                self._start = time.monotonic()
            self.text = clean_text
            self.detail = clean_detail
            self._draw_locked()

    def clear(self):
        with self._lock:
            self.text = ""
            self.detail = ""
            self._erase_locked()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(0.5)
            self._thread = None
        self.clear()

    def _run(self):
        while not self._stop.wait(1.0 / TICK_FPS):
            with self._lock:
                if self.text:
                    self._draw_locked()

    def _draw_locked(self):
        if not self.text or not getattr(self._real, "isatty", lambda: False)():
            return
        cols = max(shutil.get_terminal_size((80, 24)).columns, 20)
        spin = SPINNER_FRAMES[int(time.monotonic() * TICK_FPS) % len(SPINNER_FRAMES)]
        el = max(0.0, time.monotonic() - (self._start or time.monotonic()))
        timer = f" ({el:.1f}s)"
        raw = f"{self.text}: {self.detail}" if self.detail else self.text
        avail = max(cols - 5 - _sw(timer), 8)
        msg = _fit(raw, avail)
        if self._arabic_fix and arabic_terminal.has_arabic(msg):
            msg = arabic_terminal.format_inline(msg)
        self._real.write(f"\r\x1b[2K  {CYAN}{spin}{RESET} {msg}{DIM}{timer}{RESET}")
        self._real.flush()
        self._visible = True

    def _erase_locked(self):
        if self._visible:
            self._real.write("\r\x1b[2K")
            self._real.flush()
            self._visible = False
