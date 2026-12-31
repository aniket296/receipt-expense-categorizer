"""Full-stack End-to-End (E2E) GUI-to-SQLite workflow & regression tests."""

from __future__ import annotations

import csv
import json
import os
import tkinter as tk
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog

import pytest

from src.gui.app import ExpenseCategorizerApp
from src.gui.styles import LightTheme
from src.models.expense_models import ClassificationSource


def _boot_isolated_app(
    tk_root: tk.Tk,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> tuple[tk.Toplevel, ExpenseCategorizerApp, Path]:
    studio_dir = tmp_path / ".local_expense_categorizer"
    monkeypatch.setenv("STUDIO_DATA_DIR", str(studio_dir))
    monkeypatch.setenv("LEDGER_DB_FILENAME", "e2e_ledger.db")

    win = tk.Toplevel(tk_root)
    win.withdraw()
    app = ExpenseCategorizerApp(win)
    win.update_idletasks()
    return win, app, studio_dir / "e2e_ledger.db"


def test_e2e_app_boot_light_theme_and_clean_windows_sqlite_lock_release(
    tk_root: tk.Tk,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root, app, db_path = _boot_isolated_app(tk_root, monkeypatch, tmp_path)
    try:
        assert app.root.cget("bg") == LightTheme.BG_CANVAS
        assert app.toolbar is not None
        assert app.kpi_strip is not None
        assert app.charts_panel is not None
        assert len(app.workspace_tabs.tabs()) == 5
        assert db_path.exists()
    finally:
        app.on_close()

    # Confirm SQLite WAL/SHM file handles are fully released on Windows
    os.remove(db_path)
    assert not db_path.exists()


def test_e2e_seed_demo_full_studio_sync(
    tk_root: tk.Tk,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root, app, _ = _boot_isolated_app(tk_root, monkeypatch, tmp_path)
    try:
        app.on_seed_demo()
        root.update()

        # KPI Strip populated with positive metrics
        assert app.kpi_strip.card_expenses.value_var.get() != "$0.00"
        assert app.kpi_strip.card_tax.value_var.get() != "$0.00"
        assert app.kpi_strip.card_auto_ml.value_var.get() != "0.0%"
        assert int(app.kpi_strip.card_review.value_var.get()) >= 6
        assert app.kpi_strip.card_income.value_var.get() != "$0.00"

        # Charts rendered
        assert len(app.charts_panel.cat_canvas.find_all()) > 0
        assert len(app.charts_panel.cash_canvas.find_all()) > 0

        # All 5 tabs populated accurately
        tabs = app.workspace_tabs
        assert len(tabs.tx_tree.get_children()) == 64
        assert len(tabs.receipt_tree.get_children()) == 64
        assert len(tabs.rules_tree.get_children()) == 3
        assert len(tabs.tax_tree.get_children()) >= 5
        assert len(tabs.sub_tree.get_children()) >= 3
        assert len(tabs.dup_tree.get_children()) == 1

        # Verify at least 1 recurring subscription price increase is displayed
        sub_statuses = [
            tabs.sub_tree.item(iid, "values")[6] for iid in tabs.sub_tree.get_children()
        ]
        assert any("Price Increased" in st for st in sub_statuses)
    finally:
        app.on_close()


def test_e2e_csv_import_auto_classify_and_duplicate_skip(
    tk_root: tk.Tk,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root, app, _ = _boot_isolated_app(tk_root, monkeypatch, tmp_path)
    try:
        app.on_seed_demo()
        initial_count = len(app.db.list_transactions())

        csv_file = tmp_path / "chase_statement.csv"
        csv_file.write_text(
            "Transaction Date,Description,Amount\n"
            "2026-12-29,POS DEBIT AWS CLOUD SERVICES XXXX9911,($120.00)\n"
            "2026-12-29,SQ *BLUE BOTTLE COFFEE #441,-6.50\n"
            "2026-12-30,STRIPE PAYOUT #10099,2800.00\n"
            "2026-12-30,WHOLE FOODS MARKET #102,-95.40\n"
            "2026-12-31,ZIRCONIA NOVEL VENDOR 88,-55.00\n",
            encoding="utf-8",
        )

        monkeypatch.setattr(filedialog, "askopenfilename", lambda **_: str(csv_file))
        app.on_import_csv()
        root.update()

        assert len(app.db.list_transactions()) == initial_count + 5
        assert len(app.workspace_tabs.tx_tree.get_children()) == initial_count + 5

        # Re-importing the exact same CSV must add 0 duplicates
        app.on_import_csv()
        root.update()
        assert len(app.db.list_transactions()) == initial_count + 5
        assert "5 duplicates skipped" in app.status_var.get()
    finally:
        app.on_close()


def test_e2e_live_active_learning_and_merchant_rule_reclassify(
    tk_root: tk.Tk,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root, app, _ = _boot_isolated_app(tk_root, monkeypatch, tmp_path)
    try:
        app.on_seed_demo()
        root.update()

        tabs = app.workspace_tabs
        initial_review = int(app.kpi_strip.card_review.value_var.get())
        initial_samples = len(app.db.list_training_samples())
        assert initial_review >= 2

        # Filter to Needs Review and select the first low-confidence unreviewed item
        tabs.view_filter_var.set(f"Needs Review (<{int(app.review_threshold * 100)}%)")
        tabs._render_transactions_table()
        review_iids = list(tabs.tx_tree.get_children())
        assert len(review_iids) >= 2

        first_iid = review_iids[0]
        tabs.tx_tree.selection_set(first_iid)
        tabs._on_tx_row_selected()
        tabs.assign_cat_var.set("Office Supplies")
        tabs._handle_approve_clicked()
        root.update()

        assert int(app.kpi_strip.card_review.value_var.get()) == initial_review - 1
        assert len(app.db.list_training_samples()) == initial_samples + 1
        assert f"Training Samples: {app.classifier.get_model_stats()['sample_count']}" in tabs.ml_stats_var.get()

        # Add a deterministic MerchantRule matching the second unreviewed item
        second_tx = app.db.get_transaction(int(review_iids[1]))
        assert second_tx is not None
        tabs.rule_pattern_var.set(second_tx.normalized_merchant)
        tabs.rule_regex_var.set(False)
        tabs.rule_cat_var.set("Hardware & Equipment")
        tabs.rule_priority_var.set("1")
        tabs._handle_add_rule()
        app.on_retrain_and_reclassify()
        root.update()

        refreshed_second = app.db.get_transaction(int(review_iids[1]))
        assert refreshed_second is not None
        assert refreshed_second.category_name == "Hardware & Equipment"
        assert refreshed_second.source == ClassificationSource.RULE
        assert refreshed_second.confidence == 1.0
    finally:
        app.on_close()


def test_e2e_receipt_attachment_tax_update_and_export_round_trip(
    tk_root: tk.Tk,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root, app, _ = _boot_isolated_app(tk_root, monkeypatch, tmp_path)
    try:
        app.on_seed_demo()
        root.update()

        tabs = app.workspace_tabs
        first_tx = app.db.list_transactions()[0]
        assert first_tx.tx_id is not None

        # 1. Attach local receipt & note via Tab 2
        receipt_file = tmp_path / "aws_invoice.pdf"
        receipt_file.write_bytes(b"%PDF-1.4 receipt")
        tabs.receipt_tree.selection_set(str(first_tx.tx_id))
        tabs._on_receipt_row_selected()
        tabs.receipt_path_var.set(str(receipt_file))
        tabs.receipt_notes_var.set("Q4 cloud infrastructure invoice")
        tabs._handle_save_receipt_clicked()
        root.update()

        saved_tx = app.db.get_transaction(first_tx.tx_id)
        assert saved_tx is not None
        assert saved_tx.receipt_path == str(receipt_file)
        assert saved_tx.notes == "Q4 cloud infrastructure invoice"

        # 2. Update Business Meals deduction rate via Tab 4
        tabs.tax_edit_cat_var.set("Business Meals")
        tabs._on_tax_cat_selected()
        tabs.tax_edit_deductible_var.set(True)
        tabs.tax_edit_rate_var.set("50.00")
        tabs._handle_save_tax_setting()
        root.update()

        # 3. Export Ledger CSV, Tax-Prep CSV, and Snapshot JSON via toolbar handlers
        ledger_csv = tmp_path / "out_ledger.csv"
        tax_csv = tmp_path / "out_tax.csv"
        snap_json = tmp_path / "out_snapshot.json"

        monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **_: str(ledger_csv))
        app.on_export_ledger_csv()

        monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **_: str(tax_csv))
        app.on_export_tax_csv()

        monkeypatch.setattr(filedialog, "asksaveasfilename", lambda **_: str(snap_json))
        app.on_export_json()

        # Verify all 3 exported files round-trip cleanly
        with ledger_csv.open("r", encoding="utf-8-sig") as fh:
            ledger_rows = list(csv.DictReader(fh))
        assert len(ledger_rows) == 64
        assert any(r["Receipt_Path"] == str(receipt_file) for r in ledger_rows)

        with tax_csv.open("r", encoding="utf-8-sig") as fh:
            tax_rows = list(csv.DictReader(fh))
        assert len(tax_rows) >= 5
        assert all(Decimal(r["Deductible_Amount"]) > Decimal("0.00") for r in tax_rows)

        snap = json.loads(snap_json.read_text(encoding="utf-8"))
        assert snap["schema_version"] == "1.0"
        assert snap["summary"]["total_transactions"] == 64
        assert Decimal(snap["summary"]["net_cashflow"]) == (
            Decimal(snap["summary"]["total_income"]) - Decimal(snap["summary"]["total_expenses"])
        )
        assert len(snap["transactions"]) == 64
        assert len(snap["tax_schedule"]) == len(tax_rows)
    finally:
        app.on_close()
