"""Local logging helpers."""

import logging
import re

from django.conf import settings


class RedactSecretsFilter(logging.Filter):
    TOKEN_PATTERNS = (
        re.compile(r"Bearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE),
        re.compile(r"(api[_-]?token=)[^&\s]+", re.IGNORECASE),
        re.compile(r"((?:[?&]|\b)key=)[^&\s]+", re.IGNORECASE),
        re.compile(r"((?:[?&]|\b)app_id=)[^&\s]+", re.IGNORECASE),
    )

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        for pattern in self.TOKEN_PATTERNS:
            message = pattern.sub(self._replace, message)
        token = getattr(settings, "TMDB_API_TOKEN", "")
        if token:
            message = message.replace(token, "[redacted]")
        for setting_name in ("BETTERFLIX_B2B_KEY", "BETTERFLIX_APP_ID"):
            secret = getattr(settings, setting_name, "")
            if secret:
                message = message.replace(secret, "[redacted]")
        record.msg = message
        record.args = ()
        return True

    @staticmethod
    def _replace(match: re.Match) -> str:
        prefix = match.group(1) if match.lastindex else "Bearer "
        return f"{prefix}[redacted]"
