"""Telegram sender. Off until IPO_TELEGRAM_TOKEN and IPO_TELEGRAM_CHAT_ID are set (see README)."""
import os

import httpx


def _credentials():
    return os.environ.get("IPO_TELEGRAM_TOKEN"), os.environ.get("IPO_TELEGRAM_CHAT_ID")


def configured():
    return all(_credentials())


def send(text, post=None):
    """Send a message. Returns True on success; False when not configured or the call failed (never raises)."""
    token, chat_id = _credentials()
    if not (token and chat_id):
        return False
    post = post or httpx.post
    try:
        r = post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat_id, "text": text}, timeout=15)
        return r.status_code == 200
    except httpx.HTTPError:
        return False
