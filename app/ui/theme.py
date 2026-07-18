"""
app/ui/theme.py
================
The design system. Every color, spacing value, radius, and font used
anywhere in the app is defined here — nowhere else. If a widget needs a
new color, it gets added here first, not hardcoded at the call site.

AESTHETIC BRIEF (for anyone editing this file later):
Professional laboratory / measurement instrument. Think Fluke multimeters,
RME audio interfaces, oscilloscope UIs — precise, calm, low-saturation,
purposeful color. NOT cyberpunk, NOT gaming RGB, NOT flat "SaaS dashboard"
either. Every color used at full saturation should mean something specific
(recording = amber-red, connected = calibrated green, selected = instrument
blue) rather than being decorative.
"""

from PyQt5 import QtGui


class Colors:
    """All color tokens. Hex strings (for QSS) — use QtGui.QColor(Colors.X)
    when a QColor object is needed instead of a string."""

    # ── Surfaces (darkest to lightest) ──────────────────────────
    bg_void      = "#0D0F13"   # window background, behind everything
    bg_base      = "#14171C"   # nav rail, title bar
    bg_panel     = "#1A1E25"   # workspace background
    bg_surface   = "#20242C"   # card resting state
    bg_elevated  = "#262B34"   # card hover state / popover
    bg_pressed   = "#1C2028"   # button pressed state

    # ── Borders ──────────────────────────────────────────────────
    border_subtle = "#262B34"
    border_default = "#323844"
    border_strong  = "#454C5A"
    border_focus   = "#5B8DEF"

    # ── Text ─────────────────────────────────────────────────────
    text_primary   = "#E8EAED"
    text_secondary = "#9AA3AE"
    text_tertiary  = "#5B6470"
    text_disabled  = "#3E4450"
    text_on_accent = "#0D0F13"

    # ── Accent — instrument blue (selection, links, primary actions) ──
    accent            = "#5B8DEF"
    accent_hover       = "#6E9BF2"
    accent_pressed     = "#4A7BD8"
    accent_soft_bg     = "#1B2740"   # accent at low opacity, pre-blended for bg

    # ── Status colors — each one means exactly one thing ─────────
    status_good     = "#3DDC84"   # connected, in-tune, match found
    status_good_bg  = "#132A1E"
    status_warn     = "#E8A33D"   # recording, sharp/flat, searching
    status_warn_bg  = "#2E2312"
    status_error    = "#E5484D"   # disconnected error, no match, clipping
    status_error_bg = "#2E1618"
    status_info     = "#5B8DEF"
    status_info_bg  = "#1B2740"

    # ── Data visualization ─────────────────────────────────────────
    viz_waveform      = "#5FD4C4"   # teal — the primary signal color
    viz_waveform_glow = "#5FD4C433"
    viz_spectrum      = "#5B8DEF"
    viz_spectrum_peak = "#E8A33D"   # dominant/peak frequency marker
    viz_waterfall_lo  = "#14171C"   # waterfall colormap: quiet
    viz_waterfall_mid = "#2D5A8C"
    viz_waterfall_hi  = "#5FD4C4"
    viz_waterfall_peak= "#F2C572"   # loudest bins
    viz_needle        = "#E8EAED"
    viz_needle_intune = "#3DDC84"

    # ── Shadows (used with QGraphicsDropShadowEffect, not QSS) ───
    shadow_color = QtGui.QColor(0, 0, 0, 140)


class Spacing:
    """8px-ish grid. Use these instead of magic numbers."""
    xxs = 4
    xs  = 8
    sm  = 12
    md  = 16
    lg  = 24
    xl  = 32
    xxl = 48
    xxxl = 64


class Radius:
    sm = 6
    md = 10
    lg = 14
    xl = 20
    pill = 999


class Typography:
    """Font families with sane fallback chains — no bundled font files,
    everything here exists on a stock Linux/Mac/Windows install."""
    family_ui = '"Inter", "Segoe UI", "SF Pro Display", "Helvetica Neue", Arial, sans-serif'
    family_mono = '"JetBrains Mono", "Cascadia Code", "Consolas", "Menlo", monospace'

    # Parsed fallback chains for QFont.setFamilies() — the family_ui /
    # family_mono strings above are CSS-style (for QSS); QFont wants a
    # plain list, so this is the single place that conversion happens
    # rather than every widget hardcoding "Inter" or "JetBrains Mono"
    # as a literal and quietly drifting out of sync with the QSS.
    _ui_chain = ["Inter", "Segoe UI", "SF Pro Display", "Helvetica Neue", "Arial"]
    _mono_chain = ["JetBrains Mono", "Cascadia Code", "Consolas", "Menlo", "monospace"]

    size_display = 40   # tuner big note, splash title
    size_h1 = 24
    size_h2 = 18
    size_h3 = 15
    size_body = 13
    size_small = 11
    size_micro = 9

    @staticmethod
    def ui_font(size: int, weight=None) -> "QtGui.QFont":
        from PyQt5 import QtGui
        f = QtGui.QFont()
        f.setFamilies(Typography._ui_chain)
        f.setPixelSize(size)
        if weight is not None:
            f.setWeight(weight)
        return f

    @staticmethod
    def mono_font(size: int, weight=None) -> "QtGui.QFont":
        from PyQt5 import QtGui
        f = QtGui.QFont()
        f.setFamilies(Typography._mono_chain)
        f.setPixelSize(size)
        if weight is not None:
            f.setWeight(weight)
        return f


# ─────────────────────────────────────────────────────────────────
#  QSS STYLESHEET
#  Applied once, globally, at app startup (see main.py).
#  Custom-painted widgets (waveform/spectrum/waterfall/needle) do their
#  own thing in paintEvent and mostly ignore QSS — this covers every
#  standard Qt widget: buttons, labels, checkboxes, scrollbars, etc.
# ─────────────────────────────────────────────────────────────────
def build_stylesheet() -> str:
    C = Colors
    T = Typography
    R = Radius
    S = Spacing

    return f"""
    /* ───────── Base ───────── */
    QWidget {{
        background-color: transparent;
        color: {C.text_primary};
        font-family: {T.family_ui};
        font-size: {T.size_body}px;
    }}

    QMainWindow, #WorkspaceContainer {{
        background-color: {C.bg_panel};
    }}

    /* ───────── Labels ───────── */
    QLabel {{
        background: transparent;
        color: {C.text_primary};
    }}
    QLabel[variant="secondary"] {{ color: {C.text_secondary}; }}
    QLabel[variant="tertiary"]  {{ color: {C.text_tertiary}; }}
    QLabel[variant="mono"] {{ font-family: {T.family_mono}; }}
    QLabel[variant="h1"] {{ font-size: {T.size_h1}px; font-weight: 600; }}
    QLabel[variant="h2"] {{ font-size: {T.size_h2}px; font-weight: 600; }}
    QLabel[variant="h3"] {{ font-size: {T.size_h3}px; font-weight: 600; color: {C.text_secondary}; }}

    /* ───────── Buttons ───────── */
    QPushButton {{
        background-color: {C.bg_surface};
        border: 1px solid {C.border_default};
        border-radius: {R.md}px;
        padding: {S.xs}px {S.md}px;
        color: {C.text_primary};
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {C.bg_elevated};
        border: 1px solid {C.border_strong};
    }}
    QPushButton:pressed {{
        background-color: {C.bg_pressed};
        padding-top: {S.xs + 1}px;
    }}
    QPushButton:disabled {{
        color: {C.text_disabled};
        border-color: {C.border_subtle};
    }}
    QPushButton[variant="primary"] {{
        background-color: {C.accent};
        border: 1px solid {C.accent};
        color: {C.text_on_accent};
        font-weight: 600;
    }}
    QPushButton[variant="primary"]:hover {{ background-color: {C.accent_hover}; }}
    QPushButton[variant="primary"]:pressed {{ background-color: {C.accent_pressed}; }}

    QPushButton[variant="danger"] {{
        background-color: {C.status_error_bg};
        border: 1px solid {C.status_error};
        color: {C.status_error};
        font-weight: 600;
    }}
    QPushButton[variant="danger"]:hover {{ background-color: #3A1A1C; }}

    QPushButton[variant="ghost"] {{
        background-color: transparent;
        border: 1px solid transparent;
    }}
    QPushButton[variant="ghost"]:hover {{
        background-color: {C.bg_surface};
    }}

    /* ───────── Line edits / combo / spin ───────── */
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {C.bg_base};
        border: 1px solid {C.border_default};
        border-radius: {R.sm}px;
        padding: {S.xs}px {S.sm}px;
        color: {C.text_primary};
        selection-background-color: {C.accent};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1px solid {C.border_focus};
    }}
    QComboBox::drop-down {{ border: none; width: 24px; }}
    QComboBox QAbstractItemView {{
        background-color: {C.bg_surface};
        border: 1px solid {C.border_default};
        selection-background-color: {C.accent_soft_bg};
        outline: none;
        padding: {S.xxs}px;
    }}

    /* ───────── Checkbox ───────── */
    QCheckBox {{ spacing: {S.xs}px; color: {C.text_primary}; }}
    QCheckBox::indicator {{
        width: 18px; height: 18px;
        border-radius: {R.sm - 2}px;
        border: 1px solid {C.border_strong};
        background: {C.bg_base};
    }}
    QCheckBox::indicator:checked {{
        background: {C.accent};
        border: 1px solid {C.accent};
    }}

    /* ───────── Scrollbars — thin, unobtrusive ───────── */
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {C.border_strong};
        border-radius: 4px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {C.text_tertiary}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {C.border_strong};
        border-radius: 4px;
        min-width: 24px;
    }}

    /* ───────── Tooltip ───────── */
    QToolTip {{
        background-color: {C.bg_elevated};
        color: {C.text_primary};
        border: 1px solid {C.border_default};
        border-radius: {R.sm}px;
        padding: {S.xs}px;
    }}

    /* ───────── List / table ───────── */
    QListWidget, QTableWidget {{
        background-color: {C.bg_surface};
        border: 1px solid {C.border_subtle};
        border-radius: {R.md}px;
        outline: none;
    }}
    QListWidget::item {{
        padding: {S.sm}px;
        border-radius: {R.sm}px;
    }}
    QListWidget::item:selected {{
        background-color: {C.accent_soft_bg};
        color: {C.text_primary};
    }}
    QListWidget::item:hover:!selected {{
        background-color: {C.bg_elevated};
    }}

    QSlider::groove:horizontal {{
        height: 4px;
        background: {C.border_default};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {C.accent};
        width: 16px; height: 16px;
        margin: -6px 0;
        border-radius: 8px;
    }}
    """
