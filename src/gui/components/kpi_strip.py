"""5-Card Light-Theme KPI Strip displaying Expenses, Tax Deductions, ML Auto-Rate, Review Queue & Income."""

from __future__ import annotations

import tkinter as tk

from src.gui.styles import LightTheme
from src.models.expense_models import BookkeepingSummary
from src.utils.config import format_money


class _KpiCard(tk.Frame):
    """Elevated pure-white metric card with a crisp colored top accent bar."""

    def __init__(self, parent: tk.Widget, title: str, accent_color: str) -> None:
        super().__init__(
            parent,
            bg=LightTheme.BG_CARD,
            highlightbackground=LightTheme.BORDER,
            highlightthickness=1,
        )

        # Top accent stripe
        tk.Frame(self, bg=accent_color, height=4).pack(fill=tk.X, side=tk.TOP)

        body = tk.Frame(self, bg=LightTheme.BG_CARD, padx=12, pady=8)
        body.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            body,
            text=title.upper(),
            bg=LightTheme.BG_CARD,
            fg=LightTheme.TEXT_MUTED,
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w")

        self.value_var = tk.StringVar(value="--")
        tk.Label(
            body,
            textvariable=self.value_var,
            bg=LightTheme.BG_CARD,
            fg=accent_color,
            font=LightTheme.FONT_KPI_VALUE,
        ).pack(anchor="w", pady=(3, 1))

        self.subtitle_var = tk.StringVar(value="")
        tk.Label(
            body,
            textvariable=self.subtitle_var,
            bg=LightTheme.BG_CARD,
            fg=LightTheme.TEXT_MUTED,
            font=LightTheme.FONT_SMALL,
        ).pack(anchor="w")

    def set_metric(self, value: str, subtitle: str) -> None:
        self.value_var.set(value)
        self.subtitle_var.set(subtitle)


class KpiStrip(tk.Frame):
    """Horizontal strip of 5 high-contrast bookkeeping KPI cards."""

    def __init__(self, parent: tk.Widget, currency_symbol: str = "$") -> None:
        super().__init__(parent, bg=LightTheme.BG_CANVAS)
        self._currency_symbol = currency_symbol

        self.card_expenses = _KpiCard(self, "Total Expenses", LightTheme.ACCENT_CRIMSON)
        self.card_tax = _KpiCard(self, "Tax-Deductible Total", LightTheme.ACCENT_EMERALD)
        self.card_auto_ml = _KpiCard(self, "Auto-Categorized %", LightTheme.ACCENT_COBALT)
        self.card_review = _KpiCard(self, "Needs Review Queue", LightTheme.ACCENT_AMBER)
        self.card_income = _KpiCard(self, "Total Income", LightTheme.ACCENT_EMERALD)

        cards = [
            self.card_expenses,
            self.card_tax,
            self.card_auto_ml,
            self.card_review,
            self.card_income,
        ]
        for idx, card in enumerate(cards):
            self.columnconfigure(idx, weight=1, uniform="kpi")
            padx = (0, 8) if idx < len(cards) - 1 else (0, 0)
            card.grid(row=0, column=idx, sticky="nsew", padx=padx)

    def update_summary(self, summary: BookkeepingSummary) -> None:
        sym = self._currency_symbol
        self.card_expenses.set_metric(
            format_money(summary.total_expenses, sym),
            f"{summary.total_transactions} total ledger entries",
        )
        self.card_tax.set_metric(
            format_money(summary.total_tax_deductible, sym),
            "Schedule C eligible deductions",
        )
        self.card_auto_ml.set_metric(
            f"{summary.auto_categorized_pct:.1f}%",
            "Local rules + ML confident",
        )
        self.card_review.set_metric(
            f"{summary.needs_review_count}",
            "Low-confidence items to verify",
        )
        net_str = format_money(summary.net_cashflow, sym)
        self.card_income.set_metric(
            format_money(summary.total_income, sym),
            f"Net Cashflow: {net_str}",
        )
