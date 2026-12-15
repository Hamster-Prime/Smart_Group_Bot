"""The UI demo runs independently of the bot, database, and Telegram SDK."""

from aiohttp.test_utils import AioHTTPTestCase

from scripts.demo_settings import create_app


class DemoSettingsTest(AioHTTPTestCase):
    async def get_application(self):
        return create_app()

    async def api(self, path, method="GET", body=None, status=200):
        async with self.client.request(method, "/api/v1/" + path, json=body) as response:
            self.assertEqual(response.status, status, await response.text())
            if status == 200:
                return await response.json()

    async def test_uses_local_sdk_and_static_ui(self):
        for path in ("/", "/settings"):
            page = await (await self.client.get(path)).text()
            self.assertIn('data-demo="true"', page)
            self.assertNotIn("https://telegram.org/js/", page)
            self.assertIn('src="/demo-telegram.js"', page)
        for path in ("/demo-telegram.js", "/settings-assets/app.js", "/settings-assets/styles.css"):
            self.assertEqual((await self.client.get(path)).status, 200)

    async def test_replace_and_reload(self):
        document = await self.api("settings")
        config = document["config"]
        config["bot"]["parse_mode"] = "Markdown"
        path = "verification.hcaptcha_secret_key"
        payload = dict(revision=document["revision"], config=config,
                       secret_changes={path: dict(action="replace", value="example-only")})
        await self.api("settings", "PUT", payload)
        saved = await self.api("settings")
        self.assertEqual(saved["revision"], document["revision"] + 1)
        self.assertEqual(saved["config"]["bot"]["parse_mode"], "Markdown")
        self.assertIn(path, saved["configured_secrets"])
        self.assertNotIn("example-only", str(saved))
        await self.api("settings", "PUT", payload, status=409)

    async def test_group_and_resource_changes_are_isolated(self):
        groups = (await self.api("groups"))["groups"]
        first, second = groups[:2]
        base = f"groups/{first['id']}/"
        await self.api(base + "settings", "PUT", dict(
            revision=first["revision"], settings={"welcome_message": "新的欢迎语"},
        ))
        changed = (await self.api("groups"))["groups"]
        self.assertEqual(changed[0]["settings"]["welcome_message"], "新的欢迎语")
        self.assertEqual(changed[1], second)
        for route, item, key, payload in [
            ("keyword-replies", "keyword_reply", "keyword_replies", {"keyword": "活动"}),
            ("scheduled-messages", "scheduled_message", "scheduled_messages", {"text": "晚安"}),
            ("rules", "rule", "rules", {"pattern": "广告"}),
            ("memories", "memory", "memories", {"content": "周六上午读书"}),
        ]:
            url = base + route
            original = (await self.api(url))[key]
            created = (await self.api(url, "POST", payload))[item]
            change_url = f"{url}/{created['id']}"
            await self.api(change_url, "PATCH", {"enabled": False})
            self.assertFalse((await self.api(url))[key][0]["enabled"])
            await self.api(change_url, "DELETE")
            self.assertEqual((await self.api(url))[key], original)

    async def test_immediate_changes(self):
        await self.api("authorized-groups", "POST", dict(group_id=-12345, title="测试"))
        await self.api("groups/-12345/admins", "POST", dict(user_id=724))
        self.assertEqual((await self.api("groups/-12345/admins"))["admins"], [dict(user_id=724)])
        await self.api("authorized-groups/-12345", "DELETE")
        await self.api("groups/-12345/admins", status=404)
        await self.api("global-bans", "POST", dict(user_id=725))
        await self.api("global-bans/725", "DELETE")
        self.assertEqual((await self.api("global-exemptions"))["global_exemptions"][0]["user_id"], 725)
