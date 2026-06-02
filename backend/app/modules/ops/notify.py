"""Best-effort, env-gated Telegram alerts. Loosely coupled — any failure here
(missing env, network error, bad token) is swallowed so it NEVER crashes the job.

Gating (PLAN §3):
- QUANT_ALERT_TELEGRAM must be truthy, plus QUANT_TELEGRAM_BOT_TOKEN + _CHAT_ID.
- `fail`    → notify every time (caller already applies snowstorm suppression via
  the consecutive-failure count it passes).
- `skipped` → only notify on the 2nd consecutive non-ok run (intentional upstream
  skips stay quiet on the first occurrence).
"""
from __future__ import annotations

import logging
import os
import urllib.parse
import urllib.request
from datetime import UTC, datetime

log = logging.getLogger("quant.ops.notify")

_API = "https://api.telegram.org/bot{token}/sendMessage"


def _enabled() -> tuple[str, str] | None:
    if os.environ.get("QUANT_ALERT_TELEGRAM", "").lower() not in ("1", "true", "yes", "on"):
        return None
    token = os.environ.get("QUANT_TELEGRAM_BOT_TOKEN")
    chat = os.environ.get("QUANT_TELEGRAM_CHAT_ID")
    if not token or not chat:
        return None
    return token, chat


def _should_send(status: str, consecutive_failures: int) -> bool:
    if status == "fail":
        return True
    if status == "skipped":
        return consecutive_failures >= 2
    return False


def notify_job(
    job: str,
    status: str,
    error: str,
    duration_s: float,
    consecutive_failures: int,
) -> None:
    """Send a short Telegram alert if gated on + threshold met. Never raises."""
    try:
        creds = _enabled()
        if creds is None or not _should_send(status, consecutive_failures):
            return
        token, chat = creds
        ts = datetime.now(UTC).strftime("%Y-%m-%d %H:%M")
        first_line = (error or "").splitlines()[0] if error else ""
        icon = "⚠️" if status == "fail" else "⏭️"
        text = (
            f"{icon} quant-v2 [{job}] {status.upper()} @ {ts} — "
            f"{first_line} (dur {duration_s:.0f}s)"
        )
        data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
        req = urllib.request.Request(_API.format(token=token), data=data)  # noqa: S310 — https only
        urllib.request.urlopen(req, timeout=10)  # noqa: S310
    except Exception:  # noqa: BLE001 — alerting must never crash the job
        log.debug("telegram notify failed", exc_info=True)
