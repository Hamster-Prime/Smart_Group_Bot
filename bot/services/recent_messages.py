"""Recent-message tracking for pre-mute residue cleanup.

``banChatMember(revoke_messages=True)`` only revokes the removed account's
view of prior history; other supergroup members keep seeing everything it
posted. A join-verification mute likewise only stops future messages: the
window between the join update and ``restrictChatMember`` landing lets a fast
sender leave spam that nothing retracts afterwards.

This module records the Telegram message ids each member recently sent per
group so verification and ban enforcement can delete that residue
retroactively. Ordinary traffic stays in a bounded in-memory buffer. Only
active join/removal windows are checkpointed so a process restart during a
challenge doesn't lose those IDs or require guessing which messages to delete.
"""
from __future__ import annotations

import asyncio
import logging
from collections import deque
from datetime import datetime, timedelta

from aiogram.exceptions import TelegramRetryAfter
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bot.db.models import MemberResidue
from bot.services.authz import is_group_authorized
from bot.services.telegram_cleanup import (
    is_message_already_deleted,
    is_permanent_delete_error,
)
from bot.utils.logging_setup import sanitize_log_text
from bot.utils.telegram import schedule_message_id_delete_durable
from bot.utils.timezone import now_shanghai_naive

log = logging.getLogger(__name__)

_MAX_TRACKED_MESSAGES_PER_MEMBER = 32
_MAX_TRACKED_MEMBERS = 4096
# Bot API forbids deleting messages older than this.
_MESSAGE_RETENTION = timedelta(hours=48)
# Bot API deleteMessages accepts at most 100 ids per call.
_DELETE_BATCH_SIZE = 100
_MAX_JOIN_MARKERS = 8192
# Residue sweeps only target members whose observed join is this fresh.
# Queued join security plus profile screening finish well within the bound;
# an established member's history is never bulk-deleted by a later ban.
_JOIN_RESIDUE_WINDOW = timedelta(hours=1)
# Message updates can be processed slightly before the join update that
# logically precedes them; reach a little behind the marker.
_JOIN_MARKER_SKEW_GRACE = timedelta(seconds=30)
_MAX_TRACKED_REMOVALS = 8192
# How long a removal stays armed while waiting for Telegram to deliver the
# matching ``left_chat_member`` ("X was removed") service message update.
_REMOVAL_SERVICE_WINDOW = timedelta(minutes=10)

_RECENT_MEMBER_MESSAGES: dict[tuple[int, int], deque[tuple[int, datetime]]] = {}
# When each member's latest observed join started; sweeps triggered by the
# join flow must never reach back into a previous membership's history.
_MEMBER_JOIN_MARKERS: dict[tuple[int, int], datetime] = {}
# Members we just removed for a verification/screening/raid reason. The
# resulting ``left_chat_member`` service message reprints the unverified
# display name and is created only after the ban, so it cannot be pre-recorded
# like other residue; the gate deletes it when its update arrives.
_MEMBER_REMOVALS: dict[tuple[int, int], datetime] = {}
# A leave races the post-kick sweep. Keep the bucket for that snapshot but
# discard it before tracking a *new* membership, even within the 30s grace.
_CLOSED_BUCKETS: set[tuple[int, int]] = set()

_session_factory: async_sessionmaker[AsyncSession] | None = None
_write_locks: tuple[asyncio.Lock, ...] = ()
_next_prune = datetime.min


async def restore_recent_member_messages(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Install the checkpoint store before either updates or sweepers run."""
    global _session_factory, _write_locks, _next_prune
    clear_recent_member_messages()
    now = now_shanghai_naive()
    async with session_factory() as session:
        await session.execute(delete(MemberResidue).where(MemberResidue.expires_at < now))
        rows = (
            await session.scalars(
                select(MemberResidue)
                .order_by(MemberResidue.expires_at.desc())
                .limit(_MAX_JOIN_MARKERS + _MAX_TRACKED_REMOVALS)
            )
        ).all()
        # Restore oldest first, so the normal buffer bounds retain newer rows.
        for row in reversed(rows):
            if row.joined_at and now - _JOIN_RESIDUE_WINDOW <= row.joined_at <= now:
                mark_member_join(row.group_id, row.user_id, at=row.joined_at)
                # The checkpoint already excluded pre-join history. Do not
                # reset either the grace period or the TTL to the startup time.
                for message_id in row.message_ids:
                    record_group_message(
                        row.group_id, row.user_id, message_id, at=row.joined_at
                    )
            if row.removed_at and now - _REMOVAL_SERVICE_WINDOW <= row.removed_at <= now:
                mark_member_removed(row.group_id, row.user_id, at=row.removed_at)
        await session.commit()
    _session_factory = session_factory
    _write_locks = tuple(asyncio.Lock() for _ in range(64))
    _next_prune = now + timedelta(minutes=5)


async def persist_member_residue(group_id: int, user_id: int) -> None:
    """Checkpoint one bounded snapshot without holding a DB lock across Telegram.

    Take the snapshot *after* acquiring the stripe. A late commit from a
    previous message must never undo a concurrent leave or one-shot consume.
    """
    global _next_prune
    factory = _session_factory
    if factory is None:
        return
    key = (int(group_id), int(user_id))
    async with _write_locks[hash(key) % len(_write_locks)]:
        now = now_shanghai_naive()
        joined = _MEMBER_JOIN_MARKERS.get(key)
        removed = _MEMBER_REMOVALS.get(key)
        if joined and joined < now - _JOIN_RESIDUE_WINDOW:
            joined = None
        if removed and removed < now - _REMOVAL_SERVICE_WINDOW:
            removed = None
        ids = [
            message_id
            for message_id, seen_at in _RECENT_MEMBER_MESSAGES.get(key, ())
            if joined and seen_at >= joined - _JOIN_MARKER_SKEW_GRACE
        ]
        try:
            async with factory() as session:
                await session.execute(
                    delete(MemberResidue).where(
                        MemberResidue.group_id == key[0], MemberResidue.user_id == key[1]
                    )
                )
                if (joined or removed) and await is_group_authorized(session, key[0]):
                    session.add(
                        MemberResidue(
                            group_id=key[0],
                            user_id=key[1],
                            joined_at=joined,
                            removed_at=removed,
                            message_ids=ids,
                            expires_at=max(
                                joined + _JOIN_RESIDUE_WINDOW if joined else datetime.min,
                                removed + _REMOVAL_SERVICE_WINDOW if removed else datetime.min,
                            ),
                        )
                    )
                if now >= _next_prune:
                    await session.execute(
                        delete(MemberResidue).where(MemberResidue.expires_at < now)
                    )
                    _next_prune = now + timedelta(minutes=5)
                await session.commit()
        except Exception:
            # Keep the in-process sweep available; cleanup must never prevent
            # restricting or removing the member.
            log.exception("member residue checkpoint failed | group=%s user=%s", *key)


def _drop_bucket(key: tuple[int, int]) -> None:
    _RECENT_MEMBER_MESSAGES.pop(key, None)
    _CLOSED_BUCKETS.discard(key)


def _prune_tracked_members(now: datetime) -> None:
    fresh_floor = now - _MESSAGE_RETENTION
    expired = [
        key
        for key, bucket in _RECENT_MEMBER_MESSAGES.items()
        if not bucket or bucket[-1][1] < fresh_floor
    ]
    for key in expired:
        _drop_bucket(key)
    while len(_RECENT_MEMBER_MESSAGES) >= _MAX_TRACKED_MEMBERS:
        _drop_bucket(next(iter(_RECENT_MEMBER_MESSAGES)))


def mark_member_join(
    group_id: int,
    user_id: int,
    *,
    at: datetime | None = None,
) -> None:
    """Anchor the residue-sweep window at this member's current join.

    Durable-inbox replays re-deliver the same join update, so an existing
    marker is kept: the earliest receipt bounds the membership. A rejoin gets
    a fresh marker because the leave handler clears the old one.
    """
    key = (int(group_id), int(user_id))
    if key in _MEMBER_JOIN_MARKERS:
        return
    if key in _CLOSED_BUCKETS:
        _drop_bucket(key)
    _MEMBER_REMOVALS.pop(key, None)
    if len(_MEMBER_JOIN_MARKERS) >= _MAX_JOIN_MARKERS:
        current = at or now_shanghai_naive()
        stale_floor = current - _MESSAGE_RETENTION
        for stale_key in [
            candidate
            for candidate, marked_at in _MEMBER_JOIN_MARKERS.items()
            if marked_at < stale_floor
        ]:
            _MEMBER_JOIN_MARKERS.pop(stale_key, None)
        while len(_MEMBER_JOIN_MARKERS) >= _MAX_JOIN_MARKERS:
            _MEMBER_JOIN_MARKERS.pop(next(iter(_MEMBER_JOIN_MARKERS)), None)
    _MEMBER_JOIN_MARKERS[key] = at or now_shanghai_naive()


def clear_member_join_marker(group_id: int, user_id: int) -> None:
    key = (int(group_id), int(user_id))
    _MEMBER_JOIN_MARKERS.pop(key, None)
    if key in _RECENT_MEMBER_MESSAGES:
        _CLOSED_BUCKETS.add(key)


def mark_member_removed(
    group_id: int,
    user_id: int,
    *,
    at: datetime | None = None,
) -> None:
    """Arm deletion of the pending ``left_chat_member`` service message.

    A verification/screening/raid removal makes Telegram post a "X was
    removed" service message that reprints the unverified display name. That
    message is created after the ban and cannot be pre-recorded, so callers
    mark the removal here and the gate deletes the announcement when its
    update arrives. Bounded and short-lived — it only bridges the gap until
    that one update is seen.
    """
    key = (int(group_id), int(user_id))
    current = at or now_shanghai_naive()
    if len(_MEMBER_REMOVALS) >= _MAX_TRACKED_REMOVALS:
        stale_floor = current - _REMOVAL_SERVICE_WINDOW
        for stale_key in [
            candidate
            for candidate, marked_at in _MEMBER_REMOVALS.items()
            if marked_at < stale_floor
        ]:
            _MEMBER_REMOVALS.pop(stale_key, None)
        while len(_MEMBER_REMOVALS) >= _MAX_TRACKED_REMOVALS:
            _MEMBER_REMOVALS.pop(next(iter(_MEMBER_REMOVALS)), None)
    _MEMBER_REMOVALS[key] = current


def consume_member_removal(
    group_id: int,
    user_id: int,
    *,
    now: datetime | None = None,
) -> bool:
    """Whether this member was just removed by us, clearing the one-shot mark.

    The mark is popped on every call: one removal yields exactly one service
    message, and dropping an expired mark keeps the tracker bounded.
    """
    key = (int(group_id), int(user_id))
    marked_at = _MEMBER_REMOVALS.pop(key, None)
    if marked_at is None:
        return False
    current = now or now_shanghai_naive()
    return marked_at >= current - _REMOVAL_SERVICE_WINDOW


def member_join_marker(group_id: int, user_id: int) -> datetime | None:
    return _MEMBER_JOIN_MARKERS.get((int(group_id), int(user_id)))


def record_group_message(
    group_id: int,
    user_id: int,
    message_id: int,
    *,
    at: datetime | None = None,
) -> None:
    """Remember one member-authored group message for later sweeps."""
    message_id = int(message_id or 0)
    if message_id <= 0:
        return
    key = (int(group_id), int(user_id))
    seen_at = at or now_shanghai_naive()
    if key in _CLOSED_BUCKETS:
        _drop_bucket(key)
    bucket = _RECENT_MEMBER_MESSAGES.get(key)
    if bucket is None:
        if len(_RECENT_MEMBER_MESSAGES) >= _MAX_TRACKED_MEMBERS:
            _prune_tracked_members(seen_at)
        bucket = deque(maxlen=_MAX_TRACKED_MESSAGES_PER_MEMBER)
        _RECENT_MEMBER_MESSAGES[key] = bucket
    if any(existing == message_id for existing, _ in bucket):
        return
    bucket.append((message_id, seen_at))


async def track_group_message(
    group_id: int,
    user_id: int,
    message_id: int,
    *,
    at: datetime | None = None,
    join_notice: bool = False,
) -> None:
    """Remember out-of-order joins, without writing ordinary traffic to disk."""
    if join_notice:
        mark_member_join(group_id, user_id, at=at)
    record_group_message(group_id, user_id, message_id, at=at)
    joined = member_join_marker(group_id, user_id)
    if joined and joined >= now_shanghai_naive() - _JOIN_RESIDUE_WINDOW:
        await persist_member_residue(group_id, user_id)


def drain_recent_member_messages(
    group_id: int,
    user_id: int,
    *,
    since: datetime | None = None,
    now: datetime | None = None,
) -> list[int]:
    """Remove and return the member's deletable message ids.

    ``since`` bounds the sweep window: entries recorded earlier stay tracked
    (a rejoining member's pre-leave history must survive a join-time sweep),
    while entries past the 48-hour Bot API deletion limit are dropped
    entirely.
    """
    key = (int(group_id), int(user_id))
    bucket = _RECENT_MEMBER_MESSAGES.get(key)
    if not bucket:
        return []
    current = now or now_shanghai_naive()
    fresh_floor = current - _MESSAGE_RETENTION
    drained: list[int] = []
    kept: list[tuple[int, datetime]] = []
    for message_id, seen_at in bucket:
        if seen_at < fresh_floor:
            continue
        if since is not None and seen_at < since:
            kept.append((message_id, seen_at))
            continue
        drained.append(message_id)
    if kept:
        _RECENT_MEMBER_MESSAGES[key] = deque(
            kept, maxlen=_MAX_TRACKED_MESSAGES_PER_MEMBER
        )
    else:
        _drop_bucket(key)
    return drained


async def delete_recent_member_messages(
    bot: object,
    group_id: int,
    user_id: int,
    *,
    since: datetime | None = None,
) -> int:
    """Best-effort deletion of the member's recorded messages.

    Bulk ``deleteMessages`` skips ids it cannot find, so replays and
    already-deleted messages are harmless. Fake bots without the bulk method
    fall back to per-message deletion.
    """
    # Only forget IDs once deleted, definitively rejected or handed off to
    # durable cleanup. An interrupted request or failed enqueue can be swept
    # again, without absorbing messages that arrived during the API call.
    key = (int(group_id), int(user_id))
    floor = max(since or datetime.min, now_shanghai_naive() - _MESSAGE_RETENTION)
    message_ids = [
        message_id
        for message_id, seen_at in _RECENT_MEMBER_MESSAGES.get(key, ())
        if seen_at >= floor
    ]
    if not message_ids:
        return 0
    deleted = 0
    bulk_delete = getattr(bot, "delete_messages", None)
    batch_size = _DELETE_BATCH_SIZE if callable(bulk_delete) else 1
    finished: set[int] = set()
    for start in range(0, len(message_ids), batch_size):
        chunk = message_ids[start : start + batch_size]
        try:
            async with asyncio.timeout(10.0 if callable(bulk_delete) else 5.0):
                if callable(bulk_delete):
                    result = await bulk_delete(
                        chat_id=int(group_id),
                        message_ids=chunk,
                    )
                else:
                    result = await bot.delete_message(int(group_id), chunk[0])
            if result is False:
                raise RuntimeError("Telegram delete returned false")
            deleted += len(chunk)
            finished.update(chunk)
        except Exception as exc:
            if len(chunk) == 1 and is_message_already_deleted(exc):
                deleted += 1
                finished.update(chunk)
                continue
            log.warning(
                "recent message %sdelete failed | group=%s user=%s messages=%s "
                "error_type=%s error=%s",
                "bulk " if callable(bulk_delete) else "",
                group_id,
                user_id,
                chunk,
                type(exc).__name__,
                sanitize_log_text(exc)[:240],
            )
            # A missing ID in a failed batch does not mean *all* were
            # missing. Retry those individually; never retry missing rights.
            if is_permanent_delete_error(exc) and not is_message_already_deleted(exc):
                finished.update(chunk)
                continue
            delay = max(1, exc.retry_after) if isinstance(exc, TelegramRetryAfter) else 1
            for message_id in chunk:
                try:
                    if await schedule_message_id_delete_durable(group_id, message_id, delay):
                        finished.add(message_id)
                except Exception:
                    log.exception(
                        "recent message retry failed | group=%s user=%s message=%s",
                        group_id,
                        user_id,
                        message_id,
                    )
    if finished:
        remaining = [
            item for item in _RECENT_MEMBER_MESSAGES.get(key, ()) if item[0] not in finished
        ]
        if remaining:
            _RECENT_MEMBER_MESSAGES[key] = deque(
                remaining, maxlen=_MAX_TRACKED_MESSAGES_PER_MEMBER
            )
        else:
            _drop_bucket(key)
        await persist_member_residue(group_id, user_id)
    return deleted


def _fresh_join_anchor(
    group_id: int, user_id: int, marker: datetime | None
) -> datetime | None:
    live = member_join_marker(group_id, user_id)
    if marker is not None and live is not None and live != marker:
        return None  # A delayed enforcement must not sweep the next membership.
    anchor = marker if marker is not None else live
    if anchor is None or anchor < now_shanghai_naive() - _JOIN_RESIDUE_WINDOW:
        return None
    return anchor


async def delete_messages_since_join(
    bot: object,
    group_id: int,
    user_id: int,
    *,
    marker: datetime | None = None,
) -> int:
    """Delete residue posted since the member's recently observed join.

    Only sweeps when a fresh join marker exists: without one there is no
    verified pre-mute race window, and deleting an established member's
    tracked history on a much later ban
    would be wrong — Telegram's ``revoke_messages`` already covers the
    banned account's own view.

    Terminal enforcement (timeout kick, screening/admin ban) removes the
    member, and the resulting leave update clears the live join marker
    concurrently. Those callers must snapshot ``member_join_marker`` before
    the Telegram removal and pass it as ``marker`` so the post-removal sweep
    still sees the membership window it is cleaning.
    """
    anchor = _fresh_join_anchor(group_id, user_id, marker)
    if anchor is None:
        return 0
    return await delete_recent_member_messages(
        bot,
        group_id,
        user_id,
        since=anchor - _JOIN_MARKER_SKEW_GRACE,
    )


async def retract_removed_member_residue(
    bot: object,
    group_id: int,
    user_id: int,
    *,
    marker: datetime | None = None,
) -> int:
    """Clean up both service-message traces of a terminal member removal.

    Terminal enforcement (verification timeout kick, moderation/screening/raid
    ban) leaves two name-exposing artifacts that ``revoke_messages`` does not
    remove for other members: the "X joined" announcement plus any raced-in
    residue (deleted now via the join marker snapshot), and the "X was
    removed" service message Telegram posts as a result of this ban (deleted
    by the gate when its update arrives — armed here). ``marker`` must be the
    pre-removal ``member_join_marker`` snapshot; the removing ban emits a leave
    update whose handler clears the live marker concurrently.

    Arming the removal-notice deletion is gated on a fresh join, exactly like
    the residue sweep: only a member who joined within the residue window is
    an unverified-name exposure. An established member banned later (a stale
    moderation challenge, ``/ban``) keeps their removal notice so admins retain
    that audit trail.
    """
    anchor = _fresh_join_anchor(group_id, user_id, marker)
    if anchor is None:
        return 0
    mark_member_removed(group_id, user_id)
    await persist_member_residue(group_id, user_id)
    return await delete_messages_since_join(
        bot,
        group_id,
        user_id,
        marker=anchor,
    )


def clear_recent_member_messages() -> None:
    """Reset all tracked state (tests and shutdown)."""
    global _session_factory, _write_locks
    _session_factory = None
    _write_locks = ()
    _RECENT_MEMBER_MESSAGES.clear()
    _MEMBER_JOIN_MARKERS.clear()
    _MEMBER_REMOVALS.clear()
    _CLOSED_BUCKETS.clear()
