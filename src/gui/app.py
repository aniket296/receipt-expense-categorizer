"""Main Windows Desktop Bookkeeping Studio Application (Tkinter/TTK Light Theme)."""

from __future__ import annotations

import queue
import tkinter as tk
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional

from src.core.anomaly_and_tax import (
    compute_bookkeeping_summary,
    compute_tax_schedule,
    detect_duplicate_charges,
    detect_recurring_subscriptions,
)
from src.core.bank_csv_parser import parse_bank_csv
from src.core.demo_seeder import seed_demo_bookkeeping
from src.core.ledger_db import LedgerDatabase
from src.core.ml_classifier import LocalExpenseClassifier
from src.core.report_exporter import (
    export_bookkeeping_json,
    export_categorized_ledger_csv,
    export_tax_summary_csv,
)
from src.gui.components.expense_charts import ExpenseChartsPanel
from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.toolbar import StudioToolbar
from src.gui.components.workspace_tabs import WorkspaceTabs
from src.gui.styles import LightTheme, configure_light_theme
from src.models.expense_models import (
    CategoryDef,
    ClassificationSource,
    MerchantRule,
    PredictionResult,
)
from src.utils.config import (
    get_currency_symbol,
    get_exports_dir,
    get_ledger_db_path,
    get_resource_path,
    get_review_confidence_threshold,
)
from src.utils.logger import GUI_LOG_QUEUE, get_logger


class ExpenseCategorizerApp:
    """High-DPI Light-Theme Bookkeeping & Local ML Categorization Studio."""

    def __init__(self, root: tk.Tk | tk.Toplevel, db_path: Optional[Path] = None) -> None:
        self.root = root
        self.logger = get_logger()
        self.currency_symbol = get_currency_symbol()
        self.review_threshold = get_review_confidence_threshold()

        self.db = LedgerDatabase(db_path or get_ledger_db_path())
        self.classifier = LocalExpenseClassifier()
        self.classifier.train_from_db(self.db)

        self.root.title("Receipt and Expense Categorization Engine")
        self.root.geometry("1380x880")
        self.root.minsize(1120, 740)
        self._apply_icon()
        configure_light_theme(self.root)

        self._poll_after_id: Optional[str] = None
        self.status_var = tk.StringVar(value="Ready  •  100% Offline SQLite Ledger & Local ML")

        self._build_layout()
        self.refresh_all()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._poll_after_id = self.root.after(250, self._poll_log_queue)

    def _apply_icon(self) -> None:
        icon_path = get_resource_path("assets/app_icon.ico")
        if icon_path.exists():
            try:
                self.root.iconbitmap(str(icon_path))
            except tk.TclError:
                pass

    def _build_layout(self) -> None:
        outer = tk.Frame(self.root, bg=LightTheme.BG_CANVAS, padx=12, pady=10)
        outer.pack(fill=tk.BOTH, expand=True)

        # 1. Top Action Toolbar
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

        # 2. Upper 5-Card KPI Strip
        self.kpi_strip = KpiStrip(outer, currency_symbol=self.currency_symbol)
        self.kpi_strip.pack(fill=tk.X, pady=(0, 10))

        # 3. Middle Pure-Tkinter Light Canvas Charts
        self.charts_panel = ExpenseChartsPanel(outer, currency_symbol=self.currency_symbol)
        self.charts_panel.pack(fill=tk.X, pady=(0, 10))

        # 4. Bottom 5-Tab Workspace
        self.workspace_tabs = WorkspaceTabs(
            outer,
            currency_symbol=self.currency_symbol,
            review_threshold=self.review_threshold,
            on_approve_category=self.on_approve_category,
            on_delete_transaction=self.on_delete_transaction,
            on_save_receipt=self.on_save_receipt,
            on_test_prediction=self.on_test_prediction,
            on_add_rule=self.on_add_rule,
            on_delete_rule=self.on_delete_rule,
            on_save_category_tax=self.on_save_category_tax,
        )
        self.workspace_tabs.pack(fill=tk.BOTH, expand=True)

        # 5. Bottom Status Bar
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

    # ==================================================================
    # State Synchronization
    # ==================================================================
    def refresh_all(self) -> None:
        summary = compute_bookkeeping_summary(self.db, review_threshold=self.review_threshold)
        tax_rows = compute_tax_schedule(self.db)
        transactions = self.db.list_transactions()
        categories = self.db.list_categories()
        rules = self.db.list_merchant_rules(enabled_only=False)
        recurring = detect_recurring_subscriptions(transactions)
        duplicates = detect_duplicate_charges(transactions)
        model_stats = self.classifier.get_model_stats()

        self.kpi_strip.update_summary(summary)
        self.charts_panel.update_charts(summary)
        self.workspace_tabs.refresh_data(
            transactions=transactions,
            categories=categories,
            rules=rules,
            tax_rows=tax_rows,
            recurring=recurring,
            duplicates=duplicates,
            model_stats=model_stats,
        )

    def set_status(self, message: str) -> None:
        self.status_var.set(message)
        self.logger.info(message)

    def _poll_log_queue(self) -> None:
        self._poll_after_id = None
        try:
            while True:
                msg = GUI_LOG_QUEUE.get_nowait()
                self.status_var.set(msg)
        except queue.Empty:
            pass
        if self.root.winfo_exists():
            self._poll_after_id = self.root.after(300, self._poll_log_queue)

    # ==================================================================
    # Toolbar & Workflow Handlers
    # ==================================================================
    def import_csv_file(self, csv_path: str | Path, account_name: str = "Imported Statement") -> dict[str, int]:
        """Parse a bank CSV, classify each row via Rules + Local ML, and persist non-duplicates."""
        parsed = parse_bank_csv(csv_path, account_name=account_name)
        active_rules = self.db.list_merchant_rules(enabled_only=True)

        imported_count = 0
        duplicate_count = 0
        needs_review_count = 0

        for tx in parsed["transactions"]:
            pred = self.classifier.predict(tx.raw_description, rules=active_rules)
            tx.category_name = pred.category_name
            tx.confidence = pred.confidence
            tx.source = pred.source
            tx.reviewed = False

            inserted_id = self.db.insert_transaction(tx)
            if inserted_id is None:
                duplicate_count += 1
            else:
                imported_count += 1
                if pred.confidence < self.review_threshold:
                    needs_review_count += 1

        self.refresh_all()
        self.set_status(
            f"Imported {imported_count} transactions from {Path(csv_path).name} "
            f"({duplicate_count} duplicates skipped, {needs_review_count} queued for review)."
        )
        return {
            "imported": imported_count,
            "duplicates": duplicate_count,
            "needs_review": needs_review_count,
            "errors": len(parsed["errors"]),
        }

    def on_import_csv(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Import Bank Statement CSV",
            filetypes=[("CSV Bank Statements", "*.csv *.tsv *.txt"), ("All Files", "*.*")],
        )
        if not file_path:
            return
        account_label = Path(file_path).stem.replace("_", " ").strip()[:32] or "Bank Statement"
        result = self.import_csv_file(file_path, account_name=account_label)
        if result["errors"] > 0:
            messagebox.showwarning(
                "Import Completed with Warnings",
                f"Imported {result['imported']} rows ({result['duplicates']} duplicates skipped).\n"
                f"{result['errors']} rows had parsing issues and were skipped.",
            )

    def on_retrain_and_reclassify(self) -> None:
        stats = self.classifier.train_from_db(self.db)
        reclass = self.classifier.reclassify_unreviewed(self.db, self.review_threshold)
        self.refresh_all()
        self.set_status(
            f"Retrained local ML ({stats['sample_count']} samples, {stats['vocab_size']} terms)  •  "
            f"Reclassified {reclass['updated_count']} unreviewed items "
            f"({reclass['needs_review_count']} still need review)."
        )

    def on_seed_demo(self) -> None:
        res = seed_demo_bookkeeping(self.db, self.classifier, self.review_threshold)
        self.refresh_all()
        self.set_status(
            f"Seeded {res['transactions_count']} demo transactions & {res['rules_count']} merchant rules  •  "
            f"{res['needs_review_count']} items in Needs Review queue."
        )

    # ==================================================================
    # Workspace Tab Callbacks
    # ==================================================================
    def on_approve_category(self, tx_id: int, category_name: str) -> None:
        tx = self.db.get_transaction(tx_id)
        if tx is None:
            return
        self.db.update_transaction_category(
            tx_id=tx_id,
            category_name=category_name,
            confidence=1.0,
            source=ClassificationSource.MANUAL,
            reviewed=True,
        )
        self.db.add_training_sample(tx.normalized_merchant or tx.raw_description, category_name)
        stats = self.classifier.train_from_db(self.db)
        self.refresh_all()
        self.set_status(
            f"Approved '{tx.normalized_merchant}' → {category_name} & retrained local ML "
            f"({stats['sample_count']} samples)."
        )

    def on_delete_transaction(self, tx_id: int) -> None:
        if self.db.delete_transaction(tx_id):
            self.refresh_all()
            self.set_status(f"Deleted transaction #{tx_id}.")

    def on_save_receipt(self, tx_id: int, receipt_path: str, notes: str) -> None:
        if self.db.update_transaction_receipt(tx_id, receipt_path, notes):
            self.refresh_all()
            self.set_status(f"Saved receipt attachment & notes for transaction #{tx_id}.")

    def on_test_prediction(self, raw_description: str) -> PredictionResult:
        rules = self.db.list_merchant_rules(enabled_only=True)
        return self.classifier.predict(raw_description, rules=rules)

    def on_add_rule(self, pattern: str, is_regex: bool, category_name: str, priority: int) -> None:
        self.db.add_merchant_rule(
            MerchantRule(
                rule_id=None,
                pattern=pattern,
                is_regex=is_regex,
                category_name=category_name,
                priority=priority,
                enabled=True,
            )
        )
        self.classifier.reclassify_unreviewed(self.db, self.review_threshold)
        self.refresh_all()
        self.set_status(f"Added merchant rule '{pattern}' → {category_name} and refreshed unreviewed items.")

    def on_delete_rule(self, rule_id: int) -> None:
        if self.db.delete_merchant_rule(rule_id):
            self.refresh_all()
            self.set_status(f"Deleted merchant rule #{rule_id}.")

    def on_save_category_tax(self, category_name: str, tax_deductible: bool, rate_pct: Decimal) -> None:
        existing = self.db.get_category(category_name)
        if existing is None:
            return
        updated = CategoryDef(
            category_id=existing.category_id,
            name=existing.name,
            tax_deductible=tax_deductible,
            deduction_rate_pct=rate_pct,
            schedule_code=existing.schedule_code,
            color_hex=existing.color_hex,
        )
        self.db.upsert_category(updated)
        self.refresh_all()
        self.set_status(
            f"Updated tax setting for '{category_name}': "
            f"{'Deductible' if tax_deductible else 'Non-Deductible'} ({rate_pct:.0f}%)."
        )

    # ==================================================================
    # Exporters
    # ==================================================================
    def on_export_ledger_csv(self) -> None:
        default_dir = str(get_exports_dir())
        path = filedialog.asksaveasfilename(
            title="Export Categorized Ledger CSV",
            initialdir=default_dir,
            initialfile="categorized_ledger.csv",
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv")],
        )
        if not path:
            return
        count = export_categorized_ledger_csv(self.db.list_transactions(), path)
        self.set_status(f"Exported {count} transactions to {path}")

    def on_export_tax_csv(self) -> None:
        default_dir = str(get_exports_dir())
        path = filedialog.asksaveasfilename(
            title="Export Tax-Prep Deduction Summary CSV",
            initialdir=default_dir,
            initialfile="tax_prep_deductions.csv",
            defaultextension=".csv",
            filetypes=[("CSV Files", "*.csv")],
        )
        if not path:
            return
        count = export_tax_summary_csv(compute_tax_schedule(self.db), path)
        self.set_status(f"Exported {count} tax-deductible categories to {path}")

    def on_export_json(self) -> None:
        default_dir = str(get_exports_dir())
        path = filedialog.asksaveasfilename(
            title="Export Full Bookkeeping Snapshot JSON",
            initialdir=default_dir,
            initialfile="bookkeeping_snapshot.json",
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json")],
        )
        if not path:
            return
        summary = compute_bookkeeping_summary(self.db, self.review_threshold)
        tax_rows = compute_tax_schedule(self.db)
        transactions = self.db.list_transactions()
        export_bookkeeping_json(summary, tax_rows, transactions, path)
        self.set_status(f"Exported complete bookkeeping JSON snapshot to {path}")

    def on_close(self) -> None:
        if self._poll_after_id is not None:
            try:
                self.root.after_cancel(self._poll_after_id)
            except tk.TclError:
                pass
            self._poll_after_id = None
        self.db.close()
        if self.root.winfo_exists():
            self.root.destroy()
