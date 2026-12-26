#!/usr/bin/env python3
"""
Alert runner. Intended to be called on a schedule (GitHub Actions / cron).

  python3 agent/run_alerts.py              # check + print (no sending)
  python3 agent/run_alerts.py --notify     # check + deliver
  python3 agent/run_alerts.py --test       # send a test message and exit
  python3 agent/run_alerts.py --digest     # force-send the daily digest
"""
import sys, os, json, argparse
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, alerts, agent as agent_mod

def extras_from(snapshot):
    """Pull the alert-relevant metrics out of the evidence table."""
    E = {e["key"]: e for e in snapshot["evidence"]}
    def val(k):
        e = E.get(k)
        return e["value"] if e and e.get("value") is not None else None
    return {
        "price":      (E.get("market.btc_usd") or {}).get("value"),
        "fng":        val("sentiment.fng"),
        "funding_pct":val("derivative.funding"),
        "ust10y":     val("macro.ust10y"),
    }

def in_quiet_hours(now):
    if not config.QUIET_HOURS: return False
    a, b = config.QUIET_HOURS
    h = now.hour
    return (h >= a or h < b) if a > b else (a <= h < b)

def build_notifiers():
    out = [alerts.ConsoleNotifier()]
    if "file" in config.CHANNELS:     out.append(alerts.FileNotifier())
    if "telegram" in config.CHANNELS: out.append(alerts.TelegramNotifier())
    if "email" in config.CHANNELS:    out.append(alerts.EmailNotifier())
    if "webhook" in config.CHANNELS:  out.append(alerts.WebhookNotifier())
    return out

def custom_level_rules(sig, prev_sig):
    """Evaluate the user's own price levels as crossing alerts."""
    if not sig.get("price") or not prev_sig or not prev_sig.get("price"): return []
    px, prev = sig["price"], prev_sig["price"]
    fired = []
    for lvl, direction in config.CUSTOM_LEVELS:
        hit = (prev <= lvl < px) if direction == "above" else (prev >= lvl > px)
        if hit:
            fired.append(dict(id=f"custom_{direction}_{lvl}", severity="watch",
                title=f"custom level ${lvl:,}", value=px,
                message=f"BTC crossed {'ABOVE' if direction=='above' else 'BELOW'} your level ${lvl:,} (now ${px:,.0f}).",
                fired_at=datetime.now(timezone.utc).isoformat()))
    return fired

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--notify", action="store_true", help="actually deliver alerts")
    ap.add_argument("--test",   action="store_true", help="send a test message and exit")
    ap.add_argument("--digest", action="store_true", help="force-send the digest")
    a = ap.parse_args()

    if a.test:
        n = alerts.TelegramNotifier()
        try:
            n.send(dict(severity="info", title="TEST — connection working",
                        message="Your alert pipeline is live. This is a test message from the trader's companion agent.",
                        fired_at=datetime.now(timezone.utc).isoformat(), value=None))
            print("Test message sent. Check Telegram.")
        except Exception as e:
            print(f"FAILED: {e}\n\nCheck TELEGRAM_TOKEN and TELEGRAM_CHAT_ID.")
            sys.exit(1)
        return

    print(f"[{datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}] checking...")
    snap = agent_mod.run(verbose=False, save=True)
    sig  = snap.signals
    ex   = extras_from(snap.to_dict())

    # previous price, for custom-level crossings
    import glob
    files = sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "snapshot_*.json")))
    prev_sig = json.load(open(files[-2])).get("signals") if len(files) > 1 else None

    fired, _ = alerts.evaluate(sig, ex)
    fired += custom_level_rules(sig, prev_sig)

    notifiers = build_notifiers()
    quiet = in_quiet_hours(datetime.now(timezone.utc))

    if not fired:
        print("nothing crossed. no alert sent.")
    else:
        for f in fired: print(f"  FIRED [{f['severity']}] {f['title']}")

    # once-per-day guard: without this, a 15-minute cron sends 4 digests in the digest hour
    DIGEST_STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state", "digest_state.json")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    last_digest = None
    if os.path.exists(DIGEST_STATE):
        try: last_digest = json.load(open(DIGEST_STATE)).get("last_digest_date")
        except Exception: pass
    due = (a.digest or (config.SEND_DAILY_DIGEST
                        and datetime.now(timezone.utc).hour == config.DIGEST_HOUR_UTC
                        and last_digest != today))
    if due:
        os.makedirs(os.path.dirname(DIGEST_STATE), exist_ok=True)
        json.dump({"last_digest_date": today, "sent_at": datetime.now(timezone.utc).isoformat()},
                  open(DIGEST_STATE,"w"))
    if due:
        d = dict(severity="info", title="Daily briefing", value=None,
                 fired_at=datetime.now(timezone.utc).isoformat(),
                 message="```\n" + snap.brief[:3500] + "\n```")
        fired.append(d)
        print("  + daily digest queued")

    if a.notify and fired:
        if quiet:
            fired = [f for f in fired if f["severity"] == "act"]
            print(f"  (quiet hours: only 'act' passes through — {len(fired)} queued)")
        n = alerts.dispatch(fired, notifiers, min_severity=config.MIN_SEVERITY)
        print(f"delivered to {n} channel(s).")
    elif fired:
        print("(dry run — pass --notify to deliver)")
    return snap

if __name__ == "__main__":
    main()
