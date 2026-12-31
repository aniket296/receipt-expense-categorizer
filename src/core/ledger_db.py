"""ACID SQLite Bookkeeping Vault with WAL mode and canonical Decimal storage."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Optional

from src.models.expense_models import (
    CategoryDef,
    ClassificationSource,
    ExpenseTransaction,
    MerchantRule,
    TxDirection,
)
from src.utils.config import quantize_money


DEFAULT_CATEGORIES: list[CategoryDef] = [
    CategoryDef(None, "Groceries", False, Decimal("0.00"), "Personal", "#0D9488"),
    CategoryDef(None, "Dining & Coffee", False, Decimal("0.00"), "Personal", "#F59E0B"),
    CategoryDef(None, "Business Meals", True, Decimal("50.00"), "Schedule C - Line 24b", "#D97706"),
    CategoryDef(None, "Software & SaaS", True, Decimal("100.00"), "Schedule C - Line 18", "#2563EB"),
    CategoryDef(None, "Office Supplies", True, Decimal("100.00"), "Schedule C - Line 18", "#059669"),
    CategoryDef(None, "Utilities & Internet", True, Decimal("50.00"), "Schedule C - Line 25", "#0284C7"),
    CategoryDef(None, "Travel & Transit", True, Decimal("100.00"), "Schedule C - Line 24a", "#7C3AED"),
    CategoryDef(None, "Hardware & Equipment", True, Decimal("100.00"), "Schedule C - Line 13", "#0891B2"),
    CategoryDef(None, "Healthcare", False, Decimal("0.00"), "Personal", "#E11D48"),
    CategoryDef(None, "Entertainment", False, Decimal("0.00"), "Personal", "#9333EA"),
    CategoryDef(None, "Freelance Income", False, Decimal("0.00"), "Schedule C - Gross Receipts", "#10B981"),
    CategoryDef(None, "Uncategorized", False, Decimal("0.00"), "Unassigned", "#64748B"),
]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class LedgerDatabase:
    """ACID SQLite vault storing categories, transactions, rules, ML samples, and settings."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode = WAL;")
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()
        self.ensure_default_categories()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS categories (
                    category_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    tax_deductible INTEGER NOT NULL DEFAULT 0,
                    deduction_rate_pct TEXT NOT NULL DEFAULT '100.00',
                    schedule_code TEXT NOT NULL DEFAULT '',
                    color_hex TEXT NOT NULL DEFAULT '#2563EB'
                );

                CREATE TABLE IF NOT EXISTS transactions (
                    tx_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tx_date TEXT NOT NULL,
                    raw_description TEXT NOT NULL,
                    normalized_merchant TEXT NOT NULL,
                    amount TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    category_name TEXT NOT NULL DEFAULT 'Uncategorized',
                    confidence REAL NOT NULL DEFAULT 0.0,
                    source TEXT NOT NULL DEFAULT 'unassigned',
                    reviewed INTEGER NOT NULL DEFAULT 0,
                    account_name TEXT NOT NULL DEFAULT 'Default Account',
                    receipt_path TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    import_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_tx_date ON transactions(tx_date);
                CREATE INDEX IF NOT EXISTS idx_tx_category ON transactions(category_name);
                CREATE INDEX IF NOT EXISTS idx_tx_merchant ON transactions(normalized_merchant);

                CREATE TABLE IF NOT EXISTS merchant_rules (
                    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pattern TEXT NOT NULL,
                    is_regex INTEGER NOT NULL DEFAULT 0,
                    category_name TEXT NOT NULL,
                    priority INTEGER NOT NULL DEFAULT 10,
                    enabled INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS training_samples (
                    sample_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    normalized_text TEXT NOT NULL,
                    category_name TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def ensure_default_categories(self) -> None:
        """Seed default categories if not already present."""
        with self._conn:
            for cat in DEFAULT_CATEGORIES:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO categories
                        (name, tax_deductible, deduction_rate_pct, schedule_code, color_hex)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        cat.name,
                        int(cat.tax_deductible),
                        str(quantize_money(cat.deduction_rate_pct)),
                        cat.schedule_code,
                        cat.color_hex,
                    ),
                )

    # ------------------------------------------------------------------
    # Categories CRUD
    # ------------------------------------------------------------------
    def upsert_category(self, category: CategoryDef) -> CategoryDef:
        rate_str = str(quantize_money(category.deduction_rate_pct))
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO categories (name, tax_deductible, deduction_rate_pct, schedule_code, color_hex)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    tax_deductible = excluded.tax_deductible,
                    deduction_rate_pct = excluded.deduction_rate_pct,
                    schedule_code = excluded.schedule_code,
                    color_hex = excluded.color_hex
                """,
                (
                    category.name.strip(),
                    int(category.tax_deductible),
                    rate_str,
                    category.schedule_code.strip(),
                    category.color_hex.strip() or "#2563EB",
                ),
            )
        saved = self.get_category(category.name.strip())
        assert saved is not None
        return saved

    def get_category(self, name: str) -> Optional[CategoryDef]:
        row = self._conn.execute(
            "SELECT * FROM categories WHERE name = ?",
            (name,),
        ).fetchone()
        return self._row_to_category(row) if row else None

    def list_categories(self) -> list[CategoryDef]:
        rows = self._conn.execute(
            "SELECT * FROM categories ORDER BY name COLLATE NOCASE ASC"
        ).fetchall()
        return [self._row_to_category(r) for r in rows]

    @staticmethod
    def _row_to_category(row: sqlite3.Row) -> CategoryDef:
        return CategoryDef(
            category_id=int(row["category_id"]),
            name=str(row["name"]),
            tax_deductible=bool(row["tax_deductible"]),
            deduction_rate_pct=quantize_money(str(row["deduction_rate_pct"])),
            schedule_code=str(row["schedule_code"]),
            color_hex=str(row["color_hex"]),
        )

    # ------------------------------------------------------------------
    # Transactions CRUD
    # ------------------------------------------------------------------
    def insert_transaction(self, tx: ExpenseTransaction) -> Optional[int]:
        """Insert a transaction. Returns tx_id, or None if import_hash already exists."""
        amount_str = str(quantize_money(abs(tx.amount)))
        created_at = tx.created_at or _utc_now_iso()
        try:
            with self._conn:
                cur = self._conn.execute(
                    """
                    INSERT INTO transactions (
                        tx_date, raw_description, normalized_merchant, amount, direction,
                        category_name, confidence, source, reviewed, account_name,
                        receipt_path, notes, import_hash, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tx.tx_date,
                        tx.raw_description,
                        tx.normalized_merchant,
                        amount_str,
                        tx.direction.value,
                        tx.category_name,
                        float(tx.confidence),
                        tx.source.value,
                        int(tx.reviewed),
                        tx.account_name,
                        tx.receipt_path,
                        tx.notes,
                        tx.import_hash,
                        created_at,
                    ),
                )
                return int(cur.lastrowid) if cur.lastrowid is not None else None
        except sqlite3.IntegrityError:
            return None

    def update_transaction_category(
        self,
        tx_id: int,
        category_name: str,
        confidence: float,
        source: ClassificationSource,
        reviewed: bool,
    ) -> bool:
        with self._conn:
            cur = self._conn.execute(
                """
                UPDATE transactions
                SET category_name = ?, confidence = ?, source = ?, reviewed = ?
                WHERE tx_id = ?
                """,
                (category_name, float(confidence), source.value, int(reviewed), tx_id),
            )
            return cur.rowcount > 0

    def update_transaction_receipt(
        self,
        tx_id: int,
        receipt_path: str,
        notes: str,
    ) -> bool:
        with self._conn:
            cur = self._conn.execute(
                """
                UPDATE transactions
                SET receipt_path = ?, notes = ?
                WHERE tx_id = ?
                """,
                (receipt_path.strip(), notes.strip(), tx_id),
            )
            return cur.rowcount > 0

    def delete_transaction(self, tx_id: int) -> bool:
        with self._conn:
            cur = self._conn.execute("DELETE FROM transactions WHERE tx_id = ?", (tx_id,))
            return cur.rowcount > 0

    def get_transaction(self, tx_id: int) -> Optional[ExpenseTransaction]:
        row = self._conn.execute(
            "SELECT * FROM transactions WHERE tx_id = ?",
            (tx_id,),
        ).fetchone()
        return self._row_to_transaction(row) if row else None

    def list_transactions(
        self,
        category_name: Optional[str] = None,
        direction: Optional[TxDirection] = None,
        reviewed: Optional[bool] = None,
    ) -> list[ExpenseTransaction]:
        clauses: list[str] = []
        params: list[object] = []
        if category_name:
            clauses.append("category_name = ?")
            params.append(category_name)
        if direction is not None:
            clauses.append("direction = ?")
            params.append(direction.value)
        if reviewed is not None:
            clauses.append("reviewed = ?")
            params.append(int(reviewed))

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"SELECT * FROM transactions {where_sql} ORDER BY tx_date DESC, tx_id DESC",
            params,
        ).fetchall()
        return [self._row_to_transaction(r) for r in rows]

    @staticmethod
    def _row_to_transaction(row: sqlite3.Row) -> ExpenseTransaction:
        return ExpenseTransaction(
            tx_id=int(row["tx_id"]),
            tx_date=str(row["tx_date"]),
            raw_description=str(row["raw_description"]),
            normalized_merchant=str(row["normalized_merchant"]),
            amount=quantize_money(str(row["amount"])),
            direction=TxDirection(str(row["direction"])),
            category_name=str(row["category_name"]),
            confidence=float(row["confidence"]),
            source=ClassificationSource(str(row["source"])),
            reviewed=bool(row["reviewed"]),
            account_name=str(row["account_name"]),
            receipt_path=str(row["receipt_path"]),
            notes=str(row["notes"]),
            import_hash=str(row["import_hash"]),
            created_at=str(row["created_at"]),
        )

    # ------------------------------------------------------------------
    # Merchant Rules CRUD
    # ------------------------------------------------------------------
    def add_merchant_rule(self, rule: MerchantRule) -> MerchantRule:
        with self._conn:
            cur = self._conn.execute(
                """
                INSERT INTO merchant_rules (pattern, is_regex, category_name, priority, enabled)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    rule.pattern.strip(),
                    int(rule.is_regex),
                    rule.category_name.strip(),
                    int(rule.priority),
                    int(rule.enabled),
                ),
            )
            rule_id = int(cur.lastrowid) if cur.lastrowid is not None else None
        return MerchantRule(
            rule_id=rule_id,
            pattern=rule.pattern.strip(),
            is_regex=rule.is_regex,
            category_name=rule.category_name.strip(),
            priority=int(rule.priority),
            enabled=rule.enabled,
        )

    def list_merchant_rules(self, enabled_only: bool = False) -> list[MerchantRule]:
        sql = "SELECT * FROM merchant_rules"
        if enabled_only:
            sql += " WHERE enabled = 1"
        sql += " ORDER BY priority ASC, rule_id ASC"
        rows = self._conn.execute(sql).fetchall()
        return [
            MerchantRule(
                rule_id=int(r["rule_id"]),
                pattern=str(r["pattern"]),
                is_regex=bool(r["is_regex"]),
                category_name=str(r["category_name"]),
                priority=int(r["priority"]),
                enabled=bool(r["enabled"]),
            )
            for r in rows
        ]

    def delete_merchant_rule(self, rule_id: int) -> bool:
        with self._conn:
            cur = self._conn.execute("DELETE FROM merchant_rules WHERE rule_id = ?", (rule_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # ML Training Samples CRUD
    # ------------------------------------------------------------------
    def add_training_sample(self, normalized_text: str, category_name: str) -> int:
        cleaned = normalized_text.strip()
        with self._conn:
            cur = self._conn.execute(
                """
                INSERT INTO training_samples (normalized_text, category_name, created_at)
                VALUES (?, ?, ?)
                """,
                (cleaned, category_name.strip(), _utc_now_iso()),
            )
            return int(cur.lastrowid) if cur.lastrowid is not None else 0

    def list_training_samples(self) -> list[tuple[str, str]]:
        rows = self._conn.execute(
            "SELECT normalized_text, category_name FROM training_samples ORDER BY sample_id ASC"
        ).fetchall()
        return [(str(r["normalized_text"]), str(r["category_name"])) for r in rows]

    # ------------------------------------------------------------------
    # App Settings & Maintenance
    # ------------------------------------------------------------------
    def set_setting(self, key: str, value: str) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO app_settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def get_setting(self, key: str, default: str = "") -> str:
        row = self._conn.execute(
            "SELECT value FROM app_settings WHERE key = ?",
            (key,),
        ).fetchone()
        return str(row["value"]) if row else default

    def clear_all_data(self, keep_categories: bool = True) -> None:
        """Clear transactions, merchant rules, and training samples cleanly."""
        with self._conn:
            self._conn.execute("DELETE FROM transactions")
            self._conn.execute("DELETE FROM merchant_rules")
            self._conn.execute("DELETE FROM training_samples")
            if not keep_categories:
                self._conn.execute("DELETE FROM categories")
        if not keep_categories:
            self.ensure_default_categories()

    def close(self) -> None:
        """Close the SQLite connection cleanly."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None  # type: ignore[assignment]
