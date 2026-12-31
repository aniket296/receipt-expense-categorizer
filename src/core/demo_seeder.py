"""One-click realistic 4-month demo bank statement seeder for instant evaluation."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from src.core.bank_csv_parser import compute_import_hash, normalize_merchant_text
from src.core.ledger_db import LedgerDatabase
from src.core.ml_classifier import LocalExpenseClassifier
from src.models.expense_models import (
    ExpenseTransaction,
    MerchantRule,
    TxDirection,
)
from src.utils.config import quantize_money


INITIAL_TRAINING_CORPUS: list[tuple[str, str]] = [
    # Groceries
    ("TRADER JOES MARKET", "Groceries"),
    ("KROGER SUPERMARKET", "Groceries"),
    ("SAFEWAY GROCERY", "Groceries"),
    ("COSTCO WHOLESALE GROCERY", "Groceries"),
    # Dining & Coffee
    ("BLUE BOTTLE COFFEE", "Dining & Coffee"),
    ("STARBUCKS COFFEE", "Dining & Coffee"),
    ("CHIPOTLE MEXICAN GRILL", "Dining & Coffee"),
    ("SWEETGREEN SALAD", "Dining & Coffee"),
    # Business Meals
    ("CLIENT LUNCH BISTRO", "Business Meals"),
    ("PARTNER DINNER STEAKHOUSE", "Business Meals"),
    ("CONFERENCE CATERING LUNCH", "Business Meals"),
    ("FOUNDER COFFEE MEETING", "Business Meals"),
    # Software & SaaS
    ("GITHUB COPILOT PRO", "Software & SaaS"),
    ("FIGMA DESIGN PRO", "Software & SaaS"),
    ("NOTION LABS WORKSPACE", "Software & SaaS"),
    ("ADOBE CREATIVE CLOUD", "Software & SaaS"),
    ("VERCEL HOSTING PRO", "Software & SaaS"),
    ("SLACK TECHNOLOGIES", "Software & SaaS"),
    # Office Supplies
    ("STAPLES OFFICE SUPPLIES", "Office Supplies"),
    ("OFFICE DEPOT PAPER", "Office Supplies"),
    ("ULINE SHIPPING BOXES", "Office Supplies"),
    ("MUJI STATIONERY NOTEBOOKS", "Office Supplies"),
    # Utilities & Internet
    ("COMCAST XFINITY FIBER", "Utilities & Internet"),
    ("VERIZON WIRELESS MOBILE", "Utilities & Internet"),
    ("PACIFIC GAS ELECTRIC", "Utilities & Internet"),
    ("AT&T FIBER INTERNET", "Utilities & Internet"),
    # Travel & Transit
    ("DELTA AIR LINES", "Travel & Transit"),
    ("UBER TRIP AIRPORT", "Travel & Transit"),
    ("MARRIOTT COURTYARD HOTEL", "Travel & Transit"),
    ("AMTRAK RAIL TICKET", "Travel & Transit"),
    # Hardware & Equipment
    ("APPLE STORE MACBOOK", "Hardware & Equipment"),
    ("DELL MONITOR PRO", "Hardware & Equipment"),
    ("B&H PHOTO VIDEO GEAR", "Hardware & Equipment"),
    ("LOGITECH MECHANICAL KEYBOARD", "Hardware & Equipment"),
    # Healthcare
    ("CVS PHARMACY RX", "Healthcare"),
    ("WALGREENS HEALTH CLINIC", "Healthcare"),
    ("ONE MEDICAL CLINIC", "Healthcare"),
    # Entertainment
    ("SPOTIFY PREMIUM STREAMING", "Entertainment"),
    ("NETFLIX MONTHLY SUBSCRIPTION", "Entertainment"),
    ("AMC THEATRES TICKETS", "Entertainment"),
    # Freelance Income
    ("ACME CORP CONSULTING RETAINER", "Freelance Income"),
    ("NORTHSTAR STUDIO INVOICE", "Freelance Income"),
    ("UPWORK ESCROW PAYOUT", "Freelance Income"),
]


DEMO_TRANSACTIONS: list[tuple[str, str, str, TxDirection, str, str]] = [
    # Month 1: 2026-09 (16 transactions)
    ("2026-09-02", "STRIPE PAYOUT #9011", "3450.00", TxDirection.INCOME, "Business Checking", "September retainer payout"),
    ("2026-09-03", "POS DEBIT AWS CLOUD SERVICES XXXX4421", "94.50", TxDirection.EXPENSE, "Business Card", "Production hosting"),
    ("2026-09-04", "FIGMA DESIGN PRO SUBSCRIPTION", "15.00", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-09-05", "ADOBE CREATIVE CLOUD PLAN", "54.99", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-09-06", "POS DEBIT WHOLE FOODS #102", "118.40", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-09-07", "COMCAST XFINITY FIBER BILL", "79.99", TxDirection.EXPENSE, "Business Checking", "Home office internet"),
    ("2026-09-09", "SQ *BLUE BOTTLE COFFEE #441", "7.85", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-09-11", "STAPLES OFFICE SUPPLIES #882", "62.30", TxDirection.EXPENSE, "Business Card", "Printer toner and paper"),
    ("2026-09-13", "CLIENT LUNCH BISTRO DOWNTOWN", "86.40", TxDirection.EXPENSE, "Business Card", "Q3 roadmap lunch with client"),
    ("2026-09-15", "SPOTIFY PREMIUM STREAMING", "11.99", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-09-17", "TRADER JOES MARKET #304", "74.25", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-09-19", "ACME CORP CONSULTING RETAINER", "2200.00", TxDirection.INCOME, "Business Checking", "Milestone 1 invoice"),
    ("2026-09-21", "UBER TRIP AIRPORT SFO", "48.60", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-09-23", "CVS PHARMACY RX #119", "28.50", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-09-26", "GITHUB COPILOT PRO", "19.00", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-09-29", "KESTREL APEX VENTURES 9921", "145.00", TxDirection.EXPENSE, "Business Card", ""),  # Needs Review 1

    # Month 2: 2026-10 (16 transactions)
    ("2026-10-02", "STRIPE PAYOUT #9412", "3680.00", TxDirection.INCOME, "Business Checking", "October retainer payout"),
    ("2026-10-03", "POS DEBIT AWS CLOUD SERVICES XXXX4421", "102.15", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-10-04", "FIGMA DESIGN PRO SUBSCRIPTION", "15.00", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-10-05", "ADOBE CREATIVE CLOUD PLAN", "54.99", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-10-07", "COMCAST XFINITY FIBER BILL", "79.99", TxDirection.EXPENSE, "Business Checking", ""),
    ("2026-10-08", "POS DEBIT WHOLE FOODS #102", "132.10", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-10-10", "DELTA AIR LINES #77210", "389.00", TxDirection.EXPENSE, "Business Card", "Client onsite flight"),
    ("2026-10-11", "MARRIOTT COURTYARD HOTEL", "264.00", TxDirection.EXPENSE, "Business Card", "Onsite lodging"),
    ("2026-10-12", "PARTNER DINNER STEAKHOUSE", "142.80", TxDirection.EXPENSE, "Business Card", "Client partnership dinner"),
    ("2026-10-15", "SPOTIFY PREMIUM STREAMING", "11.99", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-10-18", "DELL MONITOR PRO 27 INCH", "429.99", TxDirection.EXPENSE, "Business Card", "Studio desk upgrade"),
    ("2026-10-20", "NORTHSTAR STUDIO INVOICE #44", "1950.00", TxDirection.INCOME, "Business Checking", ""),
    ("2026-10-22", "STARBUCKS COFFEE #551", "6.45", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-10-24", "OFFICE DEPOT PAPER & BINDERS", "47.80", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-10-26", "GITHUB COPILOT PRO", "19.00", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-10-28", "QUARTZ MERIDIAN SUPPLY CO", "88.75", TxDirection.EXPENSE, "Business Card", ""),  # Needs Review 2

    # Month 3: 2026-11 (16 transactions)
    ("2026-11-02", "STRIPE PAYOUT #9820", "3910.00", TxDirection.INCOME, "Business Checking", "November retainer payout"),
    ("2026-11-03", "POS DEBIT AWS CLOUD SERVICES XXXX4421", "108.40", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-11-04", "FIGMA DESIGN PRO SUBSCRIPTION", "18.00", TxDirection.EXPENSE, "Business Card", "Price increased from $15"),
    ("2026-11-05", "ADOBE CREATIVE CLOUD PLAN", "54.99", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-11-07", "COMCAST XFINITY FIBER BILL", "79.99", TxDirection.EXPENSE, "Business Checking", ""),
    ("2026-11-09", "POS DEBIT WHOLE FOODS #102", "126.85", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-11-11", "NOTION LABS WORKSPACE", "16.00", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-11-12", "CHIPOTLE MEXICAN GRILL #210", "16.90", TxDirection.EXPENSE, "Personal Checking", ""),
    # Intentional same-day duplicate charge (same date, normalized merchant, amount; distinct raw string)
    ("2026-11-12", "POS DEBIT CHIPOTLE MEXICAN GRILL #210 AUTH 8841", "16.90", TxDirection.EXPENSE, "Personal Checking", "Possible duplicate swipe"),
    ("2026-11-15", "SPOTIFY PREMIUM STREAMING", "11.99", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-11-18", "VERIZON WIRELESS MOBILE", "68.00", TxDirection.EXPENSE, "Business Checking", ""),
    ("2026-11-20", "ACME CORP CONSULTING RETAINER", "2400.00", TxDirection.INCOME, "Business Checking", ""),
    ("2026-11-22", "WALGREENS HEALTH CLINIC", "42.00", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-11-25", "SOLSTICE HARBOR EXCHANGE", "215.00", TxDirection.EXPENSE, "Business Card", ""),  # Needs Review 3
    ("2026-11-26", "GITHUB COPILOT PRO", "19.00", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-11-29", "COBALT VERDANT LABS", "64.50", TxDirection.EXPENSE, "Business Card", ""),  # Needs Review 4

    # Month 4: 2026-12 (16 transactions)
    ("2026-12-02", "STRIPE PAYOUT #9981", "4150.00", TxDirection.INCOME, "Business Checking", "December retainer payout"),
    ("2026-12-03", "POS DEBIT AWS CLOUD SERVICES XXXX4421", "115.20", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-12-04", "FIGMA DESIGN PRO SUBSCRIPTION", "18.00", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-12-05", "ADOBE CREATIVE CLOUD PLAN", "59.99", TxDirection.EXPENSE, "Business Card", "Price increased from $54.99"),
    ("2026-12-07", "COMCAST XFINITY FIBER BILL", "79.99", TxDirection.EXPENSE, "Business Checking", ""),
    ("2026-12-08", "POS DEBIT WHOLE FOODS #102", "141.60", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-12-10", "CLIENT LUNCH BISTRO WEST", "98.50", TxDirection.EXPENSE, "Business Card", "Year-end client review"),
    ("2026-12-12", "LOGITECH MECHANICAL KEYBOARD", "169.99", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-12-14", "AMC THEATRES TICKETS", "34.00", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-12-15", "SPOTIFY PREMIUM STREAMING", "11.99", TxDirection.EXPENSE, "Personal Checking", ""),
    ("2026-12-18", "UPWORK ESCROW PAYOUT #502", "1750.00", TxDirection.INCOME, "Business Checking", ""),
    ("2026-12-20", "ULINE SHIPPING BOXES & TAPE", "58.40", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-12-22", "NORTHWOODS ARTISAN COLLECTIVE", "73.20", TxDirection.EXPENSE, "Personal Checking", ""),  # Needs Review 5
    ("2026-12-24", "BOREALIS TIMBER & CRAFT", "129.00", TxDirection.EXPENSE, "Business Card", ""),  # Needs Review 6
    ("2026-12-26", "GITHUB COPILOT PRO", "19.00", TxDirection.EXPENSE, "Business Card", ""),
    ("2026-12-28", "VERIDIAN NEXUS HOLDINGS", "92.40", TxDirection.EXPENSE, "Business Card", ""),  # Needs Review 7
]


def seed_demo_bookkeeping(
    db: LedgerDatabase,
    classifier: LocalExpenseClassifier,
    review_threshold: float = 0.70,
) -> dict[str, Any]:
    """Seed a clean 4-month demo bookkeeping dataset, merchant rules, and local ML model."""
    db.clear_all_data(keep_categories=True)
    db.ensure_default_categories()

    for sample_text, category_name in INITIAL_TRAINING_CORPUS:
        db.add_training_sample(sample_text, category_name)

    sample_rules = [
        MerchantRule(None, "AWS CLOUD", False, "Software & SaaS", priority=1, enabled=True),
        MerchantRule(None, "WHOLE FOODS", False, "Groceries", priority=2, enabled=True),
        MerchantRule(None, "STRIPE PAYOUT", False, "Freelance Income", priority=3, enabled=True),
    ]
    for rule in sample_rules:
        db.add_merchant_rule(rule)

    model_stats = classifier.train_from_db(db)
    active_rules = db.list_merchant_rules(enabled_only=True)

    inserted = 0
    needs_review_count = 0

    for tx_date, raw_desc, amt_str, direction, account_name, notes in DEMO_TRANSACTIONS:
        amount = quantize_money(Decimal(amt_str))
        signed_amt = amount if direction == TxDirection.INCOME else -amount
        norm_merchant = normalize_merchant_text(raw_desc)
        pred = classifier.predict(raw_desc, rules=active_rules)

        imp_hash = compute_import_hash(tx_date, raw_desc, signed_amt, account_name)
        is_needs_review = pred.confidence < review_threshold
        if is_needs_review:
            needs_review_count += 1

        tx = ExpenseTransaction(
            tx_id=None,
            tx_date=tx_date,
            raw_description=raw_desc,
            normalized_merchant=norm_merchant,
            amount=amount,
            direction=direction,
            category_name=pred.category_name,
            confidence=pred.confidence,
            source=pred.source,
            reviewed=False,
            account_name=account_name,
            receipt_path="",
            notes=notes,
            import_hash=imp_hash,
        )
        tx_id = db.insert_transaction(tx)
        if tx_id is not None:
            inserted += 1

    return {
        "transactions_count": inserted,
        "rules_count": len(sample_rules),
        "needs_review_count": needs_review_count,
        "model_stats": model_stats,
    }
