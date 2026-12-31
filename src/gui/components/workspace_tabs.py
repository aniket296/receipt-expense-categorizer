"""5-Tab Light-Theme Bookkeeping & Local ML Workspace (Transactions, Receipts, ML/Rules, Tax, Audit)."""

from __future__ import annotations

import os
import tkinter as tk
from decimal import Decimal
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable, Optional

from src.gui.styles import LightTheme
from src.models.expense_models import (
    CategoryDef,
    DuplicateChargeAlert,
    ExpenseTransaction,
    MerchantRule,
    PredictionResult,
    RecurringCharge,
    TaxCategorySummary,
    TxDirection,
)
from src.utils.config import format_money, quantize_money


class WorkspaceTabs(ttk.Notebook):
    """5-tab bookkeeping studio notebook wired to controller callbacks."""

    def __init__(
        self,
        parent: tk.Widget,
        currency_symbol: str,
        review_threshold: float,
        on_approve_category: Callable[[int, str], None],
        on_delete_transaction: Callable[[int], None],
        on_save_receipt: Callable[[int, str, str], None],
        on_test_prediction: Callable[[str], PredictionResult],
        on_add_rule: Callable[[str, bool, str, int], None],
        on_delete_rule: Callable[[int], None],
        on_save_category_tax: Callable[[str, bool, Decimal], None],
    ) -> None:
        super().__init__(parent)
        self._sym = currency_symbol
        self._review_threshold = review_threshold

        self._on_approve_category = on_approve_category
        self._on_delete_transaction = on_delete_transaction
        self._on_save_receipt = on_save_receipt
        self._on_test_prediction = on_test_prediction
        self._on_add_rule = on_add_rule
        self._on_delete_rule = on_delete_rule
        self._on_save_category_tax = on_save_category_tax

        self._all_transactions: list[ExpenseTransaction] = []
        self._tx_by_id: dict[int, ExpenseTransaction] = {}
        self._categories: dict[str, CategoryDef] = {}

        self._build_tab1_transactions()
        self._build_tab2_receipts()
        self._build_tab3_ml_and_rules()
        self._build_tab4_tax_schedule()
        self._build_tab5_subscriptions_audit()

    # ==================================================================
    # Tab 1: Transactions & Review Queue
    # ==================================================================
    def _build_tab1_transactions(self) -> None:
        tab = tk.Frame(self, bg=LightTheme.BG_CARD, padx=10, pady=8)
        self.add(tab, text="📒 Transactions & Review Queue")

        # Top Filter Bar
        filter_bar = tk.Frame(tab, bg=LightTheme.BG_CARD)
        filter_bar.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(filter_bar, text="Search:", style="Card.TLabel").pack(side=tk.LEFT, padx=(0, 4))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._render_transactions_table())
        ttk.Entry(filter_bar, textvariable=self.search_var, width=26).pack(side=tk.LEFT, padx=(0, 12))

        ttk.Label(filter_bar, text="View:", style="Card.TLabel").pack(side=tk.LEFT, padx=(0, 4))
        self.view_filter_var = tk.StringVar(value="All")
        view_combo = ttk.Combobox(
            filter_bar,
            textvariable=self.view_filter_var,
            values=[
                "All",
                f"Needs Review (<{int(self._review_threshold * 100)}%)",
                "Tax-Deductible",
                "Income",
                "Expenses",
            ],
            state="readonly",
            width=22,
        )
        view_combo.pack(side=tk.LEFT, padx=(0, 12))
        view_combo.bind("<<ComboboxSelected>>", lambda _e: self._render_transactions_table())

        ttk.Label(filter_bar, text="Category:", style="Card.TLabel").pack(side=tk.LEFT, padx=(0, 4))
        self.cat_filter_var = tk.StringVar(value="All Categories")
        self.cat_filter_combo = ttk.Combobox(
            filter_bar,
            textvariable=self.cat_filter_var,
            values=["All Categories"],
            state="readonly",
            width=22,
        )
        self.cat_filter_combo.pack(side=tk.LEFT, padx=(0, 12))
        self.cat_filter_combo.bind("<<ComboboxSelected>>", lambda _e: self._render_transactions_table())

        self.tx_count_label = ttk.Label(filter_bar, text="0 rows", style="CardMuted.TLabel")
        self.tx_count_label.pack(side=tk.RIGHT)

        # Middle Treeview
        tree_wrap = tk.Frame(tab, bg=LightTheme.BG_CARD)
        tree_wrap.pack(fill=tk.BOTH, expand=True)

        cols = ("date", "merchant", "direction", "amount", "category", "confidence", "source", "reviewed", "account")
        self.tx_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", selectmode="browse")

        headings = {
            "date": ("Date", 95, "center"),
            "merchant": ("Merchant", 250, "w"),
            "direction": ("Direction", 85, "center"),
            "amount": ("Amount", 105, "e"),
            "category": ("Category", 160, "w"),
            "confidence": ("Confidence", 90, "center"),
            "source": ("Source", 85, "center"),
            "reviewed": ("Reviewed", 80, "center"),
            "account": ("Account", 140, "w"),
        }
        for col_id, (label, width, anchor) in headings.items():
            self.tx_tree.heading(col_id, text=label)
            self.tx_tree.column(col_id, width=width, anchor=anchor)

        self.tx_tree.tag_configure("review", background=LightTheme.ROW_REVIEW_BG, foreground=LightTheme.TEXT_PRIMARY)
        self.tx_tree.tag_configure("tax", background=LightTheme.ROW_TAX_BG, foreground=LightTheme.TEXT_PRIMARY)
        self.tx_tree.tag_configure("normal", background=LightTheme.BG_CARD, foreground=LightTheme.TEXT_PRIMARY)
        self.tx_tree.tag_configure("alt", background=LightTheme.ROW_ALT_BG, foreground=LightTheme.TEXT_PRIMARY)

        yscroll = ttk.Scrollbar(tree_wrap, orient=tk.VERTICAL, command=self.tx_tree.yview)
        self.tx_tree.configure(yscrollcommand=yscroll.set)
        self.tx_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        yscroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.tx_tree.bind("<<TreeviewSelect>>", self._on_tx_row_selected)

        # Bottom Quick-Classify Bar
        classify_bar = tk.Frame(
            tab,
            bg=LightTheme.BG_HEADER,
            highlightbackground=LightTheme.BORDER,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        classify_bar.pack(fill=tk.X, pady=(8, 0))

        self.selected_tx_var = tk.StringVar(value="Select a transaction above to approve or reclassify.")
        tk.Label(
            classify_bar,
            textvariable=self.selected_tx_var,
            bg=LightTheme.BG_HEADER,
            fg=LightTheme.TEXT_PRIMARY,
            font=LightTheme.FONT_BODY_BOLD,
        ).pack(side=tk.LEFT, padx=(0, 12))

        tk.Label(
            classify_bar,
            text="Assign Category:",
            bg=LightTheme.BG_HEADER,
            fg=LightTheme.TEXT_MUTED,
            font=LightTheme.FONT_BODY,
        ).pack(side=tk.LEFT, padx=(0, 6))

        self.assign_cat_var = tk.StringVar(value="Software & SaaS")
        self.assign_cat_combo = ttk.Combobox(
            classify_bar,
            textvariable=self.assign_cat_var,
            state="readonly",
            width=22,
        )
        self.assign_cat_combo.pack(side=tk.LEFT, padx=(0, 8))

        ttk.Button(
            classify_bar,
            text="✅ Approve & Retrain ML",
            style="Primary.TButton",
            command=self._handle_approve_clicked,
        ).pack(side=tk.LEFT, padx=(0, 8))

        ttk.Button(
            classify_bar,
            text="🗑️ Delete Tx",
            style="Danger.TButton",
            command=self._handle_delete_tx_clicked,
        ).pack(side=tk.RIGHT)

    # ==================================================================
    # Tab 2: Receipts & Attachment Notes
    # ==================================================================
    def _build_tab2_receipts(self) -> None:
        tab = tk.Frame(self, bg=LightTheme.BG_CARD, padx=10, pady=8)
        self.add(tab, text="🧾 Receipts & Attachment Notes")

        tree_wrap = tk.Frame(tab, bg=LightTheme.BG_CARD)
        tree_wrap.pack(fill=tk.BOTH, expand=True)

        cols = ("date", "merchant", "amount", "category", "status", "receipt_path", "notes")
        self.receipt_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", selectmode="browse")
        for cid, lbl, w, anc in [
            ("date", "Date", 95, "center"),
            ("merchant", "Merchant", 210, "w"),
            ("amount", "Amount", 95, "e"),
            ("category", "Category", 145, "w"),
            ("status", "Receipt Status", 105, "center"),
            ("receipt_path", "Receipt File Path", 260, "w"),
            ("notes", "Notes / Memo", 220, "w"),
        ]:
            self.receipt_tree.heading(cid, text=lbl)
            self.receipt_tree.column(cid, width=w, anchor=anc)

        self.receipt_tree.tag_configure("attached", background=LightTheme.ROW_TAX_BG, foreground=LightTheme.TEXT_PRIMARY)
        self.receipt_tree.tag_configure("missing", background=LightTheme.BG_CARD, foreground=LightTheme.TEXT_PRIMARY)

        rscroll = ttk.Scrollbar(tree_wrap, orient=tk.VERTICAL, command=self.receipt_tree.yview)
        self.receipt_tree.configure(yscrollcommand=rscroll.set)
        self.receipt_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        rscroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.receipt_tree.bind("<<TreeviewSelect>>", self._on_receipt_row_selected)

        # Attachment Editor Form
        editor = tk.Frame(
            tab,
            bg=LightTheme.BG_HEADER,
            highlightbackground=LightTheme.BORDER,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        editor.pack(fill=tk.X, pady=(8, 0))

        row1 = tk.Frame(editor, bg=LightTheme.BG_HEADER)
        row1.pack(fill=tk.X, pady=(0, 6))

        tk.Label(row1, text="Receipt File:", bg=LightTheme.BG_HEADER, fg=LightTheme.TEXT_PRIMARY, font=LightTheme.FONT_BODY_BOLD).pack(side=tk.LEFT, padx=(0, 6))
        self.receipt_path_var = tk.StringVar()
        ttk.Entry(row1, textvariable=self.receipt_path_var, width=54).pack(side=tk.LEFT, padx=(0, 6), fill=tk.X, expand=True)
        ttk.Button(row1, text="📎 Browse...", command=self._browse_receipt_file).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(row1, text="🔍 Open Receipt", command=self._open_receipt_file).pack(side=tk.LEFT)

        row2 = tk.Frame(editor, bg=LightTheme.BG_HEADER)
        row2.pack(fill=tk.X)

        tk.Label(row2, text="Notes / Memo:", bg=LightTheme.BG_HEADER, fg=LightTheme.TEXT_PRIMARY, font=LightTheme.FONT_BODY_BOLD).pack(side=tk.LEFT, padx=(0, 6))
        self.receipt_notes_var = tk.StringVar()
        ttk.Entry(row2, textvariable=self.receipt_notes_var, width=54).pack(side=tk.LEFT, padx=(0, 8), fill=tk.X, expand=True)
        ttk.Button(
            row2,
            text="💾 Save Receipt & Notes",
            style="Primary.TButton",
            command=self._handle_save_receipt_clicked,
        ).pack(side=tk.RIGHT)

    # ==================================================================
    # Tab 3: Local ML Trainer & Merchant Rules
    # ==================================================================
    def _build_tab3_ml_and_rules(self) -> None:
        tab = tk.Frame(self, bg=LightTheme.BG_CARD, padx=10, pady=8)
        self.add(tab, text="🧠 Local ML Trainer & Merchant Rules")

        # Top: Live ML Stats + Interactive Prediction Sandbox
        sandbox = tk.Frame(
            tab,
            bg=LightTheme.BG_HEADER,
            highlightbackground=LightTheme.BORDER,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        sandbox.pack(fill=tk.X, pady=(0, 10))

        self.ml_stats_var = tk.StringVar(value="Local ML Model: Untrained")
        tk.Label(
            sandbox,
            textvariable=self.ml_stats_var,
            bg=LightTheme.BG_HEADER,
            fg=LightTheme.ACCENT_COBALT,
            font=LightTheme.FONT_SECTION,
        ).pack(anchor="w", pady=(0, 6))

        test_row = tk.Frame(sandbox, bg=LightTheme.BG_HEADER)
        test_row.pack(fill=tk.X)

        tk.Label(test_row, text="Test Bank Description:", bg=LightTheme.BG_HEADER, fg=LightTheme.TEXT_PRIMARY, font=LightTheme.FONT_BODY_BOLD).pack(side=tk.LEFT, padx=(0, 6))
        self.sandbox_input_var = tk.StringVar(value="POS DEBIT SQ *BLUE BOTTLE #441")
        ttk.Entry(test_row, textvariable=self.sandbox_input_var, width=44).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            test_row,
            text="⚡ Test Prediction",
            style="Cobalt.TButton",
            command=self._handle_test_prediction,
        ).pack(side=tk.LEFT, padx=(0, 12))

        self.sandbox_result_var = tk.StringVar(value="Click Test Prediction to evaluate local Rules + TF-IDF/Naive Bayes.")
        tk.Label(
            test_row,
            textvariable=self.sandbox_result_var,
            bg=LightTheme.BG_HEADER,
            fg=LightTheme.TEXT_PRIMARY,
            font=LightTheme.FONT_MONO_BODY,
        ).pack(side=tk.LEFT)

        # Bottom: Deterministic Merchant Rules Form + Treeview
        rule_form = tk.Frame(tab, bg=LightTheme.BG_CARD)
        rule_form.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(rule_form, text="Pattern:", style="Card.TLabel").pack(side=tk.LEFT, padx=(0, 4))
        self.rule_pattern_var = tk.StringVar()
        ttk.Entry(rule_form, textvariable=self.rule_pattern_var, width=24).pack(side=tk.LEFT, padx=(0, 8))

        self.rule_regex_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(rule_form, text="Regex?", variable=self.rule_regex_var, style="Card.TCheckbutton").pack(side=tk.LEFT, padx=(0, 8))

        ttk.Label(rule_form, text="Category:", style="Card.TLabel").pack(side=tk.LEFT, padx=(0, 4))
        self.rule_cat_var = tk.StringVar(value="Software & SaaS")
        self.rule_cat_combo = ttk.Combobox(rule_form, textvariable=self.rule_cat_var, state="readonly", width=20)
        self.rule_cat_combo.pack(side=tk.LEFT, padx=(0, 8))

        ttk.Label(rule_form, text="Priority:", style="Card.TLabel").pack(side=tk.LEFT, padx=(0, 4))
        self.rule_priority_var = tk.StringVar(value="10")
        ttk.Entry(rule_form, textvariable=self.rule_priority_var, width=6).pack(side=tk.LEFT, padx=(0, 8))

        ttk.Button(rule_form, text="+ Add Rule", style="Primary.TButton", command=self._handle_add_rule).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(rule_form, text="Delete Rule", style="Danger.TButton", command=self._handle_delete_rule).pack(side=tk.RIGHT)

        rules_wrap = tk.Frame(tab, bg=LightTheme.BG_CARD)
        rules_wrap.pack(fill=tk.BOTH, expand=True)

        self.rules_tree = ttk.Treeview(
            rules_wrap,
            columns=("priority", "pattern", "type", "category", "enabled"),
            show="headings",
            selectmode="browse",
        )
        for cid, lbl, w, anc in [
            ("priority", "Priority", 75, "center"),
            ("pattern", "Pattern", 280, "w"),
            ("type", "Match Type", 110, "center"),
            ("category", "Assigned Category", 200, "w"),
            ("enabled", "Status", 90, "center"),
        ]:
            self.rules_tree.heading(cid, text=lbl)
            self.rules_tree.column(cid, width=w, anchor=anc)

        r_scroll = ttk.Scrollbar(rules_wrap, orient=tk.VERTICAL, command=self.rules_tree.yview)
        self.rules_tree.configure(yscrollcommand=r_scroll.set)
        self.rules_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        r_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    # ==================================================================
    # Tab 4: Tax-Prep Deduction Schedule
    # ==================================================================
    def _build_tab4_tax_schedule(self) -> None:
        tab = tk.Frame(self, bg=LightTheme.BG_CARD, padx=10, pady=8)
        self.add(tab, text="📑 Tax-Prep Deduction Schedule")

        header = tk.Frame(tab, bg=LightTheme.BG_CARD)
        header.pack(fill=tk.X, pady=(0, 6))

        self.tax_total_var = tk.StringVar(value="Total Estimated Tax-Deductible Amount: $0.00")
        tk.Label(
            header,
            textvariable=self.tax_total_var,
            bg=LightTheme.BG_CARD,
            fg=LightTheme.ACCENT_EMERALD,
            font=LightTheme.FONT_SECTION,
        ).pack(side=tk.LEFT)

        tax_wrap = tk.Frame(tab, bg=LightTheme.BG_CARD)
        tax_wrap.pack(fill=tk.BOTH, expand=True)

        self.tax_tree = ttk.Treeview(
            tax_wrap,
            columns=("category", "schedule", "tx_count", "gross", "rate", "deductible"),
            show="headings",
            selectmode="browse",
        )
        for cid, lbl, w, anc in [
            ("category", "Category", 210, "w"),
            ("schedule", "Schedule Code", 200, "w"),
            ("tx_count", "Tx Count", 90, "center"),
            ("gross", "Gross Spend", 130, "e"),
            ("rate", "Deduction Rate %", 130, "center"),
            ("deductible", "Deductible Amount", 150, "e"),
        ]:
            self.tax_tree.heading(cid, text=lbl)
            self.tax_tree.column(cid, width=w, anchor=anc)

        tscroll = ttk.Scrollbar(tax_wrap, orient=tk.VERTICAL, command=self.tax_tree.yview)
        self.tax_tree.configure(yscrollcommand=tscroll.set)
        self.tax_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tscroll.pack(side=tk.RIGHT, fill=tk.Y)

        # Quick Category Tax Settings Editor
        editor = tk.Frame(
            tab,
            bg=LightTheme.BG_HEADER,
            highlightbackground=LightTheme.BORDER,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        editor.pack(fill=tk.X, pady=(8, 0))

        tk.Label(editor, text="Category Tax Settings:", bg=LightTheme.BG_HEADER, fg=LightTheme.TEXT_PRIMARY, font=LightTheme.FONT_BODY_BOLD).pack(side=tk.LEFT, padx=(0, 8))
        self.tax_edit_cat_var = tk.StringVar()
        self.tax_edit_cat_combo = ttk.Combobox(editor, textvariable=self.tax_edit_cat_var, state="readonly", width=22)
        self.tax_edit_cat_combo.pack(side=tk.LEFT, padx=(0, 10))
        self.tax_edit_cat_combo.bind("<<ComboboxSelected>>", self._on_tax_cat_selected)

        self.tax_edit_deductible_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(editor, text="Tax Deductible?", variable=self.tax_edit_deductible_var).pack(side=tk.LEFT, padx=(0, 10))

        tk.Label(editor, text="Rate %:", bg=LightTheme.BG_HEADER, fg=LightTheme.TEXT_PRIMARY, font=LightTheme.FONT_BODY).pack(side=tk.LEFT, padx=(0, 4))
        self.tax_edit_rate_var = tk.StringVar(value="100.00")
        ttk.Entry(editor, textvariable=self.tax_edit_rate_var, width=8).pack(side=tk.LEFT, padx=(0, 10))

        ttk.Button(
            editor,
            text="💾 Save Tax Setting",
            style="Primary.TButton",
            command=self._handle_save_tax_setting,
        ).pack(side=tk.LEFT)

    # ==================================================================
    # Tab 5: Subscriptions & Duplicate Audit
    # ==================================================================
    def _build_tab5_subscriptions_audit(self) -> None:
        tab = tk.Frame(self, bg=LightTheme.BG_CARD, padx=10, pady=8)
        self.add(tab, text="🔍 Subscriptions & Duplicate Audit")

        tk.Label(
            tab,
            text="Recurring Monthly Subscriptions (24–36 Day Interval Detection & Price-Creep Alerts)",
            bg=LightTheme.BG_CARD,
            fg=LightTheme.TEXT_PRIMARY,
            font=LightTheme.FONT_SECTION,
        ).pack(anchor="w", pady=(0, 4))

        sub_wrap = tk.Frame(tab, bg=LightTheme.BG_CARD)
        sub_wrap.pack(fill=tk.BOTH, expand=True, pady=(0, 10))

        self.sub_tree = ttk.Treeview(
            sub_wrap,
            columns=("merchant", "category", "count", "avg_days", "prev", "latest", "status"),
            show="headings",
            selectmode="browse",
            height=6,
        )
        for cid, lbl, w, anc in [
            ("merchant", "Merchant", 220, "w"),
            ("category", "Category", 160, "w"),
            ("count", "Count", 65, "center"),
            ("avg_days", "Avg Days", 85, "center"),
            ("prev", f"Previous {self._sym}", 105, "e"),
            ("latest", f"Latest {self._sym}", 105, "e"),
            ("status", "Status", 180, "w"),
        ]:
            self.sub_tree.heading(cid, text=lbl)
            self.sub_tree.column(cid, width=w, anchor=anc)

        self.sub_tree.tag_configure("creep", background=LightTheme.ROW_REVIEW_BG, foreground=LightTheme.ACCENT_AMBER)
        self.sub_tree.tag_configure("stable", background=LightTheme.BG_CARD, foreground=LightTheme.TEXT_PRIMARY)

        s_scroll = ttk.Scrollbar(sub_wrap, orient=tk.VERTICAL, command=self.sub_tree.yview)
        self.sub_tree.configure(yscrollcommand=s_scroll.set)
        self.sub_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        s_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        tk.Label(
            tab,
            text="Potential Same-Day Duplicate Charges",
            bg=LightTheme.BG_CARD,
            fg=LightTheme.ACCENT_CRIMSON,
            font=LightTheme.FONT_SECTION,
        ).pack(anchor="w", pady=(0, 4))

        dup_wrap = tk.Frame(tab, bg=LightTheme.BG_CARD)
        dup_wrap.pack(fill=tk.BOTH, expand=True)

        self.dup_tree = ttk.Treeview(
            dup_wrap,
            columns=("date", "merchant", "amount", "tx_ids", "message"),
            show="headings",
            selectmode="browse",
            height=4,
        )
        for cid, lbl, w, anc in [
            ("date", "Date", 95, "center"),
            ("merchant", "Merchant", 210, "w"),
            ("amount", "Amount", 100, "e"),
            ("tx_ids", "Tx IDs", 100, "center"),
            ("message", "Alert Message", 420, "w"),
        ]:
            self.dup_tree.heading(cid, text=lbl)
            self.dup_tree.column(cid, width=w, anchor=anc)

        self.dup_tree.tag_configure("alert", background=LightTheme.ROW_ALERT_BG, foreground=LightTheme.ACCENT_CRIMSON)

        d_scroll = ttk.Scrollbar(dup_wrap, orient=tk.VERTICAL, command=self.dup_tree.yview)
        self.dup_tree.configure(yscrollcommand=d_scroll.set)
        self.dup_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        d_scroll.pack(side=tk.RIGHT, fill=tk.Y)

    # ==================================================================
    # Public Data Refresh API
    # ==================================================================
    def refresh_data(
        self,
        transactions: list[ExpenseTransaction],
        categories: list[CategoryDef],
        rules: list[MerchantRule],
        tax_rows: list[TaxCategorySummary],
        recurring: list[RecurringCharge],
        duplicates: list[DuplicateChargeAlert],
        model_stats: dict[str, Any],
    ) -> None:
        self._all_transactions = list(transactions)
        self._tx_by_id = {tx.tx_id: tx for tx in transactions if tx.tx_id is not None}
        self._categories = {cat.name: cat for cat in categories}

        cat_names = sorted(self._categories.keys())
        self.cat_filter_combo["values"] = ["All Categories"] + cat_names
        self.assign_cat_combo["values"] = cat_names
        self.rule_cat_combo["values"] = cat_names
        self.tax_edit_cat_combo["values"] = cat_names
        if cat_names and self.tax_edit_cat_var.get() not in self._categories:
            self.tax_edit_cat_var.set(cat_names[0])
            self._on_tax_cat_selected()

        self._render_transactions_table()
        self._render_receipts_table()
        self._render_rules_and_ml(rules, model_stats)
        self._render_tax_table(tax_rows)
        self._render_audit_tables(recurring, duplicates)

    # ==================================================================
    # Internal Rendering Helpers
    # ==================================================================
    def _render_transactions_table(self) -> None:
        self.tx_tree.delete(*self.tx_tree.get_children())
        query = self.search_var.get().strip().lower()
        view_mode = self.view_filter_var.get()
        cat_filter = self.cat_filter_var.get()

        shown = 0
        for idx, tx in enumerate(self._all_transactions):
            if query and query not in tx.normalized_merchant.lower() and query not in tx.raw_description.lower() and query not in tx.category_name.lower():
                continue
            if cat_filter != "All Categories" and tx.category_name != cat_filter:
                continue

            is_needs_review = (not tx.reviewed) and (tx.confidence < self._review_threshold)
            cat_def = self._categories.get(tx.category_name)
            is_tax = bool(cat_def and cat_def.tax_deductible and tx.direction == TxDirection.EXPENSE)

            if view_mode.startswith("Needs Review") and not is_needs_review:
                continue
            if view_mode == "Tax-Deductible" and not is_tax:
                continue
            if view_mode == "Income" and tx.direction != TxDirection.INCOME:
                continue
            if view_mode == "Expenses" and tx.direction != TxDirection.EXPENSE:
                continue

            if is_needs_review:
                tag = "review"
            elif is_tax:
                tag = "tax"
            else:
                tag = "alt" if idx % 2 else "normal"

            amt_text = format_money(tx.signed_amount, self._sym)
            conf_text = f"{tx.confidence * 100:.0f}%"
            rev_text = "Yes" if tx.reviewed else "No"

            self.tx_tree.insert(
                "",
                tk.END,
                iid=str(tx.tx_id),
                values=(
                    tx.tx_date,
                    tx.normalized_merchant,
                    tx.direction.value,
                    amt_text,
                    tx.category_name,
                    conf_text,
                    tx.source.value,
                    rev_text,
                    tx.account_name,
                ),
                tags=(tag,),
            )
            shown += 1

        self.tx_count_label.configure(text=f"{shown} of {len(self._all_transactions)} transactions")

    def _render_receipts_table(self) -> None:
        self.receipt_tree.delete(*self.receipt_tree.get_children())
        for tx in self._all_transactions:
            has_receipt = bool(tx.receipt_path.strip())
            status = "Attached" if has_receipt else "Missing"
            tag = "attached" if has_receipt else "missing"
            self.receipt_tree.insert(
                "",
                tk.END,
                iid=str(tx.tx_id),
                values=(
                    tx.tx_date,
                    tx.normalized_merchant,
                    format_money(tx.amount, self._sym),
                    tx.category_name,
                    status,
                    tx.receipt_path,
                    tx.notes,
                ),
                tags=(tag,),
            )

    def _render_rules_and_ml(self, rules: list[MerchantRule], stats: dict[str, Any]) -> None:
        state_lbl = "Trained" if stats.get("is_trained") else "Untrained"
        self.ml_stats_var.set(
            f"Local TF-IDF + Multinomial Naive Bayes ({state_lbl})  •  "
            f"Vocab Size: {stats.get('vocab_size', 0)}  •  "
            f"Categories: {stats.get('category_count', 0)}  •  "
            f"Training Samples: {stats.get('sample_count', 0)}"
        )

        self.rules_tree.delete(*self.rules_tree.get_children())
        for rule in rules:
            self.rules_tree.insert(
                "",
                tk.END,
                iid=str(rule.rule_id),
                values=(
                    rule.priority,
                    rule.pattern,
                    "Regex" if rule.is_regex else "Substring",
                    rule.category_name,
                    "Active" if rule.enabled else "Disabled",
                ),
            )

    def _render_tax_table(self, tax_rows: list[TaxCategorySummary]) -> None:
        self.tax_tree.delete(*self.tax_tree.get_children())
        total_deductible = sum((r.deductible_amount for r in tax_rows), Decimal("0.00"))
        self.tax_total_var.set(
            f"Total Estimated Tax-Deductible Amount: {format_money(total_deductible, self._sym)}"
        )
        for row in tax_rows:
            self.tax_tree.insert(
                "",
                tk.END,
                values=(
                    row.category_name,
                    row.schedule_code,
                    row.tx_count,
                    format_money(row.gross_spend, self._sym),
                    f"{row.deduction_rate_pct:.0f}%",
                    format_money(row.deductible_amount, self._sym),
                ),
            )

    def _render_audit_tables(
        self,
        recurring: list[RecurringCharge],
        duplicates: list[DuplicateChargeAlert],
    ) -> None:
        self.sub_tree.delete(*self.sub_tree.get_children())
        for rec in recurring:
            status = "⚠️ Price Increased" if rec.price_increased else "Stable"
            tag = "creep" if rec.price_increased else "stable"
            self.sub_tree.insert(
                "",
                tk.END,
                values=(
                    rec.normalized_merchant,
                    rec.category_name,
                    rec.occurrences,
                    f"{rec.avg_interval_days:.1f}d",
                    format_money(rec.previous_amount, self._sym),
                    format_money(rec.latest_amount, self._sym),
                    status,
                ),
                tags=(tag,),
            )

        self.dup_tree.delete(*self.dup_tree.get_children())
        for alert in duplicates:
            ids_str = ", ".join(str(i) for i in alert.tx_ids)
            self.dup_tree.insert(
                "",
                tk.END,
                values=(
                    alert.tx_date,
                    alert.normalized_merchant,
                    format_money(alert.amount, self._sym),
                    ids_str,
                    alert.message,
                ),
                tags=("alert",),
            )

    # ==================================================================
    # Widget Event Handlers
    # ==================================================================
    def _get_selected_tx_id(self, tree: ttk.Treeview) -> Optional[int]:
        sel = tree.selection()
        if not sel:
            return None
        try:
            return int(sel[0])
        except ValueError:
            return None

    def _on_tx_row_selected(self, _event: object = None) -> None:
        tx_id = self._get_selected_tx_id(self.tx_tree)
        if tx_id is None or tx_id not in self._tx_by_id:
            return
        tx = self._tx_by_id[tx_id]
        self.selected_tx_var.set(
            f"Selected: {tx.normalized_merchant} ({format_money(tx.amount, self._sym)})"
        )
        if tx.category_name in self._categories:
            self.assign_cat_var.set(tx.category_name)

    def _handle_approve_clicked(self) -> None:
        tx_id = self._get_selected_tx_id(self.tx_tree)
        if tx_id is None:
            messagebox.showinfo("Select Transaction", "Please select a transaction to approve or reclassify.")
            return
        cat = self.assign_cat_var.get().strip()
        if not cat:
            return
        self._on_approve_category(tx_id, cat)

    def _handle_delete_tx_clicked(self) -> None:
        tx_id = self._get_selected_tx_id(self.tx_tree)
        if tx_id is None:
            messagebox.showinfo("Select Transaction", "Please select a transaction to delete.")
            return
        self._on_delete_transaction(tx_id)

    def _on_receipt_row_selected(self, _event: object = None) -> None:
        tx_id = self._get_selected_tx_id(self.receipt_tree)
        if tx_id is None or tx_id not in self._tx_by_id:
            return
        tx = self._tx_by_id[tx_id]
        self.receipt_path_var.set(tx.receipt_path)
        self.receipt_notes_var.set(tx.notes)

    def _browse_receipt_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Attach Local Receipt",
            filetypes=[("Receipts", "*.pdf *.png *.jpg *.jpeg *.webp"), ("All Files", "*.*")],
        )
        if path:
            self.receipt_path_var.set(path)

    def _open_receipt_file(self) -> None:
        path = self.receipt_path_var.get().strip()
        if not path or not os.path.exists(path):
            messagebox.showwarning("Receipt Not Found", "Attach an existing local receipt file first.")
            return
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except Exception as exc:
            messagebox.showerror("Open Failed", f"Could not open receipt file:\n{exc}")

    def _handle_save_receipt_clicked(self) -> None:
        tx_id = self._get_selected_tx_id(self.receipt_tree)
        if tx_id is None:
            messagebox.showinfo("Select Transaction", "Please select a transaction in the Receipts table first.")
            return
        self._on_save_receipt(tx_id, self.receipt_path_var.get(), self.receipt_notes_var.get())

    def _handle_test_prediction(self) -> None:
        raw_text = self.sandbox_input_var.get().strip()
        if not raw_text:
            return
        pred = self._on_test_prediction(raw_text)
        cands = ", ".join(f"{c} ({p * 100:.0f}%)" for c, p in pred.top_candidates)
        self.sandbox_result_var.set(
            f"→ {pred.category_name} | {pred.confidence * 100:.1f}% [{pred.source.value}]"
            + (f"  Top: {cands}" if cands else "")
        )

    def _handle_add_rule(self) -> None:
        pattern = self.rule_pattern_var.get().strip()
        category = self.rule_cat_var.get().strip()
        if not pattern or not category:
            messagebox.showwarning("Invalid Rule", "Please enter a merchant pattern and choose a category.")
            return
        try:
            priority = int(self.rule_priority_var.get().strip())
        except ValueError:
            messagebox.showwarning("Invalid Priority", "Priority must be an integer (e.g. 10).")
            return
        self._on_add_rule(pattern, self.rule_regex_var.get(), category, priority)
        self.rule_pattern_var.set("")

    def _handle_delete_rule(self) -> None:
        sel = self.rules_tree.selection()
        if not sel:
            messagebox.showinfo("Select Rule", "Please select a merchant rule to delete.")
            return
        try:
            rule_id = int(sel[0])
        except ValueError:
            return
        self._on_delete_rule(rule_id)

    def _on_tax_cat_selected(self, _event: object = None) -> None:
        cat_name = self.tax_edit_cat_var.get()
        cat_def = self._categories.get(cat_name)
        if cat_def is None:
            return
        self.tax_edit_deductible_var.set(cat_def.tax_deductible)
        self.tax_edit_rate_var.set(f"{cat_def.deduction_rate_pct:.2f}")

    def _handle_save_tax_setting(self) -> None:
        cat_name = self.tax_edit_cat_var.get().strip()
        if not cat_name:
            return
        try:
            rate = quantize_money(self.tax_edit_rate_var.get().strip())
            if rate < Decimal("0.00") or rate > Decimal("100.00"):
                raise ValueError("Rate out of range")
        except ValueError:
            messagebox.showwarning("Invalid Deduction Rate", "Enter a percentage between 0.00 and 100.00.")
            return
        self._on_save_category_tax(cat_name, self.tax_edit_deductible_var.get(), rate)
