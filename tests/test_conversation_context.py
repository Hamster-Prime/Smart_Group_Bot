import unittest

from bot.utils.conversation_context import (
    build_current_turn_focus_context,
    build_reply_variation_context,
    join_recent_lines,
)


class ConversationContextTests(unittest.TestCase):
    @staticmethod
    def _bot(*texts: str, message_type: str = "assistant_reply") -> list[dict]:
        return [
            {"role": "assistant", "content": text, "message_type": message_type}
            for text in texts
        ]

    def test_join_recent_lines_drops_oldest_first(self) -> None:
        self.assertEqual(join_recent_lines(["old", "mid", "new"], max_chars=8), "mid\nnew")
        self.assertEqual(join_recent_lines(["a" * 20], max_chars=5), "aaaaa")
        self.assertEqual(join_recent_lines([], max_chars=5), "")

    def test_variation_context_reports_repeated_habits(self) -> None:
        context = build_reply_variation_context(
            self._bot("我看看🙂 可能是卡了", "我看看🙂 等会", "好的~", "行吧～")
        )

        self.assertIn("「我看看」", context)
        self.assertIn("不要带表情", context)
        self.assertIn("波浪号", context)

    def test_variation_context_is_absent_for_ordinary_replies(self) -> None:
        self.assertEqual(build_reply_variation_context(None), "")
        self.assertEqual(build_reply_variation_context(self._bot("刚重启过", "应该好了")), "")
        # Canned keyword replies are not the bot's own phrasing.
        self.assertEqual(
            build_reply_variation_context(
                self._bot("欢迎🎉", "欢迎🎉", message_type="assistant_keyword_reply")
            ),
            "",
        )

    def test_current_turn_focus_keeps_merged_structure(self) -> None:
        merged_context = (
            "count=2\n"
            "messages sent by the same user in the debounce window:\n"
            "[1] type=text\n"
            "best ios player?\n"
            "[2] type=text\n"
            "vlc?"
        )

        context = build_current_turn_focus_context(
            "best ios player?\nvlc?",
            merged_count=2,
            merged_context=merged_context,
        )

        self.assertIn("[CURRENT_TURN_MESSAGE_COUNT]\n2", context)
        self.assertIn("[CURRENT_TURN_MESSAGES]", context)
        self.assertIn("best ios player?", context)
        self.assertIn("vlc?", context)
        self.assertIn("Do not expand the topic into a different product category", context)


if __name__ == "__main__":
    unittest.main()
