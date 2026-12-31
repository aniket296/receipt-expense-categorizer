"""Main Windows Desktop Bookkeeping Studio Application shell (Tkinter/TTK Light Theme)."""

from __future__ import annotations

import queue
import tkinter as tk
from pathlib import Path
from typing import Optional

from src.core.anomaly_and_tax import compute_bookkeeping_summary
from src.core.ledger_db import LedgerDatabase
from src.core.ml_classifier import LocalExpenseClassifier
from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.toolbar import StudioToolbar
from src.gui.styles import LightTheme, configure_light_theme
from src.utils.config import (
    get_currency_symbol,
    get_ledger_db_path,
    get_resource_path,
    get_review_confidence_threshold,
)
from src.utils.logger import GUI_LOG_QUEUE, get_logger


class ExpenseCategorizerApp:
    """High-DPI Light-Theme Bookkeeping & Local ML Categorization Studio."""

    def __init__(self, root: tk.Tk, db_path: Optional[Path] = None) -> None:
        self.root = root
        self.logger = get_logger()
        self.currency_symbol = get_currency_symbol()
        self.review_threshold = get_review_confidence_threshold()

        self.db = LedgerDatabase(db_path or get_ledger_db_path())
        self.classifier = LocalExpenseClassifier()
        self.classifier.train_from_db(self.db)

        self.root.title("Receipt and Expense Categorization Engine")
        self.root.geometry("1360x860")
        self.root.minsize(1100, 720)
        self._apply_icon()
        configure_light_theme(self.root)

        self.status_var = tk.StringVar(value="Ready  •  100% Offline SQLite Ledger & Local ML")

        self._build_layout()
        self.refresh_all()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(250, self._poll_log_queue)

    def _apply_icon(self) -> None:
        icon_path = get_resource_path("assets/app_icon.ico")
        if icon_path.exists():
            try:
                self.root.iconbitmap(default=str(icon_path))
            except tk.TclError:
                pass

    def _build_layout(self) -> None:
        outer = tk.Frame(self.root, bg=LightTheme.BG_CANVAS, padx=12, pady=10)
        outer.pack(fill=tk.BOTH, expand=True)

        self.toolbar = StudioToolbar(
            outer,
            on_import_csv=self.on_import_csv,
            on_retrain=self.on_retrain_and_reclassify,
            on_seed_demo=self.on_seed_demo,
            on_export_ledger_csv=self.on_export_ledger_csv,
            on_export_tax_csv=self.on_export_tax_csv,
            on_export_json=self.on_export_json,
        )
        self.toolbar.pack(fill=tk.X, pady=(0, 10))

        self.kpi_strip = KpiStrip(outer, currency_symbol=self.currency_symbol)
        self.kpi_strip.pack(fill=tk.X, pady=(0, 10))

        self.content_container = tk.Frame(outer, bg=LightTheme.BG_CANVAS)
        self.content_container.pack(fill=tk.BOTH, expand=True)

        # Bottom status bar
        status_bar = tk.Frame(
            self.root,
            bg=LightTheme.BG_HEADER,
            highlightbackground=LightTheme.BORDER,
            highlightthickness=1,
            padx=12,
            pady=4,
        )
        status_bar.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Label(
            status_bar,
            textvariable=self.status_var,
            bg=LightTheme.BG_HEADER,
            fg=LightTheme.TEXT_MUTED,
            font=LightTheme.FONT_SMALL,
        ).pack(side=tk.LEFT)

    def refresh_all(self) -> None:
        summary = compute_bookkeeping_summary(self.db, review_threshold=self.review_threshold)
        self.kpi_strip.update_summary(summary)

    def set_status(self, message: str) -> None:
        self.status_var.set(message)
        self.logger.info(message)

    def _poll_log_queue(self) -> None:
        try:
            while True:
                msg = GUI_LOG_QUEUE.get_nowait()
                self.status_var.set(msg)
        except queue.Empty:
            pass
        if self.root.winfo_exists():
            self.root.after(300, self._poll_log_queue)

    # Action handlers (fully wired in Sub-Phase 3.4 alongside charts & 5-tab workspace)
    def on_import_csv(self) -> None:
        self.set_status("Select a bank statement CSV to import.")

    def on_retrain_and_reclassify(self) -> None:
        stats = self.classifier.train_from_db(self.db)
        reclass = self.classifier.reclassify_unreviewed(self.db, self.review_threshold)
        self.refresh_all()
        self.set_status(
            f"Retrained local ML ({stats['sample_count']} samples, {stats['vocab_size']} terms) — "
            f"reclassified {reclass['updated_count']} unreviewed transactions."
        )

    def on_seed_demo(self) -> None:
        from src.core.demo_seeder import seed_demo_bookkeeping

        res = seed_demo_bookkeeping(self.db, self.classifier, self.review_threshold)
        self.refresh_all()
        self.set_status(
            f"Seeded {res['transactions_count']} demo transactions & {res['rules_count']} rules "
            f"({res['needs_review_count']} queued for review)."
        )

    def on_export_ledger_csv(self) -> None:
        self.set_status("Ledger CSV export ready.")

    def on_export_tax_csv(self) -> None:
        self.set_status("Tax-Prep CSV export ready.")

    def on_export_json(self) -> None:
        self.set_status("Snapshot JSON export ready.")

    def on_close(self) -> None:
        self.db.close()
        self.root.destroy()
