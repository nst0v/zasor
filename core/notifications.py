import html
import json
import logging
import re
import urllib.parse
import urllib.request

from django.conf import settings

from .telegram import send_telegram

logger = logging.getLogger(__name__)

_API_TIMEOUT = 5
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_SUPPORTED_CHANNELS = {"telegram", "max", "both"}


def _plain_text(value: str) -> str:
    """Convert the small trusted HTML subset used by Telegram to MAX plain text."""
    return html.unescape(_HTML_TAG_RE.sub("", value or ""))


def send_max(text: str) -> bool:
    token = getattr(settings, "MAX_BOT_TOKEN", "")
    chat_id = getattr(settings, "MAX_CHAT_ID", "")
    user_id = getattr(settings, "MAX_USER_ID", "")
    recipient = {"chat_id": chat_id} if chat_id else {"user_id": user_id} if user_id else {}
    if not token or not recipient:
        return False

    query = urllib.parse.urlencode(recipient)
    url = f"https://platform-api2.max.ru/messages?{query}"
    payload = json.dumps(
        {"text": _plain_text(text)[:4000]},
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": token,
            "Content-Type": "application/json",
        },
    )
    try:
        urllib.request.urlopen(request, timeout=_API_TIMEOUT)
        return True
    except Exception:
        logger.exception("MAX notification failed")
        return False


def send_notification(text: str) -> None:
    channel = getattr(settings, "NOTIFICATION_CHANNEL", "telegram").strip().lower()
    if channel not in _SUPPORTED_CHANNELS:
        logger.warning("Unknown NOTIFICATION_CHANNEL=%s; using Telegram", channel)
        channel = "telegram"

    if channel in {"max", "both"}:
        send_max(text)
    if channel in {"telegram", "both"}:
        send_telegram(text)
