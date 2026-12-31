"""Pure-Tkinter Light-Theme Canvas Charts for Top Spending Categories and Monthly Cashflow."""

from __future__ import annotations

import tkinter as tk
from decimal import Decimal

from src.gui.styles import LightTheme
from src.models.expense_models import BookkeepingSummary
from src.utils.config import format_money


class ExpenseChartsPanel(tk.Frame):
    """Side-by-side responsive light-theme native tk.Canvas charts."""

    def __init__(self, parent: tk.Widget, currency_symbol: str = "$") -> None:
        super().__init__(parent, bg=LightTheme.BG_CANVAS)
        self._currency_symbol = currency_symbol
        self._spend_by_category: dict[str, Decimal] = {}
        self._monthly_cashflow: list[tuple[str, Decimal, Decimal]] = []

        self.columnconfigure(0, weight=1, uniform="charts")
        self.columnconfigure(1, weight=1, uniform="charts")
        self.rowconfigure(0, weight=1)

        # Left Card: Top Spending Categories
        left_card = tk.Frame(
            self,
            bg=LightTheme.BG_CARD,
            highlightbackground=LightTheme.BORDER,
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        tk.Label(
            left_card,
            text=f"📊 Top Spending Categories ({currency_symbol})",
            bg=LightTheme.BG_CARD,
            fg=LightTheme.TEXT_PRIMARY,
            font=LightTheme.FONT_SECTION,
        ).pack(anchor="w", pady=(0, 4))

        self.cat_canvas = tk.Canvas(
            left_card,
            bg=LightTheme.BG_CARD,
            height=195,
            highlightthickness=0,
        )
        self.cat_canvas.pack(fill=tk.BOTH, expand=True)
        self.cat_canvas.bind("<Configure>", lambda _e: self._draw_category_chart())

        # Right Card: Monthly Cashflow (Income vs. Expense)
        right_card = tk.Frame(
            self,
            bg=LightTheme.BG_CARD,
            highlightbackground=LightTheme.BORDER,
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        right_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        header_row = tk.Frame(right_card, bg=LightTheme.BG_CARD)
        header_row.pack(fill=tk.X, pady=(0, 4))

        tk.Label(
            header_row,
            text="📅 Monthly Cashflow (Income vs. Expense)",
            bg=LightTheme.BG_CARD,
            fg=LightTheme.TEXT_PRIMARY,
            font=LightTheme.FONT_SECTION,
        ).pack(side=tk.LEFT)

        # Crisp inline legend
        legend = tk.Frame(header_row, bg=LightTheme.BG_CARD)
        legend.pack(side=tk.RIGHT)
        tk.Label(legend, text="■", fg=LightTheme.ACCENT_EMERALD, bg=LightTheme.BG_CARD, font=LightTheme.FONT_SMALL).pack(side=tk.LEFT)
        tk.Label(legend, text="Income  ", fg=LightTheme.TEXT_MUTED, bg=LightTheme.BG_CARD, font=LightTheme.FONT_SMALL).pack(side=tk.LEFT)
        tk.Label(legend, text="■", fg=LightTheme.ACCENT_CRIMSON, bg=LightTheme.BG_CARD, font=LightTheme.FONT_SMALL).pack(side=tk.LEFT)
        tk.Label(legend, text="Expense", fg=LightTheme.TEXT_MUTED, bg=LightTheme.BG_CARD, font=LightTheme.FONT_SMALL).pack(side=tk.LEFT)

        self.cash_canvas = tk.Canvas(
            right_card,
            bg=LightTheme.BG_CARD,
            height=195,
            highlightthickness=0,
        )
        self.cash_canvas.pack(fill=tk.BOTH, expand=True)
        self.cash_canvas.bind("<Configure>", lambda _e: self._draw_cashflow_chart())

    def update_charts(self, summary: BookkeepingSummary) -> None:
        self._spend_by_category = dict(summary.spend_by_category)
        self._monthly_cashflow = list(summary.monthly_cashflow)
        self._draw_category_chart()
        self._draw_cashflow_chart()

    def _draw_empty_state(self, canvas: tk.Canvas, message: str) -> None:
        w = max(canvas.winfo_width(), 320)
        h = max(canvas.winfo_height(), 180)
        canvas.create_text(
            w / 2,
            h / 2,
            text=message,
            fill=LightTheme.TEXT_MUTED,
            font=LightTheme.FONT_BODY,
        )

    def _draw_category_chart(self) -> None:
        c = self.cat_canvas
        c.delete("all")
        w = max(c.winfo_width(), 360)
        h = max(c.winfo_height(), 180)

        items = [
            (cat, amt)
            for cat, amt in self._spend_by_category.items()
            if amt > Decimal("0.00")
        ][:6]
        if not items:
            self._draw_empty_state(c, "No expense data yet — import a CSV or click Seed Demo Statement.")
            return

        max_val = max(float(amt) for _, amt in items)
        if max_val <= 0.0:
            self._draw_empty_state(c, "No positive expense amounts to chart.")
            return

        left_margin = 135
        right_margin = 82
        top_pad = 10
        bottom_pad = 12
        chart_w = max(60, w - left_margin - right_margin)
        chart_h = max(60, h - top_pad - bottom_pad)

        # Subtle vertical gridlines
        for frac in (0.25, 0.50, 0.75, 1.0):
            gx = left_margin + chart_w * frac
            c.create_line(gx, top_pad, gx, h - bottom_pad, fill=LightTheme.GRIDLINE, dash=(2, 3))

        row_h = chart_h / len(items)
        bar_h = min(22, max(12, row_h * 0.58))

        for idx, (cat_name, amt) in enumerate(items):
            cy = top_pad + idx * row_h + row_h / 2
            bar_w = max(4.0, (float(amt) / max_val) * chart_w)
            color = LightTheme.CHART_PALETTE[idx % len(LightTheme.CHART_PALETTE)]

            label_text = cat_name if len(cat_name) <= 18 else cat_name[:17] + "…"
            c.create_text(
                left_margin - 8,
                cy,
                text=label_text,
                anchor="e",
                fill=LightTheme.TEXT_PRIMARY,
                font=LightTheme.FONT_SMALL,
            )

            # Light track background
            c.create_rectangle(
                left_margin,
                cy - bar_h / 2,
                left_margin + chart_w,
                cy + bar_h / 2,
                fill=LightTheme.BG_CANVAS,
                outline="",
            )
            # Value bar
            c.create_rectangle(
                left_margin,
                cy - bar_h / 2,
                left_margin + bar_w,
                cy + bar_h / 2,
                fill=color,
                outline="",
            )

            c.create_text(
                left_margin + bar_w + 6,
                cy,
                text=format_money(amt, self._currency_symbol),
                anchor="w",
                fill=LightTheme.TEXT_PRIMARY,
                font=("Consolas", 8, "bold"),
            )

    def _draw_cashflow_chart(self) -> None:
        c = self.cash_canvas
        c.delete("all")
        w = max(c.winfo_width(), 360)
        h = max(c.winfo_height(), 180)

        recent = self._monthly_cashflow[-6:]
        if not recent:
            self._draw_empty_state(c, "No monthly cashflow data available yet.")
            return

        max_val = max(
            max(float(inc), float(exp)) for _, inc, exp in recent
        )
        if max_val <= 0.0:
            self._draw_empty_state(c, "Zero cashflow recorded across months.")
            return

        left_margin = 58
        right_margin = 16
        top_pad = 16
        bottom_pad = 28
        chart_w = max(80, w - left_margin - right_margin)
        chart_h = max(60, h - top_pad - bottom_pad)
        baseline_y = top_pad + chart_h

        # Horizontal gridlines & Y-axis ticks
        for frac in (0.0, 0.25, 0.50, 0.75, 1.0):
            gy = baseline_y - chart_h * frac
            c.create_line(left_margin, gy, w - right_margin, gy, fill=LightTheme.GRIDLINE)
            tick_val = max_val * frac
            tick_lbl = (
                f"{self._currency_symbol}{tick_val / 1000:.1f}k"
                if tick_val >= 1000
                else f"{self._currency_symbol}{tick_val:.0f}"
            )
            c.create_text(
                left_margin - 6,
                gy,
                text=tick_lbl,
                anchor="e",
                fill=LightTheme.TEXT_MUTED,
                font=("Consolas", 8),
            )

        group_w = chart_w / len(recent)
        bar_w = min(26, max(10, group_w * 0.28))
        bar_gap = 4

        for idx, (month_lbl, inc_dec, exp_dec) in enumerate(recent):
            cx = left_margin + idx * group_w + group_w / 2
            inc_h = (float(inc_dec) / max_val) * chart_h
            exp_h = (float(exp_dec) / max_val) * chart_h

            # Income bar (Forest-Emerald)
            ix1 = cx - bar_w - bar_gap / 2
            ix2 = cx - bar_gap / 2
            if inc_h > 0:
                c.create_rectangle(
                    ix1,
                    baseline_y - inc_h,
                    ix2,
                    baseline_y,
                    fill=LightTheme.ACCENT_EMERALD,
                    outline="",
                )

            # Expense bar (Crimson)
            ex1 = cx + bar_gap / 2
            ex2 = cx + bar_w + bar_gap / 2
            if exp_h > 0:
                c.create_rectangle(
                    ex1,
                    baseline_y - exp_h,
                    ex2,
                    baseline_y,
                    fill=LightTheme.ACCENT_CRIMSON,
                    outline="",
                )

            c.create_text(
                cx,
                baseline_y + 13,
                text=month_lbl,
                fill=LightTheme.TEXT_PRIMARY,
                font=("Consolas", 8),
            )
