"""Configuration loader, local studio paths, and exact Decimal currency helpers."""

from __future__ import annotations

import os
import sys
import tempfile
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Union

from dotenv import load_dotenv

# Load .env from current working directory or project root if present
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
load_dotenv(dotenv_path=_PROJECT_ROOT / ".env", override=False)
load_dotenv(override=False)

MONEY_QUANT = Decimal("0.01")


def get_studio_dir() -> Path:
    """Return and ensure the local studio data directory (~/.local_expense_categorizer)."""
    override = os.getenv("STUDIO_DATA_DIR", "").strip()
    candidates = [Path(override)] if override else [Path.home() / ".local_expense_categorizer"]
    candidates.append(Path(tempfile.gettempdir()) / "local_expense_categorizer")
    for studio_dir in candidates:
        try:
            studio_dir.mkdir(parents=True, exist_ok=True)
            return studio_dir
        except PermissionError:
            continue
    raise PermissionError("Unable to create local studio data directory.")


def get_exports_dir() -> Path:
    """Return and ensure the local exports directory."""
    exports_dir = get_studio_dir() / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)
    return exports_dir


def get_ledger_db_path() -> Path:
    """Return the path to the local SQLite bookkeeping vault."""
    filename = os.getenv("LEDGER_DB_FILENAME", "ledger.db").strip() or "ledger.db"
    return get_studio_dir() / filename


def get_log_file_path() -> Path:
    """Return the path to the rotating application log file."""
    return get_studio_dir() / "app.log"


def get_log_level() -> str:
    """Return configured log level string (default INFO)."""
    return os.getenv("APP_LOG_LEVEL", "INFO").strip().upper() or "INFO"


def get_review_confidence_threshold() -> float:
    """Return ML confidence threshold below which transactions enter Needs Review."""
    raw = os.getenv("ML_REVIEW_CONFIDENCE_THRESHOLD", "0.70").strip()
    try:
        val = float(raw)
        if 0.0 <= val <= 1.0:
            return val
    except ValueError:
        pass
    return 0.70


def get_currency_symbol() -> str:
    """Return configured currency symbol (default '$')."""
    return os.getenv("DEFAULT_CURRENCY_SYMBOL", "$").strip() or "$"


def get_resource_path(relative_path: str) -> Path:
    """Resolve bundled asset paths cleanly in both dev and PyInstaller frozen modes."""
    base = Path(getattr(sys, "_MEIPASS", _PROJECT_ROOT))
    return base / relative_path


def quantize_money(val: Union[Decimal, str, int]) -> Decimal:
    """Quantize a Decimal, string, or integer to exact 2-decimal-place currency."""
    if isinstance(val, Decimal):
        dec = val
    elif isinstance(val, int):
        dec = Decimal(val)
    elif isinstance(val, str):
        cleaned = val.strip().replace(",", "")
        try:
            dec = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid monetary value: {val!r}") from exc
    else:
        dec = Decimal(str(val))
    return dec.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def format_money(amount: Union[Decimal, str, int], symbol: str = "$") -> str:
    """Format a monetary Decimal value with thousands separators and sign."""
    dec = quantize_money(amount)
    if dec < Decimal("0.00"):
        return f"-{symbol}{abs(dec):,.2f}"
    return f"{symbol}{dec:,.2f}"
