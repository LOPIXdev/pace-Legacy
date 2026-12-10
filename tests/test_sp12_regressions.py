"""Focused offline regressions for SP1.2."""
import asyncio
import base64
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from test_security_hardening import ENV, KNOWN, _load, _update, run
import pace_runtime


class DeepSeekIsolation(unittest.TestCase):
    def assert_disabled(self, settings):
        env = {key: value for key, value in ENV.items() if key != "DEEPSEEK_API_KEY"}
        with mock.patch.dict(os.environ, {}, clear=True):
            ai = _load(dict(env, **settings))["ai_service"]
        with mock.patch.object(ai, "AsyncOpenAI") as client, mock.patch.object(
            ai.notion_service, "get_cached_page_content",
            mock.AsyncMock(side_effect=AssertionError("disabled provider reached Notion")),
        ), mock.patch.object(
            ai.notion_service, "extract_page_mappings",
            mock.AsyncMock(side_effect=AssertionError("disabled provider fetched the catalog")),
        ):
            self.assertEqual(run(ai.get_intent("fixture", 1)), "NO_SEARCH")
            self.assertEqual(run(ai.generate_response(1, "fixture", "system")), ai.DEEPSEEK_DISABLED)
            self.assertEqual(run(ai.process_intent("ID: " + KNOWN, "fixture", 1)), ai.DEEPSEEK_DISABLED)
            self.assertEqual(run(ai.process_bugun_command(1)), ai.DEEPSEEK_DISABLED)
            self.assertEqual(run(ai.process_ders_command("fixture", 1)), ai.DEEPSEEK_DISABLED)
            self.assertEqual(run(ai.generate_summary("fixture")), ai.DEEPSEEK_DISABLED)
            self.assertEqual(run(ai.extract_gpa_variables("fixture", 1)), {})
            self.assertEqual(run(ai.process_gpa_command("fixture", 1)), ai.DEEPSEEK_DISABLED)
            with self.assertRaisesRegex(RuntimeError, "DEEPSEEK_API_KEY"):
                run(ai.generate_append_content("fixture", 1, KNOWN))
            with self.assertRaisesRegex(RuntimeError, "DEEPSEEK_API_KEY"):
                run(ai._deepseek_completion(messages=[]))
            client.assert_not_called()

    def test_missing_and_blank_credentials(self):
        for settings in ({}, {"DEEPSEEK_API_KEY": " \t "}):
            with self.subTest(settings=settings):
                self.assert_disabled(settings)

    def test_placeholder_credentials(self):
        for placeholder in (" pace_disabled_fixture ", "${OPENAI_API_KEY}", "<DeepSeek API key>"):
            with self.subTest(placeholder=placeholder):
                self.assert_disabled({"DEEPSEEK_API_KEY": placeholder})

    def test_unrelated_openai_credentials(self):
        self.assert_disabled({"OPENAI_API_KEY": "test-only-unrelated", "OPENAI_ADMIN_KEY": "test-only-admin"})

    def test_enabled_deepseek_uses_only_explicit_settings(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-only-unrelated"}, clear=True):
            ai = _load(dict(ENV, DEEPSEEK_API_KEY=" test-only-enabled "))["ai_service"]
            calls = []
            complete = mock.AsyncMock(return_value=SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="fixture reply"))]
            ))

            def client(*, api_key, base_url, organization, project, admin_api_key, webhook_secret):
                calls.append((api_key, base_url, organization, project, admin_api_key, webhook_secret))
                return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=complete)))

            with mock.patch.object(ai, "AsyncOpenAI", client):
                self.assertEqual(run(ai.generate_response(1, "fixture", "system")), "fixture reply")
                self.assertEqual(run(ai.generate_summary("fixture")), "fixture reply")
        self.assertEqual(calls, [("test-only-enabled", "https://api.deepseek.com", "", "", "", "")])
        self.assertEqual(complete.await_count, 2)


class DraftApproval(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        mods = _load(ENV)
        self.bot = mods["bot"]
        self.notion = mods["notion_service"]
        self.notion._page_mappings_cache = {"fixture": KNOWN}
        self.context = SimpleNamespace(bot=mock.AsyncMock())
        self.page_id = KNOWN.replace("-", "")

    def patches(self, draft):
        return (
            mock.patch.object(self.bot.ai_service, "get_intent", mock.AsyncMock(return_value=f"APPEND_PAGE: {KNOWN}")),
            mock.patch.object(self.bot.ai_service, "generate_append_content", draft),
            mock.patch.object(self.notion, "append_markdown_to_page", mock.AsyncMock(return_value=True)),
        )

    async def request(self, text="draft", status=None):
        status = status or SimpleNamespace(edit_text=mock.AsyncMock(), reply_document=mock.AsyncMock())
        update = _update(text=text)
        update.message.reply_text.return_value = status
        await self.bot.handle_message(update, self.context)
        return status

    async def decision(self, text, **update_fields):
        update = _update(text=text, **update_fields)
        await self.bot.handle_message(update, self.context)
        return update

    async def test_overlapping_drafts_and_exact_single_use_approval(self):
        started = asyncio.Event()
        finish = asyncio.Event()

        async def generate(*args):
            started.set()
            await finish.wait()
            return "exact immutable draft"

        intent, drafting, writing = self.patches(mock.AsyncMock(side_effect=generate))
        with intent, drafting as provider, writing as append:
            status = await self.request()
            await started.wait()
            reserved = self.bot.pending_notion_writes[99]
            await self.request("another draft")
            await self.decision(f"onayla {reserved.draft_id}")
            self.assertIs(self.bot.pending_notion_writes[99], reserved)
            finish.set()
            await asyncio.sleep(0)
            self.assertEqual(provider.await_count, 1)
            self.assertIsInstance(self.bot.pending_notion_writes[99], self.bot.PendingDraft)
            shown = status.edit_text.await_args.args[0]
            for part in ("exact immutable draft", self.page_id, reserved.draft_id):
                self.assertIn(part, shown)
            await self.decision("onayla wrong-draft-id")
            append.assert_not_awaited()
            approved = f"onayla {reserved.draft_id}"
            await asyncio.gather(self.decision(approved), self.decision(approved))
            await self.decision(approved)
            append.assert_awaited_once_with(self.page_id, "exact immutable draft")

    async def test_out_of_order_completion_cannot_replace_new_draft(self):
        release_first = asyncio.Event()

        async def generate(message, *_):
            if message == "first":
                await release_first.wait()
            return f"content {message}"

        intent, drafting, writing = self.patches(mock.AsyncMock(side_effect=generate))
        with intent, drafting, writing as append:
            first_status = await self.request("first")
            first = self.bot.pending_notion_writes[99]
            await asyncio.sleep(0)
            with mock.patch.object(self.bot, "time", SimpleNamespace(monotonic=lambda: first.expires_at)):
                await self.request("second")
                await asyncio.sleep(0)
            second = self.bot.pending_notion_writes[99]
            release_first.set()
            await asyncio.sleep(0)
            self.assertIs(self.bot.pending_notion_writes[99], second)
            first_status.edit_text.assert_not_awaited()
            await self.decision(f"onayla {first.draft_id}")
            append.assert_not_awaited()
            await self.decision(f"onayla {second.request.draft_id}")
            append.assert_awaited_once_with(self.page_id, "content second")

    async def test_failed_prompt_delivery_never_activates(self):
        status = SimpleNamespace(edit_text=mock.AsyncMock(side_effect=OSError("fixture")))
        intent, drafting, writing = self.patches(mock.AsyncMock(return_value="fixture draft"))
        with intent, drafting, writing as append:
            await self.request(status=status)
            reservation = self.bot.pending_notion_writes[99]
            await asyncio.sleep(0)
            self.assertNotIn(99, self.bot.pending_notion_writes)
            await self.decision(f"onayla {reservation.draft_id}")
            append.assert_not_awaited()

    async def test_expired_and_unauthorized_approval(self):
        intent, drafting, writing = self.patches(mock.AsyncMock(return_value="fixture draft"))
        with intent, drafting, writing as append:
            await self.request()
            await asyncio.sleep(0)
            pending = self.bot.pending_notion_writes[99]
            command = f"onayla {pending.request.draft_id}"
            for fields in ({"user_id": 7}, {"chat_type": "group"}, {"chat_id": 100}):
                await self.decision(command, **fields)
            self.assertIs(self.bot.pending_notion_writes[99], pending)
            with mock.patch.object(self.bot, "time", SimpleNamespace(monotonic=lambda: pending.expires_at)):
                await self.decision(command)
            self.assertNotIn(99, self.bot.pending_notion_writes)
            append.assert_not_awaited()

    async def test_large_draft_displays_exact_file_and_same_approval_binding(self):
        content = "📝" * 3000 + "\n"
        intent, drafting, writing = self.patches(mock.AsyncMock(return_value=content))
        with intent, drafting, writing as append:
            status = await self.request()
            await asyncio.sleep(0)
            pending = self.bot.pending_notion_writes[99]
            sent = status.reply_document.await_args.kwargs
            self.assertEqual(sent["document"].getvalue(), content.encode("utf-8"))
            self.assertIn(pending.request.draft_id, sent["caption"])
            await self.decision(f"onayla {pending.request.draft_id}")
            append.assert_awaited_once_with(self.page_id, content)


class RuntimeIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="pace-runtime-fixture-")
        cls.addClassCleanup(temp.cleanup)
        cls.temp = Path(temp.name)
        cls.repo = cls.temp / "repo"
        cls.repo.mkdir()
        for name in (*pace_runtime.APP_MODULES, "pace_runtime"):
            shutil.copyfile(pace_runtime.ROOT / f"{name}.py", cls.repo / f"{name}.py")
        cls.venv = cls.temp / "independent"
        subprocess.run([sys.executable, "-I", "-S", "-B", "-m", "venv", "--without-pip", cls.venv],
                       check=True, capture_output=True)
        cls.python = cls.venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        cls.site = pace_runtime._site_packages(cls.python)
        cls.shadow = cls.repo / "venv"
        cls.shadow.mkdir()
        cls.marker = cls.temp / "unexpected-import"
        poison = f"from pathlib import Path; Path({str(cls.marker)!r}).touch()\n"
        (cls.shadow / "certifi.py").write_text(poison, encoding="utf-8")
        (cls.repo / "httpx.py").write_text(poison, encoding="utf-8")
        (cls.site / "fixture.pth").write_text("import sys; " + poison, encoding="utf-8")
        # The stubs have wheel-shaped metadata and contain no network clients.
        cls.install("certifi", "2026.10.18", {
            "certifi/__init__.py": 'from .core import where\n__version__ = "2026.10.18"\n',
            "certifi/core.py": 'from pathlib import Path\ndef where(): return str(Path(__file__).with_name("cacert.pem"))\n',
            "certifi/cacert.pem": "offline fixture bundle\n",
        })
        cls.install("python-dotenv", "1.0.0", {"dotenv/__init__.py": "def dotenv_values(*args, **kwargs): return {}\n"})
        cls.install("httpx", "1.0.0", {
            "httpx/__init__.py": "import os\nassert os.environ['SSL_CERT_FILE'].endswith('cacert.pem')\n",
        })
        cls.install("openai", "1.0.0", {
            "openai/__init__.py": "def AsyncOpenAI(**kwargs): raise AssertionError('unexpected client')\n",
        })
        cls.install("python-telegram-bot", "20.0.0", {
            "telegram/__init__.py": "class Update: MESSAGE = 'message'\n",
            "telegram/ext/__init__.py": (
                "class ContextTypes: DEFAULT_TYPE = object\n"
                "def ApplicationBuilder(): raise AssertionError('unexpected polling')\n"
                "CommandHandler = MessageHandler = filters = None\n"
            ),
        })

    @classmethod
    def install(cls, name, version, files):
        dist = cls.site / f"{name.replace('-', '_')}-{version}.dist-info"
        dist.mkdir(exist_ok=True)
        (dist / "METADATA").write_text(f"Name: {name}\nVersion: {version}\n", encoding="utf-8")
        rows = []
        for relative, body in files.items():
            path = cls.site / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            data = body.encode()
            path.write_bytes(data)
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            rows.append(f"{relative},sha256={digest},{len(data)}\n")
        (dist / "RECORD").write_text("".join(rows), encoding="utf-8")

    def launch(self, *flags, entry="pace_runtime.py"):
        env = {key: value for key, value in os.environ.items()
               if not key.startswith(("TELEGRAM_", "NOTION_", "OPENAI_", "DEEPSEEK_", "PACE_OWNER_", "SSL_CERT_"))}
        env["PYTHONPATH"] = str(self.shadow)
        env["SSL_CERT_FILE"] = str(self.shadow / "old-bundle.pem")
        return subprocess.run([self.python, *flags, self.repo / entry], env=env, cwd=self.repo,
                              capture_output=True, text=True, encoding="utf-8", timeout=30)

    def test_independent_launch_ignores_shadow_paths_pth_and_old_tls_override(self):
        result = self.launch("-I", "-S", "-B")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.marker.exists())

    def test_rejects_unisolated_launcher_and_direct_bot(self):
        for result in (self.launch("-S", "-B"), self.launch("-I", "-S", "-B", entry="bot.py")):
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("ModuleNotFoundError", result.stderr)
        self.assertFalse(self.marker.exists())

    def test_rejects_historical_interpreter_before_dependency_import(self):
        with mock.patch.object(pace_runtime, "ROOT", self.repo):
            with self.assertRaisesRegex(RuntimeError, "outside the PACE repository"):
                pace_runtime._site_packages(self.shadow / "Scripts" / "python.exe")

    def test_rejects_stale_metadata_before_import(self):
        metadata_path = self.site / "certifi-2026.10.18.dist-info" / "METADATA"
        installed = metadata_path.read_bytes()
        try:
            metadata_path.write_text("Name: certifi\nVersion: 2026.7.22\n", encoding="utf-8")
            result = self.launch("-I", "-S", "-B")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("certifi >= 2026.10.18", result.stderr)
            self.assertFalse(self.marker.exists())
        finally:
            metadata_path.write_bytes(installed)

    def test_rejects_module_bytes_outside_the_installation_record(self):
        module = self.site / "httpx" / "__init__.py"
        original = module.read_bytes()
        try:
            module.write_text(f"from pathlib import Path; Path({str(self.marker)!r}).touch()\n", encoding="utf-8")
            result = self.launch("-I", "-S", "-B")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Installation record does not match httpx/__init__.py", result.stderr)
            self.assertFalse(self.marker.exists())
        finally:
            module.write_bytes(original)

    def test_rejects_shadowed_certifi_core_before_import(self):
        shadow_core = self.site / "certifi" / "core"
        shadow_core.mkdir()
        entry = shadow_core / "__init__.py"
        try:
            entry.write_text(f"from pathlib import Path; Path({str(self.marker)!r}).touch()\n", encoding="utf-8")
            result = self.launch("-I", "-S", "-B")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Unexpected import origin for certifi.core", result.stderr)
            self.assertFalse(self.marker.exists())
        finally:
            entry.unlink()
            shadow_core.rmdir()

    def test_rejects_mismatched_loaded_certifi_version_and_bundle(self):
        relative = self.site / "certifi" / "__init__.py"
        original = relative.read_text(encoding="utf-8")
        files = {
            "certifi/__init__.py": original,
            "certifi/core.py": (self.site / "certifi" / "core.py").read_text(encoding="utf-8"),
            "certifi/cacert.pem": (self.site / "certifi" / "cacert.pem").read_text(encoding="utf-8"),
        }
        try:
            self.install("certifi", "2026.10.18", dict(files, **{
                "certifi/__init__.py": original.replace("2026.10.18", "2026.7.22")
            }))
            result = self.launch("-I", "-S", "-B")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("certifi >= 2026.10.18", result.stderr)
            self.install("certifi", "2026.10.18", dict(files, **{
                "certifi/core.py": f"def where(): return {str(self.shadow / 'old-bundle.pem')!r}\n"
            }))
            result = self.launch("-I", "-S", "-B")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Loaded certifi does not match", result.stderr)
        finally:
            self.install("certifi", "2026.10.18", files)


if __name__ == "__main__":
    unittest.main()
