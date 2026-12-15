"""Human verification via a Telegram Mini App (join + moderation kinds).

Join flow (per-group policy):
- A new member passes ban-check + profile screening, then gets fully muted
  via restrict_chat_member. The group prompt carries a target-locked callback
  that redirects the affected member into the bot's private chat.
- /start in private chat sends a Mini App button (web_app); tapping it opens
  the challenge page inside Telegram — no visible URL, no browser jump.
- The page embeds the selected Turnstile or hCaptcha widget and submits its token together
  with Telegram's signed initData to the bot's built-in HTTP server
  (bot.services.verify_web). The server validates the widget token against
  the provider siteverify API and the initData signature against the bot token, so
  the verified user identity cannot be forged; no secret link tokens needed.
- Passing lifts the restriction (all-True permissions returns the user to a
  plain member governed by the chat's default permissions).
- Missing the deadline removes the user with a temporary
  ``banChatMember(revoke_messages=True)`` followed by ``unbanChatMember``, so
  they may rejoin and retry later while the Bot API revokes their old view.

Moderation-challenge flow (kind="moderation"):
- A message judged violating with LOW confidence under a ``ban`` rule is
  deleted, the sender is fully muted, and the same private-chat deep link +
  Mini App challenge is issued (begin_moderation_challenge).
- Passing restores permissions; missing the deadline bans the user in the
  current group until a group administrator lifts that ban.

Pending records live in join_verifications; a background sweeper enforces
deadlines even across bot restarts.
"""
from __future__ import annotations

import asyncio
import html
import logging
import time
import unicodedata
import weakref
from collections.abc import Awaitable, Callable, Iterable
from contextlib import nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import zip_longest
from typing import Any
from urllib.parse import urlencode

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNotFound,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)
from aiogram.types import (
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)
from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bot.config import Settings
from bot.db.models import AuthorizedGroup, JoinVerification, UserWarning
from bot.services.authz import (
    is_group_authorized,
    is_super_admin_user_id,
    set_group_bot_present,
)
from bot.services.ban_audit import record_ban_event
from bot.services.background_health import record_background_failure
from bot.services.join_screening import is_globally_banned
from bot.services.recent_messages import (
    delete_messages_since_join,
    member_join_marker,
    retract_removed_member_residue,
)
from bot.services.request_priority import (
    ExecutionPriority,
    ReservedCapacityGate,
    current_execution_priority,
)
from bot.services.resource_health import register_resource_health_provider
from bot.services.telegram_cleanup import (
    is_message_already_deleted,
    is_permanent_delete_error,
)
from bot.services.telegram_group_errors import (
    DETERMINISTIC_GROUP_API_ERRORS,
    clear_group_permission_backoff,
    group_permission_retry_delay,
    start_group_permission_backoff,
    telegram_group_is_unreachable_error,
    telegram_group_requires_operator_action,
)
from bot.services.message_templates import (
    card_field,
    render_progress_notice,
    render_summary_notice,
)
from bot.utils.logging_setup import sanitize_log_text
from bot.utils.telegram import (
    configured_auto_delete_seconds,
    schedule_message_auto_delete_durable,
    schedule_message_id_delete_durable,
)
from bot.utils.timezone import now_shanghai_naive

log = logging.getLogger(__name__)

_VERIFICATION_SWEEP_DEADLINE_SECONDS = 300.0

_MODERATION_CHALLENGE_LOCKS: weakref.WeakValueDictionary[
    tuple[int, int], asyncio.Lock
] = weakref.WeakValueDictionary()
_BLOCKED_VERIFICATION_CONFIGS: dict[
    tuple[int, str], tuple[Settings, tuple[str, ...], str]
] = {}

# A cancelled aiohttp/aiogram request is not guaranteed to stop immediately.
# Keep every child observable until it really exits, and refuse to create an
# unbounded number of cancellation-resistant requests when Telegram is wedged.
_TELEGRAM_CALL_CAPACITY = 16
_TELEGRAM_CALL_BACKPRESSURE_SECONDS = 0.5
_TELEGRAM_CALL_CRITICAL_RESERVE = 4
_TELEGRAM_CALL_NORMAL_CAPACITY = 8
_TELEGRAM_CALL_ORPHAN_MAX_AGE_SECONDS = 120.0
_TELEGRAM_CALL_EXHAUSTED_MAX_AGE_SECONDS = 60.0
_TELEGRAM_CALL_TASKS: set[asyncio.Future[object]] = set()


@dataclass(slots=True)
class _TelegramCallState:
    capacity: int
    gate: ReservedCapacityGate
    lock: asyncio.Lock
    tasks: set[asyncio.Future[object]]
    active_started_at: dict[asyncio.Future[object], float]
    orphan_started_at: dict[asyncio.Future[object], float]
    draining: bool = False


_TELEGRAM_CALL_STATES: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop, _TelegramCallState
] = weakref.WeakKeyDictionary()


class _TelegramCallCapacityError(RuntimeError):
    pass


def _telegram_call_state() -> _TelegramCallState:
    loop = asyncio.get_running_loop()
    state = _TELEGRAM_CALL_STATES.get(loop)
    if state is None:
        capacity = max(1, int(_TELEGRAM_CALL_CAPACITY))
        critical_reserve = min(
            max(0, capacity - 1),
            max(1, int(_TELEGRAM_CALL_CRITICAL_RESERVE)),
        )
        noncritical_capacity = max(1, capacity - critical_reserve)
        normal_capacity = max(
            1,
            min(noncritical_capacity, int(_TELEGRAM_CALL_NORMAL_CAPACITY)),
        )
        state = _TelegramCallState(
            capacity=capacity,
            gate=ReservedCapacityGate(
                total_capacity=capacity,
                noncritical_capacity=noncritical_capacity,
                normal_capacity=normal_capacity,
            ),
            lock=asyncio.Lock(),
            tasks=set(),
            active_started_at={},
            orphan_started_at={},
        )
        _TELEGRAM_CALL_STATES[loop] = state
    return state


def _active_telegram_call_tasks() -> set[asyncio.Future[object]]:
    loop = asyncio.get_running_loop()
    return {
        task
        for task in _TELEGRAM_CALL_TASKS
        if not task.done() and task.get_loop() is loop
    }


def _discard_telegram_call_state_if_idle(
    loop: asyncio.AbstractEventLoop,
    state: _TelegramCallState,
) -> None:
    if state.draining or state.tasks or state.lock.locked():
        return
    if _TELEGRAM_CALL_STATES.get(loop) is state:
        _TELEGRAM_CALL_STATES.pop(loop, None)


def _observe_telegram_call_task(
    task: asyncio.Future[object],
    state: _TelegramCallState,
) -> None:
    if task in state.tasks:
        state.tasks.discard(task)
        _TELEGRAM_CALL_TASKS.discard(task)
    state.active_started_at.pop(task, None)
    state.orphan_started_at.pop(task, None)
    try:
        task.result()
    except (asyncio.CancelledError, Exception):
        pass
    _discard_telegram_call_state_if_idle(task.get_loop(), state)


def _discard_unstarted_awaitable(awaitable: object) -> None:
    """Close a coroutine rejected before it became an asyncio Task."""

    if asyncio.isfuture(awaitable):
        awaitable.cancel()
        return
    close = getattr(awaitable, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            pass


async def _run_telegram_call(
    awaitable: object,
    *,
    state: _TelegramCallState,
    priority: ExecutionPriority,
    admission_timeout: float,
    ready: asyncio.Event,
    approved: asyncio.Event,
) -> object:
    """Hold the real priority permit until the Telegram child actually exits."""

    try:
        async with state.gate.slot(priority=priority, timeout=admission_timeout):
            async with state.lock:
                if state.draining:
                    raise _TelegramCallCapacityError(
                        "join verification Telegram calls are shutting down"
                    )
                ready.set()

            # The caller approves the start only after it has observed that a
            # slot was won.  If admission times out/cancels in the same tick,
            # the coroutine is closed without ever reaching Telegram.
            await approved.wait()
            task = asyncio.current_task()
            if task is not None:
                state.active_started_at[task] = time.monotonic()
            return await awaitable  # type: ignore[misc]
    except TimeoutError as exc:
        if ready.is_set() and approved.is_set():
            raise
        _discard_unstarted_awaitable(awaitable)
        raise _TelegramCallCapacityError(
            "join verification Telegram call capacity is saturated"
        ) from exc
    except BaseException:
        if not approved.is_set():
            _discard_unstarted_awaitable(awaitable)
        raise


async def _start_telegram_call(awaitable: object) -> asyncio.Future[object]:
    state = _telegram_call_state()
    priority = ExecutionPriority(current_execution_priority())
    wait_seconds = max(0.01, float(_TELEGRAM_CALL_BACKPRESSURE_SECONDS))
    ready = asyncio.Event()
    approved = asyncio.Event()
    task = asyncio.create_task(
        _run_telegram_call(
            awaitable,
            state=state,
            priority=priority,
            admission_timeout=wait_seconds,
            ready=ready,
            approved=approved,
        ),
        name="join-verification-telegram-call",
    )
    state.tasks.add(task)
    _TELEGRAM_CALL_TASKS.add(task)
    task.add_done_callback(
        lambda done, owned_state=state: _observe_telegram_call_task(
            done, owned_state
        )
    )

    ready_waiter = asyncio.create_task(ready.wait())
    try:
        done, _pending = await asyncio.wait(
            {task, ready_waiter},
            timeout=wait_seconds + 0.05,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if ready_waiter in done and ready.is_set():
            approved.set()
            return task
        if task in done:
            task.result()
            raise _TelegramCallCapacityError(
                "join verification Telegram call ended before admission"
            )
        task.cancel()
        raise _TelegramCallCapacityError(
            "join verification Telegram call capacity is saturated"
        )
    except BaseException:
        if not approved.is_set():
            task.cancel()
        raise
    finally:
        ready_waiter.cancel()


def _track_telegram_call_orphan(task: asyncio.Future[object]) -> None:
    if task.done():
        return
    for state in tuple(_TELEGRAM_CALL_STATES.values()):
        if task in state.tasks:
            state.orphan_started_at.setdefault(task, time.monotonic())
            return


def join_verification_telegram_health_snapshot() -> dict[str, Any]:
    now = time.monotonic()
    try:
        current_loop = asyncio.get_running_loop()
    except RuntimeError:
        states = tuple(_TELEGRAM_CALL_STATES.values())
    else:
        current_state = _TELEGRAM_CALL_STATES.get(current_loop)
        states = (current_state,) if current_state is not None else ()
    active_count = 0
    orphan_count = 0
    oldest_active_age = 0.0
    oldest_orphan_age = 0.0
    waiting_critical = 0
    waiting_high = 0
    waiting_normal = 0
    active_critical = 0
    active_high = 0
    active_normal = 0
    total_capacity = 0

    for state in states:
        started_tasks = [
            task
            for task in state.active_started_at
            if not task.done() and task in state.tasks
        ]
        active_count += len(started_tasks)
        orphan_tasks = [
            task
            for task in state.orphan_started_at
            if not task.done() and task in state.tasks
        ]
        orphan_count += len(orphan_tasks)
        oldest_active_age = max(
            oldest_active_age,
            max(
                (
                    now - state.active_started_at.get(task, now)
                    for task in started_tasks
                ),
                default=0.0,
            ),
        )
        oldest_orphan_age = max(
            oldest_orphan_age,
            max(
                (
                    now - state.orphan_started_at.get(task, now)
                    for task in orphan_tasks
                ),
                default=0.0,
            ),
        )
        gate = state.gate.snapshot()
        total_capacity += state.capacity
        active_critical += gate["active_critical"]
        active_high += gate["active_high"]
        active_normal += gate["active_normal"]
        waiting_critical += gate["waiting_critical"]
        waiting_high += gate["waiting_high"]
        waiting_normal += gate["waiting_normal"]

    exhausted = bool(total_capacity and active_count >= total_capacity)
    fatal = bool(
        oldest_orphan_age >= _TELEGRAM_CALL_ORPHAN_MAX_AGE_SECONDS
        or exhausted
        and oldest_active_age >= _TELEGRAM_CALL_EXHAUSTED_MAX_AGE_SECONDS
    )
    degraded = bool(
        fatal
        or orphan_count
        or waiting_critical
        or exhausted
    )
    return {
        "ok": not degraded,
        "fatal": fatal,
        "capacity": total_capacity,
        "active_count": active_count,
        "active_critical": active_critical,
        "active_high": active_high,
        "active_normal": active_normal,
        "waiting_critical": waiting_critical,
        "waiting_high": waiting_high,
        "waiting_normal": waiting_normal,
        "orphan_count": orphan_count,
        "oldest_active_seconds": round(oldest_active_age, 3),
        "oldest_orphan_seconds": round(oldest_orphan_age, 3),
        "exhausted": exhausted,
    }


register_resource_health_provider(
    "join_verification_telegram",
    join_verification_telegram_health_snapshot,
)

# Constant /start payload used after the target-locked group callback. Mini App
# (web_app) buttons are only allowed in private chats, so the callback redirects
# the affected user there before the actual challenge button is shown.
START_VERIFY_PAYLOAD = "verify"
# Interactive challenges (hCaptcha image rounds, slow proxies) legitimately
# finish shortly after deadline_at. Submissions and admin actions stay valid
# for this long past the deadline, and the sweeper only enforces timeouts once
# the grace has also elapsed, so a member who solved in time is never rejected
# by a race with enforcement.
CHALLENGE_SUBMIT_GRACE = timedelta(seconds=60)
VERIFICATION_KIND_JOIN = "join"
VERIFICATION_KIND_MODERATION = "moderation"
VERIFICATION_KIND_PATROL = "patrol"
VERIFICATION_KIND_RAID = "raid"
VERIFICATION_STATUS_PREPARING = "preparing"
VERIFICATION_STATUS_PENDING = "pending"
VERIFICATION_STATUS_ENFORCING = "enforcing"
VERIFICATION_STATUS_RELEASING = "releasing"
# Manual group/global unban cancellation journal. Unlike a normal successful
# challenge release, recovery must also ensure any stale in-flight permanent
# ban is lifted before this row can be deleted.
VERIFICATION_STATUS_UNBANNING = "unbanning"
PREPARING_LEASE_SECONDS = 90
TERMINAL_LEASE_SECONDS = 90
# A failed recovery must not become a 90-second log/request loop.  These
# delays are stored in ``lease_until``, so restart does not erase the backoff.
RECOVERY_RETRY_SECONDS = 15 * 60
OPERATOR_ACTION_RETRY_SECONDS = 60 * 60
UNREACHABLE_GROUP_RETRY_SECONDS = 12 * 60 * 60
UNBAN_RECOVERY_GRACE_SECONDS = 15
_RECENT_MANUAL_UNBAN_GENERATIONS: dict[tuple[int, int], datetime] = {}
VERIFICATION_KINDS = frozenset(
    {
        VERIFICATION_KIND_JOIN,
        VERIFICATION_KIND_MODERATION,
        VERIFICATION_KIND_PATROL,
        VERIFICATION_KIND_RAID,
    }
)
# Kinds whose prompt message is shared by several members: the outcome of one
# member must never edit the prompt away from the others.
SHARED_PROMPT_VERIFICATION_KINDS = frozenset(
    {VERIFICATION_KIND_PATROL, VERIFICATION_KIND_RAID}
)
# The combined provider requires solving both base challenges in one session.
COMBINED_VERIFICATION_PROVIDER = "turnstile_hcaptcha"
_BASE_VERIFICATION_PROVIDERS = ("turnstile", "hcaptcha")
VERIFICATION_PROVIDERS = frozenset(
    {*_BASE_VERIFICATION_PROVIDERS, COMBINED_VERIFICATION_PROVIDER}
)
VERIFICATION_CALLBACK_PREFIX = "jv"
VERIFICATION_CALLBACK_START = "v"
VERIFICATION_CALLBACK_APPROVE = "a"
VERIFICATION_CALLBACK_REJECT = "r"
VERIFICATION_CALLBACK_ACTIONS = frozenset(
    {
        VERIFICATION_CALLBACK_START,
        VERIFICATION_CALLBACK_APPROVE,
        VERIFICATION_CALLBACK_REJECT,
    }
)
# The patrol warning message is shared by many violators, so its button has no
# embedded user id: the handler resolves the clicker's own pending record.
PATROL_VERIFY_CALLBACK_DATA = "ptv"
# Same shared-button scheme for the raid-guard retro challenge message.
RAID_VERIFY_CALLBACK_DATA = "rgv"

_GroupBanState = tuple[int, bool] | None


@dataclass(frozen=True, slots=True)
class PreparedVerification:
    verification_id: int
    group_id: int
    user_id: int
    kind: str
    lease_until: datetime
    prompt_message_id: int = 0


@dataclass(frozen=True, slots=True)
class UnbanRecovery:
    verification_id: int
    group_id: int
    user_id: int
    lease_until: datetime
    prompt_message_id: int = 0
    private_message_id: int = 0


@dataclass(frozen=True, slots=True)
class _TelegramRecoveryResult:
    ok: bool
    error: Exception | None = None
    group_unreachable: bool = False
    operator_action_required: bool = False
    final_banned: bool | None = None
    final_restricted: bool | None = None
    invalid_ban_target: bool = False

    @property
    def retryable(self) -> bool:
        return bool(
            not self.ok
            and not self.group_unreachable
            and not self.operator_action_required
        )


@dataclass(frozen=True, slots=True)
class BanEnforcementResult:
    """Authoritative outcome of applying a durable ban policy to Telegram.

    ``final_banned`` preserves the existing tri-state contract: ``True`` means
    the latest policy is enforced as a ban, ``False`` means a newer release
    policy won and was reflected remotely, and ``None`` means enforcement did
    not reach a confirmed terminal state. When it is ``False``,
    ``final_restricted`` distinguishes a still-required verification mute from
    a full permission restore. ``retryable`` distinguishes a transient or
    ambiguous failure from a deterministic Telegram rejection.
    """

    final_banned: bool | None
    final_restricted: bool | None = None
    retryable: bool = False
    group_unreachable: bool = False
    operator_action_required: bool = False
    error: Exception | None = None


_LAST_KICK_RECOVERY_RESULT: ContextVar[_TelegramRecoveryResult | None] = ContextVar(
    "join_verification_last_kick_recovery_result",
    default=None,
)


# These are target-specific rejections, not missing rights for the entire chat.
_INVALID_PARTICIPANT = "participant id invalid"
_UNBANNABLE_TARGET_ERROR_MARKERS = (
    _INVALID_PARTICIPANT,
    "can't remove chat owner",
    "can't restrict chat owner",
    "user is an administrator of the chat",
    "user admin invalid",
)


def telegram_ban_failure_is_deterministic(exc: BaseException) -> bool:
    """Whether a ban/restrict rejection cannot succeed by retrying as-is."""

    if isinstance(
        exc,
        (TelegramForbiddenError, TelegramNotFound, TelegramUnauthorizedError),
    ):
        return True
    if telegram_group_is_unreachable_error(exc):
        return True
    if telegram_group_requires_operator_action(exc):
        return True
    if not isinstance(exc, DETERMINISTIC_GROUP_API_ERRORS):
        return False
    detail = " ".join(str(exc).replace("_", " ").lower().split())
    return any(marker in detail for marker in _UNBANNABLE_TARGET_ERROR_MARKERS)


def _invalid_participant(exc: BaseException | None) -> bool:
    return isinstance(exc, TelegramBadRequest) and _INVALID_PARTICIPANT in (
        " ".join(str(exc).replace("_", " ").lower().split())
    )


def _chat_member_status_value(member: object) -> str:
    raw_status = getattr(member, "status", "")
    return str(getattr(raw_status, "value", raw_status) or "").strip().lower()


def _telegram_ban_failure_result(exc: Exception) -> _TelegramRecoveryResult:
    group_unreachable = telegram_group_is_unreachable_error(exc)
    operator_action_required = telegram_group_requires_operator_action(exc)
    if isinstance(exc, TelegramNotFound):
        group_unreachable = True
    elif isinstance(exc, (TelegramForbiddenError, TelegramUnauthorizedError)):
        operator_action_required = not group_unreachable
    if not operator_action_required and isinstance(
        exc,
        DETERMINISTIC_GROUP_API_ERRORS,
    ):
        detail = " ".join(str(exc).replace("_", " ").lower().split())
        operator_action_required = any(
            marker in detail for marker in _UNBANNABLE_TARGET_ERROR_MARKERS
        )
    return _TelegramRecoveryResult(
        ok=False,
        error=exc,
        group_unreachable=group_unreachable,
        operator_action_required=operator_action_required,
    )


def _ban_enforcement_failure(
    failure: _TelegramRecoveryResult,
) -> BanEnforcementResult:
    return BanEnforcementResult(
        final_banned=None,
        final_restricted=failure.final_restricted,
        retryable=failure.retryable,
        group_unreachable=failure.group_unreachable,
        operator_action_required=failure.operator_action_required,
        error=failure.error,
    )


def _telegram_recovery_from_ban_enforcement(
    result: BanEnforcementResult,
) -> _TelegramRecoveryResult:
    return _TelegramRecoveryResult(
        ok=result.final_banned is True,
        error=result.error,
        group_unreachable=result.group_unreachable,
        operator_action_required=result.operator_action_required,
        final_banned=result.final_banned,
        invalid_ban_target=_invalid_participant(result.error),
    )


def _record_manual_unban_generation(
    group_id: int,
    user_id: int,
    *,
    until: datetime,
) -> None:
    _RECENT_MANUAL_UNBAN_GENERATIONS[(int(group_id), int(user_id))] = until


def activate_manual_unban_recovery(recovery: UnbanRecovery | None) -> None:
    """Publish an in-process unban generation only after its DB commit succeeds."""

    if recovery is None:
        return
    _record_manual_unban_generation(
        int(recovery.group_id),
        int(recovery.user_id),
        until=recovery.lease_until,
    )
    # The database transaction that cancelled open vote-ban sessions has
    # committed before this activation is published. Close their Telegram
    # prompts asynchronously so no network call is held inside that transaction.
    from bot.services.vote_ban import schedule_manual_unban_vote_finalization

    schedule_manual_unban_vote_finalization(int(recovery.user_id))


def activate_manual_unban_recoveries(
    recoveries: Iterable[UnbanRecovery],
) -> None:
    for recovery in recoveries:
        activate_manual_unban_recovery(recovery)


def manual_unban_generation_is_active(
    group_id: int,
    user_id: int,
    *,
    now: datetime | None = None,
) -> bool:
    """Whether an in-process stale security worker must yield to /unban.

    The durable ``unbanning`` row can be completed as soon as Telegram is
    reconciled, while an older cancellation-resistant LLM/HTTP task may still
    return later.  This short generation marker bridges that gap. It need not
    survive restart because all workers whose snapshots predate the unban are
    gone after restart as well.
    """

    current = now or now_shanghai_naive()
    key = (int(group_id), int(user_id))
    expires_at = _RECENT_MANUAL_UNBAN_GENERATIONS.get(key)
    if expires_at is None:
        return False
    if expires_at <= current:
        _RECENT_MANUAL_UNBAN_GENERATIONS.pop(key, None)
        return False
    # Opportunistically cap stale keys without a background cleanup task.
    if len(_RECENT_MANUAL_UNBAN_GENERATIONS) > 4096:
        expired = [
            candidate
            for candidate, deadline in _RECENT_MANUAL_UNBAN_GENERATIONS.items()
            if deadline <= current
        ]
        for candidate in expired:
            _RECENT_MANUAL_UNBAN_GENERATIONS.pop(candidate, None)
    return True


def normalize_verification_provider(value: object, *, default: str = "turnstile") -> str:
    provider = str(value or "").strip().lower()
    if provider in VERIFICATION_PROVIDERS:
        return provider
    fallback = str(default or "turnstile").strip().lower()
    return fallback if fallback in VERIFICATION_PROVIDERS else "turnstile"


def verification_subproviders(
    provider: object,
    *,
    default: str = "turnstile",
) -> tuple[str, ...]:
    """Base challenge services the member must solve for a selected provider.

    Base providers map to themselves; the combined provider expands to both
    base services in the order the member is guided through them.
    """
    normalized = normalize_verification_provider(provider, default=default)
    if normalized == COMBINED_VERIFICATION_PROVIDER:
        return _BASE_VERIFICATION_PROVIDERS
    return (normalized,)


def verification_deadline_passed(
    deadline_at: datetime,
    *,
    now: datetime | None = None,
) -> bool:
    """True once the deadline plus CHALLENGE_SUBMIT_GRACE has elapsed."""
    current = now if now is not None else now_shanghai_naive()
    return deadline_at <= current - CHALLENGE_SUBMIT_GRACE


async def mark_group_banned(
    session: AsyncSession,
    group_id: int,
    user_id: int,
) -> _GroupBanState:
    warning = await session.scalar(
        select(UserWarning).where(
            UserWarning.group_id == group_id,
            UserWarning.user_id == user_id,
        )
    )
    if warning is None:
        session.add(
            UserWarning(
                group_id=group_id,
                user_id=user_id,
                count=0,
                is_banned=True,
            )
        )
        return None
    previous = (max(0, int(warning.count or 0)), bool(warning.is_banned))
    warning.is_banned = True
    return previous


async def mark_profile_screening_group_ban(
    session: AsyncSession,
    group_id: int,
    user_id: int,
    *,
    reason: str,
    target_display: str = "",
    target_username: str = "",
) -> _GroupBanState:
    """Persist a profile-screening ban only in the current group.

    Profile metadata is group-rule evidence, so a hit must not create a
    cross-group ``GlobalBan``.  Keep the local policy and its audit fact in the
    same transaction so join/message enforcement and admin unban remain
    recoverable through the existing ``UserWarning`` flow.
    """

    previous = await mark_group_banned(session, int(group_id), int(user_id))
    already_banned = bool(previous is not None and previous[1])
    await record_ban_event(
        session,
        group_id=int(group_id),
        target_user_id=int(user_id),
        target_display=target_display,
        target_username=target_username,
        action="ban",
        source="profile_screening",
        outcome="policy_updated" if already_banned else "policy_added",
        reason=reason,
        details={"scope": "group"},
    )
    return previous


async def rollback_group_ban(
    session: AsyncSession,
    group_id: int,
    user_id: int,
    previous: _GroupBanState,
) -> bool:
    """Undo our local-ban write only when no concurrent update replaced it."""
    if previous is None:
        result = await session.execute(
            delete(UserWarning).where(
                UserWarning.group_id == group_id,
                UserWarning.user_id == user_id,
                UserWarning.count == 0,
                UserWarning.is_banned.is_(True),
            )
        )
        return int(result.rowcount or 0) == 1

    previous_count, was_banned = previous
    if was_banned:
        return True
    result = await session.execute(
        update(UserWarning)
        .where(
            UserWarning.group_id == group_id,
            UserWarning.user_id == user_id,
            UserWarning.count == previous_count,
            UserWarning.is_banned.is_(True),
        )
        .values(is_banned=False)
    )
    return int(result.rowcount or 0) == 1


def verification_timeout_seconds_for_kind(
    settings: Settings,
    kind: str,
    group_settings: dict | None = None,
) -> int:
    """Challenge window for a verification kind, min-clamped to 60 seconds.

    Raid challenges honor the per-group raid_guard_challenge_timeout_seconds
    override when the caller can supply the group's settings dict; the other
    kinds only have global timeouts.
    """
    if kind == VERIFICATION_KIND_MODERATION:
        raw = settings.moderation.challenge_timeout_seconds
    elif kind == VERIFICATION_KIND_PATROL:
        raw = (
            getattr(settings, "patrol_challenge_timeout_seconds", 0)
            or settings.join_verification_timeout_seconds
        )
    elif kind == VERIFICATION_KIND_RAID:
        raw = 0
        if isinstance(group_settings, dict):
            override = group_settings.get("raid_guard_challenge_timeout_seconds")
            if not isinstance(override, bool):
                try:
                    raw = max(0, int(override))
                except (TypeError, ValueError):
                    raw = 0
        raw = (
            raw
            or getattr(settings, "raid_guard_challenge_timeout_seconds", 0)
            or settings.join_verification_timeout_seconds
        )
    else:
        raw = settings.join_verification_timeout_seconds
    return max(60, int(raw))


def verification_provider(
    settings: Settings,
    group_settings: dict | None = None,
) -> str:
    default = normalize_verification_provider(
        getattr(settings, "join_verification_provider", "turnstile")
    )
    if isinstance(group_settings, dict) and "join_verification_provider" in group_settings:
        return normalize_verification_provider(
            group_settings.get("join_verification_provider"),
            default=default,
        )
    return default


def verification_keys_for_provider(
    settings: Settings,
    provider: str,
) -> tuple[str, str]:
    """Site/secret pair for one base challenge service.

    The combined provider has no single key pair; callers handling it must
    iterate verification_subproviders() instead. An unknown value falls back
    to Turnstile, matching normalize_verification_provider.
    """
    if normalize_verification_provider(provider) == "hcaptcha":
        return (
            settings.join_verification_hcaptcha_site_key.strip(),
            settings.join_verification_hcaptcha_secret_key.strip(),
        )
    return (
        settings.join_verification_turnstile_site_key.strip(),
        settings.join_verification_turnstile_secret_key.strip(),
    )


def verification_keys(settings: Settings) -> tuple[str, str]:
    return verification_keys_for_provider(settings, verification_provider(settings))


def join_verification_policy(
    settings: Settings,
    group_settings: dict | None = None,
) -> tuple[bool, str]:
    enabled = bool(settings.join_verification_enabled)
    if isinstance(group_settings, dict) and "join_verification_enabled" in group_settings:
        raw_enabled = group_settings.get("join_verification_enabled")
        if isinstance(raw_enabled, str):
            normalized = raw_enabled.strip().lower()
            if normalized in {"1", "true", "yes", "on", "enable", "enabled"}:
                enabled = True
            elif normalized in {"0", "false", "no", "off", "disable", "disabled"}:
                enabled = False
        elif raw_enabled is not None:
            enabled = bool(raw_enabled)
    return enabled, verification_provider(settings, group_settings)


def _verification_config_fingerprint(
    settings: Settings,
    provider: str | None = None,
) -> tuple[str, ...]:
    selected_provider = normalize_verification_provider(
        provider,
        default=verification_provider(settings),
    )
    parts: list[str] = [selected_provider]
    for subprovider in verification_subproviders(selected_provider):
        parts.extend(verification_keys_for_provider(settings, subprovider))
    parts.append(settings.join_verification_public_base_url.strip().rstrip("/"))
    return tuple(parts)


def mark_turnstile_configuration_unavailable(
    settings: Settings,
    *,
    reason: str,
    provider: str | None = None,
) -> None:
    """Block one provider configuration until its credentials change.

    Blocks are stored per base service; a combined provider blocks each base
    service it expands to (callers that know which one failed should pass it).
    """
    selected_provider = normalize_verification_provider(
        provider,
        default=verification_provider(settings),
    )
    for subprovider in verification_subproviders(selected_provider):
        fingerprint = _verification_config_fingerprint(settings, subprovider)
        _BLOCKED_VERIFICATION_CONFIGS[(id(settings), subprovider)] = (
            settings,
            fingerprint,
            (reason or f"{subprovider} 配置不可用").strip(),
        )


def clear_turnstile_configuration_unavailable(
    settings: Settings,
    *,
    provider: str | None = None,
) -> None:
    """Clear a provider block after the same configuration verifies successfully."""
    selected_provider = normalize_verification_provider(
        provider,
        default=verification_provider(settings),
    )
    for subprovider in verification_subproviders(selected_provider):
        fingerprint = _verification_config_fingerprint(settings, subprovider)
        key = (id(settings), subprovider)
        blocked = _BLOCKED_VERIFICATION_CONFIGS.get(key)
        if blocked is not None and blocked[0] is settings and blocked[1] == fingerprint:
            _BLOCKED_VERIFICATION_CONFIGS.pop(key, None)


def turnstile_runtime_configuration_issue(
    settings: Settings,
    provider: str | None = None,
) -> str:
    """Return a provider's runtime block, clearing it after config edits.

    A combined provider reports the first blocked base service it expands to.
    """
    selected_provider = normalize_verification_provider(
        provider,
        default=verification_provider(settings),
    )
    for subprovider in verification_subproviders(selected_provider):
        fingerprint = _verification_config_fingerprint(settings, subprovider)
        key = (id(settings), subprovider)
        blocked = _BLOCKED_VERIFICATION_CONFIGS.get(key)
        if blocked is None or blocked[0] is not settings:
            continue
        if blocked[1] != fingerprint:
            _BLOCKED_VERIFICATION_CONFIGS.pop(key, None)
            continue
        return blocked[2]
    return ""

_FULL_RESTRICT = ChatPermissions(
    can_send_messages=False,
    can_send_audios=False,
    can_send_documents=False,
    can_send_photos=False,
    can_send_videos=False,
    can_send_video_notes=False,
    can_send_voice_notes=False,
    can_send_polls=False,
    can_send_other_messages=False,
    can_add_web_page_previews=False,
    can_react_to_messages=False,
    can_edit_tag=False,
    can_change_info=False,
    can_invite_users=False,
    can_pin_messages=False,
    can_manage_topics=False,
)
# Bot API: passing True for all permissions lifts the restriction entirely,
# returning the user to a normal member governed by chat default permissions.
_FULL_ALLOW = ChatPermissions(
    can_send_messages=True,
    can_send_audios=True,
    can_send_documents=True,
    can_send_photos=True,
    can_send_videos=True,
    can_send_video_notes=True,
    can_send_voice_notes=True,
    can_send_polls=True,
    can_send_other_messages=True,
    can_add_web_page_previews=True,
    can_react_to_messages=True,
    can_edit_tag=True,
    can_change_info=True,
    can_invite_users=True,
    can_pin_messages=True,
    can_manage_topics=True,
)


def turnstile_verification_configured(
    settings: Settings,
    provider: str | None = None,
) -> bool:
    """Return whether the selected challenge provider has complete config.

    The combined provider is only configured when every base service it
    expands to is configured and unblocked.
    """
    selected_provider = normalize_verification_provider(
        provider,
        default=verification_provider(settings),
    )
    if not settings.join_verification_public_base_url.strip():
        return False
    for subprovider in verification_subproviders(selected_provider):
        site_key, secret_key = verification_keys_for_provider(settings, subprovider)
        if (
            not site_key
            or not secret_key
            or site_key == secret_key
            or turnstile_runtime_configuration_issue(settings, subprovider)
        ):
            return False
    return True


def join_verification_ready(
    settings: Settings,
    group_settings: dict | None = None,
) -> bool:
    """Return whether new-member verification is enabled and configured."""
    enabled, provider = join_verification_policy(settings, group_settings)
    return bool(enabled and turnstile_verification_configured(settings, provider))


def moderation_challenge_ready(settings: Settings) -> bool:
    """Return whether low-confidence moderation challenges can be issued."""
    provider = verification_provider(settings)
    return bool(
        settings.moderation.enabled
        and turnstile_verification_configured(settings, provider)
    )


def verification_service_ready(
    settings: Settings,
    provider: str | None = None,
) -> bool:
    """The shared service also drains pending records after toggles are off."""
    return turnstile_verification_configured(settings, provider)


def build_mini_app_url(
    settings: Settings,
    provider: str | None = None,
    verification_id: int | None = None,
) -> str:
    base = settings.join_verification_public_base_url.strip().rstrip("/")
    url = f"{base}/verify"
    query: dict[str, str] = {}
    has_verification_id = verification_id is not None and int(verification_id) > 0
    if (
        provider is not None
        and (
            has_verification_id
            or normalize_verification_provider(provider)
            != verification_provider(settings)
        )
    ):
        query["provider"] = normalize_verification_provider(provider)
    if has_verification_id:
        query["verification_id"] = str(int(verification_id))
    if not query:
        return url
    return f"{url}?{urlencode(query)}"


def build_private_deep_link(
    bot_username: str,
    group_id: int | None = None,
) -> str:
    username = (bot_username or "").strip().lstrip("@")
    payload = START_VERIFY_PAYLOAD
    if group_id is not None:
        group_id = int(group_id)
        sign = "n" if group_id < 0 else "p"
        payload = f"{START_VERIFY_PAYLOAD}_{sign}{abs(group_id)}"
    return f"https://t.me/{username}?start={payload}"


def parse_private_verify_group_id(payload: str) -> int | None:
    normalized = str(payload or "").strip()
    prefix = f"{START_VERIFY_PAYLOAD}_"
    if not normalized.startswith(prefix):
        return None
    encoded = normalized[len(prefix) :]
    if len(encoded) < 2 or encoded[0] not in {"n", "p"} or not encoded[1:].isdigit():
        return None
    group_id = int(encoded[1:])
    return -group_id if encoded[0] == "n" else group_id


def _format_timeout(timeout_seconds: int) -> str:
    seconds = max(1, int(timeout_seconds))
    if seconds % 60 == 0:
        return f"<b>{seconds // 60} 分钟</b>"
    return f"<b>{seconds} 秒</b>"


# Format/control characters are stripped from a name before it is shown.
# Even hidden inside a spoiler, a U+202E RLO reorders the rest of the notice
# line (bidi is a paragraph property, unbounded by the entity); stripping also
# keeps the id fallback meaningful for an otherwise-blank name.
_HIDDEN_NAME_CATEGORIES = frozenset({"Cf", "Cc", "Cs", "Co", "Cn"})
# Rendered blank by chat clients but not flagged invisible by Unicode category.
_BLANK_NAME_CHARS = frozenset("ᅠㅤﾠ⠀")


def _sanitize_display_name(display_name: str) -> str:
    return "".join(
        ch
        for ch in (display_name or "")
        if unicodedata.category(ch) not in _HIDDEN_NAME_CATEGORIES
        and ch not in _BLANK_NAME_CHARS
    ).strip()


def spoiler_display_name(display_name: str, user_id: int) -> str:
    """Hide an unverified member's display name behind a Telegram spoiler.

    Spam accounts carry the ad in the display name itself, so a group message
    shown during the verification window blurs it behind a tap-to-reveal
    spoiler — no passive exposure — while admins can still uncover the real
    name and notices keep the numeric id visible. Returns ready-to-embed HTML;
    callers must not escape it again. Verified outcomes and member-visible
    moderation challenges show the real name.
    """
    label = _sanitize_display_name(display_name)
    if not label:
        return html.escape(str(user_id))
    return f"<tg-spoiler>{html.escape(label)}</tg-spoiler>"


def build_profile_screening_ban_notice(
    *,
    user_id: int,
    display_name: str,
    reason: str,
) -> str:
    """Render the shared group-local profile-screening outcome notice."""

    shown = spoiler_display_name(display_name, int(user_id))
    return render_summary_notice(
        "成员资料审核 · 已处理",
        [
            card_field(
                "处理结果",
                f"已在当前群封禁成员 <b>{shown}</b>（ID: <code>{int(user_id)}</code>）",
            ),
        ],
        emphasis="如需解封，请管理员使用 <code>/unban</code> 命令。",
        details=[card_field("原因", html.escape(reason or "资料命中群规"))],
    )


_VERIFICATION_NOTICE_LABELS = {
    VERIFICATION_KIND_JOIN: "入群验证",
    VERIFICATION_KIND_MODERATION: "消息审查验证",
    VERIFICATION_KIND_PATROL: "资料巡检质询",
    VERIFICATION_KIND_RAID: "爆破防护质询",
}


def build_verification_progress_text(
    *,
    kind: str,
    status: str,
    completed: object | None = None,
    current: object | None = None,
    next_step: object | None = None,
    action: object | None = None,
    details: object | None = None,
) -> str:
    """Render a verification state with the shared flow-progress layout.

    Inputs other than ``kind`` and ``status`` are already-safe Telegram HTML.
    Keeping this wrapper here gives group prompts, private challenges, and
    terminal outcomes one stable title vocabulary without coupling callers to
    individual verification-kind labels.
    """
    label = _VERIFICATION_NOTICE_LABELS.get(str(kind or ""), "真人验证")
    return render_progress_notice(
        f"{label} · {status}",
        completed=completed,
        current=current,
        next_step=next_step,
        action=action,
        details=details,
    )


def build_group_prompt_text(
    *,
    user_id: int,
    display_name: str,
    timeout_seconds: int,
) -> str:
    shown = spoiler_display_name(display_name, user_id)
    return build_verification_progress_text(
        kind=VERIFICATION_KIND_JOIN,
        status="待完成",
        completed="已加入群聊",
        current="完成人机验证",
        next_step="恢复发言权限",
        action=(
            f'<a href="tg://user?id={user_id}">{shown}</a>，请在 '
            f"{_format_timeout(timeout_seconds)} 内点击下方「开始验证」。"
        ),
        details=[
            "验证通过后会自动恢复发言权限。",
            "超时将被移出群聊，可重新加入后再次验证。",
        ],
    )


def build_verification_callback_data(action: str, user_id: int) -> str:
    normalized_action = str(action or "").strip().lower()
    if normalized_action not in VERIFICATION_CALLBACK_ACTIONS:
        raise ValueError(f"unsupported verification callback action: {action}")
    return f"{VERIFICATION_CALLBACK_PREFIX}:{normalized_action}:{int(user_id)}"


def parse_verification_callback_data(value: str) -> tuple[str, int] | None:
    parts = str(value or "").split(":")
    if len(parts) != 3 or parts[0] != VERIFICATION_CALLBACK_PREFIX:
        return None
    action = parts[1].strip().lower()
    if action not in VERIFICATION_CALLBACK_ACTIONS:
        return None
    try:
        user_id = int(parts[2])
    except (TypeError, ValueError):
        return None
    return (action, user_id) if user_id > 0 else None


def build_group_prompt_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="开始验证",
                    callback_data=build_verification_callback_data(
                        VERIFICATION_CALLBACK_START,
                        user_id,
                    ),
                )
            ],
            [
                InlineKeyboardButton(
                    text="管理员通过",
                    callback_data=build_verification_callback_data(
                        VERIFICATION_CALLBACK_APPROVE,
                        user_id,
                    ),
                ),
                InlineKeyboardButton(
                    text="管理员拒绝",
                    callback_data=build_verification_callback_data(
                        VERIFICATION_CALLBACK_REJECT,
                        user_id,
                    ),
                ),
            ],
        ]
    )


def build_moderation_prompt_text(
    *,
    user_id: int,
    display_name: str,
    reason: str,
    timeout_seconds: int,
) -> str:
    shown = html.escape((display_name or "").strip() or str(user_id))
    safe_reason = html.escape((reason or "疑似命中群规").strip())
    return build_verification_progress_text(
        kind=VERIFICATION_KIND_MODERATION,
        status="待完成",
        completed="已暂停发言",
        current="完成人机验证",
        next_step="恢复发言权限",
        action=(
            f'<a href="tg://user?id={user_id}">{shown}</a>，请在 '
            f"{_format_timeout(timeout_seconds)} 内点击下方「开始验证」。"
        ),
        details=[
            card_field("待核验原因", safe_reason),
            "验证通过后会自动恢复发言权限；超时将被封禁。",
        ],
    )


def build_private_challenge_text(
    *,
    deadline_at: datetime,
    kind: str = VERIFICATION_KIND_JOIN,
    reason: str = "",
) -> str:
    deadline = deadline_at.strftime("%H:%M:%S")
    details: list[str] = []
    completed = "已加入群聊"
    if kind == VERIFICATION_KIND_MODERATION:
        completed = "已暂停发言"
        safe_reason = html.escape((reason or "疑似命中群规").strip())
        details = [card_field("待核验原因", safe_reason), "超时将被封禁。"]
    elif kind == VERIFICATION_KIND_PATROL:
        completed = "已暂停发言"
        safe_reason = html.escape((reason or "资料疑似命中群规").strip())
        details = [
            card_field("待核验原因", safe_reason),
            "超时将被移出群聊，之后可以重新加入。",
        ]
    elif kind == VERIFICATION_KIND_RAID:
        completed = "已暂停发言"
        safe_reason = html.escape((reason or "群组正遭遇批量加入").strip())
        details = [
            card_field("待核验原因", safe_reason),
            "超时将被移出群聊，之后可以重新加入。",
        ]
    else:
        details = ["超时将被移出群聊，之后可以重新加入。"]
    return build_verification_progress_text(
        kind=kind,
        status="待完成",
        completed=completed,
        current="完成人机验证",
        next_step="恢复群内发言权限",
        action=f"请在今天 {deadline} 前点击下方「开始验证」。",
        details=details,
    )


# Private-chat challenge entries are rewritten once their record reaches a
# terminal state so a stale WebApp button cannot keep reopening the challenge.
PRIVATE_CHALLENGE_SUPERSEDED_TEXT = build_verification_progress_text(
    kind="",
    status="已更新",
    current="请使用最新的验证入口",
)
PRIVATE_CHALLENGE_CLOSED_TEXT = build_verification_progress_text(
    kind="",
    status="已结束",
    current="本次验证流程已结束，无需再次验证",
)


def build_private_challenge_keyboard(
    settings: Settings,
    provider: str | None = None,
    verification_id: int | None = None,
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="开始验证",
                    web_app=WebAppInfo(
                        url=build_mini_app_url(
                            settings,
                            provider,
                            verification_id,
                        )
                    ),
                )
            ]
        ]
    )


async def get_join_verification(
    session: AsyncSession, group_id: int, user_id: int
) -> JoinVerification | None:
    # populate_existing: the sqlite upsert below writes past the identity map,
    # so a row loaded earlier in this session must be refreshed from the DB.
    stmt = (
        select(JoinVerification)
        .where(
            JoinVerification.group_id == group_id,
            JoinVerification.user_id == user_id,
        )
        .execution_options(populate_existing=True)
    )
    no_autoflush = getattr(session, "no_autoflush", nullcontext())
    with no_autoflush:
        result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_pending_verification_for_user(
    session: AsyncSession, user_id: int
) -> JoinVerification | None:
    stmt = (
        select(JoinVerification)
        .where(
            JoinVerification.user_id == user_id,
            JoinVerification.status == VERIFICATION_STATUS_PENDING,
        )
        .order_by(JoinVerification.deadline_at.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )
    with session.no_autoflush:
        result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_sole_pending_verification_for_user(
    session: AsyncSession, user_id: int
) -> JoinVerification | None:
    """The user's pending record, but only when it is unambiguous.

    Used to recover a submission whose page pinned a stale verification id:
    with records pending in several groups there is no way to tell which one
    the page belonged to, so recovery must not guess.
    """
    stmt = (
        select(JoinVerification)
        .where(
            JoinVerification.user_id == user_id,
            JoinVerification.status == VERIFICATION_STATUS_PENDING,
        )
        .limit(2)
        .execution_options(populate_existing=True)
    )
    with session.no_autoflush:
        result = await session.execute(stmt)
    rows = list(result.scalars().all())
    return rows[0] if len(rows) == 1 else None


async def get_pending_verification_by_id_for_user(
    session: AsyncSession,
    verification_id: int,
    user_id: int,
) -> JoinVerification | None:
    stmt = (
        select(JoinVerification)
        .where(
            JoinVerification.id == int(verification_id),
            JoinVerification.user_id == int(user_id),
            JoinVerification.status == VERIFICATION_STATUS_PENDING,
        )
        .execution_options(populate_existing=True)
    )
    with session.no_autoflush:
        result = await session.execute(stmt)
    return result.scalar_one_or_none()


def _prepared_snapshot(row: JoinVerification) -> PreparedVerification:
    lease_until = getattr(row, "lease_until", None)
    if lease_until is None:
        raise ValueError("preparing verification has no lease")
    return PreparedVerification(
        verification_id=int(row.id),
        group_id=int(row.group_id),
        user_id=int(row.user_id),
        kind=str(row.kind),
        lease_until=lease_until,
        prompt_message_id=int(row.prompt_message_id or 0),
    )


async def prepare_join_verification(
    session: AsyncSession,
    *,
    group_id: int,
    user_id: int,
    deadline_at: datetime,
    kind: str = VERIFICATION_KIND_JOIN,
    reason: str = "",
    display_name: str = "",
    prompt_message_id: int = 0,
    provider: str = "turnstile",
    ban_on_timeout: bool = False,
    lease_until: datetime | None = None,
) -> PreparedVerification | None:
    """Persist a short preparation lease before muting or posting a prompt.

    A worker crash after this commit leaves a durable record that the sweeper
    can safely unmute and remove.  Existing records of another kind are never
    overwritten. Duplicate join prompts refresh their existing pending row via
    a separate generation CAS instead of converting it to preparation state.
    """
    if kind not in VERIFICATION_KINDS:
        raise ValueError(f"unsupported verification kind: {kind}")
    selected_provider = normalize_verification_provider(provider)
    preparing_lease = lease_until or (
        now_shanghai_naive() + timedelta(seconds=PREPARING_LEASE_SECONDS)
    )
    values = {
        "kind": kind,
        "provider": selected_provider,
        "reason": (reason or "")[:500],
        "ban_on_timeout": bool(ban_on_timeout),
        "display_name": (display_name or "")[:255],
        "prompt_message_id": int(prompt_message_id or 0),
        "deadline_at": deadline_at,
        "status": VERIFICATION_STATUS_PREPARING,
        "lease_until": preparing_lease,
    }
    await session.flush()
    dialect = getattr(getattr(session, "bind", None), "dialect", None)
    if getattr(dialect, "name", "") == "sqlite":
        stmt = sqlite_insert(JoinVerification).values(
            group_id=group_id,
            user_id=user_id,
            **values,
        )
        stmt = stmt.on_conflict_do_nothing(
            index_elements=[JoinVerification.group_id, JoinVerification.user_id]
        )
        result = await session.execute(stmt)
        if int(result.rowcount or 0) != 1:
            return None
    else:
        row = await get_join_verification(session, group_id, user_id)
        if row is None:
            try:
                async with session.begin_nested():
                    session.add(
                        JoinVerification(
                            group_id=group_id,
                            user_id=user_id,
                            **values,
                        )
                    )
                    await session.flush()
            except IntegrityError:
                return None
        else:
            return None

    row = await get_join_verification(session, group_id, user_id)
    if (
        row is None
        or str(row.status or "") != VERIFICATION_STATUS_PREPARING
        or row.lease_until != preparing_lease
    ):
        return None
    return _prepared_snapshot(row)


async def activate_prepared_join_verification(
    session: AsyncSession,
    *,
    prepared: PreparedVerification,
    prompt_message_id: int,
    deadline_at: datetime | None = None,
    now: datetime | None = None,
) -> bool:
    """Atomically turn this worker's unexpired preparation into pending."""
    values: dict[str, object] = {
        "status": VERIFICATION_STATUS_PENDING,
        "lease_until": None,
        "prompt_message_id": int(prompt_message_id or 0),
    }
    if deadline_at is not None:
        values["deadline_at"] = deadline_at
    current = now or now_shanghai_naive()
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.id == prepared.verification_id,
            JoinVerification.group_id == prepared.group_id,
            JoinVerification.user_id == prepared.user_id,
            JoinVerification.kind == prepared.kind,
            JoinVerification.status == VERIFICATION_STATUS_PREPARING,
            JoinVerification.lease_until == prepared.lease_until,
            JoinVerification.lease_until.is_not(None),
            JoinVerification.lease_until > current,
        )
        .values(**values)
    )
    return bool(result.rowcount)


async def commit_prepared_join_verification(
    session: AsyncSession,
    *,
    prepared: PreparedVerification,
    prompt_message_id: int,
    deadline_at: datetime | None = None,
) -> bool:
    """Activate and commit as one cancellation-shieldable unit."""
    activated = await activate_prepared_join_verification(
        session,
        prepared=prepared,
        prompt_message_id=prompt_message_id,
        deadline_at=deadline_at,
    )
    if not activated:
        await session.rollback()
        return False
    await session.commit()
    return True


async def delete_prepared_join_verification(
    session: AsyncSession,
    *,
    prepared: PreparedVerification,
) -> bool:
    """Delete only the exact preparation lease owned by this worker."""
    result = await session.execute(
        delete(JoinVerification).where(
            JoinVerification.id == prepared.verification_id,
            JoinVerification.status == VERIFICATION_STATUS_PREPARING,
            JoinVerification.lease_until == prepared.lease_until,
        )
    )
    return bool(result.rowcount)


async def lease_prepared_verification_release(
    session: AsyncSession,
    *,
    prepared: PreparedVerification,
    lease_until: datetime,
    prompt_message_id: int = 0,
) -> bool:
    """CAS one owned preparation into durable permission-recovery work."""
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.id == prepared.verification_id,
            JoinVerification.status == VERIFICATION_STATUS_PREPARING,
            JoinVerification.lease_until == prepared.lease_until,
        )
        .values(
            status=VERIFICATION_STATUS_RELEASING,
            lease_until=lease_until,
            prompt_message_id=int(
                prompt_message_id or prepared.prompt_message_id or 0
            ),
        )
    )
    return bool(result.rowcount)


async def renew_prepared_join_verification(
    session: AsyncSession,
    *,
    prepared: PreparedVerification,
    lease_until: datetime | None = None,
) -> PreparedVerification | None:
    """Heartbeat an exact preparation lease before the next Telegram call."""
    renewed_until = lease_until or (
        now_shanghai_naive() + timedelta(seconds=PREPARING_LEASE_SECONDS)
    )
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.id == prepared.verification_id,
            JoinVerification.status == VERIFICATION_STATUS_PREPARING,
            JoinVerification.lease_until == prepared.lease_until,
        )
        .values(lease_until=renewed_until)
    )
    if not result.rowcount:
        return None
    return PreparedVerification(
        verification_id=prepared.verification_id,
        group_id=prepared.group_id,
        user_id=prepared.user_id,
        kind=prepared.kind,
        lease_until=renewed_until,
        prompt_message_id=prepared.prompt_message_id,
    )


async def abort_prepared_join_verification(
    bot: Bot,
    session: AsyncSession,
    *,
    prepared: PreparedVerification,
    prompt_message_id: int = 0,
    restore_permissions: bool = True,
) -> bool:
    """Compensate a failed/cancelled preparation without deleting newer work."""
    if not restore_permissions:
        deleted = await delete_prepared_join_verification(session, prepared=prepared)
        if not deleted:
            await session.rollback()
            return False
        await session.commit()
    else:
        recovery_lease = now_shanghai_naive() + timedelta(
            seconds=TERMINAL_LEASE_SECONDS
        )
        leased = await lease_prepared_verification_release(
            session,
            prepared=prepared,
            lease_until=recovery_lease,
            prompt_message_id=prompt_message_id,
        )
        if not leased:
            # Never restore first: a concurrent activation may now own the
            # challenge. Losing this CAS means this worker must not change the
            # member's permissions.
            await session.rollback()
            return False
        await session.commit()
        restored = await restore_member_permissions(
            bot,
            prepared.group_id,
            prepared.user_id,
        )
        if not restored:
            # Leave the releasing lease for restart/sweeper recovery.
            return False
        completed = await complete_leased_join_verification(
            session,
            verification_id=prepared.verification_id,
            lease_until=recovery_lease,
            status=VERIFICATION_STATUS_RELEASING,
        )
        if not completed:
            await session.rollback()
            return False
        await session.commit()

    stale_prompts = {
        int(message_id)
        for message_id in (prompt_message_id, prepared.prompt_message_id)
        if int(message_id or 0) > 0
    }
    for stale_prompt in stale_prompts:
        await delete_verification_prompt(bot, prepared.group_id, stale_prompt)
    return True


async def shield_abort_prepared_join_verification(
    bot: Bot,
    session: AsyncSession,
    *,
    prepared: PreparedVerification,
    prompt_message_id: int = 0,
    restore_permissions: bool = True,
) -> bool:
    """Run preparation compensation to completion while propagating cancellation."""
    task = asyncio.create_task(
        abort_prepared_join_verification(
            bot,
            session,
            prepared=prepared,
            prompt_message_id=prompt_message_id,
            restore_permissions=restore_permissions,
        ),
        name=f"verification-abort:{prepared.group_id}:{prepared.user_id}",
    )
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        # A second shutdown cancellation must not detach a task that still uses
        # the caller's AsyncSession. Drain the shielded compensation first, then
        # propagate cancellation to the caller.
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
        try:
            task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception(
                "verification abort failed while cancellation was pending | "
                "group=%s user=%s",
                prepared.group_id,
                prepared.user_id,
            )
        raise


async def upsert_join_verification(
    session: AsyncSession,
    *,
    group_id: int,
    user_id: int,
    deadline_at: datetime,
    kind: str = VERIFICATION_KIND_JOIN,
    reason: str = "",
    display_name: str = "",
    prompt_message_id: int = 0,
    provider: str = "turnstile",
    ban_on_timeout: bool = False,
) -> None:
    """Create or replace the pending verification for (group, user).

    A rejoin while a stale record exists must issue a fresh deadline, so this
    always resets every mutable field.
    """
    if kind not in VERIFICATION_KINDS:
        raise ValueError(f"unsupported verification kind: {kind}")
    selected_provider = normalize_verification_provider(provider)
    await session.flush()
    values = {
        "kind": kind,
        "provider": selected_provider,
        "reason": (reason or "")[:500],
        "ban_on_timeout": bool(ban_on_timeout),
        "display_name": (display_name or "")[:255],
        "prompt_message_id": prompt_message_id,
        "deadline_at": deadline_at,
        "status": "pending",
        "lease_until": None,
    }
    dialect = getattr(getattr(session, "bind", None), "dialect", None)
    if getattr(dialect, "name", "") == "sqlite":
        stmt = sqlite_insert(JoinVerification).values(
            group_id=group_id,
            user_id=user_id,
            **values,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[JoinVerification.group_id, JoinVerification.user_id],
            set_=values,
            where=JoinVerification.status == "pending",
        )
        await session.execute(stmt)
        return

    row = await get_join_verification(session, group_id, user_id)
    if row is None:
        try:
            async with session.begin_nested():
                session.add(
                    JoinVerification(group_id=group_id, user_id=user_id, **values)
                )
                await session.flush()
            return
        except IntegrityError:
            row = await get_join_verification(session, group_id, user_id)
            if row is None:
                raise
    if str(getattr(row, "status", "pending") or "pending") != "pending":
        return
    for key, value in values.items():
        setattr(row, key, value)


async def refresh_pending_join_verification(
    session: AsyncSession,
    *,
    verification_id: int,
    deadline_at: datetime,
    kind: str,
    new_deadline_at: datetime,
    prompt_message_id: int,
    provider: str,
    display_name: str,
) -> bool:
    """Refresh a duplicate join prompt without discarding the old work item.

    The previous pending row remains authoritative until this exact-generation
    CAS commits. Prompt/restrict failures therefore keep the old challenge and
    its recovery state instead of deleting it or leaving its mute orphaned.
    """
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.id == int(verification_id),
            JoinVerification.deadline_at == deadline_at,
            JoinVerification.kind == kind,
            JoinVerification.status == VERIFICATION_STATUS_PENDING,
        )
        .values(
            deadline_at=new_deadline_at,
            prompt_message_id=int(prompt_message_id or 0),
            provider=normalize_verification_provider(provider),
            display_name=(display_name or "")[:255],
            lease_until=None,
        )
    )
    return bool(result.rowcount)


async def delete_join_verification(
    session: AsyncSession, group_id: int, user_id: int
) -> bool:
    await session.flush()
    result = await session.execute(
        delete(JoinVerification).where(
            JoinVerification.group_id == group_id,
            JoinVerification.user_id == user_id,
        )
    )
    return bool(result.rowcount)


async def delete_join_verifications_for_user(
    session: AsyncSession, user_id: int
) -> int:
    """Drop every pending verification for a user across all groups
    (used by /ban and /unban, which operate on the global registry)."""
    await session.flush()
    result = await session.execute(
        delete(JoinVerification).where(JoinVerification.user_id == user_id)
    )
    return int(result.rowcount or 0)


async def join_verification_prompts_for_user(
    session: AsyncSession,
    user_id: int,
) -> tuple[tuple[int, int], ...]:
    """Snapshot visible prompts before a bulk terminal delete.

    Global ban/unban paths delete several verification records at once. The
    Telegram messages are separate side effects, so callers retain these ids,
    commit the database transition, then remove every stale keyboard.
    """
    await session.flush()
    rows = (
        await session.execute(
            select(
                JoinVerification.group_id,
                JoinVerification.prompt_message_id,
            ).where(JoinVerification.user_id == int(user_id))
        )
    ).all()
    return tuple(
        (int(group_id), int(message_id))
        for group_id, message_id in rows
        if int(message_id or 0) > 0
    )


async def lease_join_verification_for_unban(
    session: AsyncSession,
    group_id: int,
    user_id: int,
    *,
    now: datetime | None = None,
    manual_unban: bool = True,
) -> UnbanRecovery | None:
    """Persist cancellation before a manual group unban touches Telegram."""

    current = now or now_shanghai_naive()
    if manual_unban:
        # Local import avoids a module cycle: vote_ban itself uses the recovery
        # helpers below.  The status transition shares this exact transaction so
        # an in-flight vote worker cannot publish an older ban after the unban.
        from bot.services.vote_ban import cancel_vote_bans_for_manual_unban

        await cancel_vote_bans_for_manual_unban(
            session,
            target_user_id=int(user_id),
            group_ids=(int(group_id),),
        )
    # Every enforcing heartbeat is capped at TERMINAL_LEASE_SECONDS and the
    # Telegram ban call is bounded.  This fixed barrier outlives both even when
    # the stale worker refreshed immediately before this atomic cancellation.
    recovery_at = current + timedelta(
        seconds=TERMINAL_LEASE_SECONDS + UNBAN_RECOVERY_GRACE_SECONDS
    )
    values = {
        "group_id": int(group_id),
        "user_id": int(user_id),
        "kind": VERIFICATION_KIND_MODERATION,
        "provider": "turnstile",
        "reason": "管理员解封恢复工单",
        "display_name": "",
        "prompt_message_id": 0,
        "deadline_at": current,
        "status": VERIFICATION_STATUS_UNBANNING,
        "lease_until": recovery_at,
    }
    dialect = getattr(getattr(session, "bind", None), "dialect", None)
    if getattr(dialect, "name", "") == "sqlite":
        await session.execute(
            sqlite_insert(JoinVerification)
            .values(**values)
            .on_conflict_do_nothing(
                index_elements=[JoinVerification.group_id, JoinVerification.user_id]
            )
        )
    else:
        existing = await get_join_verification(session, int(group_id), int(user_id))
        if existing is None:
            try:
                async with session.begin_nested():
                    session.add(JoinVerification(**values))
                    await session.flush()
            except IntegrityError:
                pass
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.group_id == int(group_id),
            JoinVerification.user_id == int(user_id),
        )
        .values(
            status=VERIFICATION_STATUS_UNBANNING,
            lease_until=recovery_at,
        )
    )
    if not result.rowcount:
        return None
    row = await get_join_verification(session, int(group_id), int(user_id))
    if (
        row is None
        or str(row.status or "") != VERIFICATION_STATUS_UNBANNING
        or row.lease_until != recovery_at
    ):
        return None
    return UnbanRecovery(
        verification_id=int(row.id),
        group_id=int(row.group_id),
        user_id=int(row.user_id),
        lease_until=recovery_at,
        prompt_message_id=int(row.prompt_message_id or 0),
        private_message_id=int(getattr(row, "private_message_id", 0) or 0),
    )


async def lease_join_verifications_for_user_unban(
    session: AsyncSession,
    user_id: int,
    *,
    group_ids: Iterable[int] = (),
    now: datetime | None = None,
    manual_unban: bool = True,
) -> tuple[UnbanRecovery, ...]:
    """Persist per-group recovery journals before a global unban commit."""

    current = now or now_shanghai_naive()
    selected_group_ids = tuple(
        dict.fromkeys(int(value) for value in group_ids)
    )
    if manual_unban:
        from bot.services.vote_ban import cancel_vote_bans_for_manual_unban

        await cancel_vote_bans_for_manual_unban(
            session,
            target_user_id=int(user_id),
            # A vote may belong to a group de-authorized after the poll opened.
            # Global unban still invalidates that stale enforcement intent even
            # though Telegram fan-out is limited to currently authorized groups.
            group_ids=None,
        )
    if not selected_group_ids:
        return ()
    recovery_at = current + timedelta(
        seconds=TERMINAL_LEASE_SECONDS + UNBAN_RECOVERY_GRACE_SECONDS
    )
    for group_id in selected_group_ids:
        await lease_join_verification_for_unban(
            session,
            group_id,
            int(user_id),
            now=current,
            # The bulk cancellation above already covered every selected group.
            manual_unban=False,
        )
    await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.user_id == int(user_id),
            JoinVerification.group_id.in_(selected_group_ids),
        )
        .values(
            status=VERIFICATION_STATUS_UNBANNING,
            lease_until=recovery_at,
        )
    )
    rows = list(
        (
            await session.execute(
                select(JoinVerification)
                .where(
                    JoinVerification.user_id == int(user_id),
                    JoinVerification.group_id.in_(selected_group_ids),
                    JoinVerification.status == VERIFICATION_STATUS_UNBANNING,
                    JoinVerification.lease_until == recovery_at,
                )
                .order_by(JoinVerification.id)
                .execution_options(populate_existing=True)
            )
        )
        .scalars()
        .all()
    )
    return tuple(
        UnbanRecovery(
            verification_id=int(row.id),
            group_id=int(row.group_id),
            user_id=int(row.user_id),
            lease_until=recovery_at,
            prompt_message_id=int(row.prompt_message_id or 0),
            private_message_id=int(getattr(row, "private_message_id", 0) or 0),
        )
        for row in rows
    )


async def claim_join_verification(
    session: AsyncSession,
    *,
    verification_id: int,
    deadline_at: datetime,
    kind: str,
    now: datetime,
    expired: bool,
    lease_until: datetime | None = None,
    target_status: str = VERIFICATION_STATUS_ENFORCING,
) -> bool:
    """Lease an unchanged pending record for one crash-safe terminal action.

    ``enforcing`` means the recovery worker must kick/ban; ``releasing`` means
    it must restore permissions.  The row remains durable until the Telegram
    side effect succeeds and :func:`complete_leased_join_verification` performs
    an exact lease CAS delete.

    The deadline is enforced with CHALLENGE_SUBMIT_GRACE: a pass may still be
    claimed until deadline+grace, and a timeout only after it. The two
    conditions stay complementary, so exactly one side can win at any instant.
    """
    if target_status not in {
        VERIFICATION_STATUS_ENFORCING,
        VERIFICATION_STATUS_RELEASING,
        VERIFICATION_STATUS_UNBANNING,
    }:
        raise ValueError(f"unsupported terminal verification status: {target_status}")
    await session.flush()
    cutoff = now - CHALLENGE_SUBMIT_GRACE
    deadline_condition = (
        JoinVerification.deadline_at <= cutoff
        if expired
        else JoinVerification.deadline_at > cutoff
    )
    terminal_lease = lease_until or (
        now + timedelta(seconds=TERMINAL_LEASE_SECONDS)
    )
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.id == verification_id,
            JoinVerification.deadline_at == deadline_at,
            JoinVerification.kind == kind,
            JoinVerification.status == VERIFICATION_STATUS_PENDING,
            deadline_condition,
        )
        .values(status=target_status, lease_until=terminal_lease)
    )
    return bool(result.rowcount)


async def lease_expired_join_verification(
    session: AsyncSession,
    *,
    record: JoinVerification,
    now: datetime,
    lease_until: datetime,
    target_status: str = VERIFICATION_STATUS_ENFORCING,
) -> bool:
    """Atomically lease one expired record for crash-safe terminal recovery."""

    if target_status not in {
        VERIFICATION_STATUS_ENFORCING,
        VERIFICATION_STATUS_RELEASING,
        VERIFICATION_STATUS_UNBANNING,
    }:
        raise ValueError(f"unsupported terminal verification status: {target_status}")
    await session.flush()
    status = str(
        getattr(record, "status", VERIFICATION_STATUS_PENDING)
        or VERIFICATION_STATUS_PENDING
    )
    conditions = [
        JoinVerification.id == int(record.id),
        JoinVerification.deadline_at == record.deadline_at,
        JoinVerification.kind == record.kind,
    ]
    if status in {
        VERIFICATION_STATUS_ENFORCING,
        VERIFICATION_STATUS_RELEASING,
        VERIFICATION_STATUS_UNBANNING,
    }:
        expected_lease = getattr(record, "lease_until", None)
        conditions.extend(
            [
                JoinVerification.status == status,
                JoinVerification.lease_until == expected_lease,
                JoinVerification.lease_until.is_not(None),
                JoinVerification.lease_until <= now,
            ]
        )
    else:
        conditions.extend(
            [
                JoinVerification.status == VERIFICATION_STATUS_PENDING,
                JoinVerification.deadline_at <= now - CHALLENGE_SUBMIT_GRACE,
            ]
        )
    result = await session.execute(
        update(JoinVerification)
        .where(*conditions)
        .values(status=target_status, lease_until=lease_until)
    )
    if not result.rowcount:
        return False
    record.status = target_status
    record.lease_until = lease_until
    return True


async def complete_leased_join_verification(
    session: AsyncSession,
    *,
    verification_id: int,
    lease_until: datetime,
    status: str = VERIFICATION_STATUS_ENFORCING,
) -> bool:
    """Delete a record only if this worker still owns its enforcement lease."""

    if status not in {
        VERIFICATION_STATUS_ENFORCING,
        VERIFICATION_STATUS_RELEASING,
        VERIFICATION_STATUS_UNBANNING,
    }:
        raise ValueError(f"unsupported terminal verification status: {status}")
    result = await session.execute(
        delete(JoinVerification).where(
            JoinVerification.id == int(verification_id),
            JoinVerification.status == status,
            JoinVerification.lease_until == lease_until,
        )
    )
    return bool(result.rowcount)


async def release_join_verification_lease(
    session: AsyncSession,
    *,
    verification_id: int,
    lease_until: datetime,
    retry_at: datetime,
    status: str = VERIFICATION_STATUS_ENFORCING,
) -> bool:
    """Return a failed enforcement attempt to the pending queue."""

    if status not in {
        VERIFICATION_STATUS_ENFORCING,
        VERIFICATION_STATUS_RELEASING,
        VERIFICATION_STATUS_UNBANNING,
    }:
        raise ValueError(f"unsupported terminal verification status: {status}")
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.id == int(verification_id),
            JoinVerification.status == status,
            JoinVerification.lease_until == lease_until,
        )
        .values(
            status=VERIFICATION_STATUS_PENDING,
            lease_until=None,
            deadline_at=retry_at,
        )
    )
    return bool(result.rowcount)


async def renew_join_verification_lease(
    session: AsyncSession,
    *,
    verification_id: int,
    lease_until: datetime,
    new_lease_until: datetime,
    status: str,
) -> bool:
    """CAS-renew one terminal lease without changing its recovery intent."""
    if status not in {
        VERIFICATION_STATUS_ENFORCING,
        VERIFICATION_STATUS_RELEASING,
        VERIFICATION_STATUS_UNBANNING,
    }:
        raise ValueError(f"unsupported terminal verification status: {status}")
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.id == int(verification_id),
            JoinVerification.status == status,
            JoinVerification.lease_until == lease_until,
        )
        .values(lease_until=new_lease_until)
    )
    return bool(result.rowcount)


async def join_verification_lease_is_current(
    session: AsyncSession,
    *,
    verification_id: int,
    lease_until: datetime,
    status: str,
) -> bool:
    """Return whether one exact terminal generation still owns side effects.

    Manual unban converts the row to ``unbanning`` (or deletes it after the
    recovery journal completes).  Long-running raid/sweeper workers must check
    this exact generation immediately before a Telegram mutation instead of
    acting on the snapshot they claimed seconds earlier.
    """

    if status not in {
        VERIFICATION_STATUS_ENFORCING,
        VERIFICATION_STATUS_RELEASING,
        VERIFICATION_STATUS_UNBANNING,
    }:
        raise ValueError(f"unsupported terminal verification status: {status}")
    no_autoflush = getattr(session, "no_autoflush", nullcontext())
    with no_autoflush:
        current = await session.scalar(
            select(JoinVerification.id).where(
                JoinVerification.id == int(verification_id),
                JoinVerification.status == status,
                JoinVerification.lease_until == lease_until,
            )
        )
    return current is not None


async def _join_verification_generation_is_current(
    session: AsyncSession,
    *,
    verification_id: int,
    group_id: int,
    user_id: int,
    kind: str,
    status: str,
    deadline_at: datetime,
    lease_until: datetime | None,
) -> bool:
    """Check the exact challenge generation immediately before a side effect.

    A manual unban can replace a pending/preparing moderation challenge while
    its worker is between database commits and ``restrictChatMember``.  Matching
    only ``(group_id, user_id)`` would let that stale worker mute the member
    after the newer release completed, so every immutable generation field is
    included in this read.
    """

    conditions = [
        JoinVerification.id == int(verification_id),
        JoinVerification.group_id == int(group_id),
        JoinVerification.user_id == int(user_id),
        JoinVerification.kind == str(kind),
        JoinVerification.status == str(status),
        JoinVerification.deadline_at == deadline_at,
    ]
    if status in {
        VERIFICATION_STATUS_PREPARING,
        VERIFICATION_STATUS_ENFORCING,
        VERIFICATION_STATUS_RELEASING,
        VERIFICATION_STATUS_UNBANNING,
    } and lease_until is None:
        return False
    if lease_until is None:
        conditions.append(JoinVerification.lease_until.is_(None))
    else:
        conditions.append(JoinVerification.lease_until == lease_until)
    no_autoflush = getattr(session, "no_autoflush", nullcontext())
    with no_autoflush:
        current = await session.scalar(select(JoinVerification.id).where(*conditions))
    return current is not None


async def list_expired_preparing_verifications(
    session: AsyncSession,
    *,
    now: datetime,
    limit: int = 50,
) -> list[JoinVerification]:
    stmt = (
        select(JoinVerification)
        .outerjoin(
            AuthorizedGroup,
            AuthorizedGroup.group_id == JoinVerification.group_id,
        )
        .where(
            JoinVerification.status == VERIFICATION_STATUS_PREPARING,
            JoinVerification.lease_until.is_not(None),
            JoinVerification.lease_until <= now,
            or_(
                AuthorizedGroup.group_id.is_(None),
                AuthorizedGroup.bot_present.is_(True),
            ),
        )
        .order_by(JoinVerification.lease_until)
        .limit(max(1, limit))
    )
    with session.no_autoflush:
        result = await session.execute(stmt)
    return list(result.scalars().all())


async def lease_expired_preparing_verification(
    session: AsyncSession,
    *,
    record: JoinVerification,
    now: datetime,
    lease_until: datetime,
) -> bool:
    """Claim one expired preparation for idempotent permission recovery."""
    expected_lease = getattr(record, "lease_until", None)
    if expected_lease is None:
        return False
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.id == int(record.id),
            JoinVerification.status == VERIFICATION_STATUS_PREPARING,
            JoinVerification.lease_until == expected_lease,
            JoinVerification.lease_until <= now,
        )
        .values(lease_until=lease_until)
    )
    if not result.rowcount:
        return False
    record.lease_until = lease_until
    return True


async def list_expired_verifications(
    session: AsyncSession, *, now: datetime, limit: int = 50
) -> list[JoinVerification]:
    """Round-robin due states, oldest first within each, sharing unused slots."""
    due_at = case(
        (
            JoinVerification.status == VERIFICATION_STATUS_PENDING,
            JoinVerification.deadline_at,
        ),
        else_=JoinVerification.lease_until,
    )
    stmt = (
        select(JoinVerification)
        .outerjoin(
            AuthorizedGroup,
            AuthorizedGroup.group_id == JoinVerification.group_id,
        )
        .where(
            or_(
                AuthorizedGroup.group_id.is_(None),
                AuthorizedGroup.bot_present.is_(True),
            ),
            or_(
                (
                    (JoinVerification.status == VERIFICATION_STATUS_PENDING)
                    & (JoinVerification.deadline_at <= now - CHALLENGE_SUBMIT_GRACE)
                ),
                (
                    JoinVerification.status.in_(
                        (
                            VERIFICATION_STATUS_ENFORCING,
                            VERIFICATION_STATUS_RELEASING,
                            VERIFICATION_STATUS_UNBANNING,
                        )
                    )
                    & JoinVerification.lease_until.is_not(None)
                    & (JoinVerification.lease_until <= now)
                ),
            )
        )
        .order_by(
            func.row_number().over(
                partition_by=JoinVerification.status,
                order_by=(due_at, JoinVerification.id),
            ),
            case(
                (JoinVerification.status == VERIFICATION_STATUS_PENDING, 0),
                (JoinVerification.status == VERIFICATION_STATUS_ENFORCING, 1),
                (JoinVerification.status == VERIFICATION_STATUS_RELEASING, 2),
                else_=3,
            ),
        )
        .limit(max(1, limit))
    )
    with session.no_autoflush:
        result = await session.execute(stmt)
    return list(result.scalars().all())


async def resume_group_verification_recovery(
    session: AsyncSession,
    group_id: int,
    *,
    now: datetime | None = None,
) -> int:
    """Shorten only unmistakably long isolation leases after rejoining.

    A normal in-flight lease is at most ``TERMINAL_LEASE_SECONDS``.  Updating
    only leases beyond the regular retry horizon avoids stealing a live
    worker's CAS, while the new 105-second barrier still lets any pre-departure
    Telegram call settle before recovery resumes.
    """

    current = now or now_shanghai_naive()
    isolated_after = current + timedelta(seconds=RECOVERY_RETRY_SECONDS)
    safe_resume_at = current + timedelta(
        seconds=TERMINAL_LEASE_SECONDS + UNBAN_RECOVERY_GRACE_SECONDS
    )
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.group_id == int(group_id),
            JoinVerification.status.in_(
                (
                    VERIFICATION_STATUS_PREPARING,
                    VERIFICATION_STATUS_ENFORCING,
                    VERIFICATION_STATUS_RELEASING,
                    VERIFICATION_STATUS_UNBANNING,
                )
            ),
            JoinVerification.lease_until.is_not(None),
            JoinVerification.lease_until > isolated_after,
        )
        .values(lease_until=safe_resume_at)
    )
    return max(0, int(result.rowcount or 0))


async def quarantine_unreachable_authorized_group(
    session_factory: async_sessionmaker[AsyncSession],
    group_id: int,
    *,
    retry_at: datetime | None = None,
) -> tuple[bool, int]:
    """Persist an unreachable group without mutating recovery generations."""

    del retry_at
    async with session_factory() as session:
        changed = await set_group_bot_present(
            session,
            int(group_id),
            present=False,
        )
        await session.commit()
    return changed, 0


async def verification_release_blocked_by_ban(
    session: AsyncSession,
    *,
    group_id: int,
    user_id: int,
) -> bool:
    if await is_globally_banned(session, user_id):
        return True
    return bool(
        await session.scalar(
            select(UserWarning.id).where(
                UserWarning.group_id == int(group_id),
                UserWarning.user_id == int(user_id),
                UserWarning.is_banned.is_(True),
            )
        )
    )


async def verification_restriction_required(
    session: AsyncSession,
    *,
    group_id: int,
    user_id: int,
) -> bool:
    record = await get_join_verification(session, int(group_id), int(user_id))
    if record is None:
        return False
    return str(record.status or VERIFICATION_STATUS_PENDING) in {
        VERIFICATION_STATUS_PREPARING,
        VERIFICATION_STATUS_PENDING,
        VERIFICATION_STATUS_ENFORCING,
    }


async def extend_pending_verification_deadlines(
    session: AsyncSession,
    *,
    settings: Settings,
    now: datetime | None = None,
    provider: str | None = None,
    group_id: int | None = None,
) -> int:
    """Give solvable pending challenges a fresh window during provider outages.

    Moderation rows without explicit ban authorization are excluded because
    they must be released, not kept muted until the provider recovers.
    """
    current = now or now_shanghai_naive()
    stmt = (
        select(JoinVerification)
        .join(
            AuthorizedGroup,
            AuthorizedGroup.group_id == JoinVerification.group_id,
        )
        .where(
            JoinVerification.status == VERIFICATION_STATUS_PENDING,
            AuthorizedGroup.bot_present.is_(True),
            or_(
                JoinVerification.kind != VERIFICATION_KIND_MODERATION,
                JoinVerification.ban_on_timeout.is_(True),
            ),
        )
    )
    if group_id is not None:
        stmt = stmt.where(JoinVerification.group_id == int(group_id))
    if provider is not None:
        normalized = normalize_verification_provider(provider)
        # An unavailable base service also stalls combined records that
        # include it, so those must receive the same deadline extension.
        affected = sorted(
            candidate
            for candidate in VERIFICATION_PROVIDERS
            if candidate == normalized
            or normalized in verification_subproviders(candidate)
        )
        stmt = stmt.where(JoinVerification.provider.in_(affected))
    result = await session.execute(stmt)
    extended = 0
    for record in result.scalars().all():
        timeout_seconds = verification_timeout_seconds_for_kind(settings, record.kind)
        target = current + timedelta(seconds=timeout_seconds)
        if record.deadline_at < target:
            record.deadline_at = target
            extended += 1
    return extended


async def restrict_new_member_result(
    bot: Bot,
    chat_id: int,
    user_id: int,
) -> _TelegramRecoveryResult:
    failure = _TelegramRecoveryResult(ok=False)
    try:
        restricted = await _bounded_telegram_call(
            bot.restrict_chat_member(
                chat_id,
                user_id,
                permissions=_FULL_RESTRICT,
            ),
            timeout_seconds=10.0,
        )
        if restricted is not False:
            return _TelegramRecoveryResult(ok=True)
    except Exception as exc:
        failure = _telegram_ban_failure_result(exc)
        if failure.group_unreachable or failure.operator_action_required:
            log.error(
                "join verification restrict rejected deterministically | "
                "chat=%s user=%s unreachable=%s operator_action=%s error=%s",
                chat_id,
                user_id,
                failure.group_unreachable,
                failure.operator_action_required,
                exc,
            )
        else:
            log.exception(
                "join verification restrict failed | chat=%s user=%s",
                chat_id,
                user_id,
            )
    try:
        member = await _bounded_telegram_call(
            bot.get_chat_member(chat_id, user_id),
            timeout_seconds=4.0,
        )
        if (
            _chat_member_status_value(member) == "restricted"
            and not bool(getattr(member, "can_send_messages", False))
        ):
            log.info(
                "join verification restrict confirmed after ambiguous response | "
                "chat=%s user=%s",
                chat_id,
                user_id,
            )
            return _TelegramRecoveryResult(ok=True)
    except Exception as exc:
        probe_failure = _telegram_ban_failure_result(exc)
        if probe_failure.group_unreachable or probe_failure.operator_action_required:
            failure = probe_failure
        log.debug(
            "join verification restrict status check failed | chat=%s user=%s",
            chat_id,
            user_id,
            exc_info=True,
        )
    return failure


async def restrict_new_member(bot: Bot, chat_id: int, user_id: int) -> bool:
    result = await restrict_new_member_result(bot, chat_id, user_id)
    return result.ok


async def _restore_member_permissions_result(
    bot: Bot,
    chat_id: int,
    user_id: int,
) -> _TelegramRecoveryResult:
    last_error: Exception | None = None
    failure = _TelegramRecoveryResult(ok=False)
    for attempt in range(1, 4):
        try:
            restored = await _bounded_telegram_call(
                bot.restrict_chat_member(
                    chat_id,
                    user_id,
                    permissions=_FULL_ALLOW,
                    use_independent_chat_permissions=True,
                ),
                timeout_seconds=4.0,
            )
            if restored:
                return _TelegramRecoveryResult(ok=True)
        except Exception as exc:
            last_error = exc
            failure = _telegram_ban_failure_result(exc)
            log.warning(
                "join verification restore request failed | chat=%s user=%s "
                "attempt=%s/3 unreachable=%s operator_action=%s error=%s",
                chat_id,
                user_id,
                attempt,
                failure.group_unreachable,
                failure.operator_action_required,
                exc,
            )
            if failure.group_unreachable:
                return failure

        # Telegram may apply the permission update even when the HTTP response
        # is lost. Confirm the actual member state before retrying or reporting
        # failure to the Mini App.
        try:
            member = await _bounded_telegram_call(
                bot.get_chat_member(chat_id, user_id),
                timeout_seconds=4.0,
            )
            status = _chat_member_status_value(member)
            if status in {"member", "administrator", "creator", "left"} or (
                status == "restricted"
                and bool(getattr(member, "can_send_messages", False))
            ):
                log.info(
                    "join verification restore confirmed after ambiguous response | chat=%s user=%s",
                    chat_id,
                    user_id,
                )
                return _TelegramRecoveryResult(ok=True)
        except Exception as exc:
            probe_failure = _telegram_ban_failure_result(exc)
            if probe_failure.group_unreachable:
                return probe_failure
            if probe_failure.operator_action_required:
                failure = probe_failure
            log.debug(
                "join verification restore status check failed | chat=%s user=%s",
                chat_id,
                user_id,
                exc_info=True,
            )

        if failure.operator_action_required:
            return failure

        if attempt < 3:
            await asyncio.sleep(0.35 * attempt)

    log.error(
        "join verification restore failed | chat=%s user=%s error=%s",
        chat_id,
        user_id,
        last_error or "Telegram returned false",
    )
    if failure.error is not None:
        return failure
    return _TelegramRecoveryResult(ok=False, error=last_error)


async def restore_member_permissions(bot: Bot, chat_id: int, user_id: int) -> bool:
    result = await _restore_member_permissions_result(bot, chat_id, user_id)
    return result.ok


async def chat_member_is_present(
    bot: Bot,
    chat_id: int,
    user_id: int,
) -> bool | None:
    """Return current membership, or ``None`` when Telegram cannot confirm it.

    Queued join-security work can start long after the original update.  The
    update's ``new_chat_member`` snapshot is therefore not authority for a new
    restrict/ban.  Callers treat ``None`` as retryable/unsafe rather than
    mutating a member based on stale state.
    """

    try:
        member = await _bounded_telegram_call(
            bot.get_chat_member(int(chat_id), int(user_id)),
            timeout_seconds=4.0,
        )
    except asyncio.CancelledError:
        raise
    except Exception:
        log.warning(
            "join security membership confirmation failed | chat=%s user=%s",
            chat_id,
            user_id,
            exc_info=True,
        )
        return None
    status = _chat_member_status_value(member)
    return status not in {"left", "kicked"}


_KICK_CLEANUP_TASKS: set[asyncio.Task[object]] = set()


async def flush_join_verification_telegram_tasks(
    *, timeout_seconds: float = 2.0
) -> None:
    """Cancel and boundedly drain Telegram children owned by this module."""

    state = _telegram_call_state()
    async with state.lock:
        state.draining = True
        tasks = {task for task in state.tasks if not task.done()}
    for task in tasks:
        task.cancel()
    if not tasks:
        return
    _done, pending = await asyncio.wait(
        tasks,
        timeout=max(0.0, float(timeout_seconds)),
    )
    if pending:
        log.error(
            "%d join-verification Telegram call(s) ignored bounded shutdown",
            len(pending),
        )


async def flush_kick_cleanup_tasks(*, timeout_seconds: float = 15.0) -> None:
    """Drain cleanup parents and their Telegram children within one deadline."""

    loop = asyncio.get_running_loop()
    timeout = max(0.0, float(timeout_seconds))
    deadline = loop.time() + timeout
    tasks = {
        task
        for task in _KICK_CLEANUP_TASKS
        if not task.done() and task.get_loop() is loop
    }
    if tasks:
        # Preserve most of the deadline for the safety-critical unban/reconcile
        # work, while retaining time to cancel any HTTP child that ignores the
        # parent's cancellation.
        cleanup_budget = timeout * 0.75
        _done, pending = await asyncio.wait(tasks, timeout=cleanup_budget)
        if pending:
            log.critical(
                "kick cleanup shutdown deadline reached | pending=%d",
                len(pending),
            )
            for task in pending:
                task.cancel()
            remaining = max(0.0, deadline - loop.time())
            if remaining:
                await asyncio.wait(pending, timeout=min(0.25, remaining))

    await flush_join_verification_telegram_tasks(
        timeout_seconds=max(0.0, deadline - loop.time())
    )


async def _bounded_telegram_call(awaitable: object, *, timeout_seconds: float) -> object:
    task = await _start_telegram_call(awaitable)

    try:
        done, _ = await asyncio.wait({task}, timeout=max(0.1, timeout_seconds))
    except asyncio.CancelledError:
        task.cancel()
        _track_telegram_call_orphan(task)
        raise
    if task in done:
        return task.result()
    task.cancel()
    _track_telegram_call_orphan(task)
    raise asyncio.TimeoutError


async def _ensure_kick_unbanned_result(
    bot: Bot,
    chat_id: int,
    user_id: int,
    preserve_ban: Callable[[], Awaitable[bool]] | None = None,
) -> _TelegramRecoveryResult:
    """Idempotently lift a Telegram ban unless current policy preserves it."""

    async def finish_confirmed_unban() -> _TelegramRecoveryResult:
        if preserve_ban is not None:
            try:
                if await preserve_ban():
                    # A durable ban created while the temporary kick was being
                    # released wins the race.
                    result = await ban_member_result(bot, chat_id, user_id)
                    return _telegram_recovery_from_ban_enforcement(result)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception(
                    "kick unban post-check failed | chat=%s user=%s",
                    chat_id,
                    user_id,
                )
                return _TelegramRecoveryResult(ok=False, error=exc)
        return _TelegramRecoveryResult(ok=True)

    failure = _TelegramRecoveryResult(ok=False)
    for attempt in range(1, 4):
        if preserve_ban is not None:
            try:
                if await preserve_ban():
                    log.info(
                        "unban skipped | reason=current_ban_policy chat=%s user=%s",
                        chat_id,
                        user_id,
                    )
                    return _TelegramRecoveryResult(ok=True)
            except Exception as exc:
                log.exception(
                    "unban policy check failed | chat=%s user=%s",
                    chat_id,
                    user_id,
                )
                # Failing open here could lift a newly-created durable ban.
                return _TelegramRecoveryResult(ok=False, error=exc)
        try:
            unbanned = await _bounded_telegram_call(
                bot.unban_chat_member(
                    chat_id,
                    user_id,
                    only_if_banned=True,
                ),
                timeout_seconds=4.0,
            )
            if unbanned is not False:
                return await finish_confirmed_unban()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            failure = _telegram_ban_failure_result(exc)
            log.warning(
                "join verification unban cleanup failed | chat=%s user=%s "
                "attempt=%s/3 unreachable=%s operator_action=%s error=%s",
                chat_id,
                user_id,
                attempt,
                failure.group_unreachable,
                failure.operator_action_required,
                exc,
            )
            if failure.group_unreachable:
                return failure

        # A response may be lost after Telegram applies the unban, and owner /
        # administrator targets can reject the mutation despite already being
        # in a released state. Confirm the actual membership before retrying.
        try:
            member = await _bounded_telegram_call(
                bot.get_chat_member(chat_id, user_id),
                timeout_seconds=4.0,
            )
            if _chat_member_status_value(member) != "kicked":
                log.info(
                    "kick unban confirmed after ambiguous response | "
                    "chat=%s user=%s",
                    chat_id,
                    user_id,
                )
                return await finish_confirmed_unban()
        except Exception as exc:
            probe_failure = _telegram_ban_failure_result(exc)
            if probe_failure.group_unreachable:
                return probe_failure
            if probe_failure.operator_action_required:
                failure = probe_failure
            log.debug(
                "kick unban status check failed | chat=%s user=%s",
                chat_id,
                user_id,
                exc_info=True,
            )

        if failure.operator_action_required:
            return failure
        if attempt < 3:
            await asyncio.sleep(0.25 * attempt)
    return failure


async def _ensure_kick_unbanned(
    bot: Bot,
    chat_id: int,
    user_id: int,
    preserve_ban: Callable[[], Awaitable[bool]] | None = None,
) -> bool:
    result = await _ensure_kick_unbanned_result(
        bot,
        chat_id,
        user_id,
        preserve_ban,
    )
    return result.ok


async def _wait_for_kick_cleanup_result(
    task: asyncio.Task[_TelegramRecoveryResult],
) -> _TelegramRecoveryResult:
    """Give cleanup a bounded chance to finish even while caller is cancelling."""

    done, _ = await asyncio.wait({task}, timeout=15.0)
    if task in done:
        try:
            return task.result()
        except (asyncio.CancelledError, Exception):
            return _TelegramRecoveryResult(ok=False)
    log.critical("kick cleanup still pending after deadline | task=%s", task.get_name())
    return _TelegramRecoveryResult(ok=False)


async def _kick_member_result(
    bot: Bot,
    chat_id: int,
    user_id: int,
    *,
    preserve_ban: Callable[[], Awaitable[bool]] | None = None,
) -> _TelegramRecoveryResult:
    """Remove a member through Bot API ban+unban, leaving them rejoinable.

    ``revoke_messages=True`` is intentionally explicit on the temporary ban.
    Telegram documents this as revoking the removed account's access to prior
    chat history; it does not delete messages authored by that account.
    """

    try:
        banned = await _bounded_telegram_call(
            bot.ban_chat_member(
                chat_id,
                user_id,
                revoke_messages=True,
            ),
            timeout_seconds=10.0,
        )
    except asyncio.CancelledError:
        # The response can be lost after Telegram applies the temporary ban.
        cleanup = asyncio.create_task(
            _ensure_kick_unbanned_result(bot, chat_id, user_id, preserve_ban),
            name=f"kick-unban:{chat_id}:{user_id}",
        )
        _KICK_CLEANUP_TASKS.add(cleanup)
        cleanup.add_done_callback(_KICK_CLEANUP_TASKS.discard)
        await _wait_for_kick_cleanup_result(cleanup)
        raise
    except Exception as exc:
        failure = _telegram_ban_failure_result(exc)
        if failure.group_unreachable or failure.operator_action_required:
            log.error(
                "member kick rejected deterministically | chat=%s user=%s "
                "unreachable=%s operator_action=%s error=%s",
                chat_id,
                user_id,
                failure.group_unreachable,
                failure.operator_action_required,
                exc,
            )
            return failure
        log.exception("member kick ban failed | chat=%s user=%s", chat_id, user_id)
        cleanup = asyncio.create_task(
            _ensure_kick_unbanned_result(bot, chat_id, user_id, preserve_ban),
            name=f"kick-unban:{chat_id}:{user_id}",
        )
        _KICK_CLEANUP_TASKS.add(cleanup)
        cleanup.add_done_callback(_KICK_CLEANUP_TASKS.discard)
        cleanup_result = await _wait_for_kick_cleanup_result(cleanup)
        return cleanup_result if not cleanup_result.ok else failure

    if banned is False:
        return _TelegramRecoveryResult(ok=False)

    cleanup = asyncio.create_task(
        _ensure_kick_unbanned_result(bot, chat_id, user_id, preserve_ban),
        name=f"kick-unban:{chat_id}:{user_id}",
    )
    _KICK_CLEANUP_TASKS.add(cleanup)
    cleanup.add_done_callback(_KICK_CLEANUP_TASKS.discard)
    try:
        return await asyncio.shield(cleanup)
    except asyncio.CancelledError:
        await _wait_for_kick_cleanup_result(cleanup)
        raise


async def kick_member(
    bot: Bot,
    chat_id: int,
    user_id: int,
    *,
    preserve_ban: Callable[[], Awaitable[bool]] | None = None,
) -> bool:
    result = await _kick_member_result(
        bot,
        chat_id,
        user_id,
        preserve_ban=preserve_ban,
    )
    _LAST_KICK_RECOVERY_RESULT.set(result)
    return result.ok


async def unban_member(
    bot: Bot,
    chat_id: int,
    user_id: int,
    *,
    preserve_ban: Callable[[], Awaitable[bool]] | None = None,
) -> bool:
    """Bounded idempotent unban, optionally preserving a newly-created policy."""
    if preserve_ban is not None:
        try:
            if await preserve_ban():
                await ban_member(bot, int(chat_id), int(user_id))
                return False
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception(
                "manual unban policy check failed | chat=%s user=%s",
                chat_id,
                user_id,
            )
            return False
    unbanned = await _ensure_kick_unbanned(
        bot,
        int(chat_id),
        int(user_id),
        preserve_ban,
    )
    if preserve_ban is not None:
        try:
            if await preserve_ban():
                await ban_member(bot, int(chat_id), int(user_id))
                return False
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception(
                "manual unban post-check failed | chat=%s user=%s",
                chat_id,
                user_id,
            )
            return False
    return unbanned


async def ban_member_result(
    bot: Bot,
    chat_id: int,
    user_id: int,
) -> BanEnforcementResult:
    """Ban a member and retain whether an unconfirmed failure is retryable."""

    failure = _TelegramRecoveryResult(ok=False)
    try:
        banned = await _bounded_telegram_call(
            bot.ban_chat_member(chat_id, user_id, revoke_messages=True),
            timeout_seconds=10.0,
        )
        if banned is not False:
            return BanEnforcementResult(final_banned=True)
    except Exception as exc:
        failure = _telegram_ban_failure_result(exc)
        if failure.group_unreachable or failure.operator_action_required:
            # Still probe the remote state: Telegram may have applied the ban
            # before returning an error, and an already-kicked target is a
            # successful terminal outcome.
            # Invalid participants are common when fanning out to groups
            # the user has never joined. They are not an API/network outage.
            report = log.info if _invalid_participant(exc) else log.error
            report(
                "member ban rejected deterministically | chat=%s user=%s "
                "unreachable=%s operator_action=%s error=%s",
                chat_id,
                user_id,
                failure.group_unreachable,
                failure.operator_action_required,
                exc,
            )
        else:
            log.exception("member ban failed | chat=%s user=%s", chat_id, user_id)
    # The HTTP response can be lost after Telegram applies the ban. Confirm the
    # remote state before rolling back the durable local ban/releasing the work
    # item, otherwise a banned member could be left with a fresh pending prompt.
    try:
        member = await _bounded_telegram_call(
            bot.get_chat_member(chat_id, user_id),
            timeout_seconds=4.0,
        )
        if _chat_member_status_value(member) == "kicked":
            log.info(
                "member ban confirmed after ambiguous response | "
                "chat=%s user=%s",
                chat_id,
                user_id,
            )
            return BanEnforcementResult(final_banned=True)
    except Exception as exc:
        probe_failure = _telegram_ban_failure_result(exc)
        # An invalid *lookup* after a transport error does not prove Telegram
        # rejected the original mutation. Never retire work on that basis.
        if probe_failure.group_unreachable or (
            probe_failure.operator_action_required and not _invalid_participant(exc)
        ):
            failure = probe_failure
        log.debug(
            "moderation challenge ban status check failed | chat=%s user=%s",
            chat_id,
            user_id,
            exc_info=True,
        )
    return _ban_enforcement_failure(failure)


async def ban_member(bot: Bot, chat_id: int, user_id: int) -> bool:
    """Permanently ban a member and revoke their view of prior chat history."""

    result = await ban_member_result(bot, chat_id, user_id)
    return result.final_banned is True


async def enforce_ban_with_policy_reconciliation_result(
    bot: Bot,
    chat_id: int,
    user_id: int,
    preserve_ban: Callable[[], Awaitable[bool]],
    restriction_required: Callable[[], Awaitable[bool]] | None = None,
) -> BanEnforcementResult:
    """Make Telegram match the latest durable ban/restriction policy."""

    reconciliation = await reconcile_moderation_ban_after_lost_lease_result(
        bot,
        int(chat_id),
        int(user_id),
        preserve_ban,
        restriction_required=restriction_required,
    )
    if not reconciliation.ok:
        return _ban_enforcement_failure(reconciliation)
    if reconciliation.final_banned is None:
        log.error(
            "moderation reconciliation completed without a final ban state | "
            "chat=%s user=%s",
            chat_id,
            user_id,
        )
        return BanEnforcementResult(final_banned=None, retryable=True)
    return BanEnforcementResult(
        final_banned=reconciliation.final_banned,
        final_restricted=reconciliation.final_restricted,
    )


async def enforce_ban_with_policy_reconciliation(
    bot: Bot,
    chat_id: int,
    user_id: int,
    preserve_ban: Callable[[], Awaitable[bool]],
    restriction_required: Callable[[], Awaitable[bool]] | None = None,
) -> bool | None:
    """Ban once, then make the newest durable policy authoritative.

    Returns ``True`` when the final policy still requires a ban, ``False``
    when a newer release policy was successfully reflected to Telegram, and
    ``None`` when either the remote operation or policy reconciliation is
    ambiguous and the durable caller must retry.
    """

    result = await enforce_ban_with_policy_reconciliation_result(
        bot,
        chat_id,
        user_id,
        preserve_ban,
        restriction_required,
    )
    return result.final_banned


async def reconcile_stale_verification_restriction(
    bot: Bot,
    session_factory: async_sessionmaker[AsyncSession],
    group_id: int,
    user_id: int,
) -> bool:
    """Apply the latest durable intent after a restriction worker loses CAS.

    The old implementation could successfully call ``restrictChatMember`` and
    then discover that a concurrent ``/unban`` had converted/deleted its row.
    Merely abandoning the stale worker leaves the user muted.  Conversely,
    blindly restoring permissions could undo a newer challenge or ban.  This
    helper reads the current policy twice and makes the latest durable state
    authoritative on Telegram.
    """

    async def current_intent() -> tuple[bool, str]:
        async with session_factory() as session:
            blocked = await verification_release_blocked_by_ban(
                session,
                group_id=int(group_id),
                user_id=int(user_id),
            )
            record = await get_join_verification(
                session,
                int(group_id),
                int(user_id),
            )
            status = (
                str(record.status or VERIFICATION_STATUS_PENDING)
                if record is not None
                else ""
            )
            return bool(blocked), status

    try:
        blocked, status = await current_intent()
    except asyncio.CancelledError:
        raise
    except Exception:
        # Failing open could lift a newly-created durable ban/challenge.
        log.exception(
            "stale verification restriction policy check failed | group=%s user=%s",
            group_id,
            user_id,
        )
        return False
    if blocked:
        return await ban_member(bot, int(group_id), int(user_id))
    if status in {
        VERIFICATION_STATUS_PREPARING,
        VERIFICATION_STATUS_PENDING,
        VERIFICATION_STATUS_ENFORCING,
    }:
        return True

    # If the newer /unban already completed and removed its journal, create an
    # exact, insert-only preparation before attempting permission restoration.
    # A failed Telegram restore then remains visible to the sweeper instead of
    # leaving a permanently muted member with no durable recovery work.
    recovery: PreparedVerification | None = None
    if status not in {
        VERIFICATION_STATUS_RELEASING,
        VERIFICATION_STATUS_UNBANNING,
    }:
        for _attempt in range(2):
            async with session_factory() as session:
                recovery = await prepare_join_verification(
                    session,
                    group_id=int(group_id),
                    user_id=int(user_id),
                    deadline_at=now_shanghai_naive(),
                    kind=VERIFICATION_KIND_MODERATION,
                    reason="旧验证限制恢复工单",
                    provider="turnstile",
                )
                if recovery is not None:
                    await session.commit()
                else:
                    await session.rollback()
            if recovery is not None:
                break
            try:
                blocked, status = await current_intent()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception(
                    "stale verification recovery generation check failed | "
                    "group=%s user=%s",
                    group_id,
                    user_id,
                )
                return False
            if blocked:
                return await ban_member(bot, int(group_id), int(user_id))
            if status in {
                VERIFICATION_STATUS_PREPARING,
                VERIFICATION_STATUS_PENDING,
                VERIFICATION_STATUS_ENFORCING,
            }:
                return True
            if status in {
                VERIFICATION_STATUS_RELEASING,
                VERIFICATION_STATUS_UNBANNING,
            }:
                break
        if recovery is None and status not in {
            VERIFICATION_STATUS_RELEASING,
            VERIFICATION_STATUS_UNBANNING,
        }:
            return False

    restored = await restore_member_permissions(bot, int(group_id), int(user_id))
    if not restored:
        return False

    if recovery is not None:
        async with session_factory() as session:
            deleted = await delete_prepared_join_verification(
                session,
                prepared=recovery,
            )
            if deleted:
                await session.commit()
            else:
                await session.rollback()

    # A policy/challenge created while restoration was in flight wins.
    try:
        blocked, status = await current_intent()
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception(
            "stale verification restriction post-check failed | group=%s user=%s",
            group_id,
            user_id,
        )
        return False
    if blocked:
        return await ban_member(bot, int(group_id), int(user_id))
    if status in {
        VERIFICATION_STATUS_PREPARING,
        VERIFICATION_STATUS_PENDING,
        VERIFICATION_STATUS_ENFORCING,
    }:
        return await restrict_new_member(bot, int(group_id), int(user_id))
    return True


async def reconcile_moderation_ban_after_lost_lease_result(
    bot: Bot,
    chat_id: int,
    user_id: int,
    preserve_ban: Callable[[], Awaitable[bool]],
    *,
    restriction_required: Callable[[], Awaitable[bool]] | None = None,
    failure_observer: Callable[[_TelegramRecoveryResult], None] | None = None,
) -> _TelegramRecoveryResult:
    """Reconcile a successful Telegram ban whose durable generation was lost.

    A manual group/global unban may delete both the local policy and the
    verification row after an enforcement worker's heartbeat but before its
    Telegram ban completes.  If the exact completion CAS then loses, retaining
    the remote ban would resurrect a policy the administrator just removed.
    Policy reads fail closed; a policy created during cleanup is re-enforced.
    """

    async def checked_intent(
        stage: str,
    ) -> tuple[bool | None, bool | None, Exception | None]:
        try:
            blocked = bool(await preserve_ban())
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception(
                "moderation ban reconciliation policy check failed | "
                "stage=%s chat=%s user=%s",
                stage,
                chat_id,
                user_id,
            )
            return None, None, exc
        if blocked:
            return True, None, None
        if restriction_required is None:
            return False, False, None
        try:
            restricted = bool(await restriction_required())
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception(
                "moderation ban reconciliation challenge check failed | "
                "stage=%s chat=%s user=%s",
                stage,
                chat_id,
                user_id,
            )
            return None, None, exc
        return False, restricted, None

    async def reconcile() -> _TelegramRecoveryResult:
        # Durable ban and verification intent may both change while Telegram is
        # in flight. Every remote mutation is followed by a fresh policy read;
        # if the desired state changed, the next iteration applies the opposite
        # mutation. Bounding the loop turns policy flapping into a retryable
        # outcome instead of holding a worker forever.
        for attempt in range(1, 6):
            blocked, restricted, policy_error = await checked_intent(
                f"pre-mutation-{attempt}"
            )
            if blocked is None:
                return _TelegramRecoveryResult(ok=False, error=policy_error)

            if blocked:
                ban_result = await ban_member_result(bot, chat_id, user_id)
                if ban_result.final_banned is not True:
                    return _telegram_recovery_from_ban_enforcement(ban_result)
                blocked, _restricted, policy_error = await checked_intent(
                    f"post-ban-{attempt}"
                )
                if blocked is None:
                    return _TelegramRecoveryResult(ok=False, error=policy_error)
                if blocked:
                    return _TelegramRecoveryResult(
                        ok=True,
                        final_banned=True,
                        final_restricted=None,
                    )
                continue

            unban_result = await _ensure_kick_unbanned_result(
                bot,
                chat_id,
                user_id,
                None,
            )
            if not unban_result.ok:
                return unban_result

            blocked, restricted, policy_error = await checked_intent(
                f"post-unban-{attempt}"
            )
            if blocked is None:
                return _TelegramRecoveryResult(ok=False, error=policy_error)
            if blocked:
                continue

            if restricted:
                restriction_result = await restrict_new_member_result(
                    bot,
                    chat_id,
                    user_id,
                )
                if not restriction_result.ok:
                    return restriction_result
                blocked, restricted, policy_error = await checked_intent(
                    f"post-restrict-{attempt}"
                )
                if blocked is None:
                    return _TelegramRecoveryResult(ok=False, error=policy_error)
                if not blocked and restricted:
                    return _TelegramRecoveryResult(
                        ok=True,
                        final_banned=False,
                        final_restricted=True,
                    )
                continue

            restore_result = await _restore_member_permissions_result(
                bot,
                chat_id,
                user_id,
            )
            if not restore_result.ok:
                return restore_result
            blocked, restricted, policy_error = await checked_intent(
                f"post-restore-{attempt}"
            )
            if blocked is None:
                return _TelegramRecoveryResult(ok=False, error=policy_error)
            if not blocked and not restricted:
                return _TelegramRecoveryResult(
                    ok=True,
                    final_banned=False,
                    final_restricted=False,
                )

        log.warning(
            "moderation policy kept changing during reconciliation; "
            "durable retry required | chat=%s user=%s",
            chat_id,
            user_id,
        )
        return _TelegramRecoveryResult(ok=False)

    task = asyncio.create_task(
        reconcile(),
        name=f"moderation-ban-reconcile:{chat_id}:{user_id}",
    )
    _KICK_CLEANUP_TASKS.add(task)
    task.add_done_callback(_KICK_CLEANUP_TASKS.discard)
    try:
        result = await asyncio.shield(task)
    except asyncio.CancelledError:
        await _wait_for_kick_cleanup_result(task)
        raise
    if not result.ok and failure_observer is not None:
        failure_observer(result)
    return result


async def reconcile_moderation_ban_after_lost_lease(
    bot: Bot,
    chat_id: int,
    user_id: int,
    preserve_ban: Callable[[], Awaitable[bool]],
    *,
    restriction_required: Callable[[], Awaitable[bool]] | None = None,
    failure_observer: Callable[[_TelegramRecoveryResult], None] | None = None,
) -> bool:
    result = await reconcile_moderation_ban_after_lost_lease_result(
        bot,
        chat_id,
        user_id,
        preserve_ban,
        restriction_required=restriction_required,
        failure_observer=failure_observer,
    )
    return result.ok


async def release_moderation_restriction_after_exemption(
    bot: Bot,
    session: AsyncSession,
    recovery: UnbanRecovery,
) -> bool:
    """Publish a new exemption and retire any older ban/mute generation.

    The caller must commit the exemption and ``unbanning`` recovery row before
    invoking this function, then publish the in-process generation marker.  A
    newer durable ban/challenge always wins the post-network exact CAS.
    """

    group_id = int(recovery.group_id)
    user_id = int(recovery.user_id)

    async def preserve_ban() -> bool:
        await session.rollback()
        blocked = await verification_release_blocked_by_ban(
            session,
            group_id=group_id,
            user_id=user_id,
        )
        await session.commit()
        return bool(blocked)

    async def preserve_restriction() -> bool:
        await session.rollback()
        required = await verification_restriction_required(
            session,
            group_id=group_id,
            user_id=user_id,
        )
        await session.commit()
        return bool(required)

    if await preserve_ban():
        reconciled = await ban_member(bot, group_id, user_id)
    else:
        unbanned = await unban_member(
            bot,
            group_id,
            user_id,
            preserve_ban=preserve_ban,
        )
        reconciled = bool(
            unbanned
            and await restore_member_permissions(bot, group_id, user_id)
        )
    if not reconciled:
        return False

    await session.rollback()
    completed = await complete_leased_join_verification(
        session,
        verification_id=int(recovery.verification_id),
        lease_until=recovery.lease_until,
        status=VERIFICATION_STATUS_UNBANNING,
    )
    if completed:
        await session.commit()
        return True
    await session.rollback()
    return await reconcile_moderation_ban_after_lost_lease(
        bot,
        group_id,
        user_id,
        preserve_ban,
        restriction_required=preserve_restriction,
    )


async def edit_verification_outcome(
    bot: Bot,
    group_id: int,
    message_id: int,
    text: str,
    *,
    seconds: int,
    schedule_cleanup: Callable[[Message | None, int], Awaitable[bool]],
) -> bool:
    """Retire an individual challenge keyboard and apply notice retention.

    Only a failed edit warrants immediate deletion or a standalone fallback
    notice. A timer persistence problem must never retrigger delivery.
    """
    try:
        edited = await _bounded_telegram_call(
            bot.edit_message_text(
                chat_id=group_id,
                message_id=message_id,
                text=text,
                parse_mode="HTML",
                reply_markup=None,
            ),
            timeout_seconds=5.0,
        )
        if edited is False:
            raise RuntimeError("editMessageText returned false")
    except Exception as exc:
        if (
            isinstance(exc, TelegramBadRequest)
            and "message is not modified" in str(exc).lower()
        ):
            edited = True
        else:
            log.warning(
                "verification outcome edit failed | group=%s message=%s error=%s: %s",
                group_id,
                message_id,
                type(exc).__name__,
                sanitize_log_text(exc)[:240],
            )
            return False
    try:
        if edited is True or edited is None:
            scheduled = seconds <= 0 or await schedule_message_id_delete_durable(
                group_id, message_id, seconds
            )
        else:
            scheduled = await schedule_cleanup(edited, seconds)
        if not scheduled:
            log.error(
                "verification outcome auto-delete rejected | group=%s message=%s",
                group_id,
                message_id,
            )
    except Exception:
        log.exception(
            "verification outcome auto-delete failed | group=%s message=%s",
            group_id,
            message_id,
        )
    return True


async def retire_verification_prompt(
    bot: Bot,
    session_factory: async_sessionmaker[AsyncSession],
    *,
    group_id: int,
    message_id: int,
    kind: str,
) -> bool:
    """Clean a detached prompt only after the last owner has committed.

    A raid/patrol batch is activated in a single transaction. Enforcement
    records may still need the raid admin button, so check *all* references
    to this exact Telegram message, not just pending members.
    """
    if not message_id:
        return True
    if kind in SHARED_PROMPT_VERIFICATION_KINDS:
        try:
            async with session_factory() as session:
                owner = await session.scalar(
                    select(JoinVerification.id)
                    .where(
                        JoinVerification.group_id == group_id,
                        JoinVerification.prompt_message_id == message_id,
                    )
                    .limit(1)
                )
        except Exception:
            log.exception(
                "shared verification prompt lookup failed | group=%s message=%s",
                group_id,
                message_id,
            )
            return False
        if owner is not None:
            return False
    return await delete_verification_prompt(bot, group_id, message_id)


async def delete_verification_prompt(
    bot: Bot,
    chat_id: int,
    message_id: int,
    *,
    require_deletion: bool = False,
) -> bool:
    """Best-effort cleanup for a terminal or superseded challenge prompt.

    Verification records and Telegram messages are separate side effects. If
    an edit fails, a member leaves, or a rejoin replaces the record, deleting
    the old prompt prevents a live-looking keyboard from pointing at a record
    that no longer exists. When a durable owner still exists, removing the
    keyboard alone should not make it forget a failed deletion.
    """
    message_id = int(message_id or 0)
    if message_id <= 0:
        return True
    try:
        deleted = await _bounded_telegram_call(
            bot.delete_message(int(chat_id), message_id),
            timeout_seconds=4.0,
        )
        if deleted is not False:
            return True
        raise RuntimeError("deleteMessage returned false")
    except Exception as exc:
        if is_message_already_deleted(exc):
            log.info(
                "verification prompt already absent | chat=%s message=%s",
                chat_id,
                message_id,
            )
            return True
        retry = not is_permanent_delete_error(exc)
        log.warning(
            "verification prompt delete failed | chat=%s message=%s "
            "retryable=%s error=%s: %s",
            chat_id,
            message_id,
            retry,
            type(exc).__name__,
            sanitize_log_text(exc)[:240],
        )
        if retry:
            # The verification row is already gone. Persist the retry before
            # trying to retire the keyboard; an edit alone is not deletion.
            delay = exc.retry_after if isinstance(exc, TelegramRetryAfter) else 5
            try:
                await schedule_message_id_delete_durable(chat_id, message_id, delay)
            except Exception:
                log.exception(
                    "verification prompt delete retry scheduling failed | "
                    "chat=%s message=%s",
                    chat_id,
                    message_id,
                )
    # If Telegram refuses deletion (for example a transient permission/state
    # mismatch), at least retire the live keyboard so subsequent taps cannot
    # keep reporting a confusing expired challenge.
    try:
        edited = await _bounded_telegram_call(
            bot.edit_message_reply_markup(
                chat_id=int(chat_id),
                message_id=message_id,
                reply_markup=None,
            ),
            timeout_seconds=4.0,
        )
        if edited is not False:
            return not require_deletion
        raise RuntimeError("editMessageReplyMarkup returned false")
    except Exception as exc:
        if isinstance(exc, TelegramBadRequest):
            if "message to edit not found" in str(exc).lower():
                return True
            if "message is not modified" in str(exc).lower():
                return not require_deletion
        log.warning(
            "verification prompt keyboard cleanup failed | chat=%s message=%s "
            "error=%s: %s",
            chat_id,
            message_id,
            type(exc).__name__,
            sanitize_log_text(exc)[:240],
        )
        return False


async def close_private_challenge_message(
    bot: Bot,
    user_id: int,
    message_id: int,
    *,
    text: str = PRIVATE_CHALLENGE_CLOSED_TEXT,
) -> bool:
    """Retire a private-chat challenge entry once its record is terminal.

    The WebApp button stays clickable forever if left behind, letting an
    already-processed member reopen the challenge page and burn provider
    quota. Rewrite the message into a terminal notice; fall back to deleting
    it when Telegram rejects the edit (e.g. the 48-hour edit window passed).
    """
    message_id = int(message_id or 0)
    if not message_id:
        return True
    try:
        edited = await _bounded_telegram_call(
            bot.edit_message_text(
                chat_id=int(user_id),
                message_id=message_id,
                text=text,
                parse_mode="HTML",
                reply_markup=None,
            ),
            timeout_seconds=4.0,
        )
        if edited is not False:
            return True
        raise RuntimeError("editMessageText returned false")
    except Exception as exc:
        log.warning(
            "private challenge close edit failed | user=%s message=%s error=%s: %s",
            user_id,
            message_id,
            type(exc).__name__,
            sanitize_log_text(exc)[:240],
        )
    return await delete_verification_prompt(bot, user_id, message_id)


async def close_private_challenge_messages(
    bot: Bot,
    entries: Iterable[tuple[int, int]],
    *,
    text: str = PRIVATE_CHALLENGE_CLOSED_TEXT,
) -> int:
    """Bulk best-effort retirement of private challenge entries.

    ``entries`` is ``(user_id, private_message_id)`` pairs, mirroring
    ``delete_verification_prompts`` for the group-side keyboards.
    """
    unique = {
        (int(user_id), int(message_id))
        for user_id, message_id in entries
        if int(message_id or 0) > 0
    }
    if not unique:
        return 0
    semaphore = asyncio.Semaphore(4)

    async def close_one(user_id: int, message_id: int) -> bool:
        async with semaphore:
            return await close_private_challenge_message(
                bot, user_id, message_id, text=text
            )

    results = await asyncio.gather(
        *(close_one(user_id, message_id) for user_id, message_id in unique),
        return_exceptions=True,
    )
    return sum(result is True for result in results)


async def record_private_challenge_message(
    session: AsyncSession,
    *,
    verification_id: int,
    message_id: int,
) -> tuple[bool, int]:
    """Persist the newest private challenge message id.

    Returns ``(recorded, previous_message_id)``. Only pending records are
    updated: a record that reached a terminal state while the private send was
    in flight keeps its stored id so the terminal path (which already owns
    cleanup) does not race this writer, and the caller must retire the fresh
    message itself.
    """
    previous = int(
        await session.scalar(
            select(JoinVerification.private_message_id).where(
                JoinVerification.id == int(verification_id)
            )
        )
        or 0
    )
    result = await session.execute(
        update(JoinVerification)
        .where(
            JoinVerification.id == int(verification_id),
            JoinVerification.status == VERIFICATION_STATUS_PENDING,
        )
        .values(private_message_id=int(message_id or 0))
    )
    await session.commit()
    if not result.rowcount:
        return False, 0
    return True, previous if previous != int(message_id or 0) else 0


async def delete_verification_prompts(
    bot: Bot,
    prompts: Iterable[tuple[int, int]],
) -> int:
    """Best-effort parallel cleanup for a set of stale prompt keyboards."""
    unique = {
        (int(group_id), int(message_id))
        for group_id, message_id in prompts
        if int(message_id or 0) > 0
    }
    if not unique:
        return 0
    semaphore = asyncio.Semaphore(4)

    async def delete_one(group_id: int, message_id: int) -> bool:
        async with semaphore:
            return await delete_verification_prompt(bot, group_id, message_id)

    results = await asyncio.gather(
        *(delete_one(group_id, message_id) for group_id, message_id in unique),
        return_exceptions=True,
    )
    return sum(result is True for result in results)


async def _reconcile_moderation_challenge_restriction(
    *,
    bot: Bot,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession] | None,
    group_id: int,
    user_id: int,
) -> bool:
    """Make the newest durable intent authoritative after a stale mute.

    Production handlers provide a factory so policy reads never span Telegram
    calls.  The session fallback keeps direct helper/tests safe while preserving
    the same read-commit-side-effect-postcheck ordering.
    """

    if session_factory is not None:
        return await reconcile_stale_verification_restriction(
            bot,
            session_factory,
            int(group_id),
            int(user_id),
        )

    async def current_intent() -> tuple[bool, bool]:
        await session.rollback()
        blocked = await verification_release_blocked_by_ban(
            session,
            group_id=int(group_id),
            user_id=int(user_id),
        )
        restricted = await verification_restriction_required(
            session,
            group_id=int(group_id),
            user_id=int(user_id),
        )
        await session.commit()
        return bool(blocked), bool(restricted)

    blocked, restricted = await current_intent()
    if blocked:
        return await ban_member(bot, int(group_id), int(user_id))
    if restricted:
        # The stale call already established the restriction required by the
        # newer challenge, so no Telegram mutation is needed.
        return True
    restored = await restore_member_permissions(bot, int(group_id), int(user_id))
    if not restored:
        return False

    # A challenge or ban created while restoration was in flight wins.
    blocked, restricted = await current_intent()
    if blocked:
        return await ban_member(bot, int(group_id), int(user_id))
    if restricted:
        return await restrict_new_member(bot, int(group_id), int(user_id))
    return True


async def _shield_reconcile_moderation_challenge_restriction(
    *,
    bot: Bot,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession] | None,
    group_id: int,
    user_id: int,
) -> bool:
    """Do not detach latest-intent reconciliation during update cancellation."""

    task = asyncio.create_task(
        _reconcile_moderation_challenge_restriction(
            bot=bot,
            session=session,
            session_factory=session_factory,
            group_id=group_id,
            user_id=user_id,
        ),
        name=f"moderation-challenge-reconcile:{group_id}:{user_id}",
    )
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
        try:
            task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception(
                "moderation restriction reconciliation failed while cancellation was pending | "
                "group=%s user=%s",
                group_id,
                user_id,
            )
        raise


async def _compensate_moderation_challenge(
    *,
    bot: Bot,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession] | None,
    prepared: PreparedVerification,
    prompt_message_id: int,
    restriction_applied: bool,
) -> tuple[bool, bool]:
    """Return ``(reconciled, superseded_generation)``."""

    compensated = await abort_prepared_join_verification(
        bot,
        session,
        prepared=prepared,
        prompt_message_id=prompt_message_id,
        restore_permissions=restriction_applied,
    )
    if compensated:
        return True, False
    if int(prompt_message_id or 0) > 0:
        await delete_verification_prompt(
            bot,
            prepared.group_id,
            int(prompt_message_id),
        )
    if not restriction_applied:
        return False, True
    reconciled = await _reconcile_moderation_challenge_restriction(
        bot=bot,
        session=session,
        session_factory=session_factory,
        group_id=prepared.group_id,
        user_id=prepared.user_id,
    )
    if not reconciled:
        log.critical(
            "stale moderation restriction reconciliation failed | group=%s user=%s",
            prepared.group_id,
            prepared.user_id,
        )
    return reconciled, True


async def _shield_compensate_moderation_challenge(
    *,
    bot: Bot,
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession] | None,
    prepared: PreparedVerification,
    prompt_message_id: int,
    restriction_applied: bool,
) -> tuple[bool, bool]:
    """Drain compensation before propagating cancellation of its DB session."""

    task = asyncio.create_task(
        _compensate_moderation_challenge(
            bot=bot,
            session=session,
            session_factory=session_factory,
            prepared=prepared,
            prompt_message_id=prompt_message_id,
            restriction_applied=restriction_applied,
        ),
        name=f"moderation-challenge-compensate:{prepared.group_id}:{prepared.user_id}",
    )
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
        try:
            task.result()
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception(
                "moderation challenge compensation failed while cancellation was pending | "
                "group=%s user=%s",
                prepared.group_id,
                prepared.user_id,
            )
        raise


async def begin_moderation_challenge(
    *,
    bot: Bot,
    session: AsyncSession,
    settings: Settings,
    group_id: int,
    user_id: int,
    display_name: str,
    bot_username: str,
    reason: str,
    rule_action: str,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> bool:
    """Mute a sender, issue a provider challenge, and persist its deadline.

    Returns False when the challenge is unavailable or cannot be presented.
    A prompt failure restores permissions so callers can safely fall back to
    the rule's normal high-confidence action without stranding the member.
    """
    if str(rule_action or "").strip().lower() != "ban":
        log.error(
            "refused non-ban moderation challenge | group=%s user=%s action=%s",
            group_id,
            user_id,
            rule_action,
        )
        return False

    key = (group_id, user_id)
    lock = _MODERATION_CHALLENGE_LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _MODERATION_CHALLENGE_LOCKS[key] = lock

    async with lock:
        return await _begin_moderation_challenge_locked(
            bot=bot,
            session=session,
            settings=settings,
            group_id=group_id,
            user_id=user_id,
            display_name=display_name,
            bot_username=bot_username,
            reason=reason,
            rule_action=rule_action,
            session_factory=session_factory,
        )


async def _begin_moderation_challenge_locked(
    *,
    bot: Bot,
    session: AsyncSession,
    settings: Settings,
    group_id: int,
    user_id: int,
    display_name: str,
    bot_username: str,
    reason: str,
    rule_action: str,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> bool:
    if str(rule_action or "").strip().lower() != "ban":
        return False
    if not moderation_challenge_ready(settings):
        return False

    # This handler has already performed several reads. Close any stale
    # snapshot before checking the record created by a concurrent message.
    await session.commit()
    current = await get_join_verification(session, group_id, user_id)
    if current is not None:
        current_status = str(current.status or VERIFICATION_STATUS_PENDING)
        current_generation = {
            "verification_id": int(current.id),
            "group_id": int(current.group_id),
            "user_id": int(current.user_id),
            "kind": str(current.kind),
            "status": current_status,
            "deadline_at": current.deadline_at,
            "lease_until": getattr(current, "lease_until", None),
        }
        # The duplicate path only needs this immutable challenge snapshot.
        # End the SELECT transaction before the Telegram restriction call.
        await session.commit()
        if (
            current.kind == VERIFICATION_KIND_MODERATION
            and current_status
            in {VERIFICATION_STATUS_PENDING, VERIFICATION_STATUS_ENFORCING}
        ):
            # Another concurrent message already issued the challenge. Keep
            # the original deadline and prompt instead of extending it. Check
            # the exact generation both before and after Telegram: /unban can
            # replace/delete the row in either side of that network await.
            generation_current = await _join_verification_generation_is_current(
                session,
                **current_generation,
            )
            await session.commit()
            if not generation_current:
                log.info(
                    "duplicate moderation challenge superseded before mute | "
                    "group=%s user=%s",
                    group_id,
                    user_id,
                )
                return True
            restricted = await restrict_new_member(bot, group_id, user_id)
            if not restricted:
                return False
            generation_current = await _join_verification_generation_is_current(
                session,
                **current_generation,
            )
            await session.commit()
            if not generation_current:
                reconciled = await _shield_reconcile_moderation_challenge_restriction(
                    bot=bot,
                    session=session,
                    session_factory=session_factory,
                    group_id=group_id,
                    user_id=user_id,
                )
                if not reconciled:
                    log.critical(
                        "duplicate moderation mute lost generation and could not reconcile | "
                        "group=%s user=%s",
                        group_id,
                        user_id,
                    )
            return True
        return False

    timeout_seconds = max(60, int(settings.moderation.challenge_timeout_seconds))
    deadline = now_shanghai_naive() + timedelta(seconds=timeout_seconds)
    prepared = await prepare_join_verification(
        session,
        group_id=group_id,
        user_id=user_id,
        deadline_at=deadline,
        kind=VERIFICATION_KIND_MODERATION,
        reason=(reason or "疑似命中群规")[:500],
        display_name=display_name,
        provider=verification_provider(settings),
        ban_on_timeout=True,
    )
    if prepared is None:
        await session.rollback()
        return False
    await session.commit()

    prompt_message_id = 0
    activated = False
    restriction_applied = False
    compensation_attempted = False
    try:
        generation_current = await _join_verification_generation_is_current(
            session,
            verification_id=prepared.verification_id,
            group_id=prepared.group_id,
            user_id=prepared.user_id,
            kind=prepared.kind,
            status=VERIFICATION_STATUS_PREPARING,
            deadline_at=deadline,
            lease_until=prepared.lease_until,
        )
        await session.commit()
        if not generation_current:
            log.info(
                "moderation challenge superseded before mute | group=%s user=%s",
                group_id,
                user_id,
            )
            return True
        if not await restrict_new_member(bot, group_id, user_id):
            compensation_attempted = True
            _reconciled, superseded = await _shield_compensate_moderation_challenge(
                bot=bot,
                session=session,
                session_factory=session_factory,
                prepared=prepared,
                prompt_message_id=0,
                restriction_applied=False,
            )
            return bool(superseded)
        restriction_applied = True
        # A challenged sender who joined moments ago may have other raced-in
        # messages besides the one the caller deleted.
        await delete_messages_since_join(bot, group_id, user_id)
        generation_current = await _join_verification_generation_is_current(
            session,
            verification_id=prepared.verification_id,
            group_id=prepared.group_id,
            user_id=prepared.user_id,
            kind=prepared.kind,
            status=VERIFICATION_STATUS_PREPARING,
            deadline_at=deadline,
            lease_until=prepared.lease_until,
        )
        await session.commit()
        if not generation_current:
            compensation_attempted = True
            reconciled, _superseded = await _shield_compensate_moderation_challenge(
                bot=bot,
                session=session,
                session_factory=session_factory,
                prepared=prepared,
                prompt_message_id=0,
                restriction_applied=True,
            )
            if not reconciled:
                log.critical(
                    "moderation challenge mute lost generation and could not reconcile | "
                    "group=%s user=%s",
                    group_id,
                    user_id,
                )
            return True
        sent = await bot.send_message(
            group_id,
            build_moderation_prompt_text(
                user_id=user_id,
                display_name=display_name,
                reason=reason,
                timeout_seconds=timeout_seconds,
            ),
            parse_mode="HTML",
            reply_markup=build_group_prompt_keyboard(user_id),
        )
        prompt_message_id = int(getattr(sent, "message_id", 0) or 0)

        activation_task = asyncio.create_task(
            commit_prepared_join_verification(
                session,
                prepared=prepared,
                prompt_message_id=prompt_message_id,
                deadline_at=deadline,
            ),
            name=f"moderation-challenge-activate:{group_id}:{user_id}",
        )
        try:
            activated = await asyncio.shield(activation_task)
        except asyncio.CancelledError:
            try:
                activated = await activation_task
            except Exception:
                activated = False
                log.exception(
                    "moderation challenge activation failed while cancellation was pending | "
                    "group=%s user=%s",
                    group_id,
                    user_id,
                )
            raise
        if not activated:
            compensation_attempted = True
            _reconciled, superseded = await _shield_compensate_moderation_challenge(
                bot=bot,
                session=session,
                session_factory=session_factory,
                prepared=prepared,
                prompt_message_id=prompt_message_id,
                restriction_applied=restriction_applied,
            )
            # A superseding release/challenge is authoritative. Do not let the
            # caller fall through to an older warn/ban verdict after cleanup.
            return bool(superseded)
    except asyncio.CancelledError:
        if not activated and not compensation_attempted:
            compensation_attempted = True
            await _shield_compensate_moderation_challenge(
                bot=bot,
                session=session,
                session_factory=session_factory,
                prepared=prepared,
                prompt_message_id=prompt_message_id,
                restriction_applied=restriction_applied,
            )
        raise
    except Exception:
        log.exception(
            "moderation challenge setup failed | group=%s user=%s",
            group_id,
            user_id,
        )
        if not activated and not compensation_attempted:
            compensation_attempted = True
            _reconciled, superseded = await _shield_compensate_moderation_challenge(
                bot=bot,
                session=session,
                session_factory=session_factory,
                prepared=prepared,
                prompt_message_id=prompt_message_id,
                restriction_applied=restriction_applied,
            )
            if superseded:
                return True
        return False
    log.info(
        "moderation challenge issued | group=%s user=%s timeout=%ss",
        group_id,
        user_id,
        timeout_seconds,
    )
    return True


async def warn_if_bot_cannot_verify(
    bot: Bot,
    settings: Settings,
    session_factory: "async_sessionmaker[AsyncSession] | None" = None,
) -> bool:
    """Startup self-check: verification silently does nothing unless the
    bot is a group admin with the restrict right.

    Telegram only delivers chat_member updates (member joins) to admin bots,
    and restrict_chat_member requires can_restrict_members. Checks every
    authorized group; returns True when all of them are in place.
    """
    if session_factory is None:
        return False
    from bot.services.authz import list_authorized_groups

    async with session_factory() as session:
        rows = await list_authorized_groups(session, include_inactive=True)
    group_ids = [int(row.group_id) for row in rows]
    if not group_ids:
        log.warning(
            "真人验证已启用，但当前没有任何已授权群（/authgroup），验证不会生效。"
        )
        return False

    try:
        me = await bot.me()
    except Exception:
        log.warning("join verification self-check failed: cannot resolve bot identity")
        return False

    all_ok = True
    for group_id in group_ids:
        try:
            member = await bot.get_chat_member(group_id, me.id)
        except Exception as exc:
            if telegram_group_is_unreachable_error(exc):
                changed, _ = await quarantine_unreachable_authorized_group(
                    session_factory,
                    group_id,
                )
                log.warning(
                    "join verification self-check marked group unreachable | "
                    "group=%s changed=%s error=%s",
                    group_id,
                    changed,
                    exc,
                )
            else:
                log.warning(
                    "join verification self-check failed: cannot query bot membership "
                    "in group %s (is the bot in the group?): %s",
                    group_id,
                    exc,
                )
            all_ok = False
            continue

        status = _chat_member_status_value(member)
        if status in {"left", "kicked"}:
            changed, _ = await quarantine_unreachable_authorized_group(
                session_factory,
                group_id,
            )
            log.warning(
                "join verification self-check marked group absent | "
                "group=%s status=%s changed=%s",
                group_id,
                status,
                changed,
            )
            all_ok = False
            continue
        can_restrict = bool(getattr(member, "can_restrict_members", False))
        if status == "administrator" and getattr(member, "can_delete_messages", None) is False:
            log.warning(
                "群 %s 缺少「删除消息」权限，无法清理成员抢发的消息及入群、移除公告。",
                group_id,
            )
        operational = bool(
            status == "creator" or status == "administrator" and can_restrict
        )
        async with session_factory() as session:
            changed = await set_group_bot_present(
                session,
                group_id,
                present=True,
            )
            resumed = (
                await resume_group_verification_recovery(session, group_id)
                if changed and operational
                else 0
            )
            refreshed = (
                await extend_pending_verification_deadlines(
                    session,
                    settings=settings,
                    group_id=group_id,
                )
                if changed and operational
                else 0
            )
            await session.commit()
        if changed:
            log.info(
                "join verification self-check restored authorized group | "
                "group=%s operational=%s recovery_resumed=%s "
                "pending_refreshed=%s",
                group_id,
                operational,
                resumed,
                refreshed,
            )
        if operational:
            clear_group_permission_backoff(bot, group_id, "can_restrict_members")
            continue
        start_group_permission_backoff(bot, group_id, "can_restrict_members")
        log.warning(
            "真人验证已启用，但 bot 在群 %s 中%s：禁言/踢人需要「封禁用户」权限，"
            "入群事件也只会推送给管理员 bot。请将 bot 提升为管理员并勾选 Ban users，"
            "否则入群验证和消息审查质询不会生效。",
            group_id,
            "不是管理员" if status != "administrator" else "缺少「封禁用户」权限",
        )
        all_ok = False
    return all_ok


async def maybe_send_private_verification(
    message: Message,
    session: AsyncSession,
    settings: Settings,
    *,
    group_id: int | None = None,
) -> bool:
    """Handle /start in private chat for a user with a pending verification.

    Returns True when the Mini App button was sent (the caller should not
    fall through to the normal welcome text).
    """
    user = getattr(message, "from_user", None)
    if user is None:
        return False

    record = (
        await get_join_verification(session, int(group_id), user.id)
        if group_id is not None
        else await get_pending_verification_for_user(session, user.id)
    )
    if record is None:
        return False
    if (
        record.kind == VERIFICATION_KIND_MODERATION
        and not bool(getattr(record, "ban_on_timeout", False))
    ):
        # A moderation row without an explicit ban-rule snapshot must never
        # receive a challenge that promises a ban on failure. Queue it for the
        # sweeper's compensating unban/permission restore instead.
        release_at = now_shanghai_naive() - timedelta(seconds=1)
        queued = await session.execute(
            update(JoinVerification)
            .where(
                JoinVerification.id == int(record.id),
                JoinVerification.status == VERIFICATION_STATUS_PENDING,
                JoinVerification.ban_on_timeout.is_not(True),
            )
            .values(
                status=VERIFICATION_STATUS_UNBANNING,
                lease_until=release_at,
            )
        )
        if int(queued.rowcount or 0):
            await session.commit()
            log.warning(
                "private moderation challenge refused without ban authorization | "
                "group=%s user=%s",
                record.group_id,
                record.user_id,
            )
        else:
            await session.rollback()
        return False
    if verification_deadline_passed(record.deadline_at):
        # The sweeper will kick shortly; a fresh button would be useless.
        return False
    provider = normalize_verification_provider(record.provider)
    if not verification_service_ready(settings, provider):
        return False

    # Reaching the private chat is when the interactive solve actually starts;
    # the original deadline started at join/challenge time and may already be
    # mostly consumed by the group-prompt hop. Restart the window here so an
    # hCaptcha image challenge cannot be raced by the sweeper mid-solve.
    # Capped at 3x the timeout since issuance: repeated /start must not defer
    # the kick/ban forever.
    record_group_settings: dict | None = None
    if record.kind == VERIFICATION_KIND_RAID:
        from bot.db.models import Group

        group_row = await session.get(Group, int(record.group_id))
        if group_row is not None and isinstance(group_row.settings, dict):
            record_group_settings = group_row.settings
    timeout_seconds = verification_timeout_seconds_for_kind(
        settings, record.kind, record_group_settings
    )
    now = now_shanghai_naive()
    lifetime_cap = (record.created_at or now) + timedelta(seconds=3 * timeout_seconds)
    fresh_deadline = min(now + timedelta(seconds=timeout_seconds), lifetime_cap)
    shown_deadline = record.deadline_at
    if fresh_deadline > record.deadline_at:
        # Targeted UPDATE instead of mutating the ORM row: a concurrent pass
        # may have consumed the record, and 0 matched rows must not raise.
        result = await session.execute(
            update(JoinVerification)
            .where(
                JoinVerification.id == record.id,
                JoinVerification.deadline_at < fresh_deadline,
            )
            .values(deadline_at=fresh_deadline)
        )
        await session.commit()
        if result.rowcount:
            shown_deadline = fresh_deadline

    # The no-extension path above only performed SELECTs. Explicitly release
    # that transaction as well before waiting on Telegram; otherwise repeated
    # private /start requests can occupy the connection pool for the full Bot
    # API timeout even though no further database state is needed to render the
    # already-snapshotted challenge.
    await session.commit()
    sent = await message.answer(
        build_private_challenge_text(
            deadline_at=shown_deadline,
            kind=record.kind,
            reason=record.reason,
        ),
        parse_mode="HTML",
        reply_markup=build_private_challenge_keyboard(
            settings,
            provider,
            int(record.id),
        ),
    )
    raw_message_id = getattr(sent, "message_id", 0)
    private_message_id = raw_message_id if isinstance(raw_message_id, int) else 0
    if private_message_id > 0:
        bot = getattr(message, "bot", None)
        recorded, previous_id = await record_private_challenge_message(
            session,
            verification_id=int(record.id),
            message_id=private_message_id,
        )
        if bot is not None:
            if not recorded:
                # The record went terminal while this send was in flight; the
                # terminal owner only saw the previous id, so retire the fresh
                # entry here instead of leaving a live button behind.
                await close_private_challenge_message(
                    bot,
                    int(user.id),
                    private_message_id,
                )
            elif previous_id:
                await close_private_challenge_message(
                    bot,
                    int(user.id),
                    previous_id,
                    text=PRIVATE_CHALLENGE_SUPERSEDED_TEXT,
                )
    log.info(
        "verification mini app sent | kind=%s group=%s user=%s",
        record.kind,
        record.group_id,
        user.id,
    )
    return True


class JoinVerificationSweeper:
    """Background loop enforcing verification deadlines.

    Each pass shares a bounded batch between timeouts and durable recoveries.
    Only the current lease holder may retire a challenge or defer its intent.
    """

    def __init__(
        self,
        *,
        bot: Bot,
        session_factory: async_sessionmaker[AsyncSession],
        check_interval_seconds: float = 30.0,
        settings: Settings | None = None,
    ) -> None:
        self.bot = bot
        self.session_factory = session_factory
        self.check_interval_seconds = max(5.0, float(check_interval_seconds))
        self.settings = settings
        self._paused_providers: set[str] = set()

    async def run_forever(self) -> None:
        log.info("verification sweeper started")
        consecutive_failures = 0
        while True:
            try:
                async with asyncio.timeout(_VERIFICATION_SWEEP_DEADLINE_SECONDS):
                    await self.sweep_once()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                log.exception("join verification sweep failed")
                consecutive_failures = record_background_failure(
                    service="join verification sweeper",
                    previous_failures=consecutive_failures,
                    error=exc,
                )
            else:
                consecutive_failures = 0
            await asyncio.sleep(self.check_interval_seconds)

    async def sweep_once(self) -> int:
        # A full batch of slow Telegram calls can exceed the runner watchdog.
        # Stop admitting work once the original claim window closes; queued
        # leases are then eligible for a future pass without any mutation.
        admission_deadline = time.monotonic() + min(
            PREPARING_LEASE_SECONDS, TERMINAL_LEASE_SECONDS
        )
        async with self.session_factory() as session:
            now = now_shanghai_naive()
            unavailable_providers: set[str] = set()
            if self.settings is not None:
                for provider in sorted(VERIFICATION_PROVIDERS):
                    if verification_service_ready(self.settings, provider):
                        continue
                    unavailable_providers.add(provider)
                    extended = await extend_pending_verification_deadlines(
                        session,
                        settings=self.settings,
                        now=now,
                        provider=provider,
                    )
                    if extended and provider not in self._paused_providers:
                        log.warning(
                            "verification timeout enforcement paused | provider=%s reason=%s "
                            "pending_extended=%d",
                            provider,
                            turnstile_runtime_configuration_issue(self.settings, provider)
                            or f"{provider} 配置不完整",
                            extended,
                        )
                resumed = self._paused_providers - unavailable_providers
                for provider in sorted(resumed):
                    log.info(
                        "verification timeout enforcement resumed | provider=%s",
                        provider,
                    )
                self._paused_providers = unavailable_providers
                await session.commit()
            expired_preparing = await list_expired_preparing_verifications(
                session,
                now=now,
            )
            preparing_claimed: list[JoinVerification] = []
            for record in expired_preparing:
                recovery_lease = now + timedelta(seconds=PREPARING_LEASE_SECONDS)
                won = await lease_expired_preparing_verification(
                    session,
                    record=record,
                    now=now,
                    lease_until=recovery_lease,
                )
                if won:
                    preparing_claimed.append(record)

            expired = await list_expired_verifications(session, now=now)
            if not expired and not preparing_claimed:
                return 0
            claimed: list[JoinVerification] = []
            authorization_cache: dict[int, bool] = {}
            for record in expired:
                group_id = int(record.group_id)
                authorized = authorization_cache.get(group_id)
                if authorized is None:
                    authorized = await is_group_authorized(session, group_id)
                    authorization_cache[group_id] = authorized
                record_status = str(
                    getattr(record, "status", VERIFICATION_STATUS_PENDING)
                    or VERIFICATION_STATUS_PENDING
                )
                safe_release_moderation = bool(
                    record_status != VERIFICATION_STATUS_UNBANNING
                    and record.kind == VERIFICATION_KIND_MODERATION
                    and not bool(getattr(record, "ban_on_timeout", False))
                )
                record_provider = normalize_verification_provider(record.provider)
                if (
                    authorized
                    and record_status == VERIFICATION_STATUS_PENDING
                    and not safe_release_moderation
                    and (
                        record_provider in unavailable_providers
                        or self.settings is not None
                        and not verification_service_ready(self.settings, record_provider)
                    )
                ):
                    if self.settings is not None:
                        timeout_seconds = verification_timeout_seconds_for_kind(
                            self.settings, record.kind
                        )
                        record.deadline_at = now + timedelta(seconds=timeout_seconds)
                    continue
                lease_until = now + timedelta(seconds=TERMINAL_LEASE_SECONDS)
                if record_status == VERIFICATION_STATUS_UNBANNING or safe_release_moderation:
                    target_status = VERIFICATION_STATUS_UNBANNING
                elif record_status == VERIFICATION_STATUS_RELEASING or (
                    not authorized and record_status == VERIFICATION_STATUS_PENDING
                ):
                    target_status = VERIFICATION_STATUS_RELEASING
                else:
                    target_status = VERIFICATION_STATUS_ENFORCING
                won = await lease_expired_join_verification(
                    session,
                    record=record,
                    now=now,
                    lease_until=lease_until,
                    target_status=target_status,
                )
                if not won:
                    continue
                if safe_release_moderation:
                    log.warning(
                        "moderation challenge converted to safe release | "
                        "reason=ban_not_authorized group=%s user=%s",
                        record.group_id,
                        record.user_id,
                    )
                elif not authorized and record_status == VERIFICATION_STATUS_PENDING:
                    log.info(
                        "verification enforcement converted to release | "
                        "reason=group_unauthorized group=%s user=%s",
                        record.group_id,
                        record.user_id,
                    )
                claimed.append(record)
            # Persist leases before Telegram calls.  A crash/cancellation leaves
            # the record recoverable after lease_until instead of orphaning a
            # muted/banned member with no durable work item.
            await session.commit()

        async def enforce_claimed(record: JoinVerification) -> None:
            # Re-read policy after the lease wait so a concurrent /unban (or a
            # newly protected owner) wins before any Telegram mutation.
            if not await self._renew_terminal_record(
                record,
                status=VERIFICATION_STATUS_ENFORCING,
            ):
                return
            lease_until = getattr(record, "lease_until", None)
            if lease_until is None:
                return
            protected_owner = bool(
                self.settings is not None
                and is_super_admin_user_id(record.user_id, self.settings)
            )
            async with self.session_factory() as policy_session:
                lease_is_current = await join_verification_lease_is_current(
                    policy_session,
                    verification_id=int(record.id),
                    lease_until=lease_until,
                    status=VERIFICATION_STATUS_ENFORCING,
                )
                globally_banned = await is_globally_banned(
                    policy_session,
                    int(record.user_id),
                )
            if not lease_is_current:
                return
            log.info(
                "verification timeout | kind=%s group=%s user=%s",
                record.kind,
                record.group_id,
                record.user_id,
            )
            # Snapshot before the removal: the ban/kick below emits a leave
            # update whose handler clears the live join marker concurrently,
            # and the post-removal sweep still needs the membership window.
            residue_marker = member_join_marker(
                int(record.group_id), int(record.user_id)
            )
            shown = html.escape(
                (record.display_name or "").strip() or str(record.user_id)
            )
            if protected_owner:
                if not await self._recover_protected_owner(record):
                    return
                await self._finalize_prompt(
                    record,
                    build_verification_progress_text(
                        kind=record.kind,
                        status="已通过",
                        completed="已确认最高管理员身份",
                        current="发言权限已恢复",
                        action=f"<b>{shown}</b> 无需完成消息审查验证。",
                    ),
                )
                return
            if globally_banned:
                # The registry is policy, not proof that Telegram enforcement
                # succeeded in this group. Re-apply the idempotent ban so the
                # remote state and mandatory revoke_messages flag are confirmed.
                enforcement = await ban_member_result(
                    self.bot,
                    record.group_id,
                    record.user_id,
                )
                if enforcement.final_banned is not True:
                    deferred = await self._defer_terminal_record(
                        record,
                        status=VERIFICATION_STATUS_ENFORCING,
                        failure=_telegram_recovery_from_ban_enforcement(
                            enforcement
                        ),
                    )
                    log.warning(
                        "global-ban verification enforcement failed; deferred | "
                        "group=%s user=%s deferred=%s",
                        record.group_id,
                        record.user_id,
                        deferred,
                    )
                    return
                # revoke_messages only hides history from the banned account;
                # the join announcement, raced-in residue, and "X was removed"
                # notice stay visible to everyone else and would keep the
                # unverified name exposed after removal.
                await retract_removed_member_residue(
                    self.bot,
                    int(record.group_id),
                    int(record.user_id),
                    marker=residue_marker,
                )
                completed = await self._complete_enforcement(record)
                if not completed:
                    await self._reconcile_lost_moderation_ban(record)
                    return
                await self._retire_prompts(record)
                return
            if record.kind == VERIFICATION_KIND_MODERATION:
                if not bool(getattr(record, "ban_on_timeout", False)):
                    # Defense in depth: classification above should have sent
                    # this row through unbanning. If a future routing change
                    # regresses, convert the exact lease before any Telegram
                    # ban call instead of trusting kind="moderation" alone.
                    lease_until = getattr(record, "lease_until", None)
                    if lease_until is None:
                        return
                    async with self.session_factory() as release_session:
                        converted = await release_session.execute(
                            update(JoinVerification)
                            .where(
                                JoinVerification.id == int(record.id),
                                JoinVerification.status
                                == VERIFICATION_STATUS_ENFORCING,
                                JoinVerification.lease_until == lease_until,
                                JoinVerification.ban_on_timeout.is_not(True),
                            )
                            .values(status=VERIFICATION_STATUS_UNBANNING)
                        )
                        if int(converted.rowcount or 0) != 1:
                            await release_session.rollback()
                            return
                        await release_session.commit()
                    record.status = VERIFICATION_STATUS_UNBANNING
                    await self._recover_unbanning(record)
                    return
                enforcement = await ban_member_result(
                    self.bot,
                    record.group_id,
                    record.user_id,
                )
                if enforcement.final_banned is not True:
                    deferred = await self._defer_terminal_record(
                        record,
                        status=VERIFICATION_STATUS_ENFORCING,
                        failure=_telegram_recovery_from_ban_enforcement(
                            enforcement
                        ),
                    )
                    log.warning(
                        "moderation verification timeout ban failed | "
                        "group=%s user=%s deferred=%s",
                        record.group_id,
                        record.user_id,
                        deferred,
                    )
                    return
                await retract_removed_member_residue(
                    self.bot,
                    int(record.group_id),
                    int(record.user_id),
                    marker=residue_marker,
                )
                if not await self._complete_enforcement(record, mark_banned=True):
                    return
                text = build_verification_progress_text(
                    kind=record.kind,
                    status="已超时",
                    completed="已暂停发言",
                    current="已在当前群封禁",
                    action=f"<b>{shown}</b> 未在时限内完成验证。",
                    details="请联系管理员处理。",
                )
            else:
                async def preserve_ban() -> bool:
                    async with self.session_factory() as session:
                        return await verification_release_blocked_by_ban(
                            session,
                            group_id=int(record.group_id),
                            user_id=int(record.user_id),
                        )

                kick_token = _LAST_KICK_RECOVERY_RESULT.set(None)
                try:
                    enforced = await kick_member(
                        self.bot,
                        record.group_id,
                        record.user_id,
                        preserve_ban=preserve_ban,
                    )
                    kick_result = _LAST_KICK_RECOVERY_RESULT.get() or (
                        _TelegramRecoveryResult(ok=bool(enforced))
                    )
                finally:
                    _LAST_KICK_RECOVERY_RESULT.reset(kick_token)
                if not kick_result.ok:
                    await self._defer_terminal_record(
                        record,
                        status=VERIFICATION_STATUS_ENFORCING,
                        failure=kick_result,
                    )
                    log.warning(
                        "join verification timeout kick failed; requeued | "
                        "group=%s user=%s",
                        record.group_id,
                        record.user_id,
                    )
                    return
                # A kicked (rejoinable) member's join announcement, raced-in
                # residue, and "X was removed" notice survive the temporary
                # ban; retract them so the unverified name is not left exposed.
                await retract_removed_member_residue(
                    self.bot,
                    int(record.group_id),
                    int(record.user_id),
                    marker=residue_marker,
                )
                if not await self._complete_enforcement(record):
                    await reconcile_stale_verification_restriction(
                        self.bot,
                        self.session_factory,
                        int(record.group_id),
                        int(record.user_id),
                    )
                    return
                if record.kind == VERIFICATION_KIND_PATROL:
                    text = build_verification_progress_text(
                        kind=record.kind,
                        status="已超时",
                        completed="已暂停发言",
                        current="已移出群聊",
                        action=f"<b>{shown}</b> 未在时限内完成资料巡检质询。",
                        details="未封禁，可重新加入后再次验证。",
                    )
                elif record.kind == VERIFICATION_KIND_RAID:
                    text = build_verification_progress_text(
                        kind=record.kind,
                        status="已超时",
                        completed="已暂停发言",
                        current="已移出群聊",
                        action=f"<b>{shown}</b> 未在时限内完成爆破防护质询。",
                        details="未封禁，可重新加入后再次验证。",
                    )
                else:
                    # A timed-out joiner never verified: spoiler the name like
                    # the challenge prompt so an ad display name gets no passive
                    # exposure through the terminal notice either. The ID keeps
                    # the account identifiable for admins.
                    spoilered = spoiler_display_name(
                        record.display_name or "", record.user_id
                    )
                    text = build_verification_progress_text(
                        kind=record.kind,
                        status="已超时",
                        completed="已加入群聊",
                        current="已移出群聊",
                        action=(
                            f"<b>{spoilered}</b>（ID: <code>{record.user_id}</code>）"
                            "未在时限内完成验证。"
                        ),
                        details="可重新加入后再次验证。",
                    )
            await self._finalize_prompt(record, text)

        semaphore = asyncio.Semaphore(4)
        skipped = 0

        async def run_bounded(record: JoinVerification) -> None:
            nonlocal skipped
            async with semaphore:
                if time.monotonic() >= admission_deadline:
                    skipped += 1
                    return
                try:
                    async with asyncio.timeout(45.0):
                        status = record.status
                        if group_permission_retry_delay(
                            self.bot, record.group_id, "can_restrict_members"
                        ):
                            # A known chat-wide denial need not be rediscovered
                            # for every user. Do not drop the recovery intent.
                            failure = _TelegramRecoveryResult(
                                ok=False, operator_action_required=True
                            )
                            if status == VERIFICATION_STATUS_PREPARING:
                                await self._defer_prepared_record(
                                    _prepared_snapshot(record), failure
                                )
                            else:
                                await self._defer_terminal_record(
                                    record, status=status, failure=failure
                                )
                        elif status == VERIFICATION_STATUS_PREPARING:
                            await self._recover_preparing(record)
                        elif status == VERIFICATION_STATUS_RELEASING:
                            await self._recover_releasing(record)
                        elif status == VERIFICATION_STATUS_UNBANNING:
                            await self._recover_unbanning(record)
                        elif not authorization_cache[record.group_id]:
                            await self._recover_unauthorized_enforcing(record)
                        else:
                            await enforce_claimed(record)
                except asyncio.CancelledError:
                    await self._queue_orphaned_prompts(record)
                    raise
                except Exception:
                    log.exception(
                        "verification sweep operation failed | operation=%s:%s",
                        record.status,
                        record.id,
                    )
                    await self._queue_orphaned_prompts(record)

        # Preserve the SQL round-robin order at the semaphore too. Expired
        # preparations have a separate budget and must not monopolise it.
        await asyncio.gather(
            *(
                run_bounded(record)
                for pair in zip_longest(claimed, preparing_claimed)
                for record in pair
                if record is not None
            )
        )
        if skipped:
            log.warning("verification sweep claim window elapsed | left_for_retry=%s", skipped)
        return len(claimed) + len(preparing_claimed) - skipped

    async def _queue_orphaned_prompts(self, record: JoinVerification) -> None:
        """A timeout may interrupt cleanup *after* the terminal commit.

        Never schedule a live prompt, including a shared raid/patrol prompt
        or one now owned by another generation. Existing jobs coalesce.
        """
        group_prompt = int(record.prompt_message_id or 0)
        private_prompt = int(record.private_message_id or 0)
        if not group_prompt and not private_prompt:
            return
        try:
            async with self.session_factory() as session:
                if group_prompt and await session.scalar(
                    select(JoinVerification.id).where(
                        JoinVerification.group_id == record.group_id,
                        JoinVerification.prompt_message_id == group_prompt,
                    ).limit(1)
                ):
                    group_prompt = 0
                if private_prompt and await session.scalar(
                    select(JoinVerification.id).where(
                        JoinVerification.user_id == record.user_id,
                        JoinVerification.private_message_id == private_prompt,
                    ).limit(1)
                ):
                    private_prompt = 0
            if group_prompt:
                await schedule_message_id_delete_durable(
                    record.group_id, group_prompt, max(5, self._moderation_auto_delete_seconds())
                )
            if private_prompt:
                await schedule_message_id_delete_durable(record.user_id, private_prompt, 5)
        except Exception:
            log.exception("interrupted verification cleanup failed | record=%s", record.id)

    async def _retire_prompts(self, record: JoinVerification) -> None:
        """Close detached entries without announcing an unconfirmed outcome."""
        await retire_verification_prompt(
            self.bot,
            self.session_factory,
            group_id=int(record.group_id),
            message_id=int(record.prompt_message_id or 0),
            kind=record.kind,
        )
        await close_private_challenge_message(
            self.bot,
            int(record.user_id),
            int(record.private_message_id or 0),
        )

    async def _recover_preparing(self, record: JoinVerification) -> bool:
        """Restore and delete an expired preparation after owning its lease."""
        prepared = _prepared_snapshot(record)
        async with self.session_factory() as session:
            renewed = await renew_prepared_join_verification(
                session,
                prepared=prepared,
            )
            if renewed is None:
                await session.rollback()
                return False
            await session.commit()
            prepared = renewed
            blocked = await verification_release_blocked_by_ban(
                session,
                group_id=prepared.group_id,
                user_id=prepared.user_id,
            )
        if not blocked:
            log.warning(
                "recovering expired verification preparation | kind=%s group=%s user=%s",
                prepared.kind,
                prepared.group_id,
                prepared.user_id,
            )
            restore_result = await _restore_member_permissions_result(
                self.bot,
                prepared.group_id,
                prepared.user_id,
            )
            if not restore_result.ok:
                await self._defer_prepared_record(prepared, restore_result)
                return False
        async with self.session_factory() as session:
            deleted = await delete_prepared_join_verification(
                session,
                prepared=prepared,
            )
            if not deleted:
                await session.rollback()
                return False
            await session.commit()
        await self._retire_prompts(record)
        return True

    async def _recover_releasing(self, record: JoinVerification) -> bool:
        """Finish a crashed pass/approval/deauthorization permission release."""
        if not await self._renew_terminal_record(
            record,
            status=VERIFICATION_STATUS_RELEASING,
        ):
            return False
        lease_until = getattr(record, "lease_until", None)
        if lease_until is None:
            return False
        async with self.session_factory() as session:
            blocked = await verification_release_blocked_by_ban(
                session,
                group_id=int(record.group_id),
                user_id=int(record.user_id),
            )
        if not blocked:
            restore_result = await _restore_member_permissions_result(
                self.bot,
                int(record.group_id),
                int(record.user_id),
            )
            if not restore_result.ok:
                await self._defer_terminal_record(
                    record,
                    status=VERIFICATION_STATUS_RELEASING,
                    failure=restore_result,
                )
                return False
        async with self.session_factory() as session:
            completed = await complete_leased_join_verification(
                session,
                verification_id=int(record.id),
                lease_until=lease_until,
                status=VERIFICATION_STATUS_RELEASING,
            )
            if not completed:
                await session.rollback()
                return False
            await session.commit()
        await self._retire_prompts(record)
        return True

    async def _recover_unbanning(self, record: JoinVerification) -> bool:
        """Reconcile a manual unban or ban fan-out with current policy."""

        if not await self._renew_terminal_record(
            record,
            status=VERIFICATION_STATUS_UNBANNING,
        ):
            return False
        lease_until = getattr(record, "lease_until", None)
        if lease_until is None:
            return False

        async def preserve_ban() -> bool:
            async with self.session_factory() as session:
                return await verification_release_blocked_by_ban(
                    session,
                    group_id=int(record.group_id),
                    user_id=int(record.user_id),
                )

        async def restriction_required() -> bool:
            async with self.session_factory() as session:
                return await verification_restriction_required(
                    session,
                    group_id=int(record.group_id),
                    user_id=int(record.user_id),
                )

        result = await reconcile_moderation_ban_after_lost_lease_result(
            self.bot,
            int(record.group_id),
            int(record.user_id),
            preserve_ban,
            restriction_required=restriction_required,
        )
        if not result.ok:
            if (
                result.invalid_ban_target
                and await self._retire_invalid_ban_journal(record, lease_until)
            ):
                return True
            await self._defer_terminal_record(
                record,
                status=VERIFICATION_STATUS_UNBANNING,
                failure=result,
            )
            return False
        async with self.session_factory() as session:
            completed = await complete_leased_join_verification(
                session,
                verification_id=int(record.id),
                lease_until=lease_until,
                status=VERIFICATION_STATUS_UNBANNING,
            )
            if completed:
                await session.commit()
            else:
                await session.rollback()
                return False
        await self._retire_prompts(record)
        return True

    async def _retire_invalid_ban_journal(
        self, record: JoinVerification, lease_until: datetime
    ) -> bool:
        """Retire only an impossible re-ban, never a pending unban/restore.

        Global fan-out uses the same journal as manual unbans. The durable
        policy remains authoritative on joins and messages. Claim the exact
        generation first, then check the policy again in the same transaction;
        rollback protects an unban that won while Telegram was in flight.
        """
        async with self.session_factory() as session:
            completed = await complete_leased_join_verification(
                session,
                verification_id=int(record.id),
                lease_until=lease_until,
                status=VERIFICATION_STATUS_UNBANNING,
            )
            if not completed or not await verification_release_blocked_by_ban(
                session, group_id=record.group_id, user_id=record.user_id
            ):
                await session.rollback()
                return False
            await record_ban_event(
                session,
                group_id=record.group_id,
                target_user_id=record.user_id,
                action="ban",
                source="ban_reconciliation",
                outcome="failed",
                reason="PARTICIPANT_ID_INVALID，保留封禁策略，等待入群或发言时重新执行",
                reference_type="join_verification",
                reference_id=record.id,
            )
            await session.commit()
        log.info(
            "ban journal retired | reason=PARTICIPANT_ID_INVALID policy=preserved "
            "group=%s user=%s",
            record.group_id,
            record.user_id,
        )
        await self._retire_prompts(record)
        return True

    async def _recover_unauthorized_enforcing(
        self,
        record: JoinVerification,
    ) -> bool:
        """Stop deauthorized enforcement and clear any legacy half-kick ban."""
        if not await self._renew_terminal_record(
            record,
            status=VERIFICATION_STATUS_ENFORCING,
        ):
            return False
        lease_until = getattr(record, "lease_until", None)
        if lease_until is None:
            return False
        async with self.session_factory() as session:
            blocked = await verification_release_blocked_by_ban(
                session,
                group_id=int(record.group_id),
                user_id=int(record.user_id),
            )
        if not blocked:
            async def preserve_ban() -> bool:
                async with self.session_factory() as session:
                    return await verification_release_blocked_by_ban(
                        session,
                        group_id=int(record.group_id),
                        user_id=int(record.user_id),
                    )

            unban_result = await _ensure_kick_unbanned_result(
                self.bot,
                int(record.group_id),
                int(record.user_id),
                preserve_ban,
            )
            if not unban_result.ok:
                await self._defer_terminal_record(
                    record,
                    status=VERIFICATION_STATUS_ENFORCING,
                    failure=unban_result,
                )
                return False
            blocked = await preserve_ban()
            if not blocked:
                restore_result = await _restore_member_permissions_result(
                    self.bot,
                    int(record.group_id),
                    int(record.user_id),
                )
                restored = restore_result.ok
            else:
                restore_result = _TelegramRecoveryResult(ok=True)
                restored = True
            if not restored:
                try:
                    member = await self.bot.get_chat_member(
                        int(record.group_id),
                        int(record.user_id),
                    )
                    if _chat_member_status_value(member) not in {
                        "left",
                        "kicked",
                    }:
                        await self._defer_terminal_record(
                            record,
                            status=VERIFICATION_STATUS_ENFORCING,
                            failure=restore_result,
                        )
                        return False
                except Exception as exc:
                    lookup_failure = _TelegramRecoveryResult(
                        ok=False,
                        error=exc,
                        group_unreachable=telegram_group_is_unreachable_error(exc),
                        operator_action_required=telegram_group_requires_operator_action(exc),
                    )
                    await self._defer_terminal_record(
                        record,
                        status=VERIFICATION_STATUS_ENFORCING,
                        failure=(
                            lookup_failure
                            if lookup_failure.group_unreachable
                            or lookup_failure.operator_action_required
                            else restore_result
                        ),
                    )
                    return False
        async with self.session_factory() as session:
            completed = await complete_leased_join_verification(
                session,
                verification_id=int(record.id),
                lease_until=lease_until,
                status=VERIFICATION_STATUS_ENFORCING,
            )
            if completed:
                await session.commit()
            else:
                await session.rollback()
        if completed:
            await self._retire_prompts(record)
        return completed

    async def _recover_protected_owner(self, record: JoinVerification) -> bool:
        """Never let any verification kind kick/ban the configured owner."""
        unban_result = await _ensure_kick_unbanned_result(
            self.bot,
            int(record.group_id),
            int(record.user_id),
        )
        if not unban_result.ok:
            await self._defer_terminal_record(
                record,
                status=VERIFICATION_STATUS_ENFORCING,
                failure=unban_result,
            )
            return False
        restore_result = await _restore_member_permissions_result(
            self.bot,
            int(record.group_id),
            int(record.user_id),
        )
        if not restore_result.ok:
            await self._defer_terminal_record(
                record,
                status=VERIFICATION_STATUS_ENFORCING,
                failure=restore_result,
            )
            return False
        return await self._complete_enforcement(record)

    def _recovery_retry_seconds(
        self,
        group_id: int,
        failure: _TelegramRecoveryResult | None,
    ) -> int:
        if failure is not None and failure.group_unreachable:
            return UNREACHABLE_GROUP_RETRY_SECONDS
        if failure is not None and failure.operator_action_required:
            if failure.error and telegram_group_requires_operator_action(failure.error):
                start_group_permission_backoff(self.bot, group_id, "can_restrict_members")
            return OPERATOR_ACTION_RETRY_SECONDS
        return RECOVERY_RETRY_SECONDS

    async def _defer_prepared_record(
        self,
        prepared: PreparedVerification,
        failure: _TelegramRecoveryResult | None = None,
    ) -> bool:
        if failure is not None and failure.group_unreachable:
            await quarantine_unreachable_authorized_group(
                self.session_factory,
                prepared.group_id,
            )
        retry_seconds = self._recovery_retry_seconds(prepared.group_id, failure)
        retry_at = now_shanghai_naive() + timedelta(seconds=retry_seconds)
        async with self.session_factory() as session:
            renewed = await renew_prepared_join_verification(
                session,
                prepared=prepared,
                lease_until=retry_at,
            )
            if renewed is None:
                await session.rollback()
                return False
            await session.commit()
        log.warning(
            "verification recovery deferred | status=%s group=%s user=%s "
            "retry_in=%ss unreachable=%s operator_action=%s",
            VERIFICATION_STATUS_PREPARING,
            prepared.group_id,
            prepared.user_id,
            retry_seconds,
            bool(failure and failure.group_unreachable),
            bool(failure and failure.operator_action_required),
        )
        return True

    async def _defer_terminal_record(
        self,
        record: JoinVerification,
        *,
        status: str,
        failure: _TelegramRecoveryResult | None = None,
    ) -> bool:
        lease_until = getattr(record, "lease_until", None)
        if lease_until is None:
            return False
        if failure is not None and failure.group_unreachable:
            await quarantine_unreachable_authorized_group(
                self.session_factory,
                int(record.group_id),
            )
        retry_seconds = self._recovery_retry_seconds(record.group_id, failure)
        retry_at = now_shanghai_naive() + timedelta(seconds=retry_seconds)
        # Expired buttons cannot be used to solve a terminal challenge. Close
        # them even if removal requires admin intervention. Inaccessible chats
        # keep the IDs for when the bot rejoins.
        close_prompts = bool(
            failure
            and failure.operator_action_required
            and not failure.group_unreachable
            and (record.prompt_message_id or record.private_message_id)
        )
        async with self.session_factory() as session:
            renewed = await renew_join_verification_lease(
                session,
                verification_id=int(record.id),
                lease_until=lease_until,
                new_lease_until=retry_at,
                status=status,
            )
            if not renewed:
                await session.rollback()
                return False
            if (
                close_prompts
                and record.prompt_message_id
                and record.kind in SHARED_PROMPT_VERIFICATION_KINDS
            ):
                # While the lease update holds the SQLite writer lock, pass
                # ownership to another row if possible. The last holder must
                # keep the ID until deletion succeeds, including across crashes.
                other_owner = await session.scalar(
                    select(JoinVerification.id).where(
                        JoinVerification.id != record.id,
                        JoinVerification.group_id == record.group_id,
                        JoinVerification.prompt_message_id == record.prompt_message_id,
                    ).limit(1)
                )
                if other_owner is not None:
                    await session.execute(
                        update(JoinVerification)
                        .where(JoinVerification.id == record.id)
                        .values(prompt_message_id=0)
                    )
                    record.prompt_message_id = 0
            await session.commit()
        record.lease_until = retry_at
        if close_prompts:
            await self._close_deferred_prompts(record)
        report = (
            log.debug
            if failure and failure.operator_action_required and failure.error is None
            else log.warning
        )
        report(
            "verification recovery deferred | status=%s group=%s user=%s "
            "retry_in=%ss unreachable=%s operator_action=%s",
            status,
            record.group_id,
            record.user_id,
            retry_seconds,
            bool(failure and failure.group_unreachable),
            bool(failure and failure.operator_action_required),
        )
        return True

    async def _close_deferred_prompts(self, record: JoinVerification) -> None:
        """Keep failed prompt IDs for the next recovery, even on cancellation."""
        cleared = {}
        if record.prompt_message_id and await delete_verification_prompt(
            self.bot, record.group_id, record.prompt_message_id, require_deletion=True
        ):
            cleared["prompt_message_id"] = 0
        if record.private_message_id and await close_private_challenge_message(
            self.bot, record.user_id, record.private_message_id
        ):
            cleared["private_message_id"] = 0
        if not cleared:
            return
        async with self.session_factory() as session:
            await session.execute(
                update(JoinVerification)
                .where(
                    JoinVerification.id == record.id,
                    JoinVerification.status == record.status,
                    JoinVerification.lease_until == record.lease_until,
                    JoinVerification.prompt_message_id == record.prompt_message_id,
                    JoinVerification.private_message_id == record.private_message_id,
                )
                .values(**cleared)
            )
            await session.commit()

    async def _renew_terminal_record(
        self,
        record: JoinVerification,
        *,
        status: str,
    ) -> bool:
        old_lease = getattr(record, "lease_until", None)
        if old_lease is None:
            return False
        new_lease = now_shanghai_naive() + timedelta(seconds=TERMINAL_LEASE_SECONDS)
        async with self.session_factory() as session:
            renewed = await renew_join_verification_lease(
                session,
                verification_id=int(record.id),
                lease_until=old_lease,
                new_lease_until=new_lease,
                status=status,
            )
            if not renewed:
                await session.rollback()
                return False
            await session.commit()
        record.lease_until = new_lease
        record.status = status
        return True

    async def _complete_enforcement(
        self,
        record: JoinVerification,
        *,
        mark_banned: bool = False,
    ) -> bool:
        lease_until = getattr(record, "lease_until", None)
        if lease_until is None:
            return False
        try:
            async with self.session_factory() as session:
                if mark_banned:
                    await mark_group_banned(session, record.group_id, record.user_id)
                completed = await complete_leased_join_verification(
                    session,
                    verification_id=record.id,
                    lease_until=lease_until,
                )
                if not completed:
                    await session.rollback()
                    if mark_banned:
                        await self._reconcile_lost_moderation_ban(record)
                    return False
                await session.commit()
                return True
        except asyncio.CancelledError:
            if mark_banned:
                await self._reconcile_lost_moderation_ban(record)
            raise
        except Exception:
            log.exception(
                "verification enforcement completion failed | group=%s user=%s",
                record.group_id,
                record.user_id,
            )
            if mark_banned:
                await self._reconcile_lost_moderation_ban(record)
            return False

    async def _reconcile_lost_moderation_ban(
        self,
        record: JoinVerification,
    ) -> bool:
        async def preserve_ban() -> bool:
            async with self.session_factory() as session:
                return await verification_release_blocked_by_ban(
                    session,
                    group_id=int(record.group_id),
                    user_id=int(record.user_id),
                )

        async def restriction_required() -> bool:
            async with self.session_factory() as session:
                return await verification_restriction_required(
                    session,
                    group_id=int(record.group_id),
                    user_id=int(record.user_id),
                )

        return await reconcile_moderation_ban_after_lost_lease(
            self.bot,
            int(record.group_id),
            int(record.user_id),
            preserve_ban,
            restriction_required=restriction_required,
        )

    async def _release_enforcement(self, record: JoinVerification) -> bool:
        lease_until = getattr(record, "lease_until", None)
        if lease_until is None:
            return False
        try:
            async with self.session_factory() as session:
                retry_lease = now_shanghai_naive() + timedelta(
                    seconds=RECOVERY_RETRY_SECONDS
                )
                released = await renew_join_verification_lease(
                    session,
                    verification_id=record.id,
                    lease_until=lease_until,
                    new_lease_until=retry_lease,
                    status=VERIFICATION_STATUS_ENFORCING,
                )
                await session.commit()
                if released:
                    record.lease_until = retry_lease
                return released
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception(
                "verification enforcement lease release failed | group=%s user=%s",
                record.group_id,
                record.user_id,
            )
            return False

    def _moderation_auto_delete_seconds(self) -> int:
        """Group's retention for moderation outcome notices ("审核通知")."""
        if self.settings is None:
            return 0
        return configured_auto_delete_seconds(self.settings, "moderation")

    async def _finalize_prompt(self, record: JoinVerification, text: str) -> None:
        # The member's name is already embedded in `text` (built by the sweep
        # loop), so each outcome is identifiable in both branches. The outcome
        # is a moderation notice ("审核通知"): honor the group's auto-delete
        # retention like the ban notice does.
        await close_private_challenge_message(
            self.bot,
            int(record.user_id),
            int(getattr(record, "private_message_id", 0) or 0),
        )
        seconds = self._moderation_auto_delete_seconds()
        # A patrol/raid prompt is shared by several members; editing it would
        # remove the warning and its challenge button for the others, so post
        # the outcome as a separate message instead. The final member also
        # retires the now unused challenge, independently of notice delivery.
        if record.kind in SHARED_PROMPT_VERIFICATION_KINDS:
            await retire_verification_prompt(
                self.bot,
                self.session_factory,
                group_id=record.group_id,
                message_id=int(record.prompt_message_id or 0),
                kind=record.kind,
            )
            try:
                sent = await _bounded_telegram_call(
                    self.bot.send_message(record.group_id, text, parse_mode="HTML"),
                    timeout_seconds=5.0,
                )
                await schedule_message_auto_delete_durable(sent, seconds)
            except Exception as exc:
                log.warning(
                    "verification timeout notice failed | kind=%s group=%s user=%s "
                    "prompt=%s error=%s: %s",
                    record.kind,
                    record.group_id,
                    record.user_id,
                    record.prompt_message_id,
                    type(exc).__name__,
                    sanitize_log_text(exc)[:240],
                )
            return
        message_id = int(record.prompt_message_id or 0)
        if not message_id:
            return
        if not await edit_verification_outcome(
            self.bot,
            record.group_id,
            message_id,
            text,
            seconds=seconds,
            schedule_cleanup=schedule_message_auto_delete_durable,
        ):
            # The database row is already terminal. Do not leave a clickable
            # keyboard behind when Telegram rejected the in-place edit.
            await delete_verification_prompt(
                self.bot,
                record.group_id,
                message_id,
            )
