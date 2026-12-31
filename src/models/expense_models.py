"""Strongly-typed domain models for Receipt and Expense Categorization Engine.

All monetary amounts, deduction rates, and totals use decimal.Decimal to prevent
IEEE-754 floating-point drift.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any, Optional


class TxDirection(str, Enum):
    """Direction of a financial transaction."""

    EXPENSE = "EXPENSE"
    INCOME = "INCOME"


class ClassificationSource(str, Enum):
    """Origin of a transaction's category assignment."""

    RULE = "rule"
    ML = "ml"
    MANUAL = "manual"
    UNASSIGNED = "unassigned"


@dataclass
class CategoryDef:
    """Bookkeeping category with tax-deduction rules and display styling."""

    category_id: Optional[int]
    name: str
    tax_deductible: bool = False
    deduction_rate_pct: Decimal = field(default_factory=lambda: Decimal("100.00"))
    schedule_code: str = ""
    color_hex: str = "#2563EB"

    def to_dict(self) -> dict[str, Any]:
        return {
            "category_id": self.category_id,
            "name": self.name,
            "tax_deductible": self.tax_deductible,
            "deduction_rate_pct": str(self.deduction_rate_pct),
            "schedule_code": self.schedule_code,
            "color_hex": self.color_hex,
        }


@dataclass
class ExpenseTransaction:
    """Normalized bank or receipt transaction stored in the local SQLite ledger."""

    tx_id: Optional[int]
    tx_date: str
    raw_description: str
    normalized_merchant: str
    amount: Decimal
    direction: TxDirection
    category_name: str = "Uncategorized"
    confidence: float = 0.0
    source: ClassificationSource = ClassificationSource.UNASSIGNED
    reviewed: bool = False
    account_name: str = "Default Account"
    receipt_path: str = ""
    notes: str = ""
    import_hash: str = ""
    created_at: str = ""

    @property
    def signed_amount(self) -> Decimal:
        """Return positive amount for INCOME and negative amount for EXPENSE."""
        return self.amount if self.direction == TxDirection.INCOME else -self.amount

    def to_dict(self) -> dict[str, Any]:
        return {
            "tx_id": self.tx_id,
            "tx_date": self.tx_date,
            "raw_description": self.raw_description,
            "normalized_merchant": self.normalized_merchant,
            "amount": str(self.amount),
            "signed_amount": str(self.signed_amount),
            "direction": self.direction.value,
            "category_name": self.category_name,
            "confidence": round(float(self.confidence), 4),
            "source": self.source.value,
            "reviewed": self.reviewed,
            "account_name": self.account_name,
            "receipt_path": self.receipt_path,
            "notes": self.notes,
            "import_hash": self.import_hash,
            "created_at": self.created_at,
        }


@dataclass
class MerchantRule:
    """Deterministic merchant pattern rule evaluated before ML prediction."""

    rule_id: Optional[int]
    pattern: str
    is_regex: bool = False
    category_name: str = ""
    priority: int = 10
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "pattern": self.pattern,
            "is_regex": self.is_regex,
            "category_name": self.category_name,
            "priority": self.priority,
            "enabled": self.enabled,
        }


@dataclass
class PredictionResult:
    """Output of the hybrid merchant-rule + local TF-IDF/Naive Bayes classifier."""

    category_name: str
    confidence: float
    source: ClassificationSource
    matched_rule_pattern: str = ""
    top_candidates: list[tuple[str, float]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "category_name": self.category_name,
            "confidence": round(float(self.confidence), 4),
            "source": self.source.value,
            "matched_rule_pattern": self.matched_rule_pattern,
            "top_candidates": [
                {"category": cat, "confidence": round(float(prob), 4)}
                for cat, prob in self.top_candidates
            ],
        }


@dataclass
class TaxCategorySummary:
    """Aggregated tax-deductible spend and calculated deduction for one category."""

    category_name: str
    schedule_code: str
    tx_count: int
    gross_spend: Decimal
    deduction_rate_pct: Decimal
    deductible_amount: Decimal

    def to_dict(self) -> dict[str, Any]:
        return {
            "category_name": self.category_name,
            "schedule_code": self.schedule_code,
            "tx_count": self.tx_count,
            "gross_spend": str(self.gross_spend),
            "deduction_rate_pct": str(self.deduction_rate_pct),
            "deductible_amount": str(self.deductible_amount),
        }


@dataclass
class RecurringCharge:
    """Detected recurring monthly subscription with price-creep flag."""

    normalized_merchant: str
    category_name: str
    occurrences: int
    avg_interval_days: float
    latest_amount: Decimal
    previous_amount: Decimal
    price_increased: bool
    last_charged_date: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "normalized_merchant": self.normalized_merchant,
            "category_name": self.category_name,
            "occurrences": self.occurrences,
            "avg_interval_days": round(float(self.avg_interval_days), 1),
            "latest_amount": str(self.latest_amount),
            "previous_amount": str(self.previous_amount),
            "price_increased": self.price_increased,
            "last_charged_date": self.last_charged_date,
        }


@dataclass
class DuplicateChargeAlert:
    """Alert for multiple identical same-day charges from the same merchant."""

    tx_date: str
    normalized_merchant: str
    amount: Decimal
    tx_ids: list[int] = field(default_factory=list)
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "tx_date": self.tx_date,
            "normalized_merchant": self.normalized_merchant,
            "amount": str(self.amount),
            "tx_ids": list(self.tx_ids),
            "message": self.message,
        }


@dataclass
class BookkeepingSummary:
    """Top-level studio KPI and chart snapshot across the entire ledger."""

    as_of: str
    total_transactions: int
    total_expenses: Decimal
    total_income: Decimal
    net_cashflow: Decimal
    total_tax_deductible: Decimal
    auto_categorized_pct: Decimal
    needs_review_count: int
    spend_by_category: dict[str, Decimal] = field(default_factory=dict)
    monthly_cashflow: list[tuple[str, Decimal, Decimal]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of,
            "total_transactions": self.total_transactions,
            "total_expenses": str(self.total_expenses),
            "total_income": str(self.total_income),
            "net_cashflow": str(self.net_cashflow),
            "total_tax_deductible": str(self.total_tax_deductible),
            "auto_categorized_pct": str(self.auto_categorized_pct),
            "needs_review_count": self.needs_review_count,
            "spend_by_category": {k: str(v) for k, v in self.spend_by_category.items()},
            "monthly_cashflow": [
                {"month": m, "income": str(inc), "expense": str(exp)}
                for m, inc, exp in self.monthly_cashflow
            ],
        }
