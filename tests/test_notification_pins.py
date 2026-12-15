import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.exceptions import TelegramBadRequest

from bot.services.notification_pins import (
    pin_notification_message,
    unpin_notification_message,
)
from bot.services.telegram_group_errors import (
    clear_group_permission_backoff,
    group_permission_retry_delay,
)


class NotificationPinTests(unittest.IsolatedAsyncioTestCase):
    async def test_false_response_does_not_release_unpin_ownership(self) -> None:
        bot = SimpleNamespace(unpin_chat_message=AsyncMock(return_value=False))
        self.assertFalse(await unpin_notification_message(
            bot, chat_id=-100, message_id=1, kind="vote_ban"
        ))

    async def test_missing_or_already_unpinned_message_is_released(self) -> None:
        for detail in (
            "Bad Request: message is not pinned",
            "Bad Request: message to unpin not found",
            "Bad Request: MESSAGE_ID_INVALID",
        ):
            with self.subTest(detail=detail):
                bot = SimpleNamespace(
                    unpin_chat_message=AsyncMock(
                        side_effect=TelegramBadRequest(
                            method=SimpleNamespace(),
                            message=detail,
                        )
                    )
                )

                released = await unpin_notification_message(
                    bot,
                    chat_id=-100,
                    message_id=77,
                    kind="vote_ban",
                )

                self.assertTrue(released)

    async def test_permission_error_remains_retryable(self) -> None:
        bot = SimpleNamespace(
            unpin_chat_message=AsyncMock(
                side_effect=TelegramBadRequest(
                    method=SimpleNamespace(),
                    message=(
                        "Bad Request: not enough rights to manage pinned "
                        "messages in the chat"
                    ),
                )
            )
        )

        with self.assertLogs(
            "bot.services.notification_pins",
            level="WARNING",
        ) as captured:
            released = await unpin_notification_message(
                bot,
                chat_id=-100,
                message_id=77,
                kind="raid_guard",
            )

        self.assertFalse(released)
        self.assertEqual(len(captured.records), 1)
        self.assertIsNone(captured.records[0].exc_info)
        self.assertIn("requires operator action", captured.records[0].getMessage())

    async def test_denied_pin_and_unpin_share_only_the_chat_permission_backoff(self) -> None:
        async def denied(**_kwargs):
            await asyncio.sleep(0)
            raise TelegramBadRequest(
                method=SimpleNamespace(),
                message="Bad Request: not enough rights to manage pinned messages in the chat",
            )

        bot = SimpleNamespace(
            unpin_chat_message=AsyncMock(side_effect=denied),
            pin_chat_message=AsyncMock(return_value=True),
        )
        with self.assertLogs("bot.services.notification_pins", level="WARNING") as logs:
            released = await asyncio.gather(*(
                unpin_notification_message(
                    bot, chat_id=-100, message_id=message_id, kind="raid_guard"
                )
                for message_id in range(1, 6)
            ))
            self.assertFalse(any(released))
            self.assertFalse(await pin_notification_message(
                bot, chat_id=-100, message_id=99, kind="vote_ban"
            ))
        self.assertEqual(len(logs.records), 1)
        bot.unpin_chat_message.assert_awaited_once()
        bot.pin_chat_message.assert_not_awaited()
        self.assertEqual(group_permission_retry_delay(bot, -100, "can_restrict_members"), 0)
        self.assertTrue(await pin_notification_message(
            bot, chat_id=-101, message_id=99, kind="vote_ban"
        ))
        clear_group_permission_backoff(bot, -100, "can_pin_messages")
        bot.unpin_chat_message.side_effect = None
        self.assertTrue(await unpin_notification_message(
            bot, chat_id=-100, message_id=1, kind="raid_guard"
        ))

    async def test_pin_permission_error_is_logged_without_traceback(self) -> None:
        bot = SimpleNamespace(
            pin_chat_message=AsyncMock(
                side_effect=TelegramBadRequest(
                    method=SimpleNamespace(),
                    message="Bad Request: CHAT_ADMIN_REQUIRED",
                )
            )
        )

        with self.assertLogs(
            "bot.services.notification_pins",
            level="WARNING",
        ) as captured:
            pinned = await pin_notification_message(
                bot,
                chat_id=-100,
                message_id=77,
                kind="vote_ban",
            )

        self.assertFalse(pinned)
        self.assertEqual(len(captured.records), 1)
        self.assertIsNone(captured.records[0].exc_info)
        self.assertIn("requires operator action", captured.records[0].getMessage())


if __name__ == "__main__":
    unittest.main()
