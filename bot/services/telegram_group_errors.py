"""Telegram group access failures shared by verification and group services."""
from __future__ import annotations

import asyncio
import weakref

from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNotFound,
    TelegramUnauthorizedError,
)

DETERMINISTIC_GROUP_API_ERRORS = (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNotFound,
    TelegramUnauthorizedError,
)
_UNREACHABLE_GROUP_ERROR_MARKERS = (
    "chat not found",
    "bot was kicked from the group chat",
    "bot was kicked from the supergroup chat",
    "bot is not a member of the group chat",
    "bot is not a member of the supergroup chat",
    "group chat was deleted",
    "supergroup chat was deleted",
)
_OPERATOR_ACTION_ERROR_MARKERS = (
    "chat admin required",
    "not enough rights",
    "bot is not an administrator",
    "need administrator rights",
    "administrator rights are required",
)


def telegram_group_is_unreachable_error(exc: BaseException) -> bool:
    """Only definitive reachability errors may deactivate an authorized group."""

    if not isinstance(exc, DETERMINISTIC_GROUP_API_ERRORS):
        return False
    detail = " ".join(str(exc).replace("_", " ").lower().split())
    return any(marker in detail for marker in _UNREACHABLE_GROUP_ERROR_MARKERS)


def telegram_group_requires_operator_action(exc: BaseException) -> bool:
    """Return whether permissions/admin setup must change before retrying."""

    if not isinstance(exc, DETERMINISTIC_GROUP_API_ERRORS):
        return False
    detail = " ".join(str(exc).replace("_", " ").lower().split())
    return any(marker in detail for marker in _OPERATOR_ACTION_ERROR_MARKERS)


def telegram_group_access_denied(exc: BaseException) -> bool:
    """Chat-local denials, not invalid tokens, network errors or unknown 400s."""

    if isinstance(exc, TelegramUnauthorizedError):
        return False
    return (
        isinstance(exc, (TelegramForbiddenError, TelegramNotFound))
        or telegram_group_requires_operator_action(exc)
        or telegram_group_is_unreachable_error(exc)
    )


# A permission denial applies to all messages in this chat, not just the one
# being reconciled. Keep capabilities independent and allow periodic probes
# even if Telegram never delivers a my_chat_member update.
GROUP_PERMISSION_BACKOFF_SECONDS = 300.0
_BACKOFFS: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop, dict[tuple[int, int, str], float]
] = weakref.WeakKeyDictionary()


def group_permission_retry_delay(bot: object, group_id: int, capability: str) -> float:
    loop = asyncio.get_running_loop()
    deadlines = _BACKOFFS.get(loop)
    if not deadlines:
        return 0.0
    key = (id(bot), int(group_id), capability)
    remaining = deadlines.get(key, 0.0) - loop.time()
    if remaining <= 0:
        deadlines.pop(key, None)
        return 0.0
    return remaining


def start_group_permission_backoff(bot: object, group_id: int, capability: str) -> bool:
    """Return True once per cooldown, even if several requests failed together."""

    if group_permission_retry_delay(bot, group_id, capability):
        return False
    loop = asyncio.get_running_loop()
    deadlines = _BACKOFFS.setdefault(loop, {})
    if len(deadlines) >= 4096:
        deadlines.pop(next(iter(deadlines)))
    deadlines[id(bot), int(group_id), capability] = (
        loop.time() + GROUP_PERMISSION_BACKOFF_SECONDS
    )
    return True


def clear_group_permission_backoff(bot: object, group_id: int, capability: str) -> None:
    deadlines = _BACKOFFS.get(asyncio.get_running_loop())
    if deadlines:
        deadlines.pop((id(bot), int(group_id), capability), None)
