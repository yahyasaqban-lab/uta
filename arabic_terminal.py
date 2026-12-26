"""Zero-dependency Arabic shaping + BiDi visual renderer for terminals (e.g. Termux).

Android's Termux terminal emulator renders glyphs cell-by-cell left-to-right
without Arabic contextual joining or Unicode BiDi reordering, making Arabic
appear backwards and disconnected.

This module provides:
- Pure-Python Arabic contextual letter shaping (Presentation Forms-A/B + Lam-Alef ligatures)
- ANSI-SGR-preserving Unicode BiDi visual reordering (mixed Arabic/English/numbers/CLI tokens)
- Width-aware word wrapping *before* visual reordering (critical for narrow mobile screens)
- Auto-detection for Termux (`TERMUX_VERSION` / `com.termux`), plus config & env overrides
- Live stream wrapper (`ArabicStreamWrapper`) for classic CLI mode and a standalone CLI (`uta-ar`)
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import unicodedata
from dataclasses import dataclass

# ── Detection & settings ─────────────────────────────────────────────────────

_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_UNSHAPED_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")
_SGR_RE = re.compile(r"\x1b\[[0-9;]*m")
_CSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_RESET = "\x1b[0m"

_TRUTHY = {"1", "true", "yes", "on", "enable", "enabled"}
_FALSY = {"0", "false", "no", "off", "disable", "disabled"}

# Standard VTE/freedesktop implicit terminal BiDi mode (DECSET 2501) and env signals.
DECSET_BIDI_DISABLE = "\x1b[?2501l"
DECSET_BIDI_ENABLE = "\x1b[?2501h"
_NATIVE_BIDI_ENVS = ("TERMUX_BIDI", "TERMUX_APP__BIDI_ENABLED", "VTE_BIDI")


def has_arabic(text: str) -> bool:
    return bool(text and _ARABIC_RE.search(text))


def has_unshaped_arabic(text: str) -> bool:
    return bool(text and _UNSHAPED_ARABIC_RE.search(text))


def is_termux() -> bool:
    """Return True when running inside Termux on Android."""
    if os.environ.get("TERMUX_VERSION"):
        return True
    if "com.termux" in os.environ.get("PREFIX", ""):
        return True
    try:
        return os.path.isdir("/data/data/com.termux")
    except OSError:
        return False


def has_native_terminal_bidi() -> bool:
    """Return True when the host terminal advertises native BiDi + shaping support."""
    for key in _NATIVE_BIDI_ENVS:
        val = os.environ.get(key)
        if val is not None:
            low = val.strip().lower()
            if low in _TRUTHY:
                return True
            if low in _FALSY:
                return False
    return False


def needs_arabic_fix(mode: str | None = None) -> bool:
    """Decide whether terminal Arabic shaping + BiDi should be active.

    Precedence:
    1. `UTA_ARABIC_FIX`, `UTA_RTL`, or `UTA_RTL_SHAPING` environment variable (`on`/`off`/`auto`)
    2. `mode` argument (from config `arabic_fix`: `on`/`off`/`auto`)
    3. `auto` -> disabled if host advertises native BiDi (`TERMUX_BIDI=1`, etc.),
       otherwise enabled on stock Termux and disabled on desktop terminals.
    """
    env = (
        os.environ.get("UTA_ARABIC_FIX")
        or os.environ.get("UTA_RTL")
        or os.environ.get("UTA_RTL_SHAPING")
        or ""
    ).strip().lower()
    if env in _TRUTHY:
        return True
    if env in _FALSY:
        return False

    m = (mode or "auto").strip().lower()
    if m in _TRUTHY:
        return True
    if m in _FALSY:
        return False
    if has_native_terminal_bidi():
        return False
    return is_termux()


def arabic_align_enabled(setting: str | bool | None = None) -> bool:
    """Whether RTL-dominant lines should be right-aligned to terminal width."""
    env = os.environ.get("UTA_ARABIC_ALIGN", "").strip().lower()
    if env in _TRUTHY:
        return True
    if env in _FALSY:
        return False
    if isinstance(setting, bool):
        return setting
    if isinstance(setting, str):
        s = setting.strip().lower()
        if s in _TRUTHY:
            return True
        if s in _FALSY:
            return False
    return True


def ensure_utf8_stdio() -> None:
    """Reconfigure stdin/stdout/stderr to UTF-8 when Termux/POSIX locale defaults to ASCII."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            if hasattr(stream, "reconfigure"):
                enc = (getattr(stream, "encoding", "") or "").lower()
                if enc not in ("utf-8", "utf8"):
                    stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


# ── Character width (matches cli_screen._cw) ─────────────────────────────────

def cell_width(ch: str) -> int:
    if not ch:
        return 0
    cp = ord(ch)
    if unicodedata.combining(ch) or 0xFE00 <= cp <= 0xFE0F:
        return 0
    cat = unicodedata.category(ch)
    if cat in ("Mn", "Me", "Cf"):
        return 0
    if (
        unicodedata.east_asian_width(ch) in ("W", "F")
        or 0x1F300 <= cp <= 0x1FAFF
        or 0x23E9 <= cp <= 0x23FA
        or cp in (0x26A0, 0x26A1)
    ):
        return 2
    return 1


def display_width(text: str) -> int:
    """Visible terminal column width ignoring ANSI SGR escape sequences."""
    plain = _SGR_RE.sub("", text)
    return sum(cell_width(c) for c in plain)


# ── Arabic contextual shaping tables (Unicode Presentation Forms-A/B) ────────
# Tuple order: (isolated, final, initial, medial). None means cannot join left.

_SHAPES: dict[str, tuple[str, str | None, str | None, str | None]] = {
    "\u0621": ("\uFE80", None, None, None),          # ء HAMZA
    "\u0622": ("\uFE81", "\uFE82", None, None),      # آ ALEF WITH MADDA
    "\u0623": ("\uFE83", "\uFE84", None, None),      # أ ALEF WITH HAMZA ABOVE
    "\u0624": ("\uFE85", "\uFE86", None, None),      # ؤ WAW WITH HAMZA
    "\u0625": ("\uFE87", "\uFE88", None, None),      # إ ALEF WITH HAMZA BELOW
    "\u0626": ("\uFE89", "\uFE8A", "\uFE8B", "\uFE8C"),  # ئ YEH WITH HAMZA
    "\u0627": ("\uFE8D", "\uFE8E", None, None),      # ا ALEF
    "\u0628": ("\uFE8F", "\uFE90", "\uFE91", "\uFE92"),  # ب BEH
    "\u0629": ("\uFE93", "\uFE94", None, None),      # ة TEH MARBUTA
    "\u062A": ("\uFE95", "\uFE96", "\uFE97", "\uFE98"),  # ت TEH
    "\u062B": ("\uFE99", "\uFE9A", "\uFE9B", "\uFE9C"),  # ث THEH
    "\u062C": ("\uFE9D", "\uFE9E", "\uFE9F", "\uFEA0"),  # ج JEEM
    "\u062D": ("\uFEA1", "\uFEA2", "\uFEA3", "\uFEA4"),  # ح HAH
    "\u062E": ("\uFEA5", "\uFEA6", "\uFEA7", "\uFEA8"),  # خ KHAH
    "\u062F": ("\uFEA9", "\uFEAA", None, None),      # د DAL
    "\u0630": ("\uFEAB", "\uFEAC", None, None),      # ذ THAL
    "\u0631": ("\uFEAD", "\uFEAE", None, None),      # ر REH
    "\u0632": ("\uFEAF", "\uFEB0", None, None),      # ز ZAIN
    "\u0633": ("\uFEB1", "\uFEB2", "\uFEB3", "\uFEB4"),  # س SEEN
    "\u0634": ("\uFEB5", "\uFEB6", "\uFEB7", "\uFEB8"),  # ش SHEEN
    "\u0635": ("\uFEB9", "\uFEBA", "\uFEBB", "\uFEBC"),  # ص SAD
    "\u0636": ("\uFEBD", "\uFEBE", "\uFEBF", "\uFEC0"),  # ض DAD
    "\u0637": ("\uFEC1", "\uFEC2", "\uFEC3", "\uFEC4"),  # ط TAH
    "\u0638": ("\uFEC5", "\uFEC6", "\uFEC7", "\uFEC8"),  # ظ ZAH
    "\u0639": ("\uFEC9", "\uFECA", "\uFECB", "\uFECC"),  # ع AIN
    "\u063A": ("\uFECD", "\uFECE", "\uFECF", "\uFED0"),  # غ GHAIN
    "\u0640": ("\u0640", "\u0640", "\u0640", "\u0640"),  # ـ TATWEEL
    "\u0641": ("\uFED1", "\uFED2", "\uFED3", "\uFED4"),  # ف FEH
    "\u0642": ("\uFED5", "\uFED6", "\uFED7", "\uFED8"),  # ق QAF
    "\u0643": ("\uFED9", "\uFEDA", "\uFEDB", "\uFEDC"),  # ك KAF
    "\u0644": ("\uFEDD", "\uFEDE", "\uFEDF", "\uFEE0"),  # ل LAM
    "\u0645": ("\uFEE1", "\uFEE2", "\uFEE3", "\uFEE4"),  # م MEEM
    "\u0646": ("\uFEE5", "\uFEE6", "\uFEE7", "\uFEE8"),  # ن NOON
    "\u0647": ("\uFEE9", "\uFEEA", "\uFEEB", "\uFEEC"),  # ه HEH
    "\u0648": ("\uFEED", "\uFEEE", None, None),      # و WAW
    "\u0649": ("\uFEEF", "\uFEF0", None, None),      # ى ALEF MAKSURA
    "\u064A": ("\uFEF1", "\uFEF2", "\uFEF3", "\uFEF4"),  # ي YEH
    # Extended Persian / Kurdish / Urdu letters
    "\u0671": ("\uFB50", "\uFB51", None, None),      # ٱ ALEF WASLA
    "\u067E": ("\uFB56", "\uFB57", "\uFB58", "\uFB59"),  # پ PEH
    "\u0686": ("\uFB7A", "\uFB7B", "\uFB7C", "\uFB7D"),  # چ TCHEH
    "\u0698": ("\uFB8A", "\uFB8B", None, None),      # ژ JEH
    "\u06A4": ("\uFB6A", "\uFB6B", "\uFB6C", "\uFB6D"),  # ڤ VEH
    "\u06A9": ("\uFB8E", "\uFB8F", "\uFB90", "\uFB91"),  # ک KEHEH
    "\u06AF": ("\uFB92", "\uFB93", "\uFB94", "\uFB95"),  # گ GAF
    "\u06CC": ("\uFBFC", "\uFBFD", "\uFBFE", "\uFBFF"),  # ی FARSI YEH
}

# Mandatory Lam + Alef ligatures: (isolated, final)
_LAM_ALEF: dict[str, tuple[str, str]] = {
    "\u0622": ("\uFEF5", "\uFEF6"),  # لآ
    "\u0623": ("\uFEF7", "\uFEF8"),  # لأ
    "\u0625": ("\uFEF9", "\uFEFA"),  # لإ
    "\u0627": ("\uFEFB", "\uFEFC"),  # لا
}

_MIRROR_PAIRS: dict[str, str] = {
    "(": ")", ")": "(",
    "[": "]", "]": "[",
    "{": "}", "}": "{",
    "<": ">", ">": "<",
    "«": "»", "»": "«",
    "‹": "›", "›": "‹",
    "❯": "❮", "❮": "❯",
}

_OPEN_TO_CLOSE: dict[str, str] = {
    "(": ")",
    "[": "]",
    "{": "}",
    "<": ">",
    "«": "»",
    "‹": "›",
}
_CLOSE_BRACKETS = set(_OPEN_TO_CLOSE.values())

_LTR_ATTACH_PREFIX = set("/.-_@$#~")


@dataclass
class _Cluster:
    base: str
    marks: str
    sgr: str
    logical_idx: int

    @property
    def text(self) -> str:
        return self.base + self.marks

    @property
    def width(self) -> int:
        return cell_width(self.base)


def _is_combining(ch: str) -> bool:
    cp = ord(ch)
    if unicodedata.combining(ch) != 0 or 0xFE00 <= cp <= 0xFE0F:
        return True
    return unicodedata.category(ch) in ("Mn", "Me")


def _parse_clusters(line: str) -> list[_Cluster]:
    """Parse an ANSI-styled line into grapheme clusters keeping active SGR state."""
    out: list[_Cluster] = []
    sgr = ""
    i = 0
    n = len(line)
    logical_idx = 0
    while i < n:
        if line[i] == "\x1b":
            m = _SGR_RE.match(line, i)
            if m:
                code = m.group(0)
                sgr = "" if code in ("\x1b[0m", "\x1b[m") else sgr + code
                i = m.end()
                continue
        ch = line[i]
        if _is_combining(ch) and out:
            out[-1].marks += ch
        else:
            out.append(_Cluster(base=ch, marks="", sgr=sgr, logical_idx=logical_idx))
        logical_idx += 1
        i += 1
    return out


def _can_join_left(ch: str) -> bool:
    if ch == "\u200D":  # ZWJ
        return True
    forms = _SHAPES.get(ch)
    return bool(forms and (forms[2] is not None or forms[3] is not None))


def _can_join_right(ch: str) -> bool:
    if ch == "\u200D":
        return True
    if ch in _LAM_ALEF_SENTINEL:
        return True
    forms = _SHAPES.get(ch)
    return bool(forms and forms[1] is not None)


_LAM_ALEF_SENTINEL = {iso for iso, _ in _LAM_ALEF.values()} | {fin for _, fin in _LAM_ALEF.values()}


def _shape_clusters(clusters: list[_Cluster]) -> list[_Cluster]:
    """Apply Arabic Lam-Alef ligatures and contextual joining to clusters."""
    # Pass 1: collapse Lam + Alef into ligature placeholders (base = alef key marked via tuple)
    merged: list[tuple[_Cluster, str | None]] = []  # (cluster, lam_alef_alef_char or None)
    i = 0
    n = len(clusters)
    while i < n:
        cur = clusters[i]
        if cur.base == "\u0644" and i + 1 < n and clusters[i + 1].base in _LAM_ALEF:
            nxt = clusters[i + 1]
            lig = _Cluster(
                base=_LAM_ALEF[nxt.base][0],
                marks=cur.marks + nxt.marks,
                sgr=cur.sgr,
                logical_idx=cur.logical_idx,
            )
            merged.append((lig, nxt.base))
            i += 2
        else:
            merged.append((cur, None))
            i += 1

    # Pass 2: contextual joining
    shaped: list[_Cluster] = []
    m = len(merged)
    for idx, (cl, la_key) in enumerate(merged):
        ch = cl.base
        if ch in ("\u200C", "\u200D"):
            # Joiners already participated in neighbour checks; omit to avoid tofu in old fonts
            continue

        prev_ch = merged[idx - 1][0].base if idx > 0 else ""
        next_ch = merged[idx + 1][0].base if idx + 1 < m else ""
        prev_joins = _can_join_left(prev_ch)
        next_joins = _can_join_right(next_ch)

        if la_key is not None:
            iso, fin = _LAM_ALEF[la_key]
            new_base = fin if prev_joins else iso
            shaped.append(_Cluster(new_base, cl.marks, cl.sgr, cl.logical_idx))
            continue

        forms = _SHAPES.get(ch)
        if forms is None:
            shaped.append(cl)
            continue

        iso, fin, ini, med = forms
        if prev_joins and next_joins and med is not None:
            new_base = med
        elif prev_joins and fin is not None:
            new_base = fin
        elif next_joins and ini is not None:
            new_base = ini
        else:
            new_base = iso
        shaped.append(_Cluster(new_base, cl.marks, cl.sgr, cl.logical_idx))

    return shaped


def reshape_arabic(text: str) -> str:
    """Shape Arabic letters in `text` into Presentation Forms (without BiDi reordering)."""
    if not has_unshaped_arabic(text):
        return text
    clusters = _shape_clusters(_parse_clusters(text))
    return _emit_clusters(clusters)


# ── BiDi visual reordering (UAX #9 subset + CLI token awareness) ─────────────

def detect_base_dir(clusters: list[_Cluster]) -> str:
    """UAX #9 P2/P3: first strong directional character decides 'rtl' or 'ltr'."""
    for cl in clusters:
        bd = unicodedata.bidirectional(cl.base)
        if bd in ("R", "AL"):
            return "rtl"
        if bd == "L":
            return "ltr"
    return "ltr"


def _bidi_reorder_clusters(
    clusters: list[_Cluster],
    base_dir: str = "auto",
) -> list[_Cluster]:
    """Reorder shaped clusters from logical order into left-to-right visual order."""
    if not clusters:
        return []
    if base_dir not in ("rtl", "ltr"):
        base_dir = detect_base_dir(clusters)

    n = len(clusters)
    types: list[str] = []
    for cl in clusters:
        bd = unicodedata.bidirectional(cl.base)
        if bd in ("R", "AL"):
            types.append("R")
        elif bd == "L":
            types.append("L")
        elif bd in ("EN", "AN"):
            types.append(bd)
        elif bd in ("ES", "ET", "CS"):
            types.append(bd)
        else:
            types.append("N")

    # CLI-friendly rule: leading prefix punctuation directly attached to an LTR token
    # (e.g. `/arabic`, `--web`, `.utarc`, `~/uta`) stays attached to that LTR token.
    for i in range(n - 1):
        if clusters[i].base in _LTR_ATTACH_PREFIX and types[i] in ("CS", "ES", "ET", "N"):
            prev_is_boundary = (i == 0) or (clusters[i - 1].base.isspace()) or (clusters[i - 1].base in "([{\"'`")
            if prev_is_boundary:
                # Look ahead through consecutive prefix chars (like `--flag`) for an L/EN char
                j = i + 1
                while j < n and clusters[j].base in _LTR_ATTACH_PREFIX:
                    j += 1
                if j < n and types[j] in ("L", "EN"):
                    for k in range(i, j):
                        types[k] = "L"

    # Weak types: separators/connectors inside numbers or Latin identifiers (3.14, main.py, a-b)
    for i in range(n):
        if types[i] in ("ES", "CS"):
            prev_t = types[i - 1] if i > 0 else ""
            next_t = types[i + 1] if i + 1 < n else ""
            if prev_t == "EN" and next_t == "EN":
                types[i] = "EN"
            elif prev_t == "AN" and next_t == "AN" and types[i] == "CS":
                types[i] = "AN"
            elif prev_t in ("L", "EN") and next_t in ("L", "EN") and (prev_t == "L" or next_t == "L"):
                types[i] = "L"
            else:
                types[i] = "N"

    # European terminators adjacent to EN ($50, 100%, #42)
    changed = True
    while changed:
        changed = False
        for i in range(n):
            if types[i] == "ET":
                if (i > 0 and types[i - 1] == "EN") or (i + 1 < n and types[i + 1] == "EN"):
                    types[i] = "EN"
                    changed = True
    for i in range(n):
        if types[i] == "ET":
            types[i] = "N"

    # Also keep single connectors like `_` inside Latin identifiers (`cli_screen`)
    for i in range(1, n - 1):
        if types[i] == "N" and clusters[i].base in ("_", ":", "/", ".", "-"):
            if types[i - 1] in ("L", "EN") and types[i + 1] in ("L", "EN"):
                types[i] = "L"

    # Neutral resolution: N0 (paired brackets) then N1 & N2
    base_strong = "R" if base_dir == "rtl" else "L"
    opp_strong = "L" if base_strong == "R" else "R"

    # N0: match paired brackets and resolve their direction consistently
    stack: list[tuple[int, str]] = []
    pairs: list[tuple[int, int]] = []
    for idx, cl in enumerate(clusters):
        if types[idx] != "N":
            continue
        ch = cl.base
        if ch in _OPEN_TO_CLOSE:
            stack.append((idx, _OPEN_TO_CLOSE[ch]))
        elif ch in _CLOSE_BRACKETS:
            for s_idx in range(len(stack) - 1, -1, -1):
                if stack[s_idx][1] == ch:
                    pairs.append((stack[s_idx][0], idx))
                    del stack[s_idx:]
                    break
    pairs.sort(key=lambda p: p[0])
    for o_i, c_i in pairs:
        inner_strong = {types[k] for k in range(o_i + 1, c_i) if types[k] in ("L", "R")}
        if base_strong in inner_strong:
            chosen = base_strong
        elif opp_strong in inner_strong:
            # Find nearest preceding strong direction (or base_strong)
            prev_strong = base_strong
            for k in range(o_i - 1, -1, -1):
                if types[k] in ("L", "R"):
                    prev_strong = types[k]
                    break
            chosen = prev_strong
        else:
            # Numbers/neutrals only (e.g. "(2026)", "[100%]"): keep embedding direction
            chosen = base_strong
        types[o_i] = chosen
        types[c_i] = chosen

    # For N1 boundary detection, EN/AN act as R (standard UAX #9 N1)
    def _n1_dir(t: str) -> str:
        if t == "L":
            return "L"
        if t in ("R", "EN", "AN"):
            return "R"
        return ""

    i = 0
    while i < n:
        if types[i] != "N":
            i += 1
            continue
        j = i
        while j < n and types[j] == "N":
            j += 1
        left_d = _n1_dir(types[i - 1]) if i > 0 else base_strong
        right_d = _n1_dir(types[j]) if j < n else base_strong
        resolved = left_d if left_d == right_d and left_d else base_strong
        for k in range(i, j):
            types[k] = resolved
        i = j

    # Embedding levels (I1 / I2)
    base_level = 1 if base_dir == "rtl" else 0
    levels: list[int] = []
    for t in types:
        if base_level == 0:
            if t == "R":
                levels.append(1)
            elif t == "AN":
                levels.append(2)
            else:
                levels.append(0)
        else:
            if t in ("L", "EN", "AN"):
                levels.append(2)
            else:
                levels.append(1)

    # Copy clusters and mirror paired brackets at odd (RTL) levels (L4)
    vis: list[_Cluster] = []
    for cl, lvl in zip(clusters, levels):
        if lvl % 2 == 1 and cl.base in _MIRROR_PAIRS:
            vis.append(_Cluster(_MIRROR_PAIRS[cl.base], cl.marks, cl.sgr, cl.logical_idx))
        else:
            vis.append(cl)

    # Reorder by level (L2): highest level down to 1
    max_level = max(levels) if levels else 0
    for lvl in range(max_level, 0, -1):
        i = 0
        while i < n:
            if levels[i] < lvl:
                i += 1
                continue
            j = i
            while j < n and levels[j] >= lvl:
                j += 1
            vis[i:j] = reversed(vis[i:j])
            levels[i:j] = reversed(levels[i:j])
            i = j

    return vis


def _emit_clusters(clusters: list[_Cluster]) -> str:
    """Serialize styled clusters back into a string with minimal SGR transitions."""
    if not clusters:
        return ""
    out: list[str] = []
    cur_sgr = ""
    for cl in clusters:
        if cl.sgr != cur_sgr:
            if cur_sgr:
                out.append(_RESET)
            if cl.sgr:
                out.append(cl.sgr)
            cur_sgr = cl.sgr
        out.append(cl.text)
    if cur_sgr:
        out.append(_RESET)
    return "".join(out)


# ── Wrapping + Formatting APIs ───────────────────────────────────────────────

def _wrap_clusters(clusters: list[_Cluster], width: int) -> list[list[_Cluster]]:
    """Word-wrap logical shaped clusters into visual rows of at most `width` cells."""
    if width <= 0:
        return [clusters]
    if not clusters:
        return [[]]

    rows: list[list[_Cluster]] = []
    cur: list[_Cluster] = []
    w = 0
    for cl in clusters:
        cw = cl.width
        if cur and w + cw > width:
            # Prefer breaking at the last whitespace in the current row
            brk = -1
            for k in range(len(cur) - 1, 0, -1):
                if cur[k].base == " ":
                    brk = k
                    break
            if brk > 0:
                rows.append(cur[:brk])
                rem = cur[brk + 1:]
                cur = rem
                w = sum(c.width for c in cur)
                if cl.base == " " and not cur:
                    continue
            else:
                rows.append(cur)
                cur, w = [], 0
        cur.append(cl)
        w += cw
    rows.append(cur)
    return rows


def format_inline(text: str, base_dir: str = "auto") -> str:
    """Shape and BiDi-reorder a single inline snippet (no wrapping, no right-padding).

    Useful for status bar verbs (`يكتب…`), input prompts, and single-line labels.
    """
    if not has_unshaped_arabic(text):
        return text
    clusters = _shape_clusters(_parse_clusters(text))
    vis = _bidi_reorder_clusters(clusters, base_dir=base_dir)
    return _emit_clusters(vis)


def format_input_line(
    buf: str,
    pos: int,
    avail: int,
    base_dir: str = "auto",
) -> tuple[str, int]:
    """Format an editable input buffer for display inside a terminal input box.

    Returns `(visual_text, caret_offset_cells)` where `caret_offset_cells` is the
    0-based cell offset inside `visual_text` corresponding to logical caret `pos`.
    """
    if not buf or avail <= 0:
        return "", 0

    # Keep a logical slice around the caret that fits in `avail`
    before = buf[:pos]
    while display_width(before) > max(avail - 1, 0) and before:
        before = before[1:]
    start = len(buf[:pos]) - len(before)
    # Fit from `start` up to `avail`
    sub_chars: list[str] = []
    sub_w = 0
    for ch in buf[start:]:
        cw = cell_width(ch)
        if sub_w + cw > avail:
            break
        sub_chars.append(ch)
        sub_w += cw
    visible_logical = "".join(sub_chars)
    rel_pos = pos - start

    if not has_arabic(visible_logical):
        return visible_logical, display_width(visible_logical[:rel_pos])

    clusters = _shape_clusters(_parse_clusters(visible_logical))
    bdir = detect_base_dir(clusters) if base_dir == "auto" else base_dir
    vis = _bidi_reorder_clusters(clusters, base_dir=bdir)
    vis_text = _emit_clusters(vis)

    # Map logical caret `rel_pos` to a visual cell offset
    if rel_pos <= 0:
        caret_cells = display_width(vis_text) if bdir == "rtl" else 0
    elif rel_pos >= len(visible_logical):
        caret_cells = 0 if bdir == "rtl" else display_width(vis_text)
    else:
        # Find the cluster right before `rel_pos`
        target_idx = rel_pos - 1
        caret_cells = 0
        found = False
        acc = 0
        for cl in vis:
            if cl.logical_idx == target_idx:
                # For RTL base, caret after a char sits to its left (`acc`); for LTR, to its right (`acc + cl.width`)
                caret_cells = acc if bdir == "rtl" else acc + cl.width
                found = True
                break
            acc += cl.width
        if not found:
            caret_cells = 0 if bdir == "rtl" else display_width(vis_text)

    caret_cells = max(0, min(caret_cells, max(avail - 1, 0)))
    return vis_text, caret_cells


def format_rows(
    line: str,
    width: int,
    align_rtl: bool = True,
    base_dir: str = "auto",
) -> list[str]:
    """Shape, word-wrap to `width`, BiDi-reorder each row, and optionally right-align RTL rows."""
    if not has_unshaped_arabic(line):
        # Fast fallback: preserve exact behavior for non-Arabic or already-shaped lines
        clusters = _parse_clusters(line)
        wrapped = _wrap_clusters(clusters, width)
        return [_emit_clusters(row) for row in wrapped]

    clusters = _shape_clusters(_parse_clusters(line))
    bdir = detect_base_dir(clusters) if base_dir == "auto" else base_dir
    wrapped = _wrap_clusters(clusters, width)
    out: list[str] = []
    for row in wrapped:
        vis = _bidi_reorder_clusters(row, base_dir=bdir)
        rendered = _emit_clusters(vis)
        if align_rtl and bdir == "rtl" and width > 0:
            rw = sum(c.width for c in vis)
            pad = max(width - rw, 0)
            if pad:
                rendered = (" " * pad) + rendered
        out.append(rendered)
    return out


def format_text(text: str, width: int | None = None, align_rtl: bool = True) -> str:
    """Format multi-line text for a non-BiDi terminal."""
    if width is None:
        width = shutil.get_terminal_size((80, 24)).columns
    out_lines: list[str] = []
    for line in text.splitlines():
        out_lines.extend(format_rows(line, width, align_rtl=align_rtl))
    res = "\n".join(out_lines)
    if text.endswith("\n"):
        res += "\n"
    return res


# ── Stream wrapper for classic mode / one-shot CLI ───────────────────────────

class ArabicStreamWrapper:
    """Wraps a TTY stdout stream to shape & BiDi-reorder Arabic lines live."""

    def __init__(self, real_stream, align_rtl: bool = True):
        self._real = real_stream
        self.align_rtl = align_rtl
        self._buf = ""
        self._in_arabic_line = False
        self._enabled = True

    def _width(self) -> int:
        return max(shutil.get_terminal_size((80, 24)).columns, 20)

    def write(self, s: str) -> int:
        if not self._enabled or not s:
            return self._real.write(s)

        # Fast path: no buffered Arabic and incoming text has no Arabic
        if not self._in_arabic_line and not self._buf and not has_arabic(s):
            return self._real.write(s)

        written = len(s)
        i = 0
        while i < len(s):
            nl = s.find("\n", i)
            if nl == -1:
                chunk = s[i:]
                self._buf += chunk
                if not self._in_arabic_line and has_arabic(chunk):
                    self._in_arabic_line = True
                if self._in_arabic_line:
                    self._draw_partial()
                else:
                    self._real.write(chunk)
                break
            else:
                chunk = s[i:nl]
                self._buf += chunk
                if self._in_arabic_line or has_arabic(self._buf):
                    if self._in_arabic_line:
                        self._real.write("\r\x1b[2K")
                    rows = format_rows(self._buf, self._width(), align_rtl=self.align_rtl)
                    self._real.write("\n".join(rows) + "\n")
                else:
                    self._real.write(chunk + "\n")
                self._buf = ""
                self._in_arabic_line = False
                i = nl + 1
        return written

    def _draw_partial(self) -> None:
        w = self._width()
        rows = format_rows(self._buf, w, align_rtl=self.align_rtl)
        preview = rows[-1] if rows else ""
        self._real.write(f"\r\x1b[2K{preview}")
        self._real.flush()

    def flush(self):
        return self._real.flush()

    def __getattr__(self, name):
        return getattr(self._real, name)


# ── Termux font installer helper ─────────────────────────────────────────────

_TERMUX_FONT_URLS = [
    # DejaVu Sans Mono has full Unicode Arabic Presentation Forms-B coverage
    "https://github.com/dejavu-fonts/dejavu-fonts/raw/master/ttf/DejaVuSansMono.ttf",
]


def setup_termux_font() -> tuple[bool, str]:
    """Install an Arabic-capable monospace font into ~/.termux/font.ttf and reload Termux."""
    if not is_termux():
        return False, "Not running inside Termux. On desktop terminals, pick a font with Arabic support (e.g. DejaVu Sans Mono / Cascadia Code / Noto Sans Mono)."

    termux_dir = os.path.expanduser("~/.termux")
    font_path = os.path.join(termux_dir, "font.ttf")
    os.makedirs(termux_dir, exist_ok=True)

    # First check if a local system Arabic monospace font already exists on Android/Termux
    local_candidates = [
        "/data/data/com.termux/files/usr/share/fonts/TTF/DejaVuSansMono.ttf",
        "/system/fonts/NotoSansArabic-Regular.ttf",
        "/system/fonts/DroidSansMono.ttf",
    ]
    for cand in local_candidates:
        if os.path.isfile(cand) and "DejaVuSansMono" in cand:
            shutil.copyfile(cand, font_path)
            subprocess.run(["termux-reload-settings"], check=False)
            return True, f"Installed {cand} → {font_path} and reloaded Termux."

    # Try installing font via Termux pkg (fast & trusted) or direct download
    try:
        r = subprocess.run(["pkg", "install", "-y", "ttf-dejavu"], capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and os.path.isfile(local_candidates[0]):
            shutil.copyfile(local_candidates[0], font_path)
            subprocess.run(["termux-reload-settings"], check=False)
            return True, f"Installed DejaVuSansMono → {font_path} and reloaded Termux."
    except Exception:
        pass

    import urllib.request
    for url in _TERMUX_FONT_URLS:
        try:
            urllib.request.urlretrieve(url, font_path)
            subprocess.run(["termux-reload-settings"], check=False)
            return True, f"Downloaded DejaVuSansMono.ttf → {font_path} and reloaded Termux."
        except Exception as e:
            last_err = str(e)
    return False, f"Could not install font automatically ({last_err}). Run `pkg install ttf-dejavu` and copy DejaVuSansMono.ttf to ~/.termux/font.ttf, then run `termux-reload-settings`."


# ── Standalone CLI (`uta-ar` / `python3 arabic_terminal.py`) ─────────────────

def _cli_main(argv: list[str] | None = None) -> int:
    ensure_utf8_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    align = arabic_align_enabled()
    width: int | None = None
    run_test = False
    run_setup_font = False

    while args and args[0].startswith("-"):
        flag = args.pop(0)
        if flag in ("-h", "--help"):
            print("Usage:")
            print("  cat file.txt | uta-ar          Format Arabic text for Termux")
            print("  uta-ar <command ...>           Run any command with Arabic shaping + BiDi")
            print("  uta-ar --test                  Print an Arabic readability self-test")
            print("  uta-ar --setup-font            Install Arabic-ready font in ~/.termux/font.ttf")
            print("  uta-ar --no-align ...          Disable right-alignment of RTL lines")
            print("  uta-ar --width N ...           Override wrap width")
            return 0
        elif flag == "--no-align":
            align = False
        elif flag == "--align":
            align = True
        elif flag == "--width" and args:
            try:
                width = max(10, int(args.pop(0)))
            except ValueError:
                pass
        elif flag == "--setup-font":
            run_setup_font = True
        elif flag == "--test":
            run_test = True
        elif flag == "--":
            break

    if run_setup_font:
        ok, msg = setup_termux_font()
        print(("✅ " if ok else "⚠️ ") + msg)
        return 0 if ok else 1

    if run_test:
        w = width or shutil.get_terminal_size((60, 24)).columns
        samples = [
            "مرحباً بك في أوتا (Uta) على تيرمكس!",
            "الخطأ في ملف main.py السطر 42 — استخدم الأمر /arabic للتحكم.",
            "هذه فقرة عربية طويلة لاختبار التفاف الأسطر بشكل طبيعي من اليمين إلى اليسار على شاشة الهاتف.",
            "Mixed line: حالة النظام ممتازة (100%) — جاهز للعمل!",
        ]
        print(f"Termux detected: {'yes' if is_termux() else 'no'} · width: {w} · align: {'right' if align else 'left'}\n")
        for s in samples:
            for row in format_rows(s, w, align_rtl=align):
                print(row)
            print()
        return 0

    w = width or shutil.get_terminal_size((80, 24)).columns
    if args:
        # Run a child command and stream its output through the Arabic formatter
        proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            clean = line.rstrip("\r\n")
            for row in format_rows(clean, w, align_rtl=align):
                sys.stdout.write(row + "\n")
            sys.stdout.flush()
        return proc.wait()

    # Pipe/filter mode
    for line in sys.stdin:
        clean = line.rstrip("\r\n")
        for row in format_rows(clean, w, align_rtl=align):
            sys.stdout.write(row + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli_main())
