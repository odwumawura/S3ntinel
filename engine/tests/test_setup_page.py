"""Tests for the local /setup secrets page logic (engine/.env writer).

All secrets used here are obvious fakes. The security invariants under
test: allowlist-only writes (EXECUTION_MODE can never be set this way),
blank=unchanged, clear wipes, newline injection rejected, and masked
rendering that can never contain a full secret.
"""
import tempfile
import unittest
from pathlib import Path

from s3ntinel.setup_page import (
    apply_env_file,
    field_statuses,
    mask_value,
    parse_setup_form,
    read_env_file,
    render_setup_html,
    update_env,
)

FAKE = "sk-testSECRETvalue99"


class TestUpdateEnv(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / ".env"

    def tearDown(self):
        self.dir.cleanup()

    def test_creates_file_and_appends(self):
        summary = update_env(self.path, {"LLM_API_KEY": FAKE})
        self.assertEqual(summary["updated"], 1)
        self.assertEqual(read_env_file(self.path)["LLM_API_KEY"], FAKE)

    def test_rewrites_line_preserving_comments_and_others(self):
        self.path.write_text("# keep me\nLLM_API_KEY=old\nOTHER=stay\n", encoding="utf-8")
        update_env(self.path, {"LLM_API_KEY": "new-value-123456"})
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("# keep me", text)
        self.assertIn("OTHER=stay", text)
        self.assertIn("LLM_API_KEY=new-value-123456", text)
        self.assertNotIn("LLM_API_KEY=old", text)

    def test_clear_writes_empty_line(self):
        update_env(self.path, {"LLM_API_KEY": FAKE})
        summary = update_env(self.path, {}, clears={"LLM_API_KEY"})
        self.assertEqual(summary["cleared"], 1)
        self.assertEqual(read_env_file(self.path)["LLM_API_KEY"], "")
        self.assertIn("LLM_API_KEY=\n", self.path.read_text(encoding="utf-8"))

    def test_non_allowlisted_keys_ignored(self):
        summary = update_env(self.path, {"EXECUTION_MODE": "live", "LLM_API_KEY": FAKE})
        self.assertEqual(summary["ignored"], 1)
        data = read_env_file(self.path)
        self.assertNotIn("EXECUTION_MODE", data)
        self.assertEqual(data["LLM_API_KEY"], FAKE)

    def test_newline_injection_rejected_and_file_untouched(self):
        self.path.write_text("LLM_PROVIDER=deepseek\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            update_env(self.path, {"LLM_API_KEY": FAKE + "\nEXECUTION_MODE=live"})
        text = self.path.read_text(encoding="utf-8")
        self.assertEqual(text, "LLM_PROVIDER=deepseek\n")
        self.assertNotIn("EXECUTION_MODE", text)

    def test_quoted_paste_is_unwrapped(self):
        update_env(self.path, {"LLM_API_KEY": f'"{FAKE}"'})
        self.assertEqual(read_env_file(self.path)["LLM_API_KEY"], FAKE)


class TestMaskingAndRendering(unittest.TestCase):
    def test_mask_never_contains_full_secret(self):
        for value in ("", "short", "12345678901", FAKE, "x" * 64):
            masked = mask_value(value)
            if value:
                self.assertNotIn(value, masked)
        self.assertEqual(mask_value(""), "empty")
        self.assertIn("…", mask_value(FAKE))

    def test_render_never_embeds_secret(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ".env"
            update_env(path, {"LLM_API_KEY": FAKE, "LLM_PROVIDER": "deepseek"})
            page = render_setup_html(path)
            self.assertNotIn(FAKE, page)
            self.assertIn(mask_value(FAKE), page)
            self.assertIn('type="password" name="LLM_API_KEY"', page)
            self.assertIn('value="deepseek"', page)  # non-secret shown

    def test_statuses_reread_from_disk(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ".env"
            self.assertEqual(field_statuses(path)["LLM_API_KEY"], "empty")
            update_env(path, {"LLM_API_KEY": FAKE})
            self.assertEqual(field_statuses(path)["LLM_API_KEY"], mask_value(FAKE))


class TestParsingAndLoading(unittest.TestCase):
    def test_parse_blank_unchanged_value_set(self):
        updates, clears = parse_setup_form(
            b"LLM_API_KEY=&TELEGRAM_BOT_TOKEN=tok123&LLM_PROVIDER=deepseek")
        self.assertEqual(updates.get("TELEGRAM_BOT_TOKEN"), "tok123")
        self.assertNotIn("LLM_API_KEY", updates)
        self.assertEqual(clears, set())

    def test_parse_clear_checkbox_wins_over_value(self):
        updates, clears = parse_setup_form(
            b"LLM_API_KEY=whatever&CLEAR_LLM_API_KEY=on")
        self.assertEqual(clears, {"LLM_API_KEY"})
        self.assertNotIn("LLM_API_KEY", updates)

    def test_parse_ignores_non_allowlisted_fields(self):
        updates, _ = parse_setup_form(b"EXECUTION_MODE=live&LLM_API_KEY=x")
        self.assertNotIn("EXECUTION_MODE", updates)

    def test_read_env_file_handles_export_quotes_comments(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ".env"
            path.write_text(
                '# comment\nexport LLM_PROVIDER="openai"\nLLM_MODEL= gpt-x \n\nBADLINE\n',
                encoding="utf-8")
            data = read_env_file(path)
            self.assertEqual(data["LLM_PROVIDER"], "openai")
            self.assertEqual(data["LLM_MODEL"], "gpt-x")

    def test_apply_env_file_fills_empty_not_real_values(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / ".env"
            update_env(path, {"LLM_API_KEY": FAKE, "TELEGRAM_BOT_TOKEN": "tok-123456789"})
            environ = {"LLM_API_KEY": "", "TELEGRAM_BOT_TOKEN": "already-real"}
            loaded = apply_env_file(path, environ)
            self.assertEqual(loaded, 1)
            self.assertEqual(environ["LLM_API_KEY"], FAKE)               # empty placeholder overridden
            self.assertEqual(environ["TELEGRAM_BOT_TOKEN"], "already-real")  # real env preserved


if __name__ == "__main__":
    unittest.main()
