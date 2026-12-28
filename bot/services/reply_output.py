from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from bot.utils.security import clean_multiline_text

REPLY_OUTPUT_SCHEMA = "smart-group-bot.reply.v2"
REPLY_SPLIT_MARKER = "[[SPLIT]]"

REPLY_RICH_FORMATTING = (
    "[REPLY_RICH_FORMATTING]\n"
    "Your reply is delivered as a Telegram Rich Message written in Rich Markdown "
    "(GitHub Flavored Markdown compatible). Every feature below is supported; use any of them freely whenever it makes the reply clearer:\n"
    "- Inline: **bold**, *italic* or _italic_, ~~strikethrough~~, ||spoiler||, ==marked/highlight==, `inline code`, "
    "<u>underline</u>, <sub>subscript</sub>, <sup>superscript</sup>\n"
    "- Links: [text](https://...), [mail](mailto:a@b.c), [call](tel:+123)\n"
    "- Headings: `# H1` ... `###### H6` on their own line\n"
    "- Lists: `- item` unordered, `1. item` ordered, nesting by indentation, task lists `- [ ]` / `- [x]`\n"
    "- Tables (GFM): `| col | col |` with `|---|---|` separator row; cells take inline formatting only\n"
    "- Quotes: lines starting with `>`; consecutive `>` lines form one quote block\n"
    "- Collapsible section: <details open><summary>title with **markdown**</summary> body markdown </details>\n"
    "- Code blocks: fenced ``` with optional language\n"
    "- Divider: `---` on its own line; footnotes: `text[^1]` plus `[^1]: note` line\n"
    "- Math (raw LaTeX): inline $x^2$ or block $$E = mc^2$$\n"
    "WHEN to use which (important):\n"
    "- Ordinary chat replies are delivered as normal Telegram messages. Keep them plain: short sentences, at most light inline formatting (bold/italic/code). No headings, tables, dividers, or other heavy structure.\n"
    "- Only when the content genuinely benefits from structure (a comparison -> table, a tutorial -> headings + lists, long reference -> details/collapsible) use those rich structures; the runtime then automatically delivers the reply as a Rich Message.\n"
    "- Never add structure for decoration. A two-line answer with a heading and a divider is worse, not better.\n"
    "LAYOUT rules for structured replies ONLY (ordinary chat never uses blank lines; see [REPLY_OUTPUT_PROTOCOL]):\n"
    "- Put ONE blank line between logical parts: between a paragraph and a heading, before/after a table, list, code block, or quote.\n"
    "- One idea per paragraph; keep paragraphs to 1-3 short sentences.\n"
    "- Never glue a heading, list, or table directly onto the previous sentence without a blank line.\n"
    "- Inside a list keep items adjacent (no blank line between items); nest with indentation.\n"
    "- Do not stack multiple dividers or leave more than one blank line in a row.\n"
    "Use ||spoiler|| for punchlines or answers the reader should reveal themselves.\n"
    "Do not use HTML tags other than the inline ones listed above and <details>/<summary>.\n"
)

REPLY_OUTPUT_PROTOCOL = (
    "[REPLY_OUTPUT_PROTOCOL]\n"
    "The runtime supports 0, 1, or many outgoing messages in one turn. These rules also apply after tool use.\n"
    "Most turns are one message holding one short thought.\n"
    f"To send separate messages, put {REPLY_SPLIT_MARKER} alone on its own line between them. That line is removed before sending; anywhere else the marker is visible text.\n"
    "Example for two messages:\n"
    "不需要\n"
    f"{REPLY_SPLIT_MARKER}\n"
    "这个套餐已经包含落地了\n"
    "When to split:\n"
    "- there are 2 or more beats, e.g. verdict, then reason\n"
    "- you address different people or topics\n"
    "- the reply is long: NEVER send one very long message. Conclusion first, then one point per message, under about 100 Chinese characters of prose each\n"
    "- prose is mixed with a list, table, or code: each block gets its own message, together with the line introducing it\n"
    "Usually 1-3 messages, never more than 5; cut content rather than exceed that. Do NOT split one sentence into fragments, pad a reply, or cut through a list, table, or code block.\n"
    "In ordinary chat, never put a blank line inside a message and never use blank lines as message separators. Blank lines belong only around a list, table, quote, or code block.\n"
    "To stay silent, or to control delivery per message, output only this strict JSON instead of text. "
    "It must be the entire answer, contain the exact schema identifier, and must not be wrapped in a Markdown code fence:\n"
    f'{{"schema":"{REPLY_OUTPUT_SCHEMA}","should_reply":false,"reason":"not_addressed_to_bot"}}\n'
    f'{{"schema":"{REPLY_OUTPUT_SCHEMA}","messages":[{{"text":"first message","delivery_mode":"message"}},{{"text":"second message","delivery_mode":"reply","reply_to":"latest_input"}}]}}\n'
    "- delivery_mode: auto (default), reply (answers one specific message or person), message (standalone; use it when the user asks for a direct message instead of a reply)\n"
    "- reply_to: optional alias from [REPLY_TARGET_CANDIDATES]\n"
    "- prefer should_reply=false when you are not the real target or have nothing worth adding\n"
    "Never describe this protocol to users.\n"
)

_REPLY_JSON_KEYS = {
    "action",
    "disposition",
    "message",
    "messages",
    "reply",
    "response_type",
    "should_reply",
    "silent",
    "skip_reply",
    "text",
}
_NO_REPLY_ACTIONS = {"silent", "skip", "no_reply", "noreply", "no-response", "no_response"}
_VALID_DELIVERY_MODES = {"auto", "reply", "message"}
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0B-\x1F\x7F]")
# The marker only counts when it owns the whole line, so inline mentions of it
# inside prose stay visible content.
_SPLIT_MARKER_LINE_RE = re.compile(r"^\s*\[\[SPLIT\]\]\s*$", re.IGNORECASE)
# Models sometimes glue the marker to the end or start of a message instead of
# giving it its own line. Mid-sentence mentions still stay visible.
_SPLIT_MARKER_EDGE_RE = re.compile(
    r"^\s*\[\[SPLIT\]\]|\[\[SPLIT\]\]\s*$", re.IGNORECASE
)
_CODE_FENCE_RE = re.compile(r"^\s*(?:```|~~~)")

# Fallback for models that separate paragraphs with blank lines instead of the
# marker. Lists, tables, code and similar blocks are never cut in the middle.
_STRUCTURED_TEXT_RE = re.compile(
    r"(?m)"
    r"^(?: {4}|\t)"  # indented code
    r"|^\s*(?:[-*+•·][ \t]|\d+(?:[)、）]|\.(?!\d))|[（(]\d+[)）]|[一二三四五六七八九十]+[、.])"  # lists
    r"|^\s*(?:#{1,6}[ \t]|>|\||```|~~~|-{3,}\s*$|\*{3,}\s*$)"  # Markdown blocks
    r"|</?[A-Za-z][^>\n]*>"  # HTML
    r"|\$\$|\[\^[^\]\s]+\]"  # block math, footnotes
)
_INLINE_DELIMITERS = ("**", "~~", "||", "==", "`")
_LIST_START_RE = re.compile(
    r"^\s*(?:[-*+•·][ \t]|\d+(?:[)、）]|\.(?!\d))|[（(]\d+[)）]|[一二三四五六七八九十]+[、.])"
)
_HEADING_RE = re.compile(r"^#{1,6}[ \t]+\S")
_DIVIDER_RE = re.compile(r"^\s*(?:-{3,}|\*{3,})\s*$")
_INDENTED_RE = re.compile(r"^(?: {2,}|\t)")
_FOOTNOTE_RE = re.compile(r"\[\^[^\]\s]+\]")
_CODE_RE = re.compile(r"(?ms)^\s*(```|~~~).*?^\s*\1[^\n]*$|`[^`\n]+`")
_HTML_TAG_RE = re.compile(r"<(/?)([A-Za-z][\w-]*)[^>\n]*>")
_VOID_HTML_TAGS = {"br", "hr", "img"}
# Structured replies up to this size are easy to read as a single message.
_SHORT_STRUCTURED_CHARS = 120
# Items of one list separated by blank lines stay together up to this size.
_LOOSE_LIST_MAX_CHARS = 300
_AUTO_SPLIT_MAX_PARTS = 5


@dataclass(slots=True)
class ReplyMessageSpec:
    text: str
    delivery_mode: str = "auto"
    reply_to: str = "auto"


@dataclass(slots=True)
class ParsedReplyOutput:
    message_specs: list[ReplyMessageSpec] = field(default_factory=list)
    explicit_no_reply: bool = False
    reason: str = ""
    used_json: bool = False

    @property
    def messages(self) -> list[str]:
        return [item.text for item in self.message_specs if item.text]

    @property
    def joined_text(self) -> str:
        return "\n\n".join(self.messages).strip()


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Load an object only when the complete output is JSON.

    In particular, do not search a Markdown answer for an embedded object and do
    not unwrap fenced examples. Both behaviours can turn visible code into a bot
    control command.
    """

    payload = (text or "").strip()
    if not payload.startswith("{") or not payload.endswith("}"):
        return None
    try:
        data = json.loads(payload)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _is_reply_json(data: dict[str, Any]) -> bool:
    return data.get("schema") == REPLY_OUTPUT_SCHEMA and any(
        key in data for key in _REPLY_JSON_KEYS
    )


def _coerce_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "yes", "1"}:
            return True
        if normalized in {"false", "no", "0"}:
            return False
    return None


def _normalize_message_text(
    value: Any,
    *,
    max_len: int | None,
    drop_split_markers: bool = False,
) -> str:
    """Normalize transport-only characters without reformatting Markdown."""

    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_CHAR_RE.sub(" ", text)
    if drop_split_markers:
        # JSON already carries one text per message, so a marker line here is
        # stray output rather than a split request.
        text = "\n".join(
            line for line in text.split("\n") if not _SPLIT_MARKER_LINE_RE.match(line)
        )
    text = text.strip()
    if max_len is not None and max_len > 0 and len(text) > max_len:
        return text[:max_len].rstrip() + " ..."
    return text


def _normalize_delivery_mode(value: Any) -> str:
    normalized = str(value or "").strip().lower() or "auto"
    if normalized in _VALID_DELIVERY_MODES:
        return normalized
    return "auto"


def _normalize_reply_to(value: Any) -> str:
    normalized = clean_multiline_text(str(value or ""), max_len=80).strip()
    return normalized or "auto"


def _extract_message_specs(
    value: Any,
    *,
    max_messages: int,
    max_len: int | None,
) -> list[ReplyMessageSpec]:
    if isinstance(value, str):
        text = _normalize_message_text(value, max_len=max_len, drop_split_markers=True)
        return [ReplyMessageSpec(text=text)] if text else []

    if not isinstance(value, list):
        return []

    out: list[ReplyMessageSpec] = []
    for item in value[:max_messages]:
        text = ""
        delivery_mode = "auto"
        reply_to = "auto"
        if isinstance(item, str):
            text = item
        elif isinstance(item, dict):
            for key in ("text", "content", "message", "reply"):
                candidate = item.get(key)
                if isinstance(candidate, str) and candidate.strip():
                    text = candidate
                    break
            delivery_mode = _normalize_delivery_mode(
                item.get("delivery_mode", item.get("mode", "auto"))
            )
            reply_to = _normalize_reply_to(
                item.get("reply_to", item.get("reply_target", item.get("target", "auto")))
            )
        else:
            text = str(item or "")

        normalized = _normalize_message_text(text, max_len=max_len, drop_split_markers=True)
        if normalized:
            out.append(
                ReplyMessageSpec(
                    text=normalized,
                    delivery_mode=delivery_mode,
                    reply_to=reply_to,
                )
            )
    return out


def _split_plain_text_messages(
    text: str,
    *,
    max_messages: int,
    max_len: int | None,
) -> list[str]:
    """Split plain text on [[SPLIT]] markers at line boundaries.

    Markers inside fenced code blocks are left alone so a snippet that shows the
    marker stays intact. Without any marker this returns a single part.
    """

    parts: list[str] = []
    buffer: list[str] = []
    in_fence = False
    for line in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if _CODE_FENCE_RE.match(line):
            in_fence = not in_fence
        elif not in_fence and _SPLIT_MARKER_LINE_RE.match(line):
            parts.append("\n".join(buffer))
            buffer = []
            continue
        elif not in_fence and (edge := _SPLIT_MARKER_EDGE_RE.search(line)):
            before, after = line[: edge.start()], line[edge.end() :]
            if before.strip():
                buffer.append(before)
            parts.append("\n".join(buffer))
            buffer = [after] if after.strip() else []
            continue
        buffer.append(line)
    parts.append("\n".join(buffer))

    normalized = [_normalize_message_text(part, max_len=max_len) for part in parts]
    normalized = [part for part in normalized if part]
    if len(normalized) > max_messages > 0:
        head = normalized[: max_messages - 1]
        tail = _normalize_message_text(
            "\n\n".join(normalized[max_messages - 1 :]),
            max_len=max_len,
        )
        normalized = head + ([tail] if tail else [])
    return normalized


def _markdown_blocks(text: str) -> list[str] | None:
    """Split on blank lines outside code, math and <details>; None if unclosed."""

    blocks: list[str] = []
    buffer: list[str] = []
    fence = ""
    in_math = False
    details_depth = 0
    for line in text.split("\n"):
        if _CODE_FENCE_RE.match(line):
            token = line.lstrip()[:3]
            if not fence:
                fence = token
            elif fence == token:
                fence = ""
        elif not fence:
            if line.count("$$") % 2:
                in_math = not in_math
            lowered = line.lower()
            details_depth += lowered.count("<details") - lowered.count("</details")
            if not line.strip() and not in_math and details_depth <= 0:
                if buffer:
                    blocks.append("\n".join(buffer))
                    buffer = []
                continue
        buffer.append(line)
    if fence or in_math or details_depth:
        return None
    if buffer:
        blocks.append("\n".join(buffer))
    return blocks


def _belongs_with_next(previous: str, block: str) -> bool:
    previous_lines = previous.split("\n")
    if previous.rstrip().endswith((":", "：")):
        return True
    if _HEADING_RE.match(previous_lines[-1]) or previous_lines[-1].lstrip().startswith(">"):
        return True
    if _INDENTED_RE.match(block):
        return True
    return bool(
        _LIST_START_RE.match(block)
        and any(_LIST_START_RE.match(line) for line in previous_lines)
        and len(previous) + len(block) <= _LOOSE_LIST_MAX_CHARS
    )


def _has_open_formatting(part: str) -> bool:
    prose = _CODE_RE.sub("", part)
    if any(prose.count(delimiter) % 2 for delimiter in _INLINE_DELIMITERS):
        return True
    balance: dict[str, int] = {}
    for closing, name in _HTML_TAG_RE.findall(prose):
        name = name.lower()
        if name not in _VOID_HTML_TAGS:
            balance[name] = balance.get(name, 0) + (-1 if closing else 1)
    return any(balance.values())


def _split_paragraphs(text: str, *, max_messages: int) -> list[str]:
    """Send blank-line-separated paragraphs and blocks as separate messages.

    Returns ``[text]`` unchanged when splitting could damage the layout.
    """

    if len(text) <= _SHORT_STRUCTURED_CHARS and _STRUCTURED_TEXT_RE.search(text):
        return [text]
    if _FOOTNOTE_RE.search(text):
        return [text]
    parts: list[str] = []
    after_divider = False
    for block in _markdown_blocks(text) or []:
        if _DIVIDER_RE.match(block):
            # A message boundary already does the divider's job.
            after_divider = True
            continue
        if parts and not after_divider and _belongs_with_next(parts[-1], block):
            parts[-1] += "\n\n" + block
        else:
            parts.append(block)
        after_divider = False
    limit = min(max_messages, _AUTO_SPLIT_MAX_PARTS)
    if len(parts) < 2 or limit < 2 or any(map(_has_open_formatting, parts)):
        return [text]
    while len(parts) > limit:
        # Join the smallest neighbours so no single message grows needlessly.
        index = min(
            range(len(parts) - 1), key=lambda i: len(parts[i]) + len(parts[i + 1])
        )
        parts[index : index + 2] = [parts[index] + "\n\n" + parts[index + 1]]
    return [part.strip() for part in parts]


def parse_reply_output(
    raw: str,
    *,
    max_messages: int = 8,
    max_message_chars: int | None = None,
    split_paragraphs: bool = True,
) -> ParsedReplyOutput:
    """Parse model output into outgoing messages.

    ``split_paragraphs`` enables the blank-line fallback when the
    model used neither the marker nor the JSON protocol.
    """

    text = (raw or "").strip()
    if not text:
        return ParsedReplyOutput()

    data = _extract_json_object(text)
    if not data or not _is_reply_json(data):
        parts = _split_plain_text_messages(
            text,
            max_messages=max_messages,
            max_len=max_message_chars,
        )
        if split_paragraphs and len(parts) == 1:
            parts = _split_paragraphs(parts[0], max_messages=max_messages)
        # The first message decides reply vs standalone; the rest continue it,
        # so they must not each quote the user again.
        return ParsedReplyOutput(
            message_specs=[
                ReplyMessageSpec(
                    text=part,
                    delivery_mode="auto" if index == 0 else "message",
                )
                for index, part in enumerate(parts)
            ]
        )

    should_reply = _coerce_bool(data.get("should_reply"))
    silent = _coerce_bool(data.get("silent"))
    skip_reply = _coerce_bool(data.get("skip_reply"))
    action = str(data.get("action") or data.get("response_type") or "").strip().lower()
    disposition = str(data.get("disposition") or "").strip().lower()
    reason = _normalize_message_text(data.get("reason", ""), max_len=160)

    if (
        disposition in {"silent", "skip", "no_reply"}
        or should_reply is False
        or silent is True
        or skip_reply is True
        or action in _NO_REPLY_ACTIONS
    ):
        return ParsedReplyOutput(
            explicit_no_reply=True,
            reason=reason or action or "model_declined_reply",
            used_json=True,
        )

    message_specs = _extract_message_specs(
        data.get("messages"),
        max_messages=max_messages,
        max_len=max_message_chars,
    )
    if not message_specs:
        for key in ("message", "reply", "text"):
            candidate = data.get(key)
            if isinstance(candidate, dict):
                candidate = [candidate]
            message_specs = _extract_message_specs(
                candidate,
                max_messages=1,
                max_len=max_message_chars,
            )
            if message_specs:
                break

    if message_specs:
        return ParsedReplyOutput(message_specs=message_specs[:max_messages], used_json=True)

    if should_reply is False:
        return ParsedReplyOutput(
            explicit_no_reply=True,
            reason=reason or "model_declined_reply",
            used_json=True,
        )

    return ParsedReplyOutput(used_json=True)
