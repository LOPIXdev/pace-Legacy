"""SP1.0 security hardening tests. Offline: third-party clients are replaced by stubs."""
import asyncio
import importlib
import logging
import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class _Filter:
    def __init__(self, name="f"):
        self.name = name

    def __and__(self, other):
        return _Filter(f"({self.name}&{other.name})")

    def __invert__(self):
        return _Filter(f"~{self.name}")


def _install_stubs():
    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv = lambda *a, **k: False
    sys.modules["dotenv"] = dotenv

    httpx = types.ModuleType("httpx")

    class HTTPError(Exception):
        pass

    class AsyncClient:
        def __init__(self, *a, **k):
            raise AssertionError("network client must not be created in tests")

    httpx.HTTPError, httpx.AsyncClient = HTTPError, AsyncClient
    sys.modules["httpx"] = httpx

    openai = types.ModuleType("openai")

    class AsyncOpenAI:
        def __init__(self, *a, **k):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._fail))

        async def _fail(self, *a, **k):
            raise AssertionError("LLM must not be called in tests")

    openai.AsyncOpenAI = AsyncOpenAI
    sys.modules["openai"] = openai

    telegram = types.ModuleType("telegram")
    telegram.Update = type("Update", (), {"MESSAGE": "message", "ALL_TYPES": ["all"]})
    ext = types.ModuleType("telegram.ext")
    ext.filters = SimpleNamespace(
        User=lambda user_id=None: _Filter(f"user{user_id}"),
        ChatType=SimpleNamespace(PRIVATE=_Filter("private")),
        TEXT=_Filter("text"), COMMAND=_Filter("command"))
    ext.ContextTypes = SimpleNamespace(DEFAULT_TYPE=object)
    ext.ApplicationBuilder = mock.MagicMock(name="ApplicationBuilder")
    ext.CommandHandler = mock.MagicMock(name="CommandHandler")
    ext.MessageHandler = mock.MagicMock(name="MessageHandler")
    telegram.ext = ext
    sys.modules["telegram"] = telegram
    sys.modules["telegram.ext"] = ext


ENV = {
    "TELEGRAM_BOT_TOKEN": "PACE_DISABLED_TELEGRAM_BOT_TOKEN_PLACEHOLDER",
    "NOTION_API_KEY": "PACE_DISABLED_NOTION_API_KEY_PLACEHOLDER",
    "DEEPSEEK_API_KEY": "PACE_DISABLED_DEEPSEEK_API_KEY_PLACEHOLDER",
    "NOTION_DAILY_PAGE_ID": "11111111-2222-4333-8444-555555555555",
    "PACE_OWNER_TELEGRAM_ID": "424242",
}
KNOWN = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"


def _load(env):
    _install_stubs()
    with mock.patch.dict(os.environ, env, clear=False):
        for name in ("security", "config", "memory_service", "notion_service", "calculator_service", "ai_service", "bot"):
            sys.modules.pop(name, None)
        with mock.patch("os.makedirs"):
            mods = {n: importlib.import_module(n) for n in ("security", "config", "notion_service", "ai_service", "bot")}
    return mods


def _update(user_id=424242, chat_type="private", text="merhaba"):
    msg = SimpleNamespace(text=text, chat_id=99, reply_text=mock.AsyncMock())
    return SimpleNamespace(effective_user=SimpleNamespace(id=user_id), effective_chat=SimpleNamespace(type=chat_type), message=msg)


def run(coro):
    return asyncio.run(coro)


class SecurityHelpers(unittest.TestCase):
    def setUp(self):
        self.m = _load(ENV)
        self.s = self.m["security"]

    def test_placeholder_and_empty_secrets_are_disabled(self):
        for v in (None, "", "   ", "PACE_DISABLED_X", "pace_disabled_y"):
            self.assertIsNone(self.s.clean_secret(v))
        self.assertEqual(self.s.clean_secret(" real-looking "), "real-looking")

    def test_owner_id_fails_closed(self):
        for v in (None, "", "abc", "0", "-5", "12 3", "1e5"):
            self.assertIsNone(self.s.parse_owner_id(v))
        self.assertEqual(self.s.parse_owner_id("424242"), 424242)

    def test_notion_id_validation(self):
        self.assertEqual(self.s.normalize_notion_id(KNOWN), KNOWN.replace("-", ""))
        for v in ("../users/me", "abc", "g" * 32, "a" * 33, None, 123, "aaaaaaaa/bbbb"):
            self.assertIsNone(self.s.normalize_notion_id(v))

    def test_authorization_requires_owner_and_private_chat(self):
        self.assertTrue(self.s.is_authorized(_update(), 424242))
        self.assertFalse(self.s.is_authorized(_update(chat_type="group"), 424242))
        self.assertFalse(self.s.is_authorized(_update(user_id=1), 424242))
        self.assertFalse(self.s.is_authorized(_update(), None))
        self.assertFalse(self.s.is_authorized(SimpleNamespace(effective_user=None, effective_chat=None), 424242))

    def test_log_redaction(self):
        fake_token = "123456789:" + "A" * 35
        text = f"POST https://api.telegram.org/bot{fake_token}/getUpdates Bearer xyz.abc sk-{'b' * 20} secret_{'c' * 30} CONFIGURED"
        out = self.s.redact(text, ("CONFIGURED",))
        for leaked in (fake_token, "xyz.abc", "b" * 20, "c" * 30, "CONFIGURED"):
            self.assertNotIn(leaked, out)
        record = logging.LogRecord("httpx", logging.INFO, __file__, 1, "url %s", (f"bot{fake_token}",), None)
        self.s.RedactingFilter().filter(record)
        self.assertNotIn(fake_token, record.getMessage())
        self.s.install_log_redaction()
        self.assertGreaterEqual(logging.getLogger("httpx").level, logging.WARNING)


class ConfigDefaults(unittest.TestCase):
    def test_placeholders_and_missing_owner_disable_runtime(self):
        env = dict(ENV)
        env["PACE_OWNER_TELEGRAM_ID"] = ""
        m = _load(env)
        c = m["config"]
        self.assertIsNone(c.TELEGRAM_BOT_TOKEN)
        self.assertIsNone(c.NOTION_API_KEY)
        self.assertIsNone(c.DEEPSEEK_API_KEY)
        self.assertIsNone(c.PACE_OWNER_TELEGRAM_ID)

    def test_main_refuses_to_start_without_owner(self):
        env = dict(ENV, TELEGRAM_BOT_TOKEN="dummy-token-for-test", PACE_OWNER_TELEGRAM_ID="")
        m = _load(env)
        m["bot"].main()
        sys.modules["telegram.ext"].ApplicationBuilder.assert_not_called()

    def test_main_registers_only_owner_private_handlers(self):
        env = dict(ENV, TELEGRAM_BOT_TOKEN="dummy-token-for-test")
        m = _load(env)
        ext = sys.modules["telegram.ext"]
        m["bot"].main()
        for call in ext.CommandHandler.call_args_list:
            self.assertIn("user424242", call.kwargs["filters"].name)
            self.assertIn("private", call.kwargs["filters"].name)
        self.assertIn("user424242", ext.MessageHandler.call_args.args[0].name)
        app = ext.ApplicationBuilder.return_value.token.return_value.build.return_value
        self.assertEqual(app.run_polling.call_args.kwargs["allowed_updates"], ["message"])


class BotAuthorization(unittest.TestCase):
    def setUp(self):
        self.m = _load(ENV)
        self.bot = self.m["bot"]

    def test_unauthorized_updates_are_ignored(self):
        for upd in (_update(user_id=7), _update(chat_type="group"), _update(chat_type="supergroup")):
            for handler in (self.bot.start, self.bot.handle_message, self.bot.sync_command, self.bot.refresh_command):
                run(handler(upd, SimpleNamespace(args=["x"], bot=mock.AsyncMock())))
                upd.message.reply_text.assert_not_called()

    def test_owner_reaches_handler(self):
        upd = _update()
        run(self.bot.start(upd, SimpleNamespace(args=[])))
        upd.message.reply_text.assert_called_once()

    def test_expired_or_foreign_confirmation_does_not_write(self):
        commit = mock.AsyncMock()
        with mock.patch.object(self.bot, "background_commit_task", commit), \
             mock.patch.object(self.bot.ai_service, "get_intent", mock.AsyncMock(return_value="NO_SEARCH")), \
             mock.patch.object(self.bot.ai_service, "process_intent", mock.AsyncMock(return_value="ok")):
            self.bot.pending_notion_writes[99] = {"page_id": KNOWN, "content": "x", "user_id": 424242, "created": -10_000}
            run(self.bot.handle_message(_update(text="evet"), SimpleNamespace(bot=mock.AsyncMock())))
            self.bot.pending_notion_writes[99] = {"page_id": KNOWN, "content": "x", "user_id": 5, "created": __import__("time").monotonic()}
            run(self.bot.handle_message(_update(text="evet"), SimpleNamespace(bot=mock.AsyncMock())))
        commit.assert_not_called()
        self.assertNotIn(99, self.bot.pending_notion_writes)

    def test_append_to_unknown_page_is_rejected(self):
        draft = mock.AsyncMock()
        with mock.patch.object(self.bot, "background_draft_task", draft), \
             mock.patch.object(self.bot.ai_service, "get_intent", mock.AsyncMock(return_value="APPEND_PAGE: ffffffffffffffffffffffffffffffff|CONTENT_TYPE: x")):
            upd = _update(text="şunu notion'a yaz")
            run(self.bot.handle_message(upd, SimpleNamespace(bot=mock.AsyncMock())))
        draft.assert_not_called()
        self.assertIn("doğrulanamadı", upd.message.reply_text.call_args.args[0])

    def test_oversized_message_is_rejected(self):
        intent = mock.AsyncMock()
        with mock.patch.object(self.bot.ai_service, "get_intent", intent):
            run(self.bot.handle_message(_update(text="x" * 5000), SimpleNamespace(bot=mock.AsyncMock())))
        intent.assert_not_called()


class NotionBoundaries(unittest.TestCase):
    def setUp(self):
        self.m = _load(dict(ENV, NOTION_API_KEY="dummy-notion-key-for-test"))
        self.n = self.m["notion_service"]
        self.n._page_mappings_cache = {"ders": KNOWN}
        self.n.discovered_subpages.clear()

    def test_write_target_allowlist(self):
        self.assertEqual(self.n.validated_write_target(KNOWN.replace("-", "").upper()), KNOWN.replace("-", ""))
        self.assertEqual(self.n.validated_write_target(ENV["NOTION_DAILY_PAGE_ID"]), ENV["NOTION_DAILY_PAGE_ID"].replace("-", ""))
        self.assertIsNone(self.n.validated_write_target("f" * 32))
        self.assertIsNone(self.n.validated_write_target("../../v1/users"))

    def test_append_refuses_unknown_target_and_oversize_without_network(self):
        with mock.patch.object(self.n, "make_request", mock.AsyncMock(side_effect=AssertionError("no request"))):
            self.assertFalse(run(self.n.append_markdown_to_page("f" * 32, "merhaba")))
            self.assertFalse(run(self.n.append_markdown_to_page(KNOWN, "\n".join(f"- {i}" for i in range(400)))))

    def test_invalid_read_id_and_no_content_logging(self):
        self.assertEqual(run(self.n.get_cached_page_content("../users")), "")
        self.n.page_cache.clear()

        class _Client:
            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

        with mock.patch.object(self.n.httpx, "AsyncClient", lambda *a, **k: _Client()), \
             mock.patch.object(self.n, "get_page_content", mock.AsyncMock(return_value="PRIVATE-NOTE-CONTENT")), \
             self.assertLogs(self.n.logger, level="INFO") as logs:
            self.assertEqual(run(self.n.get_cached_page_content(KNOWN)), "PRIVATE-NOTE-CONTENT")
        self.assertFalse(any("PRIVATE-NOTE-CONTENT" in line for line in logs.output))

    def test_llm_supplied_invalid_ids_do_not_reach_notion(self):
        ai = self.m["ai_service"]
        with mock.patch.object(ai, "generate_response", mock.AsyncMock(return_value="ok")), \
             mock.patch.object(ai, "build_base_system_prompt", lambda: "sys"), \
             mock.patch.object(ai.notion_service, "get_cached_page_content", mock.AsyncMock(side_effect=AssertionError("no fetch"))):
            self.assertEqual(run(ai.process_intent("ID: ../../users|ALIAS: x", "m", 1)), "ok")
            self.assertEqual(run(ai.process_intent("FETCH_BLOCK: not-an-id", "m", 1)), "ok")


if __name__ == "__main__":
    unittest.main()
