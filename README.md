<div align="center">

# 🧾 Receipt and Expense Categorization Engine

**100% Offline, Privacy-First Windows Desktop Bookkeeping & Local ML Studio**

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/aniket296/receipt-expense-categorizer)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Local ML](https://img.shields.io/badge/Local%20ML-TF--IDF%20%2B%20Naive%20Bayes-2563EB?style=for-the-badge)](#key-features)
[![Storage](https://img.shields.io/badge/Ledger-ACID%20SQLite%20(WAL)-059669?style=for-the-badge&logo=sqlite&logoColor=white)](#key-features)
[![CSV Parser](https://img.shields.io/badge/Bank%20CSV-Multi--Bank%20%2B%20SHA--256-0D9488?style=for-the-badge)](#key-features)
[![Tax Prep](https://img.shields.io/badge/Tax--Prep-Schedule%20C%20Deductions-D97706?style=for-the-badge)](#key-features)
[![Theme](https://img.shields.io/badge/UI%20Theme-Crisp%20Paper--Alabaster%20Light-F4F6F8?style=for-the-badge&labelColor=0F172A)](#visual-design)
[![Privacy](https://img.shields.io/badge/Cloud%20Uploads-Zero%20(100%25%20Offline)-059669?style=for-the-badge)](#why-this-exists)
[![Packaging](https://img.shields.io/badge/Dist-PyInstaller%20%2B%20Inno%20Setup-475569?style=for-the-badge)](#quickstart-guide)
[![License: MIT](https://img.shields.io/badge/License-MIT-2563EB?style=for-the-badge)](LICENSE)

</div>

---

## Why This Exists

Freelancers, independent contractors, sole proprietors, and privacy-conscious households spend hours every month sorting raw bank statements and gathering tax-deductible receipts—or hand over their banking credentials to cloud fintech aggregators that monetize financial histories.

**Receipt and Expense Categorization Engine** eliminates that trade-off:
- **Zero Cloud Uploads & Zero Bank Credentials:** Every CSV statement, merchant rule, ML model weight, receipt file link, and tax deduction calculation lives strictly on your local Windows machine inside `~/.local_expense_categorizer/ledger.db`.
- **Exact Financial Precision:** All currency amounts, deduction rates, and totals are stored as canonical `Decimal` strings in SQLite—preventing IEEE-754 floating-point drift during tax preparation.
- **Instant On-Device Active Learning:** Transactions below the confidence threshold (default `70%`) surface in the **Needs Review** queue. Approving or correcting a category appends a labeled training sample and immediately retrains the pure-Python **TF-IDF + Multinomial Naive Bayes** classifier on-device.

---

## Key Features

- **Hybrid Local ML Classifier (`TF-IDF + Multinomial Naive Bayes`):** Normalizes noisy bank strings (stripping card numbers, POS prefixes like `SQ *`/`TST*`, and store IDs), evaluates deterministic user **Merchant Rules** first (`100%` confidence, substring or regex), and otherwise predicts the top category with calibrated softmax confidence and top-3 candidates.
- **Universal Multi-Bank CSV Parser with SHA-256 Deduplication:** Auto-detects encodings (`utf-8-sig`, `utf-8`, `cp1252`, `latin-1`), delimiters (`,`, `;`, `\t`), flexible date formats (`YYYY-MM-DD`, `MM/DD/YYYY`, `DD/MM/YYYY`, `YYYY/MM/DD`, `Mon DD, YYYY`), single signed `Amount` columns (including accounting parenthetical negatives like `($45.20)`), and split `Debit` / `Credit` columns. Hashes `(tx_date, raw_description, signed_amount, account_name)` via SHA-256 to safely skip duplicates across overlapping monthly statements.
- **Receipt Attachments & Tax-Prep Deduction Schedule:** Link local `.pdf`, `.png`, or `.jpg` receipts and memos to any transaction, open them directly via Windows Shell, and calculate exact Schedule C deductions with configurable per-category rates (`100%` Software/Office/Hardware, `50%` Business Meals/Utilities, etc.).
- **Recurring Subscription & Duplicate-Charge Auditor:** Detects recurring monthly charges across 24–36 day intervals, flags subscription **price creep** (`⚠️ Price Increased`), and alerts on suspicious same-day duplicate charges from the same merchant.
- **Crisp Light-Theme Studio & Pure-Tkinter Canvas Charts:** Glare-free **Paper-Alabaster (`#F4F6F8`)**, **Pure-White (`#FFFFFF`)**, **Forest-Emerald (`#059669`)**, and **Cobalt-Ledger (`#2563EB`)** light workspace with responsive native `tk.Canvas` **Top Spending Categories** and **Monthly Cashflow (Income vs. Expense)** bar charts.
- **Bookkeeping & Tax Exporters:** One-click exports for **Categorized Ledger CSV**, **Tax-Prep Deduction Summary CSV**, and **Full Bookkeeping Snapshot JSON**.
- **One-Click Demo Bank Statement Seeder:** Populate 64 realistic transactions across 4 months—including recurring SaaS price creep, an intentional same-day duplicate charge, tax-deductible items, freelance income, and unfamiliar merchants in the Needs Review queue—to explore every feature immediately.

---

## Visual Architecture

```text
receipt-expense-categorizer/
├── .env.example                    # Isolated runtime config defaults
├── pyproject.toml                  # Package metadata & pytest/pyinstaller dev deps
├── requirements.txt                # Minimal runtime deps (Pillow, python-dotenv)
├── run_local.bat                   # One-click Windows local venv & app launcher
├── build_windows.spec              # PyInstaller standalone .exe build specification
├── assets/
│   └── app_icon.ico                # Programmatic multi-res light-theme receipt icon
├── installer/
│   └── setup.iss                   # Inno Setup 6 Windows installer definition
├── scripts/
│   ├── generate_icon.py            # Pillow multi-resolution icon generator
│   ├── build_exe.bat               # Automated pytest + icon + PyInstaller build
│   └── build_installer.bat         # Automated exe + Inno Setup 6 compiler (with fallback)
├── src/
│   ├── main.py                     # Windows High-DPI entrypoint
│   ├── core/
│   │   ├── ledger_db.py            # ACID SQLite vault (WAL, foreign keys, Decimal TEXT)
│   │   ├── bank_csv_parser.py      # Multi-bank CSV parser & SHA-256 duplicate guard
│   │   ├── ml_classifier.py        # Pure-Python TF-IDF + Multinomial Naive Bayes & rules
│   │   ├── anomaly_and_tax.py      # Tax-prep schedule, subscription creep & duplicate audit
│   │   ├── demo_seeder.py          # 64-transaction 4-month demo statement seeder
│   │   └── report_exporter.py      # Ledger CSV, Tax-Prep CSV & Snapshot JSON exporters
│   ├── gui/
│   │   ├── app.py                  # Main studio controller & live ML retraining loop
│   │   ├── styles.py               # Paper-Alabaster & Forest-Emerald/Cobalt light theme
│   │   └── components/
│   │       ├── toolbar.py          # Grouped Import/ML & Export action toolbar
│   │       ├── kpi_strip.py        # 5-card elevated KPI summary strip
│   │       ├── expense_charts.py   # Responsive pure-Tkinter category & cashflow charts
│   │       └── workspace_tabs.py   # 5-tab ledger, receipts, ML/rules, tax & audit UI
│   ├── models/
│   │   └── expense_models.py       # Strongly-typed Decimal dataclasses & enums
│   └── utils/
│       ├── config.py               # Env config, studio paths & Decimal currency formatter
│       └── logger.py               # Rotating file logger & thread-safe GUI queue
└── tests/
    ├── conftest.py                 # Isolated temporary SQLite & sample CSV fixtures
    ├── test_parser_and_db.py       # Multi-bank CSV, normalization & SHA-256 dedup tests
    ├── test_ml_classifier_and_tax.py # Local ML, rules, tax rates & anomaly audit tests
    └── test_exports_and_demo.py    # Demo seeder & CSV/JSON exporter tests
```

---

## Quickstart Guide

### Option 1: Windows Installer (End Users)
1. Download `ReceiptExpenseCategorizer_Setup.exe` from **GitHub Releases**.
2. Run the installer to add Start Menu & optional Desktop shortcuts, then launch **Receipt and Expense Categorization Engine**.
3. Click **✨ Seed Demo Statement** to explore immediately, or **📂 Import Bank CSV...** to categorize your own bank statements offline.

### Option 2: One-Click Local Source Launcher (`run_local.bat`)
```bat
git clone https://github.com/aniket296/receipt-expense-categorizer.git
cd receipt-expense-categorizer
run_local.bat
```
`run_local.bat` automatically creates `.venv`, installs `requirements.txt`, generates `assets\app_icon.ico` if needed, and launches the desktop studio.

### Option 3: Developer Terminal Setup
```powershell
git clone https://github.com/aniket296/receipt-expense-categorizer.git
cd receipt-expense-categorizer
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
python -m src.main
```

### Option 4: Rebuilding the Standalone `.exe` & Windows Installer
```bat
:: Build standalone dist\ReceiptExpenseCategorizer.exe (runs pytest first)
scripts\build_exe.bat

:: Build standalone .exe + Windows Setup Installer (requires Inno Setup 6)
scripts\build_installer.bat
```

---

## Tech Stack & Testing

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Desktop UI** | Python `tkinter` / `ttk` (`clam`) | Native High-DPI Windows light-theme studio & `tk.Canvas` charts |
| **Local ML Engine** | Pure Python (`math`, `re`, `collections`) | Zero-bloat TF-IDF + Multinomial Naive Bayes with softmax calibration |
| **Persistence** | `sqlite3` (`WAL`, `foreign_keys = ON`) | ACID local ledger storing canonical `Decimal` strings |
| **CSV & Exports** | `csv`, `hashlib`, `json`, `decimal` | Multi-bank CSV ingestion, SHA-256 deduplication & tax/ledger exports |
| **Assets & Config** | `Pillow`, `python-dotenv` | Programmatic multi-res `.ico` icon & isolated `.env` configuration |
| **Packaging** | `PyInstaller`, `Inno Setup 6` | Standalone `.exe` and Windows Setup Wizard (`lzma2/ultra64`) |
| **Testing** | `pytest` | Isolated unit tests for parser, SQLite, ML, tax math, anomalies & exports |

### Running the Automated Test Suite
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## License

MIT License — 100% local, open-source, and free to customize for your personal or small-business bookkeeping workflow.
