"""Local Mini App sandbox: python3 scripts/demo_settings.py [--port 8765].

No bot imports, credentials, external requests, or persistent state. All tabs
connected to this process share the sample data until the process exits.
"""

import argparse
from ipaddress import IPv4Address, IPv4Network
from itertools import count
from pathlib import Path

from aiohttp import web


STATIC = Path(__file__).resolve().parents[1] / "bot" / "web" / "static"
ADMIN = 81000231
TITLES = (
    "开源技术交流群",
    "设计灵感收集站",
    "周末城市徒步",
    "独立开发者茶话会",
    "光影读书会",
    "产品更新通知",
)


def sample_document():
    providers = ["openai", "gemini", "deepseek"]
    models = dict(
        providers=[dict(name=p, provider=p, api_base="", api_key="", stream=p == "openai",
                        chat_endpoint="auto") for p in providers],
        retry_attempts=2, retry_backoff_sec=0.8, retry_timeout_multiplier=1.35,
    )
    for role, provider, model in [
        ("main", "openai", "gpt-4.1-mini"),
        ("vision", "gemini", "gemini-2.5-flash"),
        ("decision", "deepseek", "deepseek-chat"),
        ("moderation", "", ""),
        ("compress", "", ""),
        ("embed", "openai", "text-embedding-3-small"),
    ]:
        models[role] = dict(provider=provider, model=model, fallbacks=[], timeout_sec=15,
                            total_deadline_sec=0, request_params={})
        if role != "embed":
            models[role].update(temperature=0.7 if role == "main" else 0.2, max_tokens=2048)
    models["main"]["fallbacks"].append(dict(provider="gemini", model="gemini-2.5-flash", request_params={}))
    config = dict(
        schema_version=1, models=models,
        bot=dict(
            parse_mode="HTML", inbound_debounce_seconds=1.5, reply_batch_timeout_seconds=60,
            auto_delete_seconds=300, auto_delete_categories=["management", "moderation", "welcome"],
            auto_delete_category_seconds={"welcome": 120}, auto_delete_category_mode={"moderation": "button"},
            disable_link_preview=True, enable_typing=True, enable_streaming=True, stream_chunk_size=64,
            stream_edit_interval_sec=1.5, decision_context_items=8, max_context_tokens=32768,
            max_output_tokens=4096, memory_recent_messages=500, memory_retention_days=7,
            memory_archive_max_messages_per_group=50000, memory_recall_max_results=5,
            memory_recall_enabled=True, memory_automatic_compaction=False, member_memory_enabled=True, proactive_default_enabled=False,
            proactive_idle_minutes=240, proactive_jitter_minutes=15, proactive_check_interval_seconds=60,
            proactive_quiet_hours_start=23, proactive_quiet_hours_end=8, proactive_retry_minutes=30,
        ),
        moderation=dict(enabled=True, warn_threshold=3, high_confidence_threshold=0.95,
                        challenge_timeout_seconds=600, bot_screening_enabled=True, bot_screening_message_count=5),
        verification=dict(enabled=True, timeout_seconds=300, check_interval_seconds=10, provider="turnstile",
                          turnstile_site_key="demo-site-key", turnstile_secret_key="",
                          hcaptcha_site_key="", hcaptcha_secret_key=""),
        patrol=dict(enabled=True, schedule_time="04:30", batch_size=500, batch_pause_seconds=2,
                    challenge_timeout_seconds=600, check_interval_seconds=60, fetch_bio=False),
        call_admin=dict(enabled=True, pin_message=False, cooldown_seconds=60),
        vote_ban=dict(enabled=False, pin_message=True, vote_threshold=5, duration_seconds=600,
                      trigger_limit=3, trigger_window_seconds=3600),
        raid_guard=dict(enabled=True, pin_message=True, join_threshold=15, window_seconds=60,
                        lockdown_seconds=900, lookback_seconds=120, challenge_timeout_seconds=600),
        tts=dict(enabled=True, http_timeout_sec=12, max_text_length=500, api_base="https://voice.example.com",
                 app_id="demo", app_key="", access_key="", resource_id="seed-tts-2.0", model="", speaker="",
                 audio_format="mp3", sample_rate=24000, bit_rate=128000, emotion="", emotion_scale=3,
                 speech_rate=0, loudness_rate=0, silence_duration_ms=0),
        music=dict(enabled=True, http_timeout_sec=10, default_source="netease",
                   base_url="https://music.example.com", stable_sources=["netease", "qq"]),
        av=dict(enabled=False, http_timeout_sec=10, max_results=5, javbus_base_url="",
                madouqu_base_url="", dmm_base_url="", fc2_base_url=""),
        stickers=dict(fallback_file_ids=[]),
        movie_info=dict(enabled=True, http_timeout_sec=4, max_results=5, default_language="zh-CN",
                        default_region="CN", tmdb_read_access_token="", imdb_data_set_id="",
                        imdb_revision_id="", imdb_asset_id="", imdb_api_key="", imdb_aws_access_key_id="",
                        imdb_aws_secret_access_key="", imdb_aws_session_token=""),
        logging=dict(level="INFO", third_party_level="WARNING", color="auto", to_file=True,
                     file_path="logs/bot.log", file_max_bytes=10485760, file_backup_count=5),
        prompts=dict(
            decision="你负责判断是否需要参与当前群聊。\n\n"
                     "优先回复直接提问、提及助手或回复助手的消息。\n"
                     "先阅读最近的讨论，确认问题是否已得到解答。\n"
                     "成员之间闲聊、重复讨论或只发送表情时，保持安静。",
            moderation="请按群规逐条判断消息是否违规。\n群规：{rules_json}\n不确定时交由管理员复核。",
            casual="使用群成员的语言，简短、自然地回答。信息不足时先澄清，不猜测。",
            manage_intent="提取管理请求中的动作和目标用户；若有歧义请先询问。",
            compress="总结讨论主题、已确认的结论和未解决的问题，保留相关时间。",
            skill_tools="仅在需要实时信息或明确请求操作时调用工具。",
            sticker_decision="轻松的闲聊中可以用贴纸回应，严肃的话题请仅用文字。",
            reply_mode="尽量使用短句，复杂的操作步骤按顺序分行。",
            persona="你是小舟，友好克制的群助手，擅长整理信息和解答问题。",
            proactive_topic="围绕本群最近讨论的内容提出一个有趣、易于回答的问题。",
            style_distill="提炼样本中常用的句式和语气，不保留个人信息。",
        ),
    )
    return dict(
        revision=42, config=config, restart_required_paths=["bot.parse_mode"],
        configured_secrets=[f"providers.{p}.api_key" for p in providers] + [
            "verification.turnstile_secret_key", "tts.app_key", "tts.access_key",
            "movie_info.tmdb_read_access_token",
        ],
        bootstrap=dict(public_base_url="https://bot.example.com", listen_host="127.0.0.1",
                       listen_port=8080, database_url="sqlite+aiosqlite:///:memory:", master_key_configured=True),
    )


def permissions():
    return dict(
        version=1, timezone="Asia/Shanghai", schedule_enabled=True,
        base={f"can_send_{kind}": True for kind in (
            "messages", "audios", "documents", "photos", "videos", "voice_notes", "polls", "other_messages"
        )},
        windows=[dict(id="quiet", name="夜间静音", start="23:00", end="07:00", days=list(range(7)),
                      enabled=True, priority=1, overrides={"can_send_audios": False, "can_send_voice_notes": False})],
    )


def sample_groups():
    groups = {}
    for i, title in enumerate(TITLES):
        group_id = -1002180662731 - i * 16793
        settings = dict(
            at_reply_mode=i in (1, 3), mute_all_replies=i == 5,
            join_verification_enabled=i not in (2, 4), raid_guard_enabled=i in (0, 1, 3),
            patrol_enabled=i in (0, 3), vote_ban_enabled=i == 3,
            tts_mode="on" if i in (0, 4) else "off",
            welcome_message=f"欢迎加入{title}！请先阅读置顶群规，遇到问题可以呼叫管理员。",
            welcome_buttons=[dict(text="查看群规", action="url", value="https://example.com/rules",
                                  row=0, style="primary")],
            proactive_enabled=i in (0, 2, 4),
            proactive_task_brief=f"围绕「{title}」最近的讨论提一个开放问题。" if i in (0, 2, 4) else "",
        )
        if i == 0:
            settings.update(default_permissions=permissions(), api_model_query_enabled=True,
                            api_model_query_base_url="https://models.example.com/v1",
                            api_model_query_api_key_configured=True)
        groups[group_id] = dict(id=group_id, title=title, revision="1", settings=settings)
    return groups


def sample_resources(title):
    return {
        "admins": [dict(user_id=ADMIN, display_name="小舟"), dict(user_id=81000249, display_name="陈屿")],
        "rules": [
            dict(id=1, rule_type="llm", pattern="请勿发布未经许可的商业广告或引流信息。", action="delete", enabled=True),
            dict(id=2, rule_type="keyword", pattern="有偿推广", action="warn", enabled=True),
        ],
        "memories": [dict(id=1, content=f"{title}的线上分享在每周五晚 8 点开始，具体主题见置顶消息。")],
        "keyword-replies": [
            dict(id=1, keyword="群规", match_type="exact", enabled=True, reply_text="请友善交流，未经允许不要发布广告。"),
            dict(id=2, keyword="分享会", match_type="contains", enabled=True, reply_text="本周分享会于周五 20:00 开始。"),
        ],
        "scheduled-messages": [dict(id=1, schedule_type="daily", schedule_time="09:00", enabled=True,
                                    text=f"早上好，{title}的朋友们！今天有什么新发现？")],
        "warnings": [dict(user_id=82001352, display_name="阿然", count=2, is_banned=False)],
        "bans": [dict(user_id=83002656, display_name="旅客 07")],
        "moderation-exemptions": [dict(user_id=81000249, display_name="陈屿")],
        "reply-mutes": [dict(user_id=84003983, display_name="活动提醒助手")],
    }


# Collection and item keys are not always the endpoint name in the Mini App API.
RESOURCES = {
    "admins": ("admins", "admin"),
    "rules": ("rules", "rule"),
    "memories": ("memories", "memory"),
    "keyword-replies": ("keyword_replies", "keyword_reply"),
    "scheduled-messages": ("scheduled_messages", "scheduled_message"),
    "warnings": ("warnings", "warning"),
    "bans": ("bans", "ban"),
    "moderation-exemptions": ("exemptions", "exemption"),
    "reply-mutes": ("reply_mutes", "reply_mute"),
    "global-bans": ("global_bans", "global_ban"),
    "global-exemptions": ("global_exemptions", "global_exemption"),
}


async def index(request):
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    html = html.replace("<html ", '<html data-demo="true" ', 1)
    html = html.replace("https://telegram.org/js/telegram-web-app.js", "/demo-telegram.js")
    return web.Response(text=html, content_type="text/html", headers={"Cache-Control": "no-store"})


async def telegram_mock(request):
    return web.Response(content_type="application/javascript", text="""
        window.Telegram = { WebApp: {
          initData: "local-demo", initDataUnsafe: {user: {first_name: "小舟", id: 81000231}},
          ready() {}, expand() {}, disableVerticalSwipes() {}
        } };
    """)


def check_revision(body, current):
    if body["revision"] != current["revision"]:
        raise web.HTTPConflict(text="演示数据已更新，请重新加载。")


def save_document(document, body):
    check_revision(body, document)
    config = body["config"]
    # Simulate the configured state, never retain or return secret values.
    configured = set(document["configured_secrets"])
    for path, change in body.get("secret_changes", {}).items():
        if change["action"] == "replace":
            configured.add(path)
        elif change["action"] == "clear":
            configured.discard(path)
    providers = set()
    for provider in config["models"]["providers"]:
        provider["api_key"] = ""
        providers.add(f"providers.{provider['name']}.api_key")
    for block in ("verification", "tts", "movie_info"):
        for key in config[block]:
            if key.endswith(("secret_key", "app_key", "access_key", "api_key", "_token", "access_key_id")):
                config[block][key] = ""
    document["configured_secrets"] = sorted(
        path for path in configured if not path.startswith("providers.") or path in providers
    )
    document["revision"] += 1
    document["config"] = config


def save_group(group, body):
    check_revision(body, group)
    settings = group["settings"]
    settings.update(body["settings"])
    settings.pop("api_model_query_api_key", None)
    if change := body.get("api_model_query_secret_change"):
        settings["api_model_query_api_key_configured"] = change["action"] == "replace"
    group["revision"] = str(int(group["revision"]) + 1)
    return web.json_response(dict(group=group, permission_apply={"applied": True}))


def update_members(entries, route, user_id, adding):
    if route == "bans":
        for warning in entries["warnings"][:]:
            if warning["user_id"] == user_id:
                if adding:
                    warning["is_banned"] = True
                else:
                    entries["warnings"].remove(warning)
    if route == "global-bans":
        exemptions = entries["global-exemptions"]
        exemptions[:] = [row for row in exemptions if row["user_id"] != user_id]
        if not adding:
            exemptions.insert(0, dict(user_id=user_id, created_by=ADMIN))


def create_app():
    app = web.Application()
    document = sample_document()
    groups = sample_groups()
    resources = {key: sample_resources(group["title"]) for key, group in groups.items()}
    registry = {
        "global-bans": [dict(user_id=87001254, reason="重复发送广告"), dict(user_id=87005182, reason="冒充管理员")],
        "global-exemptions": [dict(user_id=81000249, created_by=ADMIN)],
    }
    ids = count(10)

    async def session(request):
        return web.json_response(dict(session=dict(
            user_id=ADMIN, role="super_admin", can_manage_global=True, group_ids=list(groups),
        )))

    async def settings(request):
        if request.method == "PUT":
            save_document(document, await request.json())
        return web.json_response(document)

    async def authorized(request):
        if request.method == "POST":
            body = await request.json()
            key = body["group_id"]
            group = groups.setdefault(key, dict(id=key, title="", revision="1", settings={}))
            if body.get("title"):
                group["title"] = body["title"]
            resources.setdefault(key, {route: [] for route in RESOURCES if route not in registry})
            return web.json_response(dict(created=True))
        if request.method == "DELETE":
            key = int(request.match_info["id"])
            resources.pop(key, None)
            return web.json_response(dict(deleted=groups.pop(key, None) is not None))
        return web.json_response(dict(authorized_groups=[
            dict(group_id=g["id"], title=g["title"]) for g in groups.values()
        ]))

    async def list_groups(request):
        return web.json_response(dict(groups=list(groups.values())))

    async def resource(request):
        route = request.match_info["route"]
        method = request.method
        body = await request.json() if request.can_read_body else {}
        if "group_id" in request.match_info:
            group_id = int(request.match_info["group_id"])
            if group_id not in groups:
                raise web.HTTPNotFound(text="演示群组不存在")
            group = groups[group_id]
            entries = resources[group_id]
            if route == "settings" and method == "PUT":
                return save_group(group, body)
            if route == "telegram-admins":
                return web.json_response(dict(admins=entries["admins"]))
            if route == "default-permissions":
                config = group["settings"].get("default_permissions")
                return web.json_response(dict(default_permissions=config or permissions(), configured=bool(config)))
            if route == "patrol":
                return web.json_response(dict(patrol={"started": method == "POST"}))
        else:
            entries = registry
        if route not in entries:
            raise web.HTTPNotFound()
        collection, item = RESOURCES[route]
        rows = entries[route]
        if method == "GET":
            return web.json_response({collection: rows})
        key = "id" if route in ("rules", "memories", "keyword-replies", "scheduled-messages") else "user_id"
        if method == "POST":
            if key == "id":
                body["id"] = next(ids)
                body.setdefault("enabled", True)
            else:
                user_id = body["user_id"]
                rows[:] = [row for row in rows if row[key] != user_id]
                update_members(entries, route, user_id, True)
            rows.insert(0, body)
            return web.json_response({item: body})
        value = int(request.match_info["id"])
        row = next((r for r in rows if r[key] == value), None)
        if row is None:
            raise web.HTTPNotFound(text="演示记录已删除")
        if method == "DELETE":
            rows.remove(row)
            update_members(entries, route, value, False)
            return web.json_response(dict(deleted=True))
        row.update(body)
        return web.json_response({item: row})

    for path in ("/", "/settings", "/settings/"):
        app.router.add_get(path, index)
    app.router.add_get("/demo-telegram.js", telegram_mock)
    app.router.add_static("/settings-assets", STATIC)
    api = "/api/v1"
    app.router.add_get(api + "/session", session)
    app.router.add_get(api + "/settings", settings)
    app.router.add_put(api + "/settings", settings)
    app.router.add_get(api + "/authorized-groups", authorized)
    app.router.add_post(api + "/authorized-groups", authorized)
    app.router.add_delete(api + "/authorized-groups/{id}", authorized)
    app.router.add_get(api + "/groups", list_groups)
    for path in (api + "/groups/{group_id}/{route}", api + "/{route}"):
        app.router.add_get(path, resource)
        app.router.add_post(path, resource)
        app.router.add_patch(path + "/{id}", resource)
        app.router.add_delete(path + "/{id}", resource)
    app.router.add_put(api + "/groups/{group_id}/{route:settings}", resource)
    return app


def lan_address(value):
    address = IPv4Address(value)
    if not any(address in IPv4Network(block) for block in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise argparse.ArgumentTypeError("Use a private LAN IPv4 address, not a public or wildcard address.")
    return str(address)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--lan", type=lan_address, help="Also listen on this private LAN IPv4 address (no authentication)")
    args = parser.parse_args()
    hosts = ["127.0.0.1"]
    if args.lan:
        hosts.append(args.lan)
    web.run_app(create_app(), host=hosts, port=args.port, access_log=None)
