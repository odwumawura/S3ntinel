#!/usr/bin/env python3
"""Memecoin bot — main entry point.

Usage:
  python bot.py                     # scan loop + exits (paper by default)
  python bot.py --once             # run a single scan cycle and exit
  python bot.py --dashboard        # also serve the web dashboard
  python bot.py --dashboard-only   # only the dashboard (no scanning)
  python bot.py --live --i-understand-live   # enable live execution (needs .env)

The bot NEVER executes live trades unless ALLOW_LIVE_TRADING=true is set in
.env AND the --i-understand-live flag is passed. Paper mode is the default.
"""
from __future__ import annotations

import argparse
import threading

from src.config import load_config
from src.engine import Engine
from src.log import logger


def main() -> None:
    ap = argparse.ArgumentParser(description="disciplined meme-coin trading bot")
    ap.add_argument("--once", action="store_true", help="one scan cycle, then exit")
    ap.add_argument("--dashboard", action="store_true",
                    help="serve the web dashboard alongside the loop")
    ap.add_argument("--dashboard-only", action="store_true",
                    help="serve only the dashboard (no bot loop)")
    ap.add_argument("--live", action="store_true",
                    help="request live mode (still requires env + flag below)")
    ap.add_argument("--i-understand-live", action="store_true",
                    help="confirm you accept the risk of live execution")
    ap.add_argument("--config", default=None, help="path to config.yaml")
    args = ap.parse_args()

    config = load_config(yaml_path=args.config)

    if args.dashboard_only:
        from dashboard.server import serve
        serve()
        return

    engine = Engine(config, cli_live_flag=args.i_understand_live)
    if args.live:
        logger.info("live requested: guard=%s", engine.guard.status())

    if args.dashboard:
        from dashboard.server import serve
        threading.Thread(target=serve, daemon=True).start()

    if args.once:
        result = engine.run_cycle()
        for d in engine.last_reports:
            print(f"{d['decision']:<7} {d['symbol']:<12} "
                  f"alpha={d['alpha_score']:.0f} safety={d['safety_score']:.0f} "
                  f"{d['strategy'] or '-':<13} {d['chain']}")
        print(f"--- cycle: {result['evaluated']} evaluated, {result['buys']} buys, "
              f"{result['open_positions']} open [{result['mode']}]")
        return

    engine.run_forever()


if __name__ == "__main__":
    main()
