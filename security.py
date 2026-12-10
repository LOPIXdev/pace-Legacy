"""Security helpers for PACE (SP1.0 security hardening). Standard library only."""
import logging
import re

PLACEHOLDER_PREFIX = "PACE_DISABLED_"
MAX_MESSAGE_CHARS = 4000
MAX_APPEND_BLOCKS = 300
PENDING_WRITE_TTL_SECONDS = 600

_NOTION_ID = re.compile(r"^[0-9a-fA-F]{32}$")


def clean_secret(value):
    """Return the secret, or None when it is empty or a disabled placeholder."""
    if value is None:
        return None
    value = value.strip()
    if not value or value.upper().startswith(PLACEHOLDER_PREFIX):
        return None
    return value


def parse_owner_id(value):
    """Return a positive Telegram user ID, or None (fail closed)."""
    if value is None:
        return None
    value = value.strip()
    if not value.isdigit():
        return None
    owner = int(value)
    return owner if owner > 0 else None


def normalize_notion_id(value):
    """Return a canonical 32-hex Notion ID, or None for anything else."""
    if not isinstance(value, str):
        return None
    candidate = value.strip().replace("-", "")
    if not _NOTION_ID.match(candidate):
        return None
    return candidate.lower()


def is_authorized(update, owner_id):
    """Only the configured owner, only in a private chat."""
    if owner_id is None or update is None:
        return False
    user = getattr(update, "effective_user", None)
    chat = getattr(update, "effective_chat", None)
    if user is None or chat is None:
        return False
    return getattr(user, "id", None) == owner_id and getattr(chat, "type", None) == "private"


_REDACTIONS = [
    (re.compile(r"bot\d{5,}:[A-Za-z0-9_-]{20,}"), "bot<redacted>"),
    (re.compile(r"\b\d{5,}:[A-Za-z0-9_-]{30,}\b"), "<redacted-telegram-token>"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer <redacted>"),
    (re.compile(r"\b(?:secret|ntn)_[A-Za-z0-9]{20,}\b"), "<redacted-notion-token>"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "<redacted-api-key>"),
]


def redact(text, secrets=()):
    if not isinstance(text, str):
        text = str(text)
    for secret in secrets:
        if secret:
            text = text.replace(secret, "<redacted>")
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


class RedactingFilter(logging.Filter):
    def __init__(self, secrets=()):
        super().__init__()
        self.secrets = tuple(s for s in secrets if s)

    def filter(self, record):
        try:
            message = record.getMessage()
        except Exception:
            return True
        record.msg = redact(message, self.secrets)
        record.args = ()
        return True


def install_log_redaction(secrets=()):
    """Redact credentials in every root handler and silence per-request URL logging."""
    flt = RedactingFilter(secrets)
    root = logging.getLogger()
    for handler in root.handlers:
        handler.addFilter(flt)
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    return flt
