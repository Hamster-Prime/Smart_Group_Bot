import unittest
from types import SimpleNamespace

from bot.services.casual import CasualService
from bot.services.reply_output import (
    REPLY_OUTPUT_PROTOCOL,
    REPLY_OUTPUT_SCHEMA,
    parse_reply_output,
)
from bot.services.skills.service import SkillService


def _llm_stub() -> SimpleNamespace:
    return SimpleNamespace(
        main=SimpleNamespace(model="main-model", fallbacks=[]),
        decision_config=SimpleNamespace(model="decision-model", fallbacks=[]),
        vision_config=SimpleNamespace(model="vision-model", fallbacks=[]),
        moderation_config=SimpleNamespace(model="moderation-model", fallbacks=[]),
        compress_config=SimpleNamespace(model="compress-model", fallbacks=[]),
        embed_config=SimpleNamespace(model="embed-model", fallbacks=[]),
    )


class ReplyOutputParserTests(unittest.TestCase):
    def test_plain_text_stays_single_message(self) -> None:
        parsed = parse_reply_output("just one reply")

        self.assertEqual(parsed.messages, ["just one reply"])
        self.assertEqual(len(parsed.message_specs), 1)
        self.assertEqual(parsed.message_specs[0].delivery_mode, "auto")
        self.assertEqual(parsed.message_specs[0].reply_to, "auto")
        self.assertFalse(parsed.explicit_no_reply)
        self.assertFalse(parsed.used_json)

    def test_plain_text_single_newlines_stay_in_single_message(self) -> None:
        raw = "第一行\n第二行\n第三行"
        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, [raw])
        self.assertFalse(parsed.explicit_no_reply)
        self.assertFalse(parsed.used_json)

    def test_short_chat_paragraphs_become_separate_messages(self) -> None:
        raw = "哈哈哈哈（气鼓鼓）\n\n才不要呢！主人打错字又怎样，我能看懂就好啦\n\n再说了，我会盯着看的呀~"
        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, raw.split("\n\n"))
        self.assertEqual(
            [spec.delivery_mode for spec in parsed.message_specs],
            ["auto", "message", "message"],
        )
        self.assertTrue(all(spec.reply_to == "auto" for spec in parsed.message_specs))
        self.assertFalse(parsed.explicit_no_reply)
        self.assertFalse(parsed.used_json)

    def test_paragraph_split_tolerates_messy_blank_lines(self) -> None:
        parsed = parse_reply_output("不需要\r\n \t\r\n\r\n3.5 版本就够用\n\n没意义")

        self.assertEqual(parsed.messages, ["不需要", "3.5 版本就够用", "没意义"])

    def test_paragraph_split_can_be_disabled(self) -> None:
        raw = "不需要\n\n没意义"

        self.assertEqual(
            parse_reply_output(raw, split_paragraphs=False).messages, [raw]
        )
        self.assertEqual(
            parse_reply_output(
                "不需要\n[[SPLIT]]\n没意义", split_paragraphs=False
            ).messages,
            ["不需要", "没意义"],
        )

    def test_short_structured_replies_are_not_split_on_blank_lines(self) -> None:
        cases = {
            "bullets": "可以这样\n\n- 第一点\n- 第二点",
            "numbered": "1. 先停机\n\n2. 再升级",
            "numbered_cjk": "1、先停机\n\n2、再升级",
            "chinese_numbered": "一、先停机\n\n二、再升级",
            "heading": "# 标题\n\n正文",
            "quote": "> 原话\n\n我觉得不对",
            "table": "| A | B |\n|---|---|\n| 1 | 2 |\n\n就这样",
            "divider": "上面\n\n---\n\n下面",
            "tilde_fence": "看这个\n\n~~~\na\n\nb\n~~~",
            "indented_code": "看这个\n\n    a = 1",
            "html": "<details><summary>更多</summary>\n\n内容\n\n</details>",
            "math": "$$\nx\n\ny\n$$",
            "lead_in": "命令如下：\n\nsystemctl restart nginx",
            "open_span": "**加粗开始\n\n加粗结束**",
        }
        for name, raw in cases.items():
            with self.subTest(name):
                self.assertEqual(parse_reply_output(raw).messages, [raw])

    def test_long_reply_splits_between_blocks_without_cutting_them(self) -> None:
        prose = "这里是一段比较长的解释" * 8
        blocks = [
            prose,
            "两个可能：\n\n- 第一点\n- 第二点\n\n- 第三点",
            "看配置\n```yaml\na: 1\n\nb: 2\n```",
            "## 小标题\n\n" + prose,
            "<details><summary>更多</summary>\n\n内容\n\n</details>",
        ]

        parsed = parse_reply_output("\n\n".join(blocks))

        self.assertEqual(parsed.messages, blocks)

    def test_long_reply_is_capped_and_keeps_all_content_in_order(self) -> None:
        paragraphs = [f"第{index}段" + "内容" * 30 for index in range(12)]

        messages = parse_reply_output("\n\n".join(paragraphs)).messages

        self.assertEqual(len(messages), 5)
        self.assertEqual("\n\n".join(messages).split("\n\n"), paragraphs)

    def test_divider_becomes_a_message_boundary(self) -> None:
        prose = "这里是一段比较长的解释" * 8

        parsed = parse_reply_output(f"{prose}\n\n---\n\n{prose}")

        self.assertEqual(parsed.messages, [prose, prose])

    def test_long_reply_stays_whole_when_splitting_would_break_it(self) -> None:
        prose = "这里是一段比较长的解释" * 12
        cases = {
            "unclosed_fence": f"{prose}\n\n```\na\n\nb",
            "open_bold": f"**{prose}\n\n结束**",
            "open_html": f"<u>{prose}\n\n结束</u>",
            "footnote": f"{prose}[^1]\n\n[^1]: 出处",
        }
        for name, raw in cases.items():
            with self.subTest(name):
                self.assertEqual(parse_reply_output(raw).messages, [raw])

    def test_marker_glued_to_message_edge_still_splits(self) -> None:
        for raw in (
            "不需要[[SPLIT]]\n没意义",
            "不需要\n[[SPLIT]]没意义",
            "不需要 [[split]] \n\n没意义",
        ):
            with self.subTest(raw):
                self.assertEqual(parse_reply_output(raw).messages, ["不需要", "没意义"])

    def test_fenced_code_keeps_blank_lines_and_indentation(self) -> None:
        raw = (
            "配置如下：\n\n"
            "```yaml\n"
            "dns:\n"
            "  default-nameserver:\n"
            "    - 223.5.5.5\n\n"
            "  fallback:\n"
            "    - https://example.com/dns-query\n"
            "```\n\n"
            "这是补充说明。"
        )

        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, [raw])
        self.assertFalse(parsed.used_json)

    def test_plain_text_is_not_truncated_at_1200_characters(self) -> None:
        raw = "```text\n" + ("a" * 2400) + "\n```"

        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, [raw])

    def test_split_marker_creates_separate_messages(self) -> None:
        raw = (
            "glm-5.2 不在这边列表里\n"
            "[[SPLIT]]\n"
            "所以上游情况没法从群里这边确认\n"
            "[[SPLIT]]\n"
            "你自己有渠道在用的话就看那个渠道的状态 xs"
        )

        parsed = parse_reply_output(raw)

        self.assertEqual(
            parsed.messages,
            [
                "glm-5.2 不在这边列表里",
                "所以上游情况没法从群里这边确认",
                "你自己有渠道在用的话就看那个渠道的状态 xs",
            ],
        )
        self.assertEqual(
            [spec.delivery_mode for spec in parsed.message_specs],
            ["auto", "message", "message"],
        )
        self.assertFalse(parsed.used_json)

    def test_split_marker_keeps_blank_lines_inside_each_message(self) -> None:
        raw = "第一段\n\n仍是第一条\n[[SPLIT]]\n第二条"

        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, ["第一段\n\n仍是第一条", "第二条"])

    def test_inline_split_marker_stays_visible_text(self) -> None:
        raw = "你可以用 [[SPLIT]] 来分段哦"

        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, [raw])

    def test_split_marker_inside_code_fence_is_not_a_separator(self) -> None:
        raw = "示例：\n```text\n[[SPLIT]]\n```\n就是这样"

        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, [raw])

    def test_split_marker_respects_max_messages(self) -> None:
        raw = "\n[[SPLIT]]\n".join(f"第{index}条" for index in range(1, 6))

        parsed = parse_reply_output(raw, max_messages=3)

        self.assertEqual(len(parsed.messages), 3)
        self.assertEqual(parsed.messages[0], "第1条")
        self.assertEqual(parsed.messages[1], "第2条")
        self.assertEqual(parsed.messages[2], "第3条\n\n第4条\n\n第5条")

    def test_stray_split_marker_in_json_message_is_dropped(self) -> None:
        parsed = parse_reply_output(
            '{"schema":"%s","messages":["前半\\n[[SPLIT]]\\n后半"]}' % REPLY_OUTPUT_SCHEMA
        )

        self.assertEqual(parsed.messages, ["前半\n后半"])
        self.assertTrue(parsed.used_json)

    def test_json_multiple_messages_are_preserved_in_order(self) -> None:
        parsed = parse_reply_output(
            f'{{"schema":"{REPLY_OUTPUT_SCHEMA}","messages":["first reply","second reply"],"should_reply":true}}'
        )

        self.assertEqual(parsed.messages, ["first reply", "second reply"])
        self.assertFalse(parsed.explicit_no_reply)
        self.assertTrue(parsed.used_json)

    def test_json_message_objects_keep_delivery_metadata(self) -> None:
        parsed = parse_reply_output(
            f'{{"schema":"{REPLY_OUTPUT_SCHEMA}","messages":['
            '{"text":"first reply","delivery_mode":"message"},'
            '{"text":"second reply","delivery_mode":"reply","reply_to":"input_1"}'
            ']}'
        )

        self.assertEqual(parsed.messages, ["first reply", "second reply"])
        self.assertEqual(parsed.message_specs[0].delivery_mode, "message")
        self.assertEqual(parsed.message_specs[0].reply_to, "auto")
        self.assertEqual(parsed.message_specs[1].delivery_mode, "reply")
        self.assertEqual(parsed.message_specs[1].reply_to, "input_1")

    def test_json_can_explicitly_skip_reply(self) -> None:
        parsed = parse_reply_output(
            f'{{"schema":"{REPLY_OUTPUT_SCHEMA}","should_reply":false,"reason":"not_addressed_to_bot"}}'
        )

        self.assertEqual(parsed.messages, [])
        self.assertTrue(parsed.explicit_no_reply)
        self.assertEqual(parsed.reason, "not_addressed_to_bot")
        self.assertTrue(parsed.used_json)

    def test_unversioned_multiple_messages_json_is_visible_text(self) -> None:
        raw = '{"messages":["first reply","second reply"]}'
        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, [raw])
        self.assertFalse(parsed.used_json)

    def test_unversioned_silence_json_is_visible_text(self) -> None:
        raw = '{"should_reply":false,"reason":"not_addressed_to_bot"}'
        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, [raw])
        self.assertFalse(parsed.explicit_no_reply)
        self.assertFalse(parsed.used_json)

    def test_bare_message_json_example_is_visible_text(self) -> None:
        raw = '{"message":"hello"}'

        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, [raw])
        self.assertFalse(parsed.used_json)

    def test_unrelated_action_json_is_visible_text(self) -> None:
        raw = '{"action":"allow"}'

        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, [raw])
        self.assertFalse(parsed.used_json)

    def test_fenced_json_is_visible_markdown_not_protocol(self) -> None:
        raw = '```json\n{"should_reply":false,"reason":"example"}\n```'

        parsed = parse_reply_output(raw)

        self.assertEqual(parsed.messages, [raw])
        self.assertFalse(parsed.explicit_no_reply)
        self.assertFalse(parsed.used_json)

    def test_embedded_json_is_not_extracted_from_markdown(self) -> None:
        raw = '示例：\n\n{"messages":["one","two"]}\n\n以上只是示例。'

        parsed = parse_reply_output(raw)

        self.assertEqual(
            parsed.messages,
            ['示例：\n\n{"messages":["one","two"]}', "以上只是示例。"],
        )
        self.assertFalse(parsed.used_json)

    def test_unknown_json_is_treated_as_plain_text(self) -> None:
        parsed = parse_reply_output('{"foo":"bar"}')

        self.assertEqual(parsed.messages, ['{"foo":"bar"}'])
        self.assertFalse(parsed.explicit_no_reply)
        self.assertFalse(parsed.used_json)


class ReplyOutputPromptTests(unittest.TestCase):
    def test_protocol_mentions_compact_single_message_guidance_and_per_message_control(self) -> None:
        self.assertIn("0, 1, or many outgoing messages", REPLY_OUTPUT_PROTOCOL)
        self.assertIn("also apply after tool use", REPLY_OUTPUT_PROTOCOL)
        self.assertIn(REPLY_OUTPUT_SCHEMA, REPLY_OUTPUT_PROTOCOL)
        self.assertIn("NEVER send one very long message", REPLY_OUTPUT_PROTOCOL)
        self.assertIn("must not be wrapped in a Markdown code fence", REPLY_OUTPUT_PROTOCOL)
        self.assertIn("never use blank lines as message separators", REPLY_OUTPUT_PROTOCOL)

    def test_protocol_examples_parse_as_documented(self) -> None:
        silent, multiple = [
            parse_reply_output(line)
            for line in REPLY_OUTPUT_PROTOCOL.splitlines()
            if line.startswith("{")
        ]

        self.assertTrue(silent.explicit_no_reply)
        self.assertEqual(multiple.messages, ["first message", "second message"])

    def test_casual_prompt_includes_reply_output_protocol(self) -> None:
        payload = CasualService(_llm_stub()).build_prompt_payload("test")

        self.assertIn(REPLY_OUTPUT_PROTOCOL, [item["content"] for item in payload["messages"]])

    def test_skill_prompt_includes_reply_output_protocol(self) -> None:
        payload = SkillService(_llm_stub()).build_answer_prompt_payload("test")

        self.assertIn(REPLY_OUTPUT_PROTOCOL, [item["content"] for item in payload["messages"]])


if __name__ == "__main__":
    unittest.main()
