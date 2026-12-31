"""Unit tests for local TF-IDF/Naive Bayes classifier, merchant rules, tax math, and anomaly audit."""

from __future__ import annotations

from decimal import Decimal

from src.core.anomaly_and_tax import (
    compute_bookkeeping_summary,
    compute_tax_schedule,
    detect_duplicate_charges,
    detect_recurring_subscriptions,
)
from src.core.ledger_db import LedgerDatabase
from src.core.ml_classifier import LocalExpenseClassifier, tokenize_description
from src.models.expense_models import (
    ClassificationSource,
    ExpenseTransaction,
    MerchantRule,
    TxDirection,
)


def test_ml_training_prediction_and_rule_precedence(ml_classifier: LocalExpenseClassifier) -> None:
    tokens = tokenize_description("POS DEBIT WHOLE FOODS MARKET #102")
    assert "whole" in tokens and "foods" in tokens and "whole_foods" in tokens

    samples = [
        ("WHOLE FOODS MARKET", "Groceries"),
        ("TRADER JOES MARKET", "Groceries"),
        ("SAFEWAY SUPERMARKET", "Groceries"),
        ("AWS CLOUD SERVICES", "Software & SaaS"),
        ("GITHUB COPILOT PRO", "Software & SaaS"),
        ("FIGMA DESIGN PRO", "Software & SaaS"),
        ("CLIENT LUNCH BISTRO", "Business Meals"),
        ("PARTNER DINNER STEAKHOUSE", "Business Meals"),
    ]
    stats = ml_classifier.fit(samples)
    assert stats["sample_count"] == 8
    assert stats["category_count"] == 3
    assert stats["vocab_size"] > 10

    # ML prediction on known merchant tokens
    pred = ml_classifier.predict("GITHUB COPILOT PRO RENEWAL")
    assert pred.category_name == "Software & SaaS"
    assert pred.source == ClassificationSource.ML
    assert pred.confidence >= 0.70

    # Unseen merchant tokens fall back cleanly to Uncategorized (Needs Review)
    pred_oov = ml_classifier.predict("ZEBRA QUANTUM SYNDICATE")
    assert pred_oov.category_name == "Uncategorized"
    assert pred_oov.confidence == 0.0
    assert pred_oov.source == ClassificationSource.UNASSIGNED

    # Deterministic Merchant Rule overrides ML with 100% confidence
    rules = [
        MerchantRule(1, "GITHUB", False, "Office Supplies", priority=1, enabled=True),
        MerchantRule(2, r"ZEBRA\s+QUANTUM", True, "Hardware & Equipment", priority=2, enabled=True),
    ]
    rule_pred = ml_classifier.predict("GITHUB COPILOT PRO", rules=rules)
    assert rule_pred.category_name == "Office Supplies"
    assert rule_pred.confidence == 1.0
    assert rule_pred.source == ClassificationSource.RULE
    assert rule_pred.matched_rule_pattern == "GITHUB"

    regex_pred = ml_classifier.predict("ZEBRA QUANTUM SYNDICATE", rules=rules)
    assert regex_pred.category_name == "Hardware & Equipment"
    assert regex_pred.confidence == 1.0
    assert regex_pred.source == ClassificationSource.RULE


def test_incremental_retraining_from_db(
    ledger_db: LedgerDatabase,
    ml_classifier: LocalExpenseClassifier,
) -> None:
    ledger_db.add_training_sample("STAPLES OFFICE SUPPLIES", "Office Supplies")
    ledger_db.add_training_sample("BLUE BOTTLE COFFEE", "Dining & Coffee")
    ml_classifier.train_from_db(ledger_db)

    # Insert an unreviewed transaction for a new merchant
    tx_id = ledger_db.insert_transaction(
        ExpenseTransaction(
            tx_id=None,
            tx_date="2026-02-10",
            raw_description="ACME LASER TONER",
            normalized_merchant="ACME LASER TONER",
            amount=Decimal("55.00"),
            direction=TxDirection.EXPENSE,
            category_name="Uncategorized",
            confidence=0.0,
            source=ClassificationSource.UNASSIGNED,
            reviewed=False,
            import_hash="hash_retrain_1",
        )
    )
    assert tx_id is not None

    # User corrects & approves transaction + adds training sample, then retrains
    ledger_db.update_transaction_category(tx_id, "Office Supplies", 1.0, ClassificationSource.MANUAL, True)
    ledger_db.add_training_sample("ACME LASER TONER", "Office Supplies")
    stats = ml_classifier.train_from_db(ledger_db)
    assert stats["sample_count"] >= 3

    # Subsequent unreviewed transaction from same merchant is now auto-categorized
    tx2_id = ledger_db.insert_transaction(
        ExpenseTransaction(
            tx_id=None,
            tx_date="2026-03-10",
            raw_description="ACME LASER TONER REFILL",
            normalized_merchant="ACME LASER TONER REFILL",
            amount=Decimal("55.00"),
            direction=TxDirection.EXPENSE,
            import_hash="hash_retrain_2",
        )
    )
    assert tx2_id is not None
    reclass = ml_classifier.reclassify_unreviewed(ledger_db, review_threshold=0.70)
    assert reclass["updated_count"] == 1
    tx2 = ledger_db.get_transaction(tx2_id)
    assert tx2 is not None
    assert tx2.category_name == "Office Supplies"
    assert tx2.confidence >= 0.70


def test_tax_schedule_recurring_price_creep_and_duplicates(ledger_db: LedgerDatabase) -> None:
    txs = [
        # 100% deductible Software & SaaS recurring with price creep ($15 -> $18)
        ExpenseTransaction(None, "2026-01-04", "FIGMA PRO", "FIGMA PRO", Decimal("15.00"), TxDirection.EXPENSE, "Software & SaaS", 0.95, ClassificationSource.ML, True, "Card", "", "", "t1"),
        ExpenseTransaction(None, "2026-02-04", "FIGMA PRO", "FIGMA PRO", Decimal("18.00"), TxDirection.EXPENSE, "Software & SaaS", 0.95, ClassificationSource.ML, True, "Card", "", "", "t2"),
        # 50% deductible Business Meals ($120 -> $60 deductible)
        ExpenseTransaction(None, "2026-02-14", "CLIENT LUNCH", "CLIENT LUNCH", Decimal("120.00"), TxDirection.EXPENSE, "Business Meals", 0.92, ClassificationSource.ML, True, "Card", "", "", "t3"),
        # Non-deductible personal duplicate charges on same day
        ExpenseTransaction(None, "2026-02-20", "CAFE A", "CAFE A", Decimal("14.50"), TxDirection.EXPENSE, "Dining & Coffee", 0.88, ClassificationSource.ML, False, "Card", "", "", "t4"),
        ExpenseTransaction(None, "2026-02-20", "CAFE A AUTH 91", "CAFE A", Decimal("14.50"), TxDirection.EXPENSE, "Dining & Coffee", 0.88, ClassificationSource.ML, False, "Card", "", "", "t5"),
        # Income
        ExpenseTransaction(None, "2026-02-01", "CLIENT INVOICE", "CLIENT INVOICE", Decimal("1000.00"), TxDirection.INCOME, "Freelance Income", 1.0, ClassificationSource.RULE, True, "Checking", "", "", "t6"),
    ]
    for tx in txs:
        assert ledger_db.insert_transaction(tx) is not None

    tax_rows = {r.category_name: r for r in compute_tax_schedule(ledger_db)}
    assert tax_rows["Software & SaaS"].gross_spend == Decimal("33.00")
    assert tax_rows["Software & SaaS"].deductible_amount == Decimal("33.00")
    assert tax_rows["Business Meals"].gross_spend == Decimal("120.00")
    assert tax_rows["Business Meals"].deduction_rate_pct == Decimal("50.00")
    assert tax_rows["Business Meals"].deductible_amount == Decimal("60.00")
    assert "Dining & Coffee" not in tax_rows

    summary = compute_bookkeeping_summary(ledger_db, review_threshold=0.70)
    assert summary.total_expenses == Decimal("182.00")
    assert summary.total_income == Decimal("1000.00")
    assert summary.net_cashflow == Decimal("818.00")
    assert summary.total_tax_deductible == Decimal("93.00")

    loaded = ledger_db.list_transactions()
    recurring = detect_recurring_subscriptions(loaded)
    assert len(recurring) == 1
    assert recurring[0].normalized_merchant == "FIGMA PRO"
    assert recurring[0].price_increased is True
    assert recurring[0].previous_amount == Decimal("15.00")
    assert recurring[0].latest_amount == Decimal("18.00")

    dups = detect_duplicate_charges(loaded)
    assert len(dups) == 1
    assert dups[0].normalized_merchant == "CAFE A"
    assert dups[0].amount == Decimal("14.50")
    assert len(dups[0].tx_ids) == 2
