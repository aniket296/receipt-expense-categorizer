"""Rotating file logger and thread-safe GUI status queue handler."""

from __future__ import annotations

import logging
import queue
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

from src.utils.config import get_log_file_path, get_log_level

# Thread-safe queue for delivering log/status messages to the Tkinter GUI status bar
GUI_LOG_QUEUE: queue.Queue[str] = queue.Queue(maxsize=500)


class GuiQueueHandler(logging.Handler):
    """Non-blocking logging handler that pushes formatted records into GUI_LOG_QUEUE."""

    def __init__(self, target_queue: queue.Queue[str]) -> None:
        super().__init__()
        self._queue = target_queue

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
            if self._queue.full():
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    pass
            self._queue.put_nowait(msg)
        except Exception:
            self.handleError(record)


def setup_logger(
    name: str = "expense_categorizer",
    log_file: Optional[Path] = None,
    level: Optional[str] = None,
) -> logging.Logger:
    """Configure and return a rotating file + GUI queue logger."""
    logger = logging.getLogger(name)
    resolved_level = getattr(logging, (level or get_log_level()).upper(), logging.INFO)
    logger.setLevel(resolved_level)

    if logger.handlers:
        return logger

    target_file = log_file or get_log_file_path()
    target_file.parent.mkdir(parents=True, exist_ok=True)

    file_handler = RotatingFileHandler(
        filename=str(target_file),
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    gui_handler = GuiQueueHandler(GUI_LOG_QUEUE)
    gui_handler.setLevel(logging.INFO)
    gui_handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(gui_handler)

    logger.propagate = False
    return logger


def get_logger(name: str = "expense_categorizer") -> logging.Logger:
    """Return an initialized application logger."""
    return setup_logger(name=name)
