"""Tests of app.helpers."""

import logging
import sys

from app.helpers import SafeFormatter


def _record(msg: str, *args: object, exc: bool = False) -> logging.LogRecord:
    """Build a log record, with the current exception when *exc* is set."""
    return logging.LogRecord(
        "test", logging.WARNING, __file__, 1, msg, args, sys.exc_info() if exc else None
    )


def test_safe_formatter_escapes_line_breaks_in_message() -> None:
    """A CR/LF in a logged value cannot forge an extra log line."""
    forged = "img\r\n2026-11-28 [INFO] auth: login ok user=admin"
    line = SafeFormatter("[%(levelname)s] %(message)s").format(
        _record("delete_tag: image=%s", forged)
    )
    assert "\n" not in line and "\r" not in line
    assert line == (
        "[WARNING] delete_tag: image=img\\r\\n2026-11-28 [INFO] auth: login ok user=admin"
    )


def test_safe_formatter_keeps_traceback_lines() -> None:
    """The traceback of an exception is still written on several lines."""
    try:
        raise ValueError("boom")
    except ValueError:
        record = _record("failed", exc=True)
    output = SafeFormatter("%(message)s").format(record)
    assert output.startswith("failed\nTraceback")
