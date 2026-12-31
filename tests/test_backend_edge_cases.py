"""Deep-coverage backend edge-case tests for CSV parsing, local ML, rules, tax math, and anomalies."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from src.core.anomaly_and_tax import (
    compute_tax_schedule,
    detect_duplicate_charges,
    detect_recurring_subscriptions,
)
from src.core.bank_csv_parser import (
    normalize_merchant_text,
    parse_bank_csv,
)
from src.core.ledger_db import LedgerDatabase
from src.core.ml_classifier import LocalExpenseClassifier
from src.models.expense_models import (
    ClassificationSource,
    ExpenseTransaction,
    MerchantRule,
    TxDirection,
)


def test_hostile_single_amount_csv_formats(tmp_path: Path) -> None:
    csv_path = tmp_path / "hostile_single.csv"
    csv_path.write_text(
        "Transaction Date,Description,Amount\n"
        '2026-01-05,POS DEBIT SQ *BLUE BOTTLE #441 XXXX4421,"($142.50)"\n'
        '01/18/2026,PAYPAL *EURO HOSTING CARD 9012,-€89.99\n'
        '25/01/2026,TST* CLIENT RETAINER,"$1,250.00"\n'
        '"Feb 02, 2026",ACME OFFICE DEPOT STORE 204,-45.10\n',
        encoding="utf-8-sig",
    )

    res = parse_bank_csv(csv_path, account_name="Mixed Bank")
    assert res["errors"] == []
    txs = res["transactions"]
    assert len(txs) == 4

    assert txs[0].tx_date == "2026-01-05"
    assert txs[0].direction == TxDirection.EXPENSE
    assert txs[0].amount == Decimal("142.50")
    assert txs[0].normalized_merchant == "BLUE BOTTLE"

    assert txs[1].tx_date == "2026-01-18"
    assert txs[1].direction == TxDirection.EXPENSE
    assert txs[1].amount == Decimal("89.99")
    assert txs[1].normalized_merchant == "EURO HOSTING"

    assert txs[2].tx_date == "2026-01-25"
    assert txs[2].direction == TxDirection.INCOME
    assert txs[2].amount == Decimal("1250.00")
    assert txs[2].normalized_merchant == "CLIENT RETAINER"

    assert txs[3].tx_date == "2026-02-02"
    assert txs[3].direction == TxDirection.EXPENSE
    assert txs[3].amount == Decimal("45.10")
    assert txs[3].normalized_merchant == "ACME OFFICE DEPOT"


def test_hostile_split_cp1252_semicolon_csv_with_malformed_rows(tmp_path: Path) -> None:
    csv_path = tmp_path / "cp1252_split.csv"
    content = (
        "Posted Date;Merchant;Debit;Credit\n"
        "14/02/2026;CAFÉ BOULANGERIE #12;18,75;\n"
        ";;;\n"
        "15/02/2026;BAD AMOUNT VENDOR;NOT_A_NUMBER;\n"
        "16/02/2026;CONSULTING WIRE;;2.450,00\n"
        "BAD_DATE;MISSING DATE VENDOR;12,00;\n"
    )
    csv_path.write_bytes(content.encode("cp1252"))

    res = parse_bank_csv(csv_path, account_name="Euro Checking")
    assert len(res["transactions"]) == 2
    assert res["skipped_rows"] == 3
    assert len(res["errors"]) == 2

    assert res["transactions"][0].tx_date == "2026-02-14"
    assert res["transactions"][0].direction == TxDirection.EXPENSE
    assert res["transactions"][0].amount == Decimal("18.75")

    assert res["transactions"][1].tx_date == "2026-02-16"
    assert res["transactions"][1].direction == TxDirection.INCOME
    assert res["transactions"][1].amount == Decimal("2450.00")


def test_merchant_normalization_and_overlapping_csv_sha256_dedup(
    ledger_db: LedgerDatabase,
    tmp_path: Path,
) -> None:
    assert normalize_merchant_text("POS DEBIT SQ *ARTISAN COFFEE #441 XXXX4421") == "ARTISAN COFFEE"
    assert normalize_merchant_text("TST* DOWNTOWN BISTRO CARD 9012") == "DOWNTOWN BISTRO"
    assert normalize_merchant_text("PAYPAL *CLOUD TOOLS STORE 88") == "CLOUD TOOLS"

    csv_jan = tmp_path / "jan.csv"
    csv_jan.write_text(
        "Date,Description,Amount\n"
        "2026-01-10,AWS CLOUD,-50.00\n"
        "2026-01-15,WHOLE FOODS,-80.00\n"
        "2026-01-20,FIGMA PRO,-15.00\n"
        "2026-01-25,STRIPE PAYOUT,2000.00\n",
        encoding="utf-8",
    )

    csv_overlap = tmp_path / "jan_feb_overlap.csv"
    csv_overlap.write_text(
        "Date,Description,Amount\n"
        "2026-01-20,FIGMA PRO,-15.00\n"
        "2026-01-25,STRIPE PAYOUT,2000.00\n"
        "2026-02-02,NOTION LABS,-16.00\n"
        "2026-02-05,TRADER JOES,-65.00\n",
        encoding="utf-8",
    )

    # First import: 4 inserted
    r1 = parse_bank_csv(csv_jan, account_name="Main")
    ins1 = [ledger_db.insert_transaction(tx) for tx in r1["transactions"]]
    assert sum(1 for x in ins1 if x is not None) == 4

    # Exact re-import: 0 inserted, zero IntegrityError exceptions raised
    ins1_dup = [ledger_db.insert_transaction(tx) for tx in r1["transactions"]]
    assert sum(1 for x in ins1_dup if x is not None) == 0

    # Overlapping CSV (50% overlap): only 2 new rows inserted
    r2 = parse_bank_csv(csv_overlap, account_name="Main")
    ins2 = [ledger_db.insert_transaction(tx) for tx in r2["transactions"]]
    assert sum(1 for x in ins2 if x is not None) == 2
    assert len(ledger_db.list_transactions()) == 6


def test_ml_edge_cases_numerical_stability_and_malformed_regex(
    ml_classifier: LocalExpenseClassifier,
) -> None:
    # Untrained classifier
    p_untrained = ml_classifier.predict("AWS CLOUD SERVICES")
    assert p_untrained.category_name == "Uncategorized"
    assert p_untrained.confidence == 0.0
    assert p_untrained.source == ClassificationSource.UNASSIGNED

    # Train on balanced corpus
    ml_classifier.fit(
        [
            ("AWS CLOUD SERVICES", "Software & SaaS"),
            ("GITHUB COPILOT PRO", "Software & SaaS"),
            ("WHOLE FOODS MARKET", "Groceries"),
            ("TRADER JOES MARKET", "Groceries"),
            ("BLUE BOTTLE COFFEE", "Dining & Coffee"),
        ]
    )

    for hostile_input in ("", "   ", "123456 7890", "XYZZY QUANTUM BAZAAR"):
        pred = ml_classifier.predict(hostile_input)
        assert 0.0 <= pred.confidence <= 1.0
        assert sum(prob for _, prob in pred.top_candidates) <= 1.0001

    # Priority ordering & malformed regex resilience
    rules = [
        MerchantRule(1, "[unclosed(", True, "Healthcare", priority=1, enabled=True),
        MerchantRule(2, "AWS CLOUD", False, "Hardware & Equipment", priority=5, enabled=True),
        MerchantRule(3, "AWS", False, "Office Supplies", priority=2, enabled=True),
    ]
    pred_rule = ml_classifier.predict("POS DEBIT AWS CLOUD SERVICES", rules=rules)
    assert pred_rule.category_name == "Office Supplies"  # priority 2 beats priority 5
    assert pred_rule.confidence == 1.0
    assert pred_rule.source == ClassificationSource.RULE

    # Malformed regex alone safely falls back to ML
    pred_fallback = ml_classifier.predict("GITHUB COPILOT PRO", rules=[rules[0]])
    assert pred_fallback.category_name == "Software & SaaS"
    assert pred_fallback.source == ClassificationSource.ML
    assert 0.0 < pred_fallback.confidence <= 1.0


def test_active_learning_incremental_retraining(
    ledger_db: LedgerDatabase,
    ml_classifier: LocalExpenseClassifier,
) -> None:
    base_samples = [
        ("WHOLE FOODS MARKET", "Groceries"),
        ("TRADER JOES MARKET", "Groceries"),
        ("BLUE BOTTLE COFFEE", "Dining & Coffee"),
        ("STARBUCKS COFFEE", "Dining & Coffee"),
        ("GITHUB COPILOT PRO", "Software & SaaS"),
    ]
    for txt, cat in base_samples:
        ledger_db.add_training_sample(txt, cat)
    ml_classifier.train_from_db(ledger_db)

    initial_pred = ml_classifier.predict("CLOUDFLARE R2 STORAGE")
    assert initial_pred.confidence < 0.70

    # Insert 2 unreviewed transactions for novel merchant
    tx1_id = ledger_db.insert_transaction(
        ExpenseTransaction(
            tx_id=None,
            tx_date="2026-10-01",
            raw_description="CLOUDFLARE R2 STORAGE",
            normalized_merchant="CLOUDFLARE R2 STORAGE",
            amount=Decimal("25.00"),
            direction=TxDirection.EXPENSE,
            category_name=initial_pred.category_name,
            confidence=initial_pred.confidence,
            source=initial_pred.source,
            reviewed=False,
            import_hash="cf_hash_1",
        )
    )
    tx2_id = ledger_db.insert_transaction(
        ExpenseTransaction(
            tx_id=None,
            tx_date="2026-11-01",
            raw_description="CLOUDFLARE R2 STORAGE BILLING",
            normalized_merchant="CLOUDFLARE R2 STORAGE BILLING",
            amount=Decimal("27.50"),
            direction=TxDirection.EXPENSE,
            category_name=initial_pred.category_name,
            confidence=initial_pred.confidence,
            source=initial_pred.source,
            reviewed=False,
            import_hash="cf_hash_2",
        )
    )
    assert tx1_id is not None and tx2_id is not None

    # User approves tx1 -> Software & SaaS and retrains
    ledger_db.update_transaction_category(tx1_id, "Software & SaaS", 1.0, ClassificationSource.MANUAL, True)
    ledger_db.add_training_sample("CLOUDFLARE R2 STORAGE", "Software & SaaS")
    ml_classifier.train_from_db(ledger_db)
    ml_classifier.reclassify_unreviewed(ledger_db, review_threshold=0.70)

    tx2_after = ledger_db.get_transaction(tx2_id)
    assert tx2_after is not None
    assert tx2_after.category_name == "Software & SaaS"
    assert tx2_after.confidence > initial_pred.confidence
    assert tx2_after.confidence >= 0.70


def test_exact_decimal_tax_rounding_recurring_creep_and_duplicate_alerts(
    ledger_db: LedgerDatabase,
) -> None:
    txs = [
        # 100% deductible Software & SaaS + 3-month recurring price creep ($19.99 -> $24.99)
        ExpenseTransaction(None, "2026-09-05", "ACME CLOUD", "ACME CLOUD", Decimal("19.99"), TxDirection.EXPENSE, "Software & SaaS", 0.95, ClassificationSource.ML, True, "Card", "", "", "ax1"),
        ExpenseTransaction(None, "2026-10-05", "ACME CLOUD", "ACME CLOUD", Decimal("19.99"), TxDirection.EXPENSE, "Software & SaaS", 0.95, ClassificationSource.ML, True, "Card", "", "", "ax2"),
        ExpenseTransaction(None, "2026-11-05", "ACME CLOUD", "ACME CLOUD", Decimal("24.99"), TxDirection.EXPENSE, "Software & SaaS", 0.95, ClassificationSource.ML, True, "Card", "", "", "ax3"),
        # 50% deductible Business Meals: $73.33 * 50% = 36.665 -> $36.67 (ROUND_HALF_UP)
        ExpenseTransaction(None, "2026-11-08", "CLIENT BISTRO", "CLIENT BISTRO", Decimal("73.33"), TxDirection.EXPENSE, "Business Meals", 0.90, ClassificationSource.ML, True, "Card", "", "", "ax4"),
        # 0% non-deductible Groceries
        ExpenseTransaction(None, "2026-11-09", "WHOLE FOODS", "WHOLE FOODS", Decimal("110.00"), TxDirection.EXPENSE, "Groceries", 1.0, ClassificationSource.RULE, True, "Card", "", "", "ax5"),
        # Income (must be excluded from tax deductions)
        ExpenseTransaction(None, "2026-11-10", "CLIENT WIRE", "CLIENT WIRE", Decimal("4500.00"), TxDirection.INCOME, "Freelance Income", 1.0, ClassificationSource.RULE, True, "Checking", "", "", "ax6"),
        # Same-day duplicate charges for COFFEE ROASTERS
        ExpenseTransaction(None, "2026-11-12", "COFFEE ROASTERS #1", "COFFEE ROASTERS", Decimal("6.50"), TxDirection.EXPENSE, "Dining & Coffee", 0.88, ClassificationSource.ML, False, "Card", "", "", "ax7"),
        ExpenseTransaction(None, "2026-11-12", "COFFEE ROASTERS #2", "COFFEE ROASTERS", Decimal("6.50"), TxDirection.EXPENSE, "Dining & Coffee", 0.88, ClassificationSource.ML, False, "Card", "", "", "ax8"),
    ]
    inserted_ids = [ledger_db.insert_transaction(tx) for tx in txs]
    assert all(i is not None for i in inserted_ids)

    tax_map = {row.category_name: row for row in compute_tax_schedule(ledger_db)}
    assert set(tax_map.keys()) == {"Software & SaaS", "Business Meals"}
    assert tax_map["Software & SaaS"].gross_spend == Decimal("64.97")
    assert tax_map["Software & SaaS"].deductible_amount == Decimal("64.97")
    assert tax_map["Business Meals"].gross_spend == Decimal("73.33")
    assert tax_map["Business Meals"].deductible_amount == Decimal("36.67")

    loaded = ledger_db.list_transactions()
    recurring = detect_recurring_subscriptions(loaded)
    assert len(recurring) == 1
    assert recurring[0].normalized_merchant == "ACME CLOUD"
    assert recurring[0].occurrences == 3
    assert recurring[0].previous_amount == Decimal("19.99")
    assert recurring[0].latest_amount == Decimal("24.99")
    assert recurring[0].price_increased is True

    duplicates = detect_duplicate_charges(loaded)
    assert len(duplicates) == 1
    assert duplicates[0].normalized_merchant == "COFFEE ROASTERS"
    assert duplicates[0].amount == Decimal("6.50")
    assert set(duplicates[0].tx_ids) == {inserted_ids[6], inserted_ids[7]}
