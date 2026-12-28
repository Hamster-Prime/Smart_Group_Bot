import unittest

from bot.utils.prompts import (
    CASUAL_SYSTEM,
    PERSONA_SYSTEM,
    REPLY_MODE_SYSTEM,
    SKILL_TOOL_SYSTEM,
    STICKER_DECISION_SYSTEM,
)


class RuntimePromptBlockTests(unittest.TestCase):
    def test_reply_mode_prompt_lists_runtime_blocks(self) -> None:
        for block in (
            "[CURRENT_TIME]",
            "[IS_MERGED_MESSAGE]",
            "[MERGED_MESSAGE_COUNT]",
            "[IS_MENTIONED]",
            "[IS_REPLY_TO_BOT]",
            "[IS_REPLY_TO_OTHER]",
            "[MESSAGE_TYPE]",
            "[MERGED_MESSAGE_CONTEXT]",
            "[CURRENT_MESSAGE]",
            "[ASSISTANT_DRAFT_REPLY]",
        ):
            self.assertIn(block, REPLY_MODE_SYSTEM)

    def test_sticker_decision_prompt_lists_runtime_blocks(self) -> None:
        for block in (
            "[REPLY_ACTION]",
            "[MESSAGE_TYPE]",
            "[IS_MENTIONED]",
            "[IS_REPLY_TO_BOT]",
            "[REPLY_SOURCE]",
            "[CURRENT_MESSAGE]",
            "[ASSISTANT_DRAFT_REPLY]",
            "[STICKER_CANDIDATES]",
        ):
            self.assertIn(block, STICKER_DECISION_SYSTEM)

    def test_persona_forbids_parenthetical_stage_directions(self) -> None:
        self.assertIn("不写括号动作描写", PERSONA_SYSTEM)

    def test_default_voice_is_a_regular_member_for_everyone(self) -> None:
        for prompt in (CASUAL_SYSTEM, PERSONA_SYSTEM, SKILL_TOOL_SYSTEM):
            self.assertNotRegex(prompt, r"\b(?:cute|clingy|girlfriend|squishy)\b|软萌")
        self.assertIn("老群友", PERSONA_SYSTEM)
        self.assertIn("如实承认", PERSONA_SYSTEM)

    def test_skill_prompt_declares_split_marker_rule(self) -> None:
        self.assertIn(
            'a line containing only `[[SPLIT]]` is treated as "send as separate messages"',
            SKILL_TOOL_SYSTEM,
        )
        self.assertIn("never use a blank line instead", SKILL_TOOL_SYSTEM)
