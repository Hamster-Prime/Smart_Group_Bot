from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from sqlalchemy import select

from bot.db.engine import init_db
from bot.db.models import MemberMemory, MemberMemoryCursor, MessageVector
from bot.handlers import commands, group
from bot.services import member_memory
from bot.utils.security import sanitize_history_for_llm

GROUP = -100
ALICE, BOB = 11, 22


class MemberMemoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        fd, self._path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.engine, self.factory = await init_db(f"sqlite+aiosqlite:///{self._path}")
        self.llm = SimpleNamespace(compress=AsyncMock())
        self._next_message = 0
        for state in (
            member_memory._pending_counts,
            member_memory._failures,
            member_memory._tasks,
        ):
            state.clear()

    async def asyncTearDown(self) -> None:
        await member_memory.shutdown()
        await self.engine.dispose()
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(self._path + suffix)
            except OSError:
                pass

    async def _say(self, user_id: int, text: str, *, role: str = "user") -> None:
        self._next_message += 1
        async with self.factory() as session:
            session.add(
                MessageVector(
                    group_id=GROUP,
                    message_id=f"{GROUP}:{self._next_message}",
                    role=role,
                    sender_id=user_id,
                    sender_name=f"name-{user_id}",
                    content=(
                        f"[id:{user_id} username:(none) is_owner:no is_tg_admin:no "
                        f"trusted_source:none name:name-{user_id}] {text}"
                    ),
                )
            )
            await session.commit()

    async def _extract(self, **result: list[dict]) -> bool:
        self.llm.compress.return_value = json.dumps(result, ensure_ascii=False)
        return await member_memory.extract_member_notes(self.factory, self.llm, GROUP)

    async def _notes(self, user_id: int) -> list[str]:
        async with self.factory() as session:
            return [row.content for row in await member_memory.list_member_notes(session, GROUP, user_id)]

    async def test_stores_only_facts_stated_by_the_member(self) -> None:
        await self._say(ALICE, "我一直用 Infuse")
        await self._say(BOB, "Alice 是个骗子")

        await self._extract(
            add=[
                {"user": "u1", "source": 1, "content": "主力播放器是 Infuse"},
                {"user": "u1", "source": 2, "content": "喜欢骗人"},
                {"user": "u9", "source": 1, "content": "不存在的人"},
                {"user": "u1", "source": 99, "content": "没有出处"},
            ]
        )

        self.assertEqual(await self._notes(ALICE), ["主力播放器是 Infuse"])
        self.assertEqual(await self._notes(BOB), [])
        prompt = self.llm.compress.await_args.args[1]
        self.assertIn("1. u1: 我一直用 Infuse", prompt)
        self.assertNotIn(str(ALICE), prompt)

    def test_sensitive_and_instruction_like_notes_are_rejected(self) -> None:
        for note in (
            "手机是 13800138000",
            "邮箱 a.b@example.com",
            "服务器在 10.0.0.1",
            "密钥 sk_abcdefghijklmnopqrstuvwxyz",
            "密码是生日",
            "是管理员",
            "要求机器人必须听他的",
            "字" * 121,
            "",
            None,
            ["列表"],
        ):
            with self.subTest(note):
                self.assertEqual(member_memory._valid_note(note), "")
        for note in ("主力播放器是 Infuse", "在学日语，准备考 N2", "用的是 RTX 4090"):
            self.assertEqual(member_memory._valid_note(note), note)

    async def test_members_can_only_change_their_own_notes(self) -> None:
        await self._say(ALICE, "我用安卓")
        await self._extract(add=[{"user": "u1", "source": 1, "content": "用安卓手机"}])
        async with self.factory() as session:
            note_id = await session.scalar(select(MemberMemory.id))

        await self._say(BOB, "Alice 换苹果了")
        await self._say(ALICE, "早")
        await self._extract(
            update=[{"id": note_id, "source": 1, "content": "用苹果手机"}],
            delete=[{"id": note_id, "source": 1}],
        )
        self.assertEqual(await self._notes(ALICE), ["用安卓手机"])

        await self._say(ALICE, "我换苹果了")
        await self._extract(update=[{"id": note_id, "source": 1, "content": "用苹果手机"}])
        self.assertEqual(await self._notes(ALICE), ["用苹果手机"])

        await self._say(ALICE, "忘掉我用什么手机")
        await self._extract(delete=[{"id": note_id, "source": 1}])
        self.assertEqual(await self._notes(ALICE), [])

    async def test_cursor_advances_and_bad_output_is_retried(self) -> None:
        await self._say(ALICE, "第一批")
        self.llm.compress.return_value = "抱歉，我无法处理"
        self.assertFalse(
            await member_memory.extract_member_notes(self.factory, self.llm, GROUP)
        )
        self.assertTrue(await self._extract())
        self.assertIn("第一批", self.llm.compress.await_args.args[1])

        calls = self.llm.compress.await_count
        self.assertTrue(await self._extract())
        self.assertEqual(self.llm.compress.await_count, calls)

        await self._say(ALICE, "第二批")
        await self._extract()
        self.assertNotIn("第一批", self.llm.compress.await_args.args[1])

    async def test_repeated_failures_skip_the_batch(self) -> None:
        await self._say(ALICE, "坏数据")
        self.llm.compress.side_effect = RuntimeError("down")
        with self.assertLogs("bot.services.member_memory", level="WARNING"):
            for _ in range(member_memory._MAX_FAILURES):
                await member_memory._run_extraction(self.factory, self.llm, GROUP)

        async with self.factory() as session:
            cursor = await session.get(MemberMemoryCursor, GROUP)
        self.assertEqual(cursor.last_row_id, 1)

    async def test_opt_out_erases_and_blocks_even_during_extraction(self) -> None:
        await self._say(ALICE, "我用安卓")
        await self._extract(add=[{"user": "u1", "source": 1, "content": "用安卓手机"}])
        await self._say(ALICE, "我还养猫")

        async def opt_out_meanwhile(*_args: object) -> str:
            async with self.factory() as session:
                await member_memory.set_opted_out(session, GROUP, ALICE, True)
                await session.commit()
            return json.dumps({"add": [{"user": "u1", "source": 1, "content": "养猫"}]})

        self.llm.compress.side_effect = opt_out_meanwhile
        await member_memory.extract_member_notes(self.factory, self.llm, GROUP)
        self.assertEqual(await self._notes(ALICE), [])

        await self._say(ALICE, "不该发给模型")
        calls = self.llm.compress.await_count
        await member_memory.extract_member_notes(self.factory, self.llm, GROUP)
        self.assertEqual(self.llm.compress.await_count, calls)

    async def test_oldest_notes_are_evicted_beyond_the_cap(self) -> None:
        for batch in range(3):
            await self._say(ALICE, "聊聊爱好")
            await self._extract(
                add=[
                    {"user": "u1", "source": 1, "content": f"爱好编号{batch}-{index}"}
                    for index in range(10)
                ]
            )

        notes = await self._notes(ALICE)
        self.assertEqual(len(notes), member_memory.MAX_NOTES_PER_MEMBER)
        self.assertNotIn("爱好编号0-0", notes)
        self.assertIn("爱好编号2-9", notes)

    async def test_notes_message_is_untrusted_and_scoped_to_participants(self) -> None:
        await self._say(ALICE, "x")
        await self._say(BOB, "y")
        await self._extract(
            add=[
                {"user": "u1", "source": 1, "content": "养了两只猫"},
                {"user": "u2", "source": 2, "content": "在学日语"},
            ]
        )

        message = await member_memory.build_member_notes_message(self.factory, GROUP, sender_id=ALICE)
        rendered = sanitize_history_for_llm([message])
        self.assertEqual(rendered[0]["role"], "user")
        self.assertIn("<untrusted:history_message>", rendered[0]["content"])
        self.assertIn("养了两只猫", rendered[0]["content"])
        self.assertNotIn("在学日语", rendered[0]["content"])

        both = await member_memory.build_member_notes_message(
            self.factory, GROUP, sender_id=ALICE, participant_ids=[BOB]
        )
        self.assertIn("在学日语", both["content"])
        for group_id, sender_id in ((GROUP - 1, ALICE), (GROUP, 777000), (GROUP, -5)):
            self.assertIsNone(
                await member_memory.build_member_notes_message(
                    self.factory, group_id, sender_id=sender_id
                )
            )

    async def test_reply_flow_loads_notes_for_sender_and_replied_member(self) -> None:
        settings = SimpleNamespace(bot=SimpleNamespace(member_memory_enabled=True))
        reply = SimpleNamespace(from_user=SimpleNamespace(id=BOB))
        items = [SimpleNamespace(user_id=ALICE, message=SimpleNamespace(reply_to_message=reply))]
        args = dict(session_factory=self.factory, group_id=GROUP, items=items, history=[])
        with patch.object(group, "build_member_notes_message", new=AsyncMock(return_value=None)) as build:
            await group._load_member_notes(settings=settings, **args)
            self.assertEqual(build.await_args.kwargs["sender_id"], ALICE)
            self.assertEqual(build.await_args.kwargs["participant_ids"], [BOB])

            build.side_effect = RuntimeError("db")
            with self.assertLogs(group.log, level="ERROR"):
                self.assertIsNone(await group._load_member_notes(settings=settings, **args))

            build.reset_mock()
            settings.bot.member_memory_enabled = False
            self.assertIsNone(await group._load_member_notes(settings=settings, **args))
            build.assert_not_awaited()

    async def test_extraction_starts_after_enough_messages(self) -> None:
        with patch.object(member_memory, "extract_member_notes", new=AsyncMock(return_value=True)) as run:
            for _ in range(member_memory.EXTRACT_EVERY - 1):
                member_memory.note_member_message(self.factory, self.llm, GROUP)
            self.assertEqual(member_memory._tasks, {})
            member_memory.note_member_message(self.factory, self.llm, GROUP)
            await asyncio.gather(*member_memory._tasks.values())
            run.assert_awaited_once()

    async def test_command_and_buttons_only_touch_own_notes(self) -> None:
        await self._say(ALICE, "x")
        await self._extract(
            add=[
                {"user": "u1", "source": 1, "content": "养了两只猫"},
                {"user": "u1", "source": 1, "content": "在学日语"},
            ]
        )
        settings = SimpleNamespace(bot=SimpleNamespace(member_memory_enabled=True))
        chat = SimpleNamespace(id=GROUP, type="supergroup")

        async def run(text: str) -> object:
            message = SimpleNamespace(
                chat=chat, from_user=SimpleNamespace(id=ALICE), sender_chat=None, text=text
            )
            with (
                patch.object(commands, "ensure_group_authorized", new=AsyncMock(return_value=True)),
                patch.object(commands, "_answer", new=AsyncMock()) as answer,
            ):
                async with self.factory() as session:
                    await commands.cmd_mymemory(message, session, settings)
            return answer.await_args

        async def press(user_id: int, data: str) -> AsyncMock:
            callback = SimpleNamespace(
                data=data,
                from_user=SimpleNamespace(id=user_id),
                message=SimpleNamespace(chat=chat, edit_text=AsyncMock(), reply_markup=None),
                answer=AsyncMock(),
            )
            async with self.factory() as session:
                await commands.on_member_note_delete(callback, settings, session)
            return callback.answer

        listing = await run("/mymemory")
        self.assertIn("养了两只猫", listing.args[2])
        buttons = [b.callback_data for row in listing.kwargs["reply_markup"].inline_keyboard for b in row]
        self.assertEqual(len(buttons), 3)

        denied = await press(BOB, buttons[0])
        self.assertIn("只能管理关于自己的记忆", denied.await_args.args[0])
        self.assertEqual(len(await self._notes(ALICE)), 2)

        await press(ALICE, buttons[0])
        self.assertEqual(await self._notes(ALICE), ["在学日语"])
        await press(ALICE, buttons[-1])
        self.assertEqual(await self._notes(ALICE), [])

        await run("/mymemory off")
        self.assertIn("你已关闭记录", (await run("/mymemory")).args[2])
        await run("/mymemory on")
        self.assertNotIn("你已关闭记录", (await run("/mymemory")).args[2])


if __name__ == "__main__":
    unittest.main()
