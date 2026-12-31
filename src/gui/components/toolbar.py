"""Top studio action toolbar with grouped Import/ML and Bookkeeping/Tax Export controls."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from src.gui.styles import LightTheme


class StudioToolbar(tk.Frame):
    """Crisp white studio header bar with brand title and grouped action buttons."""

    def __init__(
        self,
        parent: tk.Widget,
        on_import_csv: Callable[[], None],
        on_retrain: Callable[[], None],
        on_seed_demo: Callable[[], None],
        on_export_ledger_csv: Callable[[], None],
        on_export_tax_csv: Callable[[], None],
        on_export_json: Callable[[], None],
    ) -> None:
        super().__init__(
            parent,
            bg=LightTheme.BG_CARD,
            highlightbackground=LightTheme.BORDER,
            highlightthickness=1,
            padx=14,
            pady=10,
        )

        # Left Brand Header
        brand_frame = tk.Frame(self, bg=LightTheme.BG_CARD)
        brand_frame.pack(side=tk.LEFT, padx=(0, 18))

        tk.Label(
            brand_frame,
            text="Receipt & Expense Categorizer",
            bg=LightTheme.BG_CARD,
            fg=LightTheme.TEXT_PRIMARY,
            font=LightTheme.FONT_TITLE,
        ).pack(anchor="w")

        tk.Label(
            brand_frame,
            text="100% Offline Bookkeeping Studio  •  Local TF-IDF/NB ML  •  ACID SQLite",
            bg=LightTheme.BG_CARD,
            fg=LightTheme.TEXT_MUTED,
            font=LightTheme.FONT_SMALL,
        ).pack(anchor="w")

        # Vertical Divider
        tk.Frame(self, bg=LightTheme.BORDER, width=1).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=2)

        # Group 1: Import & Local ML
        ml_group = tk.Frame(self, bg=LightTheme.BG_CARD)
        ml_group.pack(side=tk.LEFT, padx=(4, 12))

        ttk.Label(ml_group, text="IMPORT & LOCAL ML", style="ToolbarGroup.TLabel").pack(anchor="w", pady=(0, 3))
        ml_btns = tk.Frame(ml_group, bg=LightTheme.BG_CARD)
        ml_btns.pack(anchor="w")

        ttk.Button(
            ml_btns,
            text="📂 Import Bank CSV...",
            style="Primary.TButton",
            command=on_import_csv,
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            ml_btns,
            text="🧠 Retrain & Reclassify",
            style="Cobalt.TButton",
            command=on_retrain,
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            ml_btns,
            text="✨ Seed Demo Statement",
            command=on_seed_demo,
        ).pack(side=tk.LEFT)

        # Vertical Divider
        tk.Frame(self, bg=LightTheme.BORDER, width=1).pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=2)

        # Group 2: Bookkeeping & Tax Exports
        export_group = tk.Frame(self, bg=LightTheme.BG_CARD)
        export_group.pack(side=tk.LEFT, padx=(4, 0))

        ttk.Label(export_group, text="BOOKKEEPING & TAX EXPORTS", style="ToolbarGroup.TLabel").pack(
            anchor="w", pady=(0, 3)
        )
        exp_btns = tk.Frame(export_group, bg=LightTheme.BG_CARD)
        exp_btns.pack(anchor="w")

        ttk.Button(
            exp_btns,
            text="📊 Ledger CSV",
            command=on_export_ledger_csv,
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            exp_btns,
            text="🧾 Tax-Prep CSV",
            command=on_export_tax_csv,
        ).pack(side=tk.LEFT, padx=(0, 6))

        ttk.Button(
            exp_btns,
            text="💾 Snapshot JSON",
            command=on_export_json,
        ).pack(side=tk.LEFT)
