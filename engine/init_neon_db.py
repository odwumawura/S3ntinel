#!/usr/bin/env python3
"""
S3ntinel Neon PostgreSQL Verification & Table Initialization Script.
Tests connection to serverless PostgreSQL and verifies all tables.
"""

import os
import sys
from s3ntinel.config import settings
from s3ntinel.db.neon import NeonClient


def main():
    print("=" * 65)
    print("      S3NTINEL NEON POSTGRESQL VERIFICATION & SETUP")
    print("=" * 65)

    db_url = settings.database_url or os.getenv("DATABASE_URL") or os.getenv("NEON_DATABASE_URL")
    if not db_url:
        print("\n[INFO] No DATABASE_URL or NEON_DATABASE_URL configured yet.")
        print("To connect Neon PostgreSQL:")
        print("1. Go to https://neon.tech and create a free project.")
        print("2. Copy your connection string: postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require")
        print("3. Add it to engine/.env:")
        print("   DATABASE_URL=postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require")
        print("4. Add it to GitHub Secrets (Settings -> Secrets and variables -> Actions -> DATABASE_URL)\n")
        print("-> S3ntinel is running safely on resilient local JSONL storage until connected.")
        print("=" * 65)
        return

    # Mask credentials for display
    masked_url = db_url.split("@")[-1] if "@" in db_url else "configured"
    print(f"\n[1/2] Connecting to Neon PostgreSQL host: {masked_url}...")

    client = NeonClient(db_url)
    try:
        with client.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version();")
                ver = cur.fetchone()[0]
                print(f"  ✓ CONNECTED! PostgreSQL version: {ver.split(',')[0]}")
    except Exception as e:
        print(f"  ✗ Connection failed: {e}")
        return

    print("\n[2/2] Initializing Relational Tables...")
    ok = client.init_schema()
    if ok:
        counts = client.get_table_counts()
        print("  ✓ Tables verified & live row counts:")
        print(f"    • cron_telemetry  : {counts.get('cron_telemetry', 0):>4} rows (30-min cloud runs & uptime)")
        print(f"    • radar_snapshots : {counts.get('radar_snapshots', 0):>4} rows (18-feed market radar & indicators)")
        print(f"    • trade_journal   : {counts.get('trade_journal', 0):>4} rows (Trade execution ledger)")
        print(f"    • token_audits    : {counts.get('token_audits', 0):>4} rows (On-chain anti-rug token history)")
        print("\n[SUCCESS] Neon Database is 100% operational!")
    else:
        print("  ✗ Schema initialization failed.")

    print("=" * 65)


if __name__ == "__main__":
    main()
