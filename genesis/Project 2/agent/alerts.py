#!/usr/bin/env python3
"""
Alert engine — detection is deliberately separated from delivery.

Detection (this file) decides WHAT is worth telling you and WHEN, with hysteresis,
cooldowns and re-arming so it cannot spam. Delivery is a pluggable Notifier, so the
same engine works for console, Telegram, email, WhatsApp, SMS or a webhook without
changing a line of logic.
"""
import json, os, time
from datetime import datetime, timezone, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(BASE, "state", "alert_state.json")

# ---------------------------------------------------------------------------
# RULES. Each rule: id, description, what it watches, direction, severity,
# hysteresis (re-arm band, fraction), cooldown (hours), message template.
# severity: act = worth interrupting you, watch = worth telling you, info = digest only
# ---------------------------------------------------------------------------
RULES = [
 # --- price levels against structural references ---
 dict(id="cross_below_cycle_low", severity="act", direction="below", metric="price",
      level=58526, level_name="June 2026 cycle low broken ($58,526)",
      hysteresis=0.02, cooldown=72,
      msg="BTC traded below the June 2026 cycle low. A lower low invalidates the entire recovery structure."),
 dict(id="cross_above_breakout", severity="watch", direction="above", metric="price",
      level=87500, level_name="breakout confirm ($87,500)",
      hysteresis=0.02, cooldown=72,
      msg="BTC closed ABOVE $87,500 — the first bear-market resistance cleared this cycle."),
 dict(id="cross_below_200dma", severity="watch", direction="below", metric="price_vs_200dma_pct",
      level=0.0, level_name="200-day moving average", hysteresis=0.01, cooldown=48,
      msg="BTC crossed BELOW its 200-day moving average. Trend filter has flipped negative."),
 dict(id="cross_above_200dma", severity="info", direction="above", metric="price_vs_200dma_pct",
      level=0.0, level_name="200-day moving average", hysteresis=0.01, cooldown=48,
      msg="BTC crossed back ABOVE its 200-day moving average."),
 dict(id="cross_below_200wma", severity="act", direction="below", metric="price_vs_200wma_pct",
      level=0.0, level_name="200-week moving average", hysteresis=0.015, cooldown=168,
      msg="BTC crossed BELOW its 200-WEEK moving average. This is the cycle-bottom line; it broke in June 2026 and reclaimed in August."),
 dict(id="cross_above_200wma", severity="watch", direction="above", metric="price_vs_200wma_pct",
      level=0.0, level_name="200-week moving average", hysteresis=0.015, cooldown=168,
      msg="BTC reclaimed its 200-WEEK moving average."),
 dict(id="drawdown_deepens_40", severity="act", direction="below", metric="drawdown_pct",
      level=-40.0, level_name="-40% drawdown", hysteresis=0.02, cooldown=168,
      msg="Drawdown passed -40% from the all-time high. Historical base rate shifts materially below this level."),
 # --- positioning / crowding: the precursor to liquidation cascades ---
 dict(id="funding_crowded_long", severity="watch", direction="above", metric="funding_pct",
      level=0.05, level_name="funding >0.05%/8h (~55% annualised)",
      hysteresis=0.20, cooldown=24,
      msg="Perp funding at {value:.4f}%/8h — longs are crowded and paying heavily. This is stage-1 of a liquidation cascade."),
 dict(id="funding_flipped_negative", severity="info", direction="below", metric="funding_pct",
      level=-0.005, level_name="negative funding",
      hysteresis=0.50, cooldown=24,
      msg="Perp funding turned negative ({value:.4f}%/8h) — shorts paying longs. Frequently seen near local lows."),
 # --- sentiment extremes ---
 dict(id="fng_extreme_greed", severity="watch", direction="above", metric="fng",
      level=80, level_name="Fear & Greed >= 80", hysteresis=0.10, cooldown=48,
      msg="Fear & Greed at {value:.0f} — extreme greed. Historically a poor risk/reward entry."),
 dict(id="fng_extreme_fear", severity="watch", direction="below", metric="fng",
      level=20, level_name="Fear & Greed <= 20", hysteresis=0.10, cooldown=48,
      msg="Fear & Greed at {value:.0f} — extreme fear. Historically an accumulation zone."),
 # --- macro ---
 dict(id="ust10y_headwind", severity="watch", direction="above", metric="ust10y",
      level=5.50, level_name="10y yield 5.50%", hysteresis=0.01, cooldown=72,
      msg="US 10-year yield at {value:.3f}% — further into headwind territory for non-yielding assets."),
 dict(id="ust10y_relief", severity="info", direction="below", metric="ust10y",
      level=4.75, level_name="10y yield 4.75%", hysteresis=0.01, cooldown=72,
      msg="US 10-year yield fell to {value:.3f}% — macro headwind easing."),
]

# ---------------------------------------------------------------------------
# metric extraction: map rule.metric -> a number from the agent's signal dict
# ---------------------------------------------------------------------------
def extract(metric, sig):
    m = {
      "price": sig.get("price"),
      "price_vs_200dma_pct": sig.get("above_200dma_pct"),
      "price_vs_200wma_pct": sig.get("above_200wma_pct"),
      "drawdown_pct": sig.get("drawdown_pct"),
    }
    if metric in m: return m[metric]
    return None   # funding/fng/ust10y injected by caller as extras

def load_state():
    if os.path.exists(STATE):
        try: return json.load(open(STATE))
        except Exception: return {}
    return {}

def save_state(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    json.dump(st, open(STATE,"w"), indent=1)

def evaluate(sig, extras=None, now=None):
    """Return (fired_alerts, new_state). Pure detection — no delivery."""
    extras = extras or {}
    now = now or datetime.now(timezone.utc)
    st = load_state()
    fired = []
    for r in RULES:
        rid = r["id"]
        val = extras.get(r["metric"]) if r["metric"] in extras else extract(r["metric"], sig)
        if val is None: continue
        rec = st.get(rid, {"armed": True, "last_fired": None, "prev": None})
        prev = rec.get("prev")
        armed = rec.get("armed", True)
        last = rec.get("last_fired")

        crossed = False
        if prev is not None:
            if r["direction"] == "above" and prev <= r["level"] < val: crossed = True
            if r["direction"] == "below" and prev >= r["level"] > val: crossed = True

        # re-arm logic: price must retreat beyond the hysteresis band
        band = abs(r["level"]) * r["hysteresis"] if r["level"] != 0 else abs(r["hysteresis"])
        if not armed:
            if r["direction"] == "above" and val < r["level"] - band: armed = True
            if r["direction"] == "below" and val > r["level"] + band: armed = True

        cooling = False
        if last:
            elapsed = (now - datetime.fromisoformat(last)).total_seconds()/3600.0
            cooling = elapsed < r["cooldown"]

        if crossed and armed and not cooling:
            fired.append(dict(id=rid, severity=r["severity"], title=r["level_name"],
                              message=r["msg"].format(level=r["level_name"], value=val),
                              value=val, fired_at=now.isoformat()))
            armed = False
            rec["last_fired"] = now.isoformat()
        rec["armed"] = armed
        rec["prev"] = val
        st[rid] = rec
    save_state(st)
    return fired, st

# ---------------------------------------------------------------------------
# DELIVERY. Pluggable notifiers. Detection never knows which one is in use.
# ---------------------------------------------------------------------------
class Notifier:
    name = "base"
    def send(self, alert): raise NotImplementedError

class ConsoleNotifier(Notifier):
    name = "console"
    def send(self, alert):
        tag = alert["severity"].upper()
        print(f"\n  [{tag}] {alert['title']}\n        {alert['message']}\n")
        return True

class FileNotifier(Notifier):
    name = "file"
    path = "/home/user/agent/journal/alerts.jsonl"
    def send(self, alert):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path,"a") as f:
            f.write(json.dumps(alert)+"\n")
        return True

# --- stubs: same interface, add credentials to activate ---
class TelegramNotifier(Notifier):
    name = "telegram"
    def __init__(self, token=None, chat_id=None):
        self.token = token or os.environ.get("TELEGRAM_TOKEN")
        self.chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID")
    def send(self, alert):
        if not (self.token and self.chat_id):
            raise RuntimeError("TELEGRAM_TOKEN / TELEGRAM_CHAT_ID not set")
        import urllib.request, urllib.parse
        text = f"*{alert['severity'].upper()}* — {alert['title']}\n\n{alert['message']}"
        data = urllib.parse.urlencode({"chat_id":self.chat_id,"text":text,"parse_mode":"Markdown"}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{self.token}/sendMessage", data=data, timeout=20)
        return True

class EmailNotifier(Notifier):
    name = "email"
    def __init__(self, host=None, port=587, user=None, password=None, to=None):
        self.host=host or os.environ.get("SMTP_HOST"); self.port=port
        self.user=user or os.environ.get("SMTP_USER"); self.password=password or os.environ.get("SMTP_PASS")
        self.to=to or os.environ.get("ALERT_EMAIL_TO")
    def send(self, alert):
        if not (self.host and self.user and self.password and self.to):
            raise RuntimeError("SMTP_* env vars not set")
        import smtplib
        from email.message import EmailMessage
        m=EmailMessage()
        m["Subject"]=f"[{alert['severity'].upper()}] {alert['title']}"
        m["From"]=self.user; m["To"]=self.to
        m.set_content(alert["message"]+f"\n\nfired_at: {alert['fired_at']}\nvalue: {alert['value']}")
        with smtplib.SMTP(self.host,self.port) as s:
            s.starttls(); s.login(self.user,self.password); s.send_message(m)
        return True

class WebhookNotifier(Notifier):
    """Discord, Slack, or any HTTP endpoint that accepts a JSON/text payload."""
    name = "webhook"
    def __init__(self, url=None, template="**{severity}** — {title}\n{message}"):
        self.url=url or os.environ.get("ALERT_WEBHOOK_URL"); self.template=template
    def send(self, alert):
        if not self.url: raise RuntimeError("ALERT_WEBHOOK_URL not set")
        import urllib.request
        payload=json.dumps({"content":self.template.format(**alert),"text":self.template.format(**alert)}).encode()
        req=urllib.request.Request(self.url,data=payload,headers={"Content-Type":"application/json"})
        urllib.request.urlopen(req,timeout=20); return True

NOTIFIERS={"console":ConsoleNotifier,"file":FileNotifier,"telegram":TelegramNotifier,
           "email":EmailNotifier,"webhook":WebhookNotifier}

def dispatch(fired, notifiers, min_severity="watch"):
    order={"info":0,"watch":1,"act":2}
    sent=0
    for a in fired:
        if order[a["severity"]] < order[min_severity]: continue
        for n in notifiers:
            try: n.send(a); sent+=1
            except Exception as e: print(f"  [delivery failed via {n.name}] {e}")
    return sent
