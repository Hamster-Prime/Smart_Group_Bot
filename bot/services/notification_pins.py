"""Best-effort pin lifecycle helpers for group-wide notifications."""
from __future__ import annotations

import asyncio
import logging
import weakref
from typing import Any, Literal

from aiogram.exceptions import TelegramBadRequest

from bot.config import Settings
from bot.services.telegram_group_errors import (
    GROUP_PERMISSION_BACKOFF_SECONDS,
    group_permission_retry_delay,
    start_group_permission_backoff,
    telegram_group_access_denied,
)

log = logging.getLogger(__name__)

NotificationPinKind = Literal["vote_ban", "raid_guard", "call_admin"]

_PIN_SETTING_KEYS: dict[NotificationPinKind, tuple[str, bool]] = {
    "vote_ban": ("vote_ban_pin_message", True),
    "raid_guard": ("raid_guard_pin_message", True),
    "call_admin": ("call_admin_pin_message", False),
}

_PIN_API_TIMEOUT_SECONDS = 10.0
_PIN_LOCKS: weakref.WeakValueDictionary[tuple[int, int], asyncio.Lock] = (
    weakref.WeakValueDictionary()
)
_ALREADY_UNPINNED_MARKERS = (
    "message is not pinned",
    "message not found",
    "message to unpin not found",
    "message to be unpinned not found",
    "message id invalid",
)


def _telegram_error_detail(exc: BaseException) -> str:
    return " ".join(str(exc).replace("_", " ").lower().split())


def _already_unpinned(exc: TelegramBadRequest) -> bool:
    detail = _telegram_error_detail(exc)
    return any(marker in detail for marker in _ALREADY_UNPINNED_MARKERS)


def notification_pin_enabled(
    settings: Settings,
    group_settings: dict[str, Any] | None,
    kind: NotificationPinKind,
) -> bool:
    """Resolve a nullable per-group override against its global default."""

    key, fallback = _PIN_SETTING_KEYS[kind]
    default = bool(getattr(settings, key, fallback))
    if not isinstance(group_settings, dict) or group_settings.get(key) is None:
        return default
    raw = group_settings.get(key)
    if isinstance(raw, str):
        normalized = raw.strip().lower()
        if normalized in {"1", "true", "yes", "on", "enable", "enabled"}:
            return True
        if normalized in {"0", "false", "no", "off", "disable", "disabled"}:
            return False
        return default
    return bool(raw)


async def pin_notification_message(
    bot: Any,
    *,
    chat_id: int,
    message_id: int,
    kind: NotificationPinKind,
) -> bool:
    """Pin one exact message without making the primary workflow fail."""

    return await _change_pin(bot, chat_id, message_id, kind, pin=True)


async def unpin_notification_message(
    bot: Any,
    *,
    chat_id: int,
    message_id: int,
    kind: NotificationPinKind,
) -> bool:
    """Unpin one exact message without disturbing other pinned messages."""

    return await _change_pin(bot, chat_id, message_id, kind, pin=False)


async def _change_pin(
    bot: Any,
    chat_id: int,
    message_id: int,
    kind: NotificationPinKind,
    *,
    pin: bool,
) -> bool:
    action = "pin" if pin else "unpin"
    method = getattr(bot, f"{action}_chat_message", None)
    if not callable(method) or int(message_id or 0) <= 0:
        return False
    # Many pending vote/raid cleanups may wake together. Only one should
    # probe restored rights; a skipped unpin must keep its durable ownership.
    lock = _PIN_LOCKS.setdefault((id(bot), int(chat_id)), asyncio.Lock())
    try:
        async with asyncio.timeout(_PIN_API_TIMEOUT_SECONDS), lock:
            if group_permission_retry_delay(bot, chat_id, "can_pin_messages"):
                return False
            confirmed = await method(
                chat_id=int(chat_id),
                message_id=int(message_id),
                **({"disable_notification": True} if pin else {}),
            )
        return confirmed is not False
    except Exception as exc:
        if not pin and isinstance(exc, TelegramBadRequest) and _already_unpinned(exc):
            return True
        if telegram_group_access_denied(exc):
            if start_group_permission_backoff(bot, chat_id, "can_pin_messages"):
                log.warning(
                    "notification %s requires operator action | "
                    "kind=%s chat=%s message=%s permission=can_pin_messages "
                    "retry_in=%.0fs error=%s",
                    action,
                    kind,
                    chat_id,
                    message_id,
                    GROUP_PERMISSION_BACKOFF_SECONDS,
                    exc,
                )
            return False
        log.warning(
            "notification %s failed | kind=%s chat=%s message=%s",
            action,
            kind,
            chat_id,
            message_id,
            exc_info=True,
        )
        return False


__all__ = [
    "NotificationPinKind",
    "notification_pin_enabled",
    "pin_notification_message",
    "unpin_notification_message",
]
