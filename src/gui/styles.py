"""Crisp Paper-Alabaster & Forest-Emerald / Cobalt-Ledger LIGHT Theme for Tkinter/TTK."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class LightTheme:
    """Project-specific light-mode palette and typography constants."""

    # Surfaces
    BG_CANVAS = "#F4F6F8"        # Soft Paper-Alabaster Canvas
    BG_CARD = "#FFFFFF"          # Pure-White Elevated Card / Panel Surface
    BG_HEADER = "#EEF2F6"        # Subtle Tinted Header / Alternate Row Surface
    BORDER = "#CBD5E1"           # Crisp Structural Border / Divider
    GRIDLINE = "#E2E8F0"         # Subtle Chart Gridline

    # Brand & Semantic Accents
    ACCENT_EMERALD = "#059669"   # Tax-Deductible, Income & Primary Actions
    ACCENT_EMERALD_HOVER = "#047857"
    ACCENT_COBALT = "#2563EB"    # Local ML Predictions, Active Tabs & Rules
    ACCENT_COBALT_HOVER = "#1D4ED8"
    ACCENT_AMBER = "#D97706"     # Needs Review Queue & Subscription Price Creep
    ACCENT_CRIMSON = "#DC2626"   # Expense Outflow & Duplicate Warnings

    # Typography
    TEXT_PRIMARY = "#0F172A"     # Deep Charcoal-Slate
    TEXT_MUTED = "#475569"       # Muted Slate
    TEXT_ON_ACCENT = "#FFFFFF"

    # Interactive & Table Row Tints
    SELECT_BG = "#DBEAFE"        # Light Cobalt Selection Highlight
    ROW_ALT_BG = "#F8FAFC"
    ROW_REVIEW_BG = "#FEF3C7"    # Soft Amber Tint for Needs Review rows
    ROW_TAX_BG = "#ECFDF5"       # Soft Emerald Tint for Tax-Deductible rows
    ROW_ALERT_BG = "#FEE2E2"     # Soft Crimson Tint for Duplicate / Creep alerts

    # Fonts
    FONT_FAMILY = "Segoe UI"
    FONT_MONO = "Consolas"

    FONT_TITLE = ("Segoe UI", 13, "bold")
    FONT_SUBTITLE = ("Segoe UI", 9)
    FONT_SECTION = ("Segoe UI", 10, "bold")
    FONT_BODY = ("Segoe UI", 9)
    FONT_BODY_BOLD = ("Segoe UI", 9, "bold")
    FONT_SMALL = ("Segoe UI", 8)
    FONT_KPI_VALUE = ("Consolas", 16, "bold")
    FONT_MONO_BODY = ("Consolas", 9)

    # Accessible Chart Palette (Light Theme)
    CHART_PALETTE = [
        "#2563EB",  # Cobalt-Ledger
        "#059669",  # Forest-Emerald
        "#D97706",  # Warm Amber
        "#7C3AED",  # Indigo Violet
        "#0891B2",  # Teal Cyan
        "#DC2626",  # Crimson
    ]


def configure_light_theme(root: tk.Tk | tk.Toplevel) -> ttk.Style:
    """Apply the Paper-Alabaster light theme cleanly across all ttk widgets."""
    root.configure(bg=LightTheme.BG_CANVAS)

    style = ttk.Style(root)
    style.theme_use("clam")

    # Base widget defaults
    style.configure(
        ".",
        background=LightTheme.BG_CANVAS,
        foreground=LightTheme.TEXT_PRIMARY,
        font=LightTheme.FONT_BODY,
        bordercolor=LightTheme.BORDER,
        focuscolor=LightTheme.ACCENT_COBALT,
    )

    # Frames & Labels
    style.configure("TFrame", background=LightTheme.BG_CANVAS)
    style.configure("Card.TFrame", background=LightTheme.BG_CARD, relief="solid", borderwidth=1)
    style.configure("Toolbar.TFrame", background=LightTheme.BG_CARD)
    style.configure("Header.TFrame", background=LightTheme.BG_HEADER)

    style.configure(
        "TLabel",
        background=LightTheme.BG_CANVAS,
        foreground=LightTheme.TEXT_PRIMARY,
        font=LightTheme.FONT_BODY,
    )
    style.configure(
        "Card.TLabel",
        background=LightTheme.BG_CARD,
        foreground=LightTheme.TEXT_PRIMARY,
        font=LightTheme.FONT_BODY,
    )
    style.configure(
        "CardMuted.TLabel",
        background=LightTheme.BG_CARD,
        foreground=LightTheme.TEXT_MUTED,
        font=LightTheme.FONT_SMALL,
    )
    style.configure(
        "CardTitle.TLabel",
        background=LightTheme.BG_CARD,
        foreground=LightTheme.TEXT_PRIMARY,
        font=LightTheme.FONT_SECTION,
    )
    style.configure(
        "ToolbarGroup.TLabel",
        background=LightTheme.BG_CARD,
        foreground=LightTheme.TEXT_MUTED,
        font=("Segoe UI", 8, "bold"),
    )

    # Buttons
    style.configure(
        "TButton",
        background=LightTheme.BG_CARD,
        foreground=LightTheme.TEXT_PRIMARY,
        bordercolor=LightTheme.BORDER,
        lightcolor=LightTheme.BG_CARD,
        darkcolor=LightTheme.BORDER,
        padding=(10, 5),
        font=LightTheme.FONT_BODY_BOLD,
    )
    style.map(
        "TButton",
        background=[("active", LightTheme.BG_HEADER), ("pressed", LightTheme.SELECT_BG)],
        foreground=[("disabled", LightTheme.TEXT_MUTED)],
    )

    style.configure(
        "Primary.TButton",
        background=LightTheme.ACCENT_EMERALD,
        foreground=LightTheme.TEXT_ON_ACCENT,
        bordercolor=LightTheme.ACCENT_EMERALD,
        padding=(11, 5),
        font=LightTheme.FONT_BODY_BOLD,
    )
    style.map(
        "Primary.TButton",
        background=[("active", LightTheme.ACCENT_EMERALD_HOVER), ("pressed", "#065F46")],
        foreground=[("disabled", "#E2E8F0")],
    )

    style.configure(
        "Cobalt.TButton",
        background=LightTheme.ACCENT_COBALT,
        foreground=LightTheme.TEXT_ON_ACCENT,
        bordercolor=LightTheme.ACCENT_COBALT,
        padding=(11, 5),
        font=LightTheme.FONT_BODY_BOLD,
    )
    style.map(
        "Cobalt.TButton",
        background=[("active", LightTheme.ACCENT_COBALT_HOVER), ("pressed", "#1E40AF")],
        foreground=[("disabled", "#E2E8F0")],
    )

    style.configure(
        "Danger.TButton",
        background=LightTheme.BG_CARD,
        foreground=LightTheme.ACCENT_CRIMSON,
        bordercolor=LightTheme.ACCENT_CRIMSON,
        padding=(9, 5),
        font=LightTheme.FONT_BODY_BOLD,
    )
    style.map(
        "Danger.TButton",
        background=[("active", LightTheme.ROW_ALERT_BG)],
    )

    # Inputs (Entry, Combobox, Checkbutton)
    style.configure(
        "TEntry",
        fieldbackground=LightTheme.BG_CARD,
        foreground=LightTheme.TEXT_PRIMARY,
        insertcolor=LightTheme.TEXT_PRIMARY,
        bordercolor=LightTheme.BORDER,
        padding=(6, 4),
    )
    style.configure(
        "TCombobox",
        fieldbackground=LightTheme.BG_CARD,
        background=LightTheme.BG_HEADER,
        foreground=LightTheme.TEXT_PRIMARY,
        arrowcolor=LightTheme.TEXT_PRIMARY,
        bordercolor=LightTheme.BORDER,
        padding=(6, 4),
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", LightTheme.BG_CARD)],
        foreground=[("readonly", LightTheme.TEXT_PRIMARY)],
        selectbackground=[("readonly", LightTheme.SELECT_BG)],
        selectforeground=[("readonly", LightTheme.TEXT_PRIMARY)],
    )
    style.configure(
        "Card.TCheckbutton",
        background=LightTheme.BG_CARD,
        foreground=LightTheme.TEXT_PRIMARY,
        font=LightTheme.FONT_BODY,
    )

    # Notebook (Tabs)
    style.configure(
        "TNotebook",
        background=LightTheme.BG_CANVAS,
        borderwidth=0,
        tabmargins=(2, 4, 2, 0),
    )
    style.configure(
        "TNotebook.Tab",
        background=LightTheme.BG_HEADER,
        foreground=LightTheme.TEXT_MUTED,
        padding=(12, 7),
        font=LightTheme.FONT_BODY_BOLD,
        bordercolor=LightTheme.BORDER,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", LightTheme.BG_CARD), ("active", "#E2E8F0")],
        foreground=[("selected", LightTheme.ACCENT_COBALT), ("active", LightTheme.TEXT_PRIMARY)],
    )

    # Treeview
    style.configure(
        "Treeview",
        background=LightTheme.BG_CARD,
        fieldbackground=LightTheme.BG_CARD,
        foreground=LightTheme.TEXT_PRIMARY,
        rowheight=26,
        bordercolor=LightTheme.BORDER,
        font=LightTheme.FONT_BODY,
    )
    style.configure(
        "Treeview.Heading",
        background=LightTheme.BG_HEADER,
        foreground=LightTheme.TEXT_PRIMARY,
        font=LightTheme.FONT_BODY_BOLD,
        relief="flat",
        padding=(6, 6),
    )
    style.map(
        "Treeview",
        background=[("selected", LightTheme.SELECT_BG)],
        foreground=[("selected", LightTheme.TEXT_PRIMARY)],
    )
    style.map(
        "Treeview.Heading",
        background=[("active", "#E2E8F0")],
    )

    # Scrollbar
    style.configure(
        "Vertical.TScrollbar",
        background=LightTheme.BG_HEADER,
        troughcolor=LightTheme.BG_CANVAS,
        bordercolor=LightTheme.BORDER,
        arrowcolor=LightTheme.TEXT_MUTED,
    )

    # Ensure combobox dropdown popups also use crisp light colors
    root.option_add("*TCombobox*Listbox.background", LightTheme.BG_CARD)
    root.option_add("*TCombobox*Listbox.foreground", LightTheme.TEXT_PRIMARY)
    root.option_add("*TCombobox*Listbox.selectBackground", LightTheme.SELECT_BG)
    root.option_add("*TCombobox*Listbox.selectForeground", LightTheme.TEXT_PRIMARY)

    return style
