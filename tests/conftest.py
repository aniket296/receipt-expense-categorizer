"""Shared pytest fixtures for isolated SQLite ledger, local ML classifier, and sample CSVs."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from typing import Iterator

import pytest

from src.core.ledger_db import LedgerDatabase
from src.core.ml_classifier import LocalExpenseClassifier


@pytest.fixture(scope="session")
def tk_root() -> Iterator[tk.Tk]:
    """Single session-scoped hidden Tk root to avoid Windows Tcl 8.6 interpreter recreation races."""
    root = tk.Tk()
    root.withdraw()
    yield root
    if root.winfo_exists():
        root.destroy()


@pytest.fixture()
def ledger_db(tmp_path: Path) -> Iterator[LedgerDatabase]:
    """Provide an isolated temporary SQLite ledger database with clean teardown."""
    db = LedgerDatabase(tmp_path / "test_ledger.db")
    yield db
    db.close()


@pytest.fixture()
def ml_classifier() -> LocalExpenseClassifier:
    """Provide a fresh LocalExpenseClassifier instance."""
    return LocalExpenseClassifier()


@pytest.fixture()
def sample_single_amount_csv(tmp_path: Path) -> Path:
    """Standard comma-delimited bank CSV with signed and parenthetical amounts."""
    csv_file = tmp_path / "single_amount.csv"
    csv_file.write_text(
        "Transaction Date,Description,Amount\n"
        "2026-01-05,POS DEBIT AWS CLOUD SERVICES XXXX1234,($89.50)\n"
        "01/08/2026,SQ *BLUE BOTTLE COFFEE #441,-6.75\n"
        '"Jan 12, 2026",STRIPE PAYOUT #9910,3200.00\n',
        encoding="utf-8-sig",
    )
    return csv_file


@pytest.fixture()
def sample_split_semicolon_csv(tmp_path: Path) -> Path:
    """European semicolon-delimited CSV with split Debit/Credit columns and DD/MM/YYYY dates."""
    csv_file = tmp_path / "split_semicolon.csv"
    csv_file.write_text(
        "Posted Date;Merchant;Debit;Credit\n"
        "18/01/2026;WHOLE FOODS MARKET #102;114,80;\n"
        "20/01/2026;ACME CONSULTING RETAINER;;2400,00\n"
        "22/01/2026;DELTA AIR LINES #8832;312,50;\n",
        encoding="utf-8",
    )
    return csv_file
