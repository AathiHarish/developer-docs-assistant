"""Structured logging, secret redaction, and thread-safe JSONL request writer."""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_BEARER_RE = re.compile(
    r"(Bearer\s+)(?=[A-Za-z0-9\-._~+/=]*[\d._\-+/=]|[A-Za-z0-9\-._~+/=]{16,})[A-Za-z0-9\-._~+/]+=*",
    re.IGNORECASE,
)
_SK_OR_RE = re.compile(r"sk-or-[A-Za-z0-9\-_]{10,}", re.IGNORECASE)


class SecretRedactionFilter(logging.Filter):
    """Redact known secrets and bearer tokens from standard log records."""

    def __init__(self, secrets: list[str] | None = None) -> None:
        super().__init__()
        self._secrets = [s for s in (secrets or []) if s]

    def redact(self, text: str) -> str:
        result = _BEARER_RE.sub(r"\1[REDACTED]", text)
        result = _SK_OR_RE.sub("[REDACTED]", result)
        for secret in self._secrets:
            if secret in result:
                result = result.replace(secret, "[REDACTED]")
        return result

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self.redact(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: self.redact(v) if isinstance(v, str) else v for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    self.redact(arg) if isinstance(arg, str) else arg for arg in record.args
                )
        return True


def configure_logging(log_level: str = "INFO", secrets: list[str] | None = None) -> None:
    """Configure root logger with secret redaction."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    redactor = SecretRedactionFilter(secrets=secrets)

    if not root.handlers:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        )
        root.addHandler(stream_handler)

    for handler in root.handlers:
        handler.filters = [f for f in handler.filters if not isinstance(f, SecretRedactionFilter)]
        handler.addFilter(redactor)


class JsonlRequestLogger:
    """Thread-safe JSONL writer for /ask observability logs."""

    def __init__(self, log_file: Path, secrets: list[str] | None = None) -> None:
        self._log_file = log_file
        self._lock = threading.Lock()
        self._redactor = SecretRedactionFilter(secrets=secrets)

    def _sanitize_value(self, value: Any) -> Any:
        if isinstance(value, str):
            return self._redactor.redact(value)
        if isinstance(value, list):
            return [self._sanitize_value(item) for item in value]
        if isinstance(value, dict):
            return {k: self._sanitize_value(v) for k, v in value.items()}
        return value

    def write(self, payload: dict[str, Any]) -> None:
        """Append one redacted JSON line to the JSONL log file."""
        record = {
            "timestamp": datetime.now(UTC).isoformat(),
            **self._sanitize_value(payload),
        }
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            self._log_file.parent.mkdir(parents=True, exist_ok=True)
            with self._log_file.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
