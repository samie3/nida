"""Optional error tracking (GlitchTip or Sentry, both free) - off unless SENTRY_DSN is set.

GlitchTip (self-hosted, free) and Sentry's free plan both take the same DSN and the same `sentry-sdk`.
Privacy (PDPL): no personal data is sent - no request bodies, cookies, user IPs or local variables, and
phone numbers and email addresses are masked in every message, exception text and breadcrumb.
Settings: SENTRY_DSN, SENTRY_ENVIRONMENT (default APP_ENV), SENTRY_TRACES_SAMPLE_RATE (default 0).
"""

import logging
import os
import re

log = logging.getLogger("nida")

_PHONE = re.compile(r"(?<![\w:\-])(?!\d{4}-\d{1,2}-\d{1,2})\+?\d[\d \-]{7,}\d(?![\w:])")
_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+\.[\w.\-]+")
_SECRET_KEYS = ("password", "secret", "token", "key", "authorization", "cookie", "dsn")


def _phone(m: re.Match) -> str:
    # 9+ digits is a phone number; dates and times ("2026-12-27") have fewer and stay readable.
    return "[phone]" if sum(c.isdigit() for c in m.group(0)) >= 9 else m.group(0)


def scrub(value):
    """Mask phone numbers, emails and secret-looking fields anywhere in an event (dicts, lists, text)."""
    if isinstance(value, str):
        masked = _PHONE.sub(_phone, value)
        return _EMAIL.sub("[email]", masked)
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if isinstance(k, str) and any(s in k.lower() for s in _SECRET_KEYS):
                out[k] = "[filtered]"
            else:
                out[k] = scrub(v)
        return out
    if isinstance(value, list | tuple):
        return [scrub(v) for v in value]
    return value


def before_send(event, _hint=None):
    event = scrub(event)
    event.pop("user", None)
    req = event.get("request")
    if isinstance(req, dict):
        for k in ("data", "cookies", "env"):
            req.pop(k, None)
    return event


def init(service: str) -> bool:
    """Start error tracking for one service. Returns True when it is on."""
    dsn = os.getenv("SENTRY_DSN", "").strip()
    if not dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:  # pragma: no cover - the package is in requirements.txt
        log.warning("SENTRY_DSN is set but sentry-sdk is not installed; error tracking stays off.")
        return False
    try:
        rate = float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0") or 0)
    except ValueError:
        rate = 0.0
    sentry_sdk.init(
        dsn=dsn,
        environment=os.getenv("SENTRY_ENVIRONMENT") or os.getenv("APP_ENV") or "development",
        server_name=service,
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        traces_sample_rate=max(0.0, min(rate, 1.0)),
        before_send=before_send,
        before_breadcrumb=lambda crumb, _hint=None: scrub(crumb),
    )
    sentry_sdk.set_tag("service", service)
    log.info("Error tracking on for %s.", service)
    return True
