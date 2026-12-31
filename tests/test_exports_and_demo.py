"""Unit tests for the demo bank statement seeder and CSV/JSON bookkeeping exporters."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path

from src.core.anomaly_and_tax import (
    compute_bookkeeping_summary,
    compute_tax_schedule,
    detect_duplicate_charges,
    detect_recurring_subscriptions,
)
from src.core.demo_seeder import seed_demo_bookkeeping
from src.core.ledger_db import LedgerDatabase
from src.core.ml_classifier import LocalExpenseClassifier
from src.core.report_exporter import (
    export_bookkeeping_json,
    export_categorized_ledger_csv,
    export_tax_summary_csv,
)


def test_demo_seeder_and_all_exporters(
    ledger_db: LedgerDatabase,
    ml_classifier: LocalExpenseClassifier,
    tmp_path: Path,
) -> None:
    result = seed_demo_bookkeeping(ledger_db, ml_classifier, review_threshold=0.70)
    assert result["transactions_count"] == 64
    assert result["rules_count"] == 3
    assert result["needs_review_count"] >= 6
    assert result["model_stats"]["sample_count"] >= 36

    transactions = ledger_db.list_transactions()
    assert len(transactions) == 64

    recurring = detect_recurring_subscriptions(transactions)
    assert len(recurring) >= 3
    assert any(r.price_increased for r in recurring)

    duplicates = detect_duplicate_charges(transactions)
    assert len(duplicates) == 1

    summary = compute_bookkeeping_summary(ledger_db, review_threshold=0.70)
    tax_rows = compute_tax_schedule(ledger_db)
    assert summary.total_expenses > Decimal("0.00")
    assert summary.total_income > Decimal("0.00")
    assert summary.total_tax_deductible > Decimal("0.00")
    assert len(summary.monthly_cashflow) == 4
    assert len(tax_rows) >= 5

    # Export Categorized Ledger CSV
    ledger_csv = tmp_path / "categorized_ledger.csv"
    written_tx = export_categorized_ledger_csv(transactions, ledger_csv)
    assert written_tx == 64
    with ledger_csv.open("r", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 64
    assert set(rows[0].keys()) >= {
        "Date", "Raw_Description", "Merchant", "Direction", "Amount",
        "Category", "Confidence_Pct", "Source", "Reviewed", "Account",
    }

    # Export Tax-Prep Summary CSV
    tax_csv = tmp_path / "tax_summary.csv"
    written_tax = export_tax_summary_csv(tax_rows, tax_csv)
    assert written_tax == len(tax_rows)
    with tax_csv.open("r", encoding="utf-8-sig") as fh:
        tax_csv_rows = list(csv.DictReader(fh))
    assert len(tax_csv_rows) == len(tax_rows)
    assert "Deductible_Amount" in tax_csv_rows[0]

    # Export Bookkeeping Snapshot JSON
    snap_json = tmp_path / "bookkeeping_snapshot.json"
    export_bookkeeping_json(summary, tax_rows, transactions, snap_json)
    payload = json.loads(snap_json.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.0"
    assert payload["summary"]["total_transactions"] == 64
    assert len(payload["transactions"]) == 64
    assert len(payload["tax_schedule"]) == len(tax_rows)
