import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import secret_scan  # noqa: E402


class TestPlaceholderClassification(unittest.TestCase):
    def test_short_and_obvious_placeholders_pass(self):
        for pw in ("pass", "password", "secret", "your-password-here",
                   "change-me", "********", "xxxx", "example123", "test123"):
            self.assertTrue(secret_scan.is_placeholder_password(pw), pw)

    def test_real_looking_password_fails(self):
        self.assertFalse(secret_scan.is_placeholder_password("Xk9$vQ2!mZ77Lp"))


class TestFindings(unittest.TestCase):
    def kinds(self, text):
        return [p for _, _, p in secret_scan.findings_for_text(text, "x.md")]

    def test_credentialed_dsn_flagged(self):
        text = "DATABASE_URL=postgres://neondb_owner:Xk9$vQ2!mZ77Lp@ep-abc.neon.tech/neondb"
        self.assertIn("postgres-dsn", self.kinds(text))

    def test_placeholder_dsn_passes(self):
        text = "postgres://user:pass@ep-xxx.neon.tech/neondb"
        self.assertEqual(self.kinds(text), [])

    def test_credential_less_dsn_passes(self):
        text = "postgresql://neondb_owner@ep-abc.neon.tech/neondb"
        self.assertEqual(self.kinds(text), [])

    def test_telegram_token_flagged(self):
        text = "Bot123456789:" + "A" * 35
        self.assertIn("telegram-token", self.kinds(text))

    def test_sk_key_flagged(self):
        text = "LLM_API_KEY=sk-" + "aB3_" * 12
        self.assertIn("sk-key", self.kinds(text))

    def test_short_sk_placeholder_passes(self):
        self.assertEqual(self.kinds("LLM_API_KEY=sk-your-key-here"), [])

    def test_libsql_token_flagged(self):
        text = "libsql://db.turso.io?authToken=abcdEFGH1234"  # token= form required
        text = "libsql://db.turso.io?token=" + "abcdEFGH1234"
        self.assertIn("libsql-token", self.kinds(text))

    def test_values_never_in_findings(self):
        text = "postgres://u:Sup3rSecretPw99@h/d Bot123456789:" + "B" * 35
        for rel, line, pattern in secret_scan.findings_for_text(text, "x.md"):
            self.assertNotIn("Sup3rSecretPw99", rel + pattern)
            self.assertNotIn("B" * 10, rel + pattern)
            self.assertIsInstance(line, int)


class TestRepoScan(unittest.TestCase):
    def test_tracked_tree_is_clean(self):
        self.assertEqual(secret_scan.scan(), [])


if __name__ == "__main__":
    unittest.main()
