"""Universal multi-bank CSV parser with merchant normalization and SHA-256 deduplication."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Optional

from src.models.expense_models import (
    ClassificationSource,
    ExpenseTransaction,
    TxDirection,
)
from src.utils.config import quantize_money


_PREFIX_PATTERNS = [
    r"^(?:POS\s+DEBIT|POS\s+PURCHASE|DEBIT\s+CARD\s+PURCHASE|CHECKCARD|ACH\s+DEBIT|ACH\s+CREDIT|ONLINE\s+PAYMENT)\s*[-:*]*\s*",
    r"^(?:SQ\s*\*|TST\s*\*|PAYPAL\s*\*|SP\s*\*|PP\s*\*|AMZN\s+MKTP\s+US\*|STRIPE\s*\*|GOOGLE\s*\*)\s*",
]

_NOISE_PATTERNS = [
    r"\bXXXX\d{2,6}\b",
    r"\bCARD\s*#?\s*\d{2,6}\b",
    r"\bAUTH\s*#?\s*[A-Z0-9]{4,}\b",
    r"\bREF\s*#?\s*[A-Z0-9]{4,}\b",
    r"\b\d{2}/\d{2}(?:/\d{2,4})?\b",
    r"#\s*\d{2,}\b",
    r"\b\d{5,}\b",
]

_DATE_FORMATS = [
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%m/%d/%y",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%d %b %Y",
]

_HEADER_ALIASES = {
    "date": {"date", "transaction date", "trans date", "posted date", "post date", "posting date", "value date"},
    "description": {"description", "merchant", "memo", "payee", "details", "name", "narrative", "transaction description"},
    "amount": {"amount", "transaction amount", "amt", "value", "net amount", "usd"},
    "debit": {"debit", "withdrawal", "outflow", "debit amount", "charge", "paid out"},
    "credit": {"credit", "deposit", "inflow", "credit amount", "paid in"},
    "account": {"account", "account name", "card", "source account"},
}


def normalize_merchant_text(raw: str) -> str:
    """Normalize a raw bank statement string into a clean uppercase merchant token string."""
    text = (raw or "").upper().strip()
    if not text:
        return "UNKNOWN MERCHANT"

    # Strip common POS / processor prefixes (may be stacked)
    for _ in range(2):
        for pat in _PREFIX_PATTERNS:
            text = re.sub(pat, "", text, flags=re.IGNORECASE).strip()

    # Strip card suffixes, store IDs, dates, and reference numbers
    for pat in _NOISE_PATTERNS:
        text = re.sub(pat, " ", text, flags=re.IGNORECASE)

    # Replace non-alphanumeric separators with spaces (preserve & and ')
    text = re.sub(r"[^A-Z0-9&'\s]", " ", text)
    # Remove trailing standalone short store numbers like "STORE 442" or " 104"
    text = re.sub(r"\bSTORE\s+\d+\b", " ", text)
    text = re.sub(r"\s+\d{2,4}$", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or "UNKNOWN MERCHANT"


def parse_date_flexible(val: str) -> str:
    """Parse common multi-bank date formats into canonical YYYY-MM-DD."""
    raw = (val or "").strip()
    if not raw:
        raise ValueError("Empty date value")

    # Handle slash dates smartly when day > 12 (DD/MM/YYYY) vs month <= 12 (MM/DD/YYYY)
    slash_match = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$", raw)
    if slash_match:
        p1, p2, yr = int(slash_match.group(1)), int(slash_match.group(2)), int(slash_match.group(3))
        if yr < 100:
            yr += 2000
        if p1 > 12 and 1 <= p2 <= 12:
            return datetime(yr, p2, p1).strftime("%Y-%m-%d")
        if p2 > 12 and 1 <= p1 <= 12:
            return datetime(yr, p1, p2).strftime("%Y-%m-%d")
        # Ambiguous: default MM/DD/YYYY
        return datetime(yr, p1, p2).strftime("%Y-%m-%d")

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue

    # ISO timestamp fallback (e.g. 2026-01-15T14:22:00Z)
    if len(raw) >= 10 and re.match(r"^\d{4}-\d{2}-\d{2}", raw):
        return datetime.strptime(raw[:10], "%Y-%m-%d").strftime("%Y-%m-%d")

    raise ValueError(f"Unrecognized date format: {raw!r}")


def parse_amount_decimal(val: str) -> Decimal:
    """Parse currency strings, commas, and parenthetical negatives into exact Decimal."""
    raw = (val or "").strip()
    if not raw:
        raise ValueError("Empty amount value")

    negative = False
    if raw.startswith("(") and raw.endswith(")"):
        negative = True
        raw = raw[1:-1].strip()

    # Strip currency symbols and spaces
    cleaned = re.sub(r"[$€£₹\s]", "", raw)
    if cleaned.startswith("-"):
        negative = not negative
        cleaned = cleaned[1:]
    elif cleaned.startswith("+"):
        cleaned = cleaned[1:]

    # Handle European decimal comma formats like "1.234,56" or "45,20"
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            cleaned = f"{parts[0]}.{parts[1]}"
        else:
            cleaned = cleaned.replace(",", "")

    try:
        dec = quantize_money(Decimal(cleaned))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid amount value: {val!r}") from exc

    return -abs(dec) if negative else abs(dec)


def compute_import_hash(
    tx_date: str,
    raw_description: str,
    signed_amount: Decimal,
    account_name: str = "",
) -> str:
    """Compute deterministic SHA-256 hash to prevent duplicate imports across overlapping CSVs."""
    canonical = (
        f"{tx_date.strip()}|"
        f"{raw_description.strip().upper()}|"
        f"{quantize_money(signed_amount)}|"
        f"{account_name.strip().upper()}"
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _read_text_with_encoding_fallback(path: Path) -> str:
    raw_bytes = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("latin-1", errors="replace")


def _detect_delimiter(sample_text: str) -> str:
    first_lines = "\n".join(sample_text.splitlines()[:10])
    try:
        dialect = csv.Sniffer().sniff(first_lines, delimiters=",;\t")
        return dialect.delimiter
    except csv.Error:
        counts = {d: first_lines.count(d) for d in (",", ";", "\t")}
        return max(counts, key=counts.get)  # type: ignore[arg-type]


def _resolve_header_map(fieldnames: list[str]) -> dict[str, Optional[str]]:
    normalized = {h.strip().lower(): h for h in fieldnames if h is not None}
    resolved: dict[str, Optional[str]] = {
        "date": None,
        "description": None,
        "amount": None,
        "debit": None,
        "credit": None,
        "account": None,
    }
    for canonical_key, aliases in _HEADER_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                resolved[canonical_key] = normalized[alias]
                break
        if resolved[canonical_key] is None:
            for norm_header, orig_header in normalized.items():
                if any(alias in norm_header for alias in aliases):
                    resolved[canonical_key] = orig_header
                    break
    return resolved


def parse_bank_csv(csv_path: str | Path, account_name: str = "Checking") -> dict[str, Any]:
    """Parse a multi-bank CSV statement into ExpenseTransaction objects.

    Supports single signed Amount columns (including parenthetical negatives) and
    split Debit/Credit columns across comma, semicolon, and tab delimiters.
    """
    path = Path(csv_path)
    if not path.exists():
        return {
            "transactions": [],
            "skipped_rows": 0,
            "errors": [f"CSV file not found: {path}"],
        }

    text = _read_text_with_encoding_fallback(path)
    if not text.strip():
        return {"transactions": [], "skipped_rows": 0, "errors": ["CSV file is empty."]}

    delimiter = _detect_delimiter(text)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames:
        return {"transactions": [], "skipped_rows": 0, "errors": ["CSV header row missing."]}

    hmap = _resolve_header_map(list(reader.fieldnames))
    if not hmap["date"] or not hmap["description"]:
        return {
            "transactions": [],
            "skipped_rows": 0,
            "errors": [
                f"Could not detect required Date/Description columns from headers: {reader.fieldnames}"
            ],
        }
    if not hmap["amount"] and not (hmap["debit"] or hmap["credit"]):
        return {
            "transactions": [],
            "skipped_rows": 0,
            "errors": [
                f"Could not detect Amount or Debit/Credit columns from headers: {reader.fieldnames}"
            ],
        }

    transactions: list[ExpenseTransaction] = []
    errors: list[str] = []
    skipped_rows = 0

    for row_idx, row in enumerate(reader, start=2):
        if not row or all(not (v or "").strip() for v in row.values()):
            skipped_rows += 1
            continue

        try:
            raw_date = (row.get(hmap["date"] or "") or "").strip()
            raw_desc = (row.get(hmap["description"] or "") or "").strip()
            if not raw_date or not raw_desc:
                skipped_rows += 1
                continue

            tx_date = parse_date_flexible(raw_date)
            row_account = (
                (row.get(hmap["account"]) or "").strip()
                if hmap["account"]
                else ""
            ) or account_name

            # Determine signed amount and direction
            if hmap["amount"] and (row.get(hmap["amount"]) or "").strip():
                signed_amt = parse_amount_decimal(row[hmap["amount"]])
                if signed_amt == Decimal("0.00"):
                    skipped_rows += 1
                    continue
                if signed_amt < Decimal("0.00"):
                    direction = TxDirection.EXPENSE
                    abs_amount = abs(signed_amt)
                else:
                    direction = TxDirection.INCOME
                    abs_amount = signed_amt
            else:
                debit_raw = (row.get(hmap["debit"] or "") or "").strip()
                credit_raw = (row.get(hmap["credit"] or "") or "").strip()
                debit_val = abs(parse_amount_decimal(debit_raw)) if debit_raw else Decimal("0.00")
                credit_val = abs(parse_amount_decimal(credit_raw)) if credit_raw else Decimal("0.00")
                if debit_val > Decimal("0.00"):
                    direction = TxDirection.EXPENSE
                    abs_amount = debit_val
                    signed_amt = -debit_val
                elif credit_val > Decimal("0.00"):
                    direction = TxDirection.INCOME
                    abs_amount = credit_val
                    signed_amt = credit_val
                else:
                    skipped_rows += 1
                    continue

            norm_merchant = normalize_merchant_text(raw_desc)
            imp_hash = compute_import_hash(tx_date, raw_desc, signed_amt, row_account)

            transactions.append(
                ExpenseTransaction(
                    tx_id=None,
                    tx_date=tx_date,
                    raw_description=raw_desc,
                    normalized_merchant=norm_merchant,
                    amount=quantize_money(abs_amount),
                    direction=direction,
                    category_name="Uncategorized",
                    confidence=0.0,
                    source=ClassificationSource.UNASSIGNED,
                    reviewed=False,
                    account_name=row_account,
                    import_hash=imp_hash,
                )
            )
        except Exception as exc:
            skipped_rows += 1
            errors.append(f"Row {row_idx}: {exc}")

    return {
        "transactions": transactions,
        "skipped_rows": skipped_rows,
        "errors": errors,
    }
