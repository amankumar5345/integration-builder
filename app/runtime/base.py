"""Base class every AI-generated connector must extend.

The platform provides the safe transport (self.http), secrets, config and a
logger. The AI writes the app-specific parts: auth headers, pagination,
error mapping, usage collection and normalisation into UnifiedUser.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable, Optional

from .safe_http import SafeHttpClient
from .schema import UnifiedUser


class ConnectorError(Exception):
    """A clear, user-facing error raised by a connector."""


class AuthError(ConnectorError):
    """Credentials missing, invalid, expired or lacking permission."""


class RateLimitError(ConnectorError):
    """Rate limit still exceeded after the platform's automatic retries."""


class Logger:
    def __init__(self, sink: Callable[[str, str], None]):
        self._sink = sink

    def info(self, msg: str) -> None:
        self._sink("info", str(msg))

    def warn(self, msg: str) -> None:
        self._sink("warn", str(msg))

    warning = warn

    def error(self, msg: str) -> None:
        self._sink("error", str(msg))

    def debug(self, msg: str) -> None:
        self._sink("debug", str(msg))


class BaseConnector:
    app_name: str = "unknown"

    def __init__(self, http: SafeHttpClient, secrets: dict[str, str], config: dict[str, Any], log: Logger):
        self.http = http
        self.secrets = secrets
        self.config = config
        self.log = log

    # ---- to be implemented by the generated connector -------------------
    def authenticate(self) -> None:
        """Set auth headers/params on self.http and verify the credentials work."""
        raise NotImplementedError

    def list_users(self) -> Iterable[dict]:
        """Yield raw user records, following ALL pages."""
        raise NotImplementedError

    def get_usage(self, raw_users: list[dict]) -> dict[str, dict]:
        """Optional. Return {external_id: {"last_active_at": iso|None, "usage_events_30d": int|None}}."""
        return {}

    def normalize_user(self, raw: dict, usage: Optional[dict]) -> UnifiedUser | dict:
        """Map one raw record (+ its usage) to UnifiedUser."""
        raise NotImplementedError
