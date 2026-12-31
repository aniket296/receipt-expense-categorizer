"""Tax-prep deduction schedule calculator, bookkeeping KPI summary, and anomaly auditor."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal

from src.core.ledger_db import LedgerDatabase
from src.models.expense_models import (
    BookkeepingSummary,
    DuplicateChargeAlert,
    ExpenseTransaction,
    RecurringCharge,
    TaxCategorySummary,
    TxDirection,
)
from src.utils.config import quantize_money


def compute_tax_schedule(db: LedgerDatabase) -> list[TaxCategorySummary]:
    """Aggregate tax-deductible expense categories applying configured deduction percentages."""
    categories = {cat.name: cat for cat in db.list_categories()}
    expenses = db.list_transactions(direction=TxDirection.EXPENSE)

    grouped_spend: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    grouped_count: dict[str, int] = defaultdict(int)

    for tx in expenses:
        cat_def = categories.get(tx.category_name)
        if cat_def and cat_def.tax_deductible:
            grouped_spend[tx.category_name] += tx.amount
            grouped_count[tx.category_name] += 1

    rows: list[TaxCategorySummary] = []
    for cat_name, gross in grouped_spend.items():
        cat_def = categories[cat_name]
        gross_q = quantize_money(gross)
        rate_q = quantize_money(cat_def.deduction_rate_pct)
        deductible_q = quantize_money(gross_q * rate_q / Decimal("100.00"))
        rows.append(
            TaxCategorySummary(
                category_name=cat_name,
                schedule_code=cat_def.schedule_code,
                tx_count=grouped_count[cat_name],
                gross_spend=gross_q,
                deduction_rate_pct=rate_q,
                deductible_amount=deductible_q,
            )
        )

    rows.sort(key=lambda r: r.deductible_amount, reverse=True)
    return rows


def compute_bookkeeping_summary(
    db: LedgerDatabase,
    review_threshold: float = 0.70,
) -> BookkeepingSummary:
    """Compute top-level KPI metrics, category spend breakdown, and monthly cashflow."""
    transactions = db.list_transactions()
    tax_rows = compute_tax_schedule(db)

    total_expenses = Decimal("0.00")
    total_income = Decimal("0.00")
    spend_by_category: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    monthly_income: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    monthly_expense: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))

    needs_review_count = 0
    confident_or_reviewed = 0

    for tx in transactions:
        month_key = tx.tx_date[:7] if len(tx.tx_date) >= 7 else "Unknown"
        if tx.direction == TxDirection.EXPENSE:
            total_expenses += tx.amount
            spend_by_category[tx.category_name] += tx.amount
            monthly_expense[month_key] += tx.amount
        else:
            total_income += tx.amount
            monthly_income[month_key] += tx.amount

        if not tx.reviewed and tx.confidence < review_threshold:
            needs_review_count += 1
        elif tx.category_name != "Uncategorized":
            confident_or_reviewed += 1

    total_tx = len(transactions)
    auto_pct = (
        quantize_money(Decimal(confident_or_reviewed) * Decimal("100.00") / Decimal(total_tx))
        if total_tx > 0
        else Decimal("0.00")
    )

    total_tax_deductible = quantize_money(
        sum((r.deductible_amount for r in tax_rows), Decimal("0.00"))
    )
    total_expenses_q = quantize_money(total_expenses)
    total_income_q = quantize_money(total_income)
    net_cashflow_q = quantize_money(total_income_q - total_expenses_q)

    sorted_spend = dict(
        sorted(
            ((k, quantize_money(v)) for k, v in spend_by_category.items()),
            key=lambda kv: kv[1],
            reverse=True,
        )
    )

    all_months = sorted(set(monthly_income.keys()) | set(monthly_expense.keys()))
    monthly_cashflow = [
        (
            m,
            quantize_money(monthly_income[m]),
            quantize_money(monthly_expense[m]),
        )
        for m in all_months
    ]

    return BookkeepingSummary(
        as_of=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        total_transactions=total_tx,
        total_expenses=total_expenses_q,
        total_income=total_income_q,
        net_cashflow=net_cashflow_q,
        total_tax_deductible=total_tax_deductible,
        auto_categorized_pct=auto_pct,
        needs_review_count=needs_review_count,
        spend_by_category=sorted_spend,
        monthly_cashflow=monthly_cashflow,
    )


def detect_recurring_subscriptions(
    transactions: list[ExpenseTransaction],
) -> list[RecurringCharge]:
    """Identify recurring monthly expenses (24-36 day average interval) and flag price creep."""
    grouped: dict[str, list[ExpenseTransaction]] = defaultdict(list)
    for tx in transactions:
        if tx.direction == TxDirection.EXPENSE and tx.normalized_merchant:
            grouped[tx.normalized_merchant].append(tx)

    recurring: list[RecurringCharge] = []
    for merchant, txs in grouped.items():
        if len(txs) < 2:
            continue

        # Sort chronologically by date
        parsed_txs: list[tuple[datetime, ExpenseTransaction]] = []
        for tx in txs:
            try:
                dt = datetime.strptime(tx.tx_date[:10], "%Y-%m-%d")
                parsed_txs.append((dt, tx))
            except ValueError:
                continue

        if len(parsed_txs) < 2:
            continue
        parsed_txs.sort(key=lambda item: item[0])

        # Compute day intervals between distinct billing dates
        intervals = [
            (parsed_txs[i][0] - parsed_txs[i - 1][0]).days
            for i in range(1, len(parsed_txs))
            if (parsed_txs[i][0] - parsed_txs[i - 1][0]).days > 0
        ]
        if not intervals:
            continue

        avg_interval = sum(intervals) / len(intervals)
        if 24.0 <= avg_interval <= 36.0:
            latest_tx = parsed_txs[-1][1]
            prev_tx = parsed_txs[-2][1]
            latest_amt = quantize_money(latest_tx.amount)
            prev_amt = quantize_money(prev_tx.amount)
            recurring.append(
                RecurringCharge(
                    normalized_merchant=merchant,
                    category_name=latest_tx.category_name,
                    occurrences=len(parsed_txs),
                    avg_interval_days=round(avg_interval, 1),
                    latest_amount=latest_amt,
                    previous_amount=prev_amt,
                    price_increased=latest_amt > prev_amt,
                    last_charged_date=latest_tx.tx_date,
                )
            )

    recurring.sort(key=lambda r: (not r.price_increased, -r.latest_amount))
    return recurring


def detect_duplicate_charges(
    transactions: list[ExpenseTransaction],
) -> list[DuplicateChargeAlert]:
    """Detect multiple identical same-day expense charges from the same merchant."""
    buckets: dict[tuple[str, str, Decimal], list[ExpenseTransaction]] = defaultdict(list)
    for tx in transactions:
        if tx.direction == TxDirection.EXPENSE:
            key = (tx.tx_date, tx.normalized_merchant, quantize_money(tx.amount))
            buckets[key].append(tx)

    alerts: list[DuplicateChargeAlert] = []
    for (tx_date, merchant, amount), group in buckets.items():
        if len(group) >= 2:
            tx_ids = [tx.tx_id for tx in group if tx.tx_id is not None]
            alerts.append(
                DuplicateChargeAlert(
                    tx_date=tx_date,
                    normalized_merchant=merchant,
                    amount=amount,
                    tx_ids=tx_ids,
                    message=(
                        f"{len(group)} identical charges of ${amount:,.2f} from "
                        f"{merchant} on {tx_date}."
                    ),
                )
            )

    alerts.sort(key=lambda a: (a.tx_date, a.amount), reverse=True)
    return alerts
