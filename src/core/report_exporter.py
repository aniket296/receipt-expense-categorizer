"""Categorized Ledger CSV, Tax-Prep Deduction Summary CSV, and Full Snapshot JSON exporters."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from src.models.expense_models import (
    BookkeepingSummary,
    ExpenseTransaction,
    TaxCategorySummary,
)


def export_categorized_ledger_csv(
    transactions: list[ExpenseTransaction],
    csv_path: str | Path,
) -> int:
    """Export categorized transactions to a UTF-8-SIG CSV file. Returns row count."""
    target = Path(csv_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    headers = [
        "Date",
        "Raw_Description",
        "Merchant",
        "Direction",
        "Amount",
        "Category",
        "Confidence_Pct",
        "Source",
        "Reviewed",
        "Account",
        "Receipt_Path",
        "Notes",
    ]
    with target.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for tx in transactions:
            writer.writerow(
                [
                    tx.tx_date,
                    tx.raw_description,
                    tx.normalized_merchant,
                    tx.direction.value,
                    f"{tx.amount:.2f}",
                    tx.category_name,
                    f"{tx.confidence * 100:.1f}%",
                    tx.source.value,
                    "Yes" if tx.reviewed else "No",
                    tx.account_name,
                    tx.receipt_path,
                    tx.notes,
                ]
            )
    return len(transactions)


def export_tax_summary_csv(
    tax_rows: list[TaxCategorySummary],
    csv_path: str | Path,
) -> int:
    """Export tax-prep deduction summary to a UTF-8-SIG CSV file. Returns row count."""
    target = Path(csv_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    headers = [
        "Category",
        "Schedule_Code",
        "Tx_Count",
        "Gross_Spend",
        "Deduction_Rate_Pct",
        "Deductible_Amount",
    ]
    with target.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        for row in tax_rows:
            writer.writerow(
                [
                    row.category_name,
                    row.schedule_code,
                    row.tx_count,
                    f"{row.gross_spend:.2f}",
                    f"{row.deduction_rate_pct:.2f}",
                    f"{row.deductible_amount:.2f}",
                ]
            )
    return len(tax_rows)


def export_bookkeeping_json(
    summary: BookkeepingSummary,
    tax_rows: list[TaxCategorySummary],
    transactions: list[ExpenseTransaction],
    json_path: str | Path,
) -> None:
    """Export full bookkeeping snapshot (summary, tax schedule, transactions) as JSON."""
    target = Path(json_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "schema_version": "1.0",
        "summary": summary.to_dict(),
        "tax_schedule": [row.to_dict() for row in tax_rows],
        "transactions": [tx.to_dict() for tx in transactions],
    }
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
