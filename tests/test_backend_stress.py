"""High-volume 5,000-transaction stress benchmark for SQLite, local ML, tax/anomaly, and exports."""

from __future__ import annotations

import time
from decimal import Decimal
from pathlib import Path

from src.core.anomaly_and_tax import (
    compute_bookkeeping_summary,
    compute_tax_schedule,
    detect_duplicate_charges,
    detect_recurring_subscriptions,
)
from src.core.ledger_db import DEFAULT_CATEGORIES, LedgerDatabase
from src.core.ml_classifier import LocalExpenseClassifier
from src.core.report_exporter import (
    export_bookkeeping_json,
    export_categorized_ledger_csv,
    export_tax_summary_csv,
)
from src.models.expense_models import (
    ClassificationSource,
    ExpenseTransaction,
    MerchantRule,
    TxDirection,
)


def test_5000_transaction_stress_pipeline(
    ledger_db: LedgerDatabase,
    ml_classifier: LocalExpenseClassifier,
    tmp_path: Path,
) -> None:
    categories = [c.name for c in DEFAULT_CATEGORIES]  # 12 categories

    # 200 training samples across categories
    samples: list[tuple[str, str]] = []
    for i in range(200):
        cat = categories[i % 11]  # exclude Uncategorized from training
        samples.append((f"MERCHANT_{cat.split()[0].upper()}_{i % 25} SERVICES", cat))

    # 15 merchant rules
    rules = [
        MerchantRule(i + 1, f"RULE_VENDOR_{i}", False, categories[i % 11], priority=i + 1, enabled=True)
        for i in range(15)
    ]

    # Bulk-insert 5,000 transactions spanning 12 months cleanly in one SQLite transaction
    tx_rows = []
    for i in range(5000):
        month = (i % 12) + 1
        day = (i % 28) + 1
        tx_date = f"2026-{month:02d}-{day:02d}"
        cat = categories[i % 12]
        is_income = cat == "Freelance Income"
        direction = TxDirection.INCOME if is_income else TxDirection.EXPENSE
        amount = Decimal(f"{(i % 250) + 10}.{(i * 7) % 100:02d}")
        merchant = f"VENDOR {cat.split()[0].upper()} {i % 60}"
        tx_rows.append(
            (
                tx_date,
                f"POS DEBIT {merchant} #{i}",
                merchant,
                f"{amount:.2f}",
                direction.value,
                cat,
                0.88 if cat != "Uncategorized" else 0.25,
                ClassificationSource.ML.value,
                0,
                "Stress Checking",
                "",
                "",
                f"stress_hash_{i}",
                "2026-12-31T00:00:00Z",
            )
        )

    with ledger_db._conn:  # noqa: SLF001
        ledger_db._conn.executemany(  # noqa: SLF001
            """
            INSERT INTO transactions (
                tx_date, raw_description, normalized_merchant, amount, direction,
                category_name, confidence, source, reviewed, account_name,
                receipt_path, notes, import_hash, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            tx_rows,
        )

    start = time.perf_counter()

    # 1. Fit local ML model on 200 samples
    fit_stats = ml_classifier.fit(samples)
    assert fit_stats["sample_count"] == 200

    # 2. Batch predict across 1,000 descriptions
    transactions = ledger_db.list_transactions()
    assert len(transactions) == 5000
    preds = [ml_classifier.predict(tx.raw_description, rules=rules) for tx in transactions[:1000]]
    assert len(preds) == 1000

    # 3. Bookkeeping summary, tax schedule, recurring & duplicate audit
    summary = compute_bookkeeping_summary(ledger_db, review_threshold=0.70)
    tax_rows = compute_tax_schedule(ledger_db)
    recurring = detect_recurring_subscriptions(transactions)
    duplicates = detect_duplicate_charges(transactions)

    # 4. All 3 exporters
    n_ledger = export_categorized_ledger_csv(transactions, tmp_path / "stress_ledger.csv")
    n_tax = export_tax_summary_csv(tax_rows, tmp_path / "stress_tax.csv")
    export_bookkeeping_json(summary, tax_rows, transactions, tmp_path / "stress_snap.json")

    elapsed = time.perf_counter() - start

    assert summary.total_transactions == 5000
    assert summary.net_cashflow == summary.total_income - summary.total_expenses
    assert len(summary.monthly_cashflow) == 12
    assert n_ledger == 5000
    assert n_tax == len(tax_rows)
    assert isinstance(recurring, list)
    assert isinstance(duplicates, list)
    assert elapsed < 5.0, f"Stress pipeline took {elapsed:.2f}s (limit: 5.0s)"
