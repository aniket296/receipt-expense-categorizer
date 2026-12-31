"""Automated frontend Tkinter/TTK tests for Light-Theme styles, toolbar, KPI strip, charts, and 5-tab workspace."""

from __future__ import annotations

import os
import tkinter as tk
from decimal import Decimal
from pathlib import Path
from tkinter import ttk

import pytest

from src.gui.components.expense_charts import ExpenseChartsPanel
from src.gui.components.kpi_strip import KpiStrip
from src.gui.components.toolbar import StudioToolbar
from src.gui.components.workspace_tabs import WorkspaceTabs
from src.gui.styles import LightTheme, configure_light_theme
from src.models.expense_models import (
    BookkeepingSummary,
    CategoryDef,
    ClassificationSource,
    DuplicateChargeAlert,
    ExpenseTransaction,
    MerchantRule,
    PredictionResult,
    RecurringCharge,
    TaxCategorySummary,
    TxDirection,
)


def _find_buttons(widget: tk.Widget) -> list[ttk.Button]:
    found: list[ttk.Button] = []
    for child in widget.winfo_children():
        if isinstance(child, ttk.Button):
            found.append(child)
        found.extend(_find_buttons(child))
    return found


def test_light_theme_styles_toolbar_and_kpi_strip(tk_root: tk.Tk) -> None:
    root = tk.Toplevel(tk_root)
    root.withdraw()
    try:
        style = configure_light_theme(root)
        assert style.theme_use() == "clam"
        assert LightTheme.BG_CANVAS == "#F4F6F8"
        assert LightTheme.BG_CARD == "#FFFFFF"
        assert LightTheme.TEXT_PRIMARY == "#0F172A"
        assert root.cget("bg") == LightTheme.BG_CANVAS

        called: list[str] = []
        toolbar = StudioToolbar(
            root,
            on_import_csv=lambda: called.append("import"),
            on_retrain=lambda: called.append("retrain"),
            on_seed_demo=lambda: called.append("seed"),
            on_export_ledger_csv=lambda: called.append("ledger_csv"),
            on_export_tax_csv=lambda: called.append("tax_csv"),
            on_export_json=lambda: called.append("json"),
        )
        toolbar.pack(fill=tk.X)
        buttons = _find_buttons(toolbar)
        assert len(buttons) == 6
        for btn in buttons:
            btn.invoke()
        assert called == ["import", "retrain", "seed", "ledger_csv", "tax_csv", "json"]

        kpi = KpiStrip(root, currency_symbol="$")
        kpi.pack(fill=tk.X)

        # 1. Empty state ($0.00)
        kpi.update_summary(
            BookkeepingSummary(
                "now", 0, Decimal("0.00"), Decimal("0.00"), Decimal("0.00"),
                Decimal("0.00"), Decimal("0.00"), 0, {}, [],
            )
        )
        assert kpi.card_expenses.value_var.get() == "$0.00"
        assert kpi.card_review.value_var.get() == "0"

        # 2. Positive net cashflow
        kpi.update_summary(
            BookkeepingSummary(
                "now", 25, Decimal("1200.50"), Decimal("3500.00"), Decimal("2299.50"),
                Decimal("640.00"), Decimal("88.0"), 3, {}, [],
            )
        )
        assert kpi.card_expenses.value_var.get() == "$1,200.50"
        assert kpi.card_tax.value_var.get() == "$640.00"
        assert kpi.card_auto_ml.value_var.get() == "88.0%"
        assert kpi.card_review.value_var.get() == "3"
        assert "$2,299.50" in kpi.card_income.subtitle_var.get()

        # 3. Negative net cashflow
        kpi.update_summary(
            BookkeepingSummary(
                "now", 10, Decimal("2500.00"), Decimal("1000.00"), Decimal("-1500.00"),
                Decimal("300.00"), Decimal("60.0"), 4, {}, [],
            )
        )
        assert "-$1,500.00" in kpi.card_income.subtitle_var.get()

        root.update_idletasks()
    finally:
        root.destroy()


def test_expense_charts_all_edge_cases_and_resize(tk_root: tk.Tk) -> None:
    root = tk.Toplevel(tk_root)
    root.withdraw()
    try:
        configure_light_theme(root)
        charts = ExpenseChartsPanel(root, currency_symbol="$")
        charts.pack(fill=tk.BOTH, expand=True)

        assert charts.cat_canvas.cget("bg") == LightTheme.BG_CARD
        assert charts.cash_canvas.cget("bg") == LightTheme.BG_CARD

        ten_categories = {f"Category {i}": Decimal(f"{(10 - i) * 100}.00") for i in range(10)}
        cases = [
            # 1. Empty ledger
            BookkeepingSummary("now", 0, Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), Decimal("0"), 0, {}, []),
            # 2. Expense-only ledger
            BookkeepingSummary("now", 2, Decimal("450"), Decimal("0"), Decimal("-450"), Decimal("450"), Decimal("100"), 0, {"Software & SaaS": Decimal("450")}, [("2026-10", Decimal("0"), Decimal("450"))]),
            # 3. Income-only ledger
            BookkeepingSummary("now", 1, Decimal("0"), Decimal("2000"), Decimal("2000"), Decimal("0"), Decimal("100"), 0, {}, [("2026-10", Decimal("2000"), Decimal("0"))]),
            # 4. Multi-month mixed ledger with 10 categories (must cleanly render top 6)
            BookkeepingSummary(
                "now", 40, Decimal("5500"), Decimal("8000"), Decimal("2500"), Decimal("2100"), Decimal("92.5"), 2,
                ten_categories,
                [
                    ("2026-09", Decimal("3800"), Decimal("2600")),
                    ("2026-10", Decimal("4200"), Decimal("2900")),
                ],
            ),
        ]

        for summary in cases:
            charts.update_charts(summary)
            root.update_idletasks()
            assert len(charts.cat_canvas.find_all()) > 0
            assert len(charts.cash_canvas.find_all()) > 0

        # 5. Simulate extreme <Configure> resize events (width=1 and width=960)
        for w, h in [(1, 1), (960, 240)]:
            charts.cat_canvas.configure(width=w, height=h)
            charts.cash_canvas.configure(width=w, height=h)
            charts.cat_canvas.event_generate("<Configure>", width=w, height=h)
            charts.cash_canvas.event_generate("<Configure>", width=w, height=h)
            root.update_idletasks()
            assert len(charts.cat_canvas.find_all()) > 0
            assert len(charts.cash_canvas.find_all()) > 0
    finally:
        root.destroy()


def test_workspace_five_tabs_interactions(
    tk_root: tk.Tk,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root = tk.Toplevel(tk_root)
    root.withdraw()
    try:
        configure_light_theme(root)
        events: dict[str, list[object]] = {
            "approve": [],
            "delete_tx": [],
            "save_receipt": [],
            "add_rule": [],
            "delete_rule": [],
            "save_tax": [],
            "opened_files": [],
        }

        monkeypatch.setattr(os, "startfile", lambda p: events["opened_files"].append(p), raising=False)

        tabs = WorkspaceTabs(
            root,
            currency_symbol="$",
            review_threshold=0.70,
            on_approve_category=lambda tx_id, cat: events["approve"].append((tx_id, cat)),
            on_delete_transaction=lambda tx_id: events["delete_tx"].append(tx_id),
            on_save_receipt=lambda tx_id, path, notes: events["save_receipt"].append((tx_id, path, notes)),
            on_test_prediction=lambda raw: PredictionResult(
                "Dining & Coffee", 0.91, ClassificationSource.ML, "", [("Dining & Coffee", 0.91), ("Business Meals", 0.06)]
            ),
            on_add_rule=lambda pat, is_rx, cat, prio: events["add_rule"].append((pat, is_rx, cat, prio)),
            on_delete_rule=lambda rid: events["delete_rule"].append(rid),
            on_save_category_tax=lambda cat, ded, rate: events["save_tax"].append((cat, ded, rate)),
        )
        tabs.pack(fill=tk.BOTH, expand=True)
        assert len(tabs.tabs()) == 5

        dummy_receipt = tmp_path / "receipt_1.pdf"
        dummy_receipt.write_bytes(b"%PDF-1.4 dummy")

        categories = [
            CategoryDef(1, "Software & SaaS", True, Decimal("100.00"), "Schedule C - Line 18", "#2563EB"),
            CategoryDef(2, "Business Meals", True, Decimal("50.00"), "Schedule C - Line 24b", "#D97706"),
            CategoryDef(3, "Groceries", False, Decimal("0.00"), "Personal", "#0D9488"),
            CategoryDef(4, "Freelance Income", False, Decimal("0.00"), "Gross Receipts", "#10B981"),
            CategoryDef(5, "Uncategorized", False, Decimal("0.00"), "Unassigned", "#64748B"),
        ]
        transactions = [
            ExpenseTransaction(1, "2026-10-01", "AWS CLOUD", "AWS CLOUD", Decimal("95.00"), TxDirection.EXPENSE, "Software & SaaS", 1.0, ClassificationSource.RULE, False, "Card", str(dummy_receipt), "Cloud hosting", "h1"),
            ExpenseTransaction(2, "2026-10-02", "MYSTERY CO", "MYSTERY CO", Decimal("44.00"), TxDirection.EXPENSE, "Uncategorized", 0.25, ClassificationSource.UNASSIGNED, False, "Card", "", "", "h2"),
            ExpenseTransaction(3, "2026-10-03", "STRIPE PAYOUT", "STRIPE PAYOUT", Decimal("2500.00"), TxDirection.INCOME, "Freelance Income", 1.0, ClassificationSource.MANUAL, True, "Checking", "", "Retainer", "h3"),
        ]
        rules = [MerchantRule(10, "AWS CLOUD", False, "Software & SaaS", 1, True)]
        tax_rows = [
            TaxCategorySummary("Software & SaaS", "Schedule C - Line 18", 1, Decimal("95.00"), Decimal("100.00"), Decimal("95.00")),
        ]
        recurring = [
            RecurringCharge("FIGMA PRO", "Software & SaaS", 3, 30.5, Decimal("18.00"), Decimal("15.00"), True, "2026-11-04"),
        ]
        duplicates = [
            DuplicateChargeAlert("2026-10-12", "CAFE DUP", Decimal("9.50"), [11, 12], "2 identical charges"),
        ]
        model_stats = {"is_trained": True, "vocab_size": 120, "category_count": 8, "sample_count": 40}

        tabs.refresh_data(transactions, categories, rules, tax_rows, recurring, duplicates, model_stats)
        root.update_idletasks()

        # Tab 1: Filters & Quick-Classify
        assert len(tabs.tx_tree.get_children()) == 3
        tabs.view_filter_var.set("Needs Review (<70%)")
        tabs._render_transactions_table()
        assert list(tabs.tx_tree.get_children()) == ["2"]

        tabs.view_filter_var.set("Tax-Deductible")
        tabs._render_transactions_table()
        assert list(tabs.tx_tree.get_children()) == ["1"]

        tabs.view_filter_var.set("Income")
        tabs._render_transactions_table()
        assert list(tabs.tx_tree.get_children()) == ["3"]

        tabs.view_filter_var.set("Expenses")
        tabs._render_transactions_table()
        assert len(tabs.tx_tree.get_children()) == 2

        tabs.view_filter_var.set("All")
        tabs.search_var.set("MYSTERY")
        assert list(tabs.tx_tree.get_children()) == ["2"]
        tabs.search_var.set("")

        tabs.tx_tree.selection_set("2")
        tabs._on_tx_row_selected()
        tabs.assign_cat_var.set("Software & SaaS")
        tabs._handle_approve_clicked()
        assert events["approve"] == [(2, "Software & SaaS")]

        tabs._handle_delete_tx_clicked()
        assert events["delete_tx"] == [2]

        # Tab 2: Receipts & Attachment Notes + monkeypatched os.startfile
        assert len(tabs.receipt_tree.get_children()) == 3
        tabs.receipt_tree.selection_set("1")
        tabs._on_receipt_row_selected()
        assert tabs.receipt_path_var.get() == str(dummy_receipt)
        tabs._open_receipt_file()
        assert events["opened_files"] == [str(dummy_receipt)]

        tabs.receipt_notes_var.set("Updated memo")
        tabs._handle_save_receipt_clicked()
        assert events["save_receipt"] == [(1, str(dummy_receipt), "Updated memo")]

        # Tab 3: Local ML Sandbox & Merchant Rules
        assert "Vocab Size: 120" in tabs.ml_stats_var.get()
        tabs.sandbox_input_var.set("POS DEBIT SQ *BLUE BOTTLE #441")
        tabs._handle_test_prediction()
        assert "Dining & Coffee" in tabs.sandbox_result_var.get()
        assert "91.0%" in tabs.sandbox_result_var.get()

        tabs.rule_pattern_var.set("CLOUDFLARE")
        tabs.rule_regex_var.set(False)
        tabs.rule_cat_var.set("Software & SaaS")
        tabs.rule_priority_var.set("5")
        tabs._handle_add_rule()

        tabs.rule_pattern_var.set(r"^UBER\s+TRIP")
        tabs.rule_regex_var.set(True)
        tabs.rule_cat_var.set("Software & SaaS")
        tabs.rule_priority_var.set("8")
        tabs._handle_add_rule()
        assert events["add_rule"] == [
            ("CLOUDFLARE", False, "Software & SaaS", 5),
            (r"^UBER\s+TRIP", True, "Software & SaaS", 8),
        ]

        tabs.rules_tree.selection_set("10")
        tabs._handle_delete_rule()
        assert events["delete_rule"] == [10]

        # Tab 4: Tax-Prep Deduction Schedule
        assert len(tabs.tax_tree.get_children()) == 1
        assert "$95.00" in tabs.tax_total_var.get()
        tabs.tax_edit_cat_var.set("Business Meals")
        tabs._on_tax_cat_selected()
        tabs.tax_edit_deductible_var.set(True)
        tabs.tax_edit_rate_var.set("50.00")
        tabs._handle_save_tax_setting()
        assert events["save_tax"] == [("Business Meals", True, Decimal("50.00"))]

        # Tab 5: Subscriptions & Duplicate Audit
        assert len(tabs.sub_tree.get_children()) == 1
        sub_vals = tabs.sub_tree.item(tabs.sub_tree.get_children()[0], "values")
        assert "Price Increased" in sub_vals[6]

        assert len(tabs.dup_tree.get_children()) == 1
        dup_vals = tabs.dup_tree.item(tabs.dup_tree.get_children()[0], "values")
        assert dup_vals[1] == "CAFE DUP"

        root.update_idletasks()
    finally:
        root.destroy()
