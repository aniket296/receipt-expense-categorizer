"""Unit tests for universal multi-bank CSV parsing, SHA-256 deduplication, and SQLite vault."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from src.core.bank_csv_parser import (
    compute_import_hash,
    normalize_merchant_text,
    parse_amount_decimal,
    parse_bank_csv,
    parse_date_flexible,
)
from src.core.ledger_db import LedgerDatabase
from src.models.expense_models import (
    CategoryDef,
    ClassificationSource,
    MerchantRule,
    TxDirection,
)


def test_merchant_normalization() -> None:
    assert normalize_merchant_text("POS DEBIT SQ *BLUE BOTTLE #441 XXXX1234") == "BLUE BOTTLE"
    assert normalize_merchant_text("TST* CLIENT LUNCH BISTRO CARD 9981") == "CLIENT LUNCH BISTRO"
    assert normalize_merchant_text("  ") == "UNKNOWN MERCHANT"


def test_flexible_date_and_amount_parsing() -> None:
    assert parse_date_flexible("2026-03-14") == "2026-03-14"
    assert parse_date_flexible("03/14/2026") == "2026-03-14"
    assert parse_date_flexible("25/03/2026") == "2026-03-25"
    assert parse_date_flexible("2026/03/14") == "2026-03-14"
    assert parse_date_flexible("Mar 14, 2026") == "2026-03-14"

    assert parse_amount_decimal("($45.20)") == Decimal("-45.20")
    assert parse_amount_decimal("$1,250.00") == Decimal("1250.00")
    assert parse_amount_decimal("-89.95") == Decimal("-89.95")
    assert parse_amount_decimal("1.234,56") == Decimal("1234.56")


def test_parse_single_amount_csv(sample_single_amount_csv: Path) -> None:
    result = parse_bank_csv(sample_single_amount_csv, account_name="Main Checking")
    assert result["errors"] == []
    txs = result["transactions"]
    assert len(txs) == 3

    assert txs[0].tx_date == "2026-01-05"
    assert txs[0].direction == TxDirection.EXPENSE
    assert txs[0].amount == Decimal("89.50")
    assert txs[0].signed_amount == Decimal("-89.50")
    assert txs[0].normalized_merchant == "AWS CLOUD SERVICES"

    assert txs[1].tx_date == "2026-01-08"
    assert txs[1].direction == TxDirection.EXPENSE
    assert txs[1].amount == Decimal("6.75")

    assert txs[2].tx_date == "2026-01-12"
    assert txs[2].direction == TxDirection.INCOME
    assert txs[2].amount == Decimal("3200.00")
    assert txs[2].signed_amount == Decimal("3200.00")


def test_parse_split_semicolon_csv(sample_split_semicolon_csv: Path) -> None:
    result = parse_bank_csv(sample_split_semicolon_csv, account_name="Euro Bank")
    assert result["errors"] == []
    txs = result["transactions"]
    assert len(txs) == 3

    assert txs[0].tx_date == "2026-01-18"
    assert txs[0].direction == TxDirection.EXPENSE
    assert txs[0].amount == Decimal("114.80")

    assert txs[1].tx_date == "2026-01-20"
    assert txs[1].direction == TxDirection.INCOME
    assert txs[1].amount == Decimal("2400.00")


def test_sqlite_acid_crud_and_sha256_duplicate_guard(
    ledger_db: LedgerDatabase,
    sample_single_amount_csv: Path,
) -> None:
    parsed = parse_bank_csv(sample_single_amount_csv, account_name="Main Checking")
    txs = parsed["transactions"]

    # First insert succeeds
    inserted_ids = [ledger_db.insert_transaction(tx) for tx in txs]
    assert all(tid is not None for tid in inserted_ids)
    assert len(ledger_db.list_transactions()) == 3

    # Re-importing the exact same CSV rows is blocked by SHA-256 import_hash UNIQUE constraint
    dup_ids = [ledger_db.insert_transaction(tx) for tx in txs]
    assert all(tid is None for tid in dup_ids)
    assert len(ledger_db.list_transactions()) == 3

    # Update category, receipt, notes, and verify persistence
    first_id = inserted_ids[0]
    assert first_id is not None
    assert ledger_db.update_transaction_category(
        first_id, "Software & SaaS", 0.96, ClassificationSource.ML, True
    )
    assert ledger_db.update_transaction_receipt(first_id, "C:/receipts/aws_jan.pdf", "Jan cloud")

    loaded = ledger_db.get_transaction(first_id)
    assert loaded is not None
    assert loaded.category_name == "Software & SaaS"
    assert loaded.reviewed is True
    assert loaded.receipt_path == "C:/receipts/aws_jan.pdf"
    assert loaded.notes == "Jan cloud"

    # Category upsert and merchant rule CRUD
    custom_cat = ledger_db.upsert_category(
        CategoryDef(None, "Legal & Accounting", True, Decimal("100.00"), "Schedule C - Line 17", "#4F46E5")
    )
    assert custom_cat.category_id is not None
    assert custom_cat.deduction_rate_pct == Decimal("100.00")

    rule = ledger_db.add_merchant_rule(MerchantRule(None, "AWS CLOUD", False, "Software & SaaS", 1, True))
    assert rule.rule_id is not None
    assert len(ledger_db.list_merchant_rules(enabled_only=True)) == 1
    assert ledger_db.delete_merchant_rule(rule.rule_id) is True

    # Hash determinism check
    h1 = compute_import_hash("2026-01-05", "AWS CLOUD", Decimal("-89.50"), "Main")
    h2 = compute_import_hash("2026-01-05", "aws cloud", Decimal("-89.50"), "MAIN")
    assert h1 == h2
