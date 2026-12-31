"""
Uta v6 — Design System & Theme Tokens
Hayula AI Lab Brand Book theme (Deep Charcoal, Warm Cream, and Heat).
"""

# ── Core Palette (Hayula AI Lab Brand Book — no blue, purple, or cyan) ──
BASE = "#111827"         # Deep Charcoal primary background
SURFACE = "#161F30"      # Elevated charcoal surface
OVERLAY = "#1E293B"      # Panels, sidebars, hover states
MANTLE = "#0B101B"       # Activity bar, deepest elements
CRUST = "#0E1422"        # Borders, dividers

TEXT = "#FAF8F4"         # Warm Cream primary text
SUB_TEXT = "#D6D3CD"     # Secondary warm neutral text
OVERLAY_TEXT = "#9CA3AF" # Muted neutral text

# Exported accent constants preserved for compatibility, mapped strictly to Hayula heat palette
BLUE = "#F97316"         # Primary highlight -> Vibrant Orange
TEAL = "#FACC15"         # Secondary highlight -> Golden Amber
GREEN = "#FACC15"        # Positive / terminal prompt -> Golden Amber
YELLOW = "#FACC15"       # Focus / warnings -> Golden Amber
ORANGE = "#F97316"       # Vibrant Orange
RED = "#EF4444"          # Fiery Red (errors, deletions)
PINK = "#EF4444"         # Mapped to Fiery Red
PURPLE = "#F59E0B"       # Mapped to Mid Amber
PEACH = "#F97316"        # Highlights -> Vibrant Orange

# ── Semantic Tokens ──
BG_ACTIVITY_BAR = CRUST
BG_SIDEBAR = SURFACE
BG_EDITOR = BASE
BG_PANEL = OVERLAY
BG_STATUS_BAR = MANTLE
BG_TAB_ACTIVE = OVERLAY
BG_TAB_INACTIVE = SURFACE

BORDER = "#2B3548"
BORDER_ACTIVE = ORANGE
BORDER_FOCUS = YELLOW

BTN_HOVER = OVERLAY
BTN_ACTIVE = "#2B3548"

# ── Textual CSS theme (injected as CSS vars) ──
THEME_CSS = f"""
Screen {{
    background: {BASE};
}}

/* ── Activity Bar ── */
#activity-bar {{
    width: 3;
    height: 1fr;
    background: {CRUST};
    border-right: solid {BORDER};
    align: center top;
    padding: 1 0;
}}

#activity-bar > Static {{
    width: 3;
    height: 3;
    content-align: center middle;
    color: {SUB_TEXT};
    background: transparent;
}}

#activity-bar > Static:hover {{
    color: {TEXT};
    background: {OVERLAY};
}}

#activity-bar > Static.active {{
    color: {BLUE};
    border-left: solid {BLUE};
}}

#activity-bar > Static.active:hover {{
    background: {OVERLAY};
}}

/* ── Sidebar ── */
#sidebar {{
    width: 56;
    min-width: 40;
    max-width: 80;
    height: 1fr;
    background: {SURFACE};
    border-right: solid {BORDER};
}}

#sidebar-header {{
    height: 1;
    padding: 0 1;
    background: {SURFACE};
    color: {SUB_TEXT};
    text-style: bold;
    border-bottom: solid {BORDER};
}}

/* ── File Tree ── */
Tree {{
    width: 1fr;
    background: {SURFACE};
    color: {TEXT};
}}

Tree:focus {{
    border: none;
}}

Tree > .tree--label {{
    padding: 0 1;
}}

Tree > .tree--label:hover {{
    background: {OVERLAY};
}}

Tree > .tree--selected {{
    background: {OVERLAY};
    color: {BLUE};
}}

/* ── Main Content Area ── */
#content-area {{
    width: 1fr;
    height: 1fr;
    background: {BASE};
}}

/* ── Tab Bar ── */
TabbedContent {{
    background: {BASE};
}}

TabbedContent > .tabbed-content--tabs {{
    background: {SURFACE};
    border-bottom: solid {BORDER};
    height: 3;
}}

TabbedContent > .tabbed-content--tabs > Horizontal > Tab {{
    background: {SURFACE};
    color: {SUB_TEXT};
    padding: 0 1;
    min-width: 12;
    text-style: none;
}}

TabbedContent > .tabbed-content--tabs > Horizontal > Tab:hover {{
    background: {OVERLAY};
    color: {TEXT};
}}

TabbedContent > .tabbed-content--tabs > Horizontal > Tab.-active {{
    background: {OVERLAY};
    color: {TEXT};
    text-style: bold;
    border-bottom: tall {BLUE};
}}

TabbedContent > .tabbed-content--content {{
    background: {BASE};
    padding: 0;
}}

/* ── Editor Pane ── */
#editor-pane {{
    height: 1fr;
    background: {BASE};
}}

#editor-header {{
    height: 1;
    padding: 0 1;
    background: {SURFACE};
    color: {SUB_TEXT};
    border-bottom: solid {BORDER};
}}

TextArea {{
    background: {BASE};
    color: {TEXT};
}}

TextArea:focus {{
    border: none;
    background: {BASE};
}}

TextArea > .text-area--cursor {{
    color: {TEXT};
    background: {BLUE};
}}

TextArea > .text-area--selection {{
    background: rgba(249, 115, 22, 0.28);
}}

/* ── Chat Pane ── */
#chat-pane {{
    height: 1fr;
    background: {BASE};
}}

#chat-scroll {{
    height: 1fr;
    background: {BASE};
    padding: 1;
}}

#chat-scroll > Static {{
    width: 1fr;
    padding: 0 1;
}}

#chat-input {{
    dock: bottom;
    height: 3;
    background: {SURFACE};
    color: {TEXT};
    border: solid {BORDER};
    padding: 0 1;
    margin: 0;
}}

#chat-input:focus {{
    border: solid {BLUE};
}}

/* ── Bottom Panel (Terminal / Problems / Output) ── */
#bottom-panel {{
    height: 10;
    min-height: 4;
    max-height: 16;
    background: {SURFACE};
    border-top: solid {BORDER};
}}

#bottom-tabs {{
    height: 1fr;
    background: {SURFACE};
}}

#bottom-tabs > .tabbed-content--tabs {{
    background: {MANTLE};
    border-bottom: solid {BORDER};
    height: 1;
}}

#bottom-tabs > .tabbed-content--tabs > Horizontal > Tab {{
    background: {MANTLE};
    color: {SUB_TEXT};
    padding: 0 1;
    min-width: 8;
    text-style: none;
    height: 1;
}}

#bottom-tabs > .tabbed-content--tabs > Horizontal > Tab:hover {{
    background: {OVERLAY};
    color: {TEXT};
}}

#bottom-tabs > .tabbed-content--tabs > Horizontal > Tab.-active {{
    background: {SURFACE};
    color: {TEXT};
    border-bottom: solid {BLUE};
}}

#bottom-tabs > .tabbed-content--content {{
    background: {SURFACE};
}}

/* ── Terminal Pane ── */
#term-pane {{
    height: 1fr;
    background: {MANTLE};
}}

#term-output {{
    height: 1fr;
    background: {MANTLE};
    color: {GREEN};
    padding: 0 1;
}}

#term-input {{
    dock: bottom;
    height: 1;
    background: {SURFACE};
    color: {GREEN};
    border: none;
    border-top: solid {BORDER};
    padding: 0 1;
    margin: 0;
}}

#term-input:focus {{
    border: none;
    border-top: solid {BLUE};
}}

/* ── Output Log ── */
#output-log {{
    height: 1fr;
    background: {SURFACE};
    color: {TEXT};
    padding: 0 1;
}}

/* ── Diagnostics ── */
#diag-pane {{
    height: 1fr;
    background: {SURFACE};
    padding: 0;
}}

#diag-header {{
    height: 1;
    padding: 0 1;
    background: {SURFACE};
    color: {SUB_TEXT};
    border-bottom: solid {BORDER};
}}

ListView {{
    background: {SURFACE};
    color: {TEXT};
}}

ListView > ListItem {{
    padding: 0 1;
    height: 1;
}}

ListView > ListItem:hover {{
    background: {OVERLAY};
}}

/* ── Status Bar ── */
#status-bar {{
    height: 1;
    background: {MANTLE};
    color: {SUB_TEXT};
    padding: 0 1;
}}

#status-bar > Static {{
    height: 1;
    padding: 0 1;
}}

#sb-left {{
    width: 1fr;
}}

#sb-right {{
    width: auto;
    content-align: right middle;
}}

/* ── Help Screen ── */
#help-screen {{
    background: {BASE};
    color: {TEXT};
    padding: 2 4;
}}

#help-screen > Static {{
    padding: 0;
}}
"""
