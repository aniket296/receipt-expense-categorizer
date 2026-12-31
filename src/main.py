"""Application entrypoint for Receipt and Expense Categorization Engine."""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk

from src.gui.app import ExpenseCategorizerApp


def enable_high_dpi() -> None:
    """Enable crisp Windows High-DPI scaling before creating the Tk root window."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass


def main() -> None:
    enable_high_dpi()
    root = tk.Tk()
    ExpenseCategorizerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
