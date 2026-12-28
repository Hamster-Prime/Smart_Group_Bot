from __future__ import annotations

from collections import Counter
import re
from typing import Any

from bot.utils.security import clean_multiline_text


def join_recent_lines(lines: list[str], *, max_chars: int) -> str:
    """Join chronological lines, dropping the oldest ones to fit the limit."""

    kept: list[str] = []
    used = 0
    for line in reversed(lines):
        used += len(line) + 1
        if kept and used > max_chars:
            break
        kept.append(line[:max_chars])
    return "\n".join(reversed(kept))


_EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
_SELF_REPLY_SAMPLE = 8


def build_reply_variation_context(history: list[dict[str, Any]] | None) -> str:
    """Tell the model which habits its latest replies have already overused."""

    replies = [
        str(item.get("content", "")).strip()
        for item in history or []
        if str(item.get("role", "")).strip().lower() == "assistant"
        and str(item.get("message_type", "")) in {"", "assistant_reply"}
        and str(item.get("content", "")).strip()
    ][-_SELF_REPLY_SAMPLE:]
    if len(replies) < 2:
        return ""

    hints: list[str] = []
    openers = Counter(re.sub(r"\W", "", reply)[:3] for reply in replies)
    repeated = [opener for opener, count in openers.most_common(3) if opener and count >= 2]
    if repeated:
        hints.append(
            "最近重复用过这些开头：" + "、".join(f"「{item}」" for item in repeated) + "，这次换一种说法。"
        )
    with_emoji = [reply for reply in replies if _EMOJI_RE.search(reply)]
    if len(with_emoji) >= 2 or _EMOJI_RE.search(replies[-1]):
        hints.append("最近已经用过表情，这次不要带表情。")
    if sum(reply.rstrip().endswith(("~", "～")) for reply in replies) >= 2:
        hints.append("最近句尾波浪号用多了，这次不要用。")
    if sum(map(len, replies)) / len(replies) > 45:
        hints.append("最近回得偏长；如果只是闲聊，这次一句话说完。")
    if not hints:
        return ""
    return "[REPLY_VARIATION]\n以下是对你最近发言的统计，优先于口头禅和人格画像里的习惯：\n" + "\n".join(
        f"- {hint}" for hint in hints
    )


def build_current_turn_focus_context(
    user_text: str,
    *,
    merged_count: int = 1,
    merged_context: str = "",
    max_user_chars: int = 1600,
    max_context_chars: int = 1600,
) -> str:
    """Explain how the model should anchor on the current turn."""
    normalized_user_text = clean_multiline_text(user_text, max_len=max_user_chars)
    normalized_merged_context = clean_multiline_text(merged_context, max_len=max_context_chars)

    lines = [
        "[CURRENT_TURN_FOCUS]",
        "Prioritize answering the current sender's latest request in this turn.",
        "If the final message is very short or looks like a follow-up, use the transcript above and current-turn messages to recover the omitted subject before answering.",
        "Do not expand the topic into a different product category or a different subject unless the context clearly changed.",
        "If the subject is still unclear after checking context, ask one short clarifying question instead of guessing.",
    ]

    if max(1, int(merged_count or 1)) > 1:
        lines.append(f"[CURRENT_TURN_MESSAGE_COUNT]\n{max(1, int(merged_count or 1))}")
        if normalized_merged_context:
            lines.append("[CURRENT_TURN_MESSAGES]")
            lines.append(normalized_merged_context)
        elif normalized_user_text:
            lines.append("[CURRENT_TURN_MESSAGES]")
            lines.append(normalized_user_text)
    elif normalized_user_text:
        lines.append("[CURRENT_TURN_MESSAGE]")
        lines.append(normalized_user_text)

    return "\n".join(lines)
