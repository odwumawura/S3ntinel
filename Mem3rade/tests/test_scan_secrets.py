"""Secrets-in-docs scanner tests: synthetic files, no network, no real keys.
Values used here are FAKE shapes (correct format, dead content) on purpose —
that is exactly what the scanner must catch.

Run:  python tests/test_scan_secrets.py
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.scan_secrets import scan   # noqa: E402

tmp = tempfile.mkdtemp(prefix="scan_test_")

def write(name, text):
    p = os.path.join(tmp, name)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)
    return name

def hits_for(name):
    return {n: c for f, n, c in scan(tmp) if f == name}

print("1. credentialed postgres DSN in a doc ⇒ caught")
n = write("a.md", "connect with postgres://admin:Sup3rSecret@db.example.com/prod")
h = hits_for(n)
assert "credentialed-db-url" in h, h
print("   ✔ credentialed-db-url ×", h["credentialed-db-url"])

print("2. fake telegram token + fake github PAT + fake sk- key ⇒ caught")
n = write("b.md",
          "Bot123456789:AAFakeFakeFakeFakeFakeFakeFakeFakeFakeFake\n"
          "ghp_0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJ\n"
          "sk-abcdefghijklmnop123456\n")
h = hits_for(n)
assert "telegram-bot-token" in h and "github-token" in h \
    and "openai-style-key" in h, h
print("   ✔ 3 shapes caught")

print("3. clean docs (placeholders, prose, our real patterns) ⇒ no hits")
n = write("c.md",
          "URL https://mem3rade.vercel.app/api/cron-run?secret=<YOUR_CRON_SECRET>\n"
          "libsql://mydb-myorg.turso.io (no token in URL)\n"
          "The sk- prefix alone and Bot[0-9]{8,}: regex TEXT are not secrets.\n"
          "Set GITHUB_PAT on the keys page; value-free .env.example.\n"
          "postgres:// DSN mentioned without credentials.\n")
h = hits_for(n)
assert h == {}, h
print("   ✔ prose/placeholder text does not false-positive")

print("4. data/, node_modules/, .git are skipped")
os.makedirs(os.path.join(tmp, "data"), exist_ok=True)
n2 = write("data/bot-notes.md",
           "postgres://admin:Sup3rSecret@db.example.com/prod")
os.makedirs(os.path.join(tmp, "node_modules", "x"), exist_ok=True)
n3 = write("node_modules/x/pkg.md", "AKIA" + "0123456789ABCDEFGH")
hits = scan(tmp)
assert all(not f.startswith("data") and not f.startswith("node_modules")
           for f, _, _ in hits), hits
print("   ✔ skipped dirs produce no findings")

print("5. --allow suppresses a named pattern")
hits = scan(tmp, allow={"credentialed-db-url"})
assert all(n != "credentialed-db-url" for _, n, _ in hits)
print("   ✔ allowlist works (after human review)")

print("\nALL SCAN-SECRETS TESTS PASSED ✔")
