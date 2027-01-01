from __future__ import annotations
import html
import json
import math
import os
import time
import urllib.parse
from datetime import datetime, timezone
from s3ntinel.alerts.dispatcher import AlertDispatcher
from s3ntinel.config import settings
from s3ntinel.db.neon import get_neon_client
from s3ntinel.execution.mode import get_effective_mode
from s3ntinel.execution.operating_mode import (
    get_enabled_types,
    get_operating_mode,
    meme_auto_entry_decision,
)
from s3ntinel.modes.sniper.hunter import hunt_safe_memecoins
from s3ntinel.modes.sniper.scanner import scan_onchain_token
from s3ntinel.modes.sniper.tracking import (
    STATE_ALERTED,
    STATE_ARCHIVED,
    STATE_SKIPPED,
    STATE_STARRED,
    MemeTokenRecord,
    build_dev_sell_card,
    build_meme_card,
    build_tracking_card,
    detect_milestones,
    evaluate_realert,
    get_meme_registry,
    handle_meme_callback,
    parse_sync_interval,
)

DEFAULT_POLL_INTERVAL_SECONDS = 25
MIN_POLL_INTERVAL_SECONDS = 5
MAX_POLL_INTERVAL_SECONDS = 3600
# Starred tokens are re-audited at most this often (cost control); skipped
# tokens only when this stale (their re-alert path is throttled anyway).
STARRED_REAUDIT_SECONDS = 60
SKIPPED_REAUDIT_SECONDS = 600

# Discovery-card flood control (anti-spam): brand-new "GEM DISCOVERED"
# cards are capped at one per cooldown window and N per rolling hour.
# Suppressed gems are kept as pending registry records (alert_count=0)
# and retried only once the gate opens AND the pending retry delay has
# passed — never re-carded every poll cycle.
DEFAULT_DISCOVERY_ALERT_COOLDOWN_SECONDS = 300
MAX_DISCOVERY_ALERT_COOLDOWN_SECONDS = 86400
DEFAULT_DISCOVERY_ALERTS_PER_HOUR = 6
MAX_DISCOVERY_ALERTS_PER_HOUR = 10000
PENDING_ALERT_RETRY_SECONDS = 300
DISCOVERY_COOLDOWN_ENV = "MEME_DISCOVERY_ALERT_COOLDOWN_SECONDS"
DISCOVERY_PER_HOUR_ENV = "MEME_DISCOVERY_ALERTS_PER_HOUR"

# Live worker status for the render health endpoint (audit B5): the health
# payload is derived from this instead of a hardcoded "active".
_WORKER_STATUS: dict = {
    "status": "starting",
    "started_at": None,           # epoch float (loop entry; startup grace)
    "cycles_completed": 0,
    "last_cycle_at": None,        # epoch float
    "last_success_at": None,      # epoch float (last cycle that completed a hunt)
    "last_error": None,
}


def parse_poll_interval(raw: str | None) -> int:
    """Validated MEME_POLL_INTERVAL (audit B5): garbage/empty ⇒ default,
    clamped to [MIN, MAX] so 0 cannot busy-loop and a negative can never
    reach ``time.sleep``."""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = DEFAULT_POLL_INTERVAL_SECONDS
    return max(MIN_POLL_INTERVAL_SECONDS, min(MAX_POLL_INTERVAL_SECONDS, value))


def parse_discovery_cooldown(raw: str | None) -> int:
    """Validated MEME_DISCOVERY_ALERT_COOLDOWN_SECONDS: garbage/empty ⇒
    default, clamped to [0, 86400]. 0 disables the minimum gap."""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = DEFAULT_DISCOVERY_ALERT_COOLDOWN_SECONDS
    return max(0, min(MAX_DISCOVERY_ALERT_COOLDOWN_SECONDS, value))


def parse_discovery_alerts_per_hour(raw: str | None) -> int:
    """Validated MEME_DISCOVERY_ALERTS_PER_HOUR: garbage/empty ⇒ default,
    clamped to [1, 10000] (a huge value effectively disables the cap)."""
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = DEFAULT_DISCOVERY_ALERTS_PER_HOUR
    return max(1, min(MAX_DISCOVERY_ALERTS_PER_HOUR, value))


# Autonomous fast-seek profile (owner, 2026-12-31): in Autonomous mode a
# qualifying gem reaches the human's approval card sooner — memes decay
# in minutes, so the discovery throttle tightens dynamically. Human
# approval remains the gate (this changes alert speed only, never
# auto-entry). Env/base values stay the reference: autonomous can only
# tighten (smaller cooldown/retry, larger hourly cap), never loosen.
AUTONOMOUS_DISCOVERY_COOLDOWN_SECONDS = 60
AUTONOMOUS_DISCOVERY_ALERTS_PER_HOUR = 20
AUTONOMOUS_PENDING_ALERT_RETRY_SECONDS = 60


def effective_discovery_throttle(operating_mode, cooldown: int, per_hour: int):
    """(cooldown, per_hour) actually applied this cycle. Autonomous
    tightens the base values; every other/unknown mode uses them
    unchanged — fail-closed to today's behaviour."""
    if str(operating_mode or "").strip().lower() == "autonomous":
        return (min(cooldown, AUTONOMOUS_DISCOVERY_COOLDOWN_SECONDS),
                max(per_hour, AUTONOMOUS_DISCOVERY_ALERTS_PER_HOUR))
    return (cooldown, per_hour)


def effective_pending_retry_seconds(operating_mode) -> int:
    """Pending-card retry delay this cycle (Autonomous seeks sooner)."""
    if str(operating_mode or "").strip().lower() == "autonomous":
        return min(PENDING_ALERT_RETRY_SECONDS,
                   AUTONOMOUS_PENDING_ALERT_RETRY_SECONDS)
    return PENDING_ALERT_RETRY_SECONDS


def _discovery_gate_open(alert_times: list[float], now: float, cooldown: int, max_per_hour: int) -> bool:
    """True when a new discovery card may be sent now. Prunes the rolling
    window in place (window = max(1h, cooldown) so a >1h cooldown still
    remembers the last send)."""
    window = max(3600.0, float(cooldown or 0))
    alert_times[:] = [t for t in alert_times if now - t < window]
    if not alert_times:
        return True
    if cooldown and (now - alert_times[-1]) < cooldown:
        return False
    if max_per_hour:
        recent = sum(1 for t in alert_times if now - t < 3600.0)
        if recent >= max_per_hour:
            return False
    return True


def _seed_discovery_alert_times(registry) -> list[float]:
    """Seed the throttle from durable registry history so a restart does
    not immediately re-open the floodgates. Best-effort: any registry
    without list_by_state simply starts with an empty window."""
    times: list[float] = []
    list_by_state = getattr(registry, "list_by_state", None)
    if not callable(list_by_state):
        return times
    for state in (STATE_ALERTED, STATE_STARRED, STATE_SKIPPED, STATE_ARCHIVED):
        try:
            records = list_by_state(state) or []
        except Exception:
            continue
        for rec in records:
            ts = getattr(rec, "last_alert_at", None)
            try:
                if ts:
                    times.append(float(ts))
            except (TypeError, ValueError):
                continue
    return sorted(times)


def get_worker_status() -> dict:
    """Snapshot of loop liveness for health checks."""
    return dict(_WORKER_STATUS)


def _telegram_for_gem(gem, safety_pct: int, execution_mode: str) -> tuple[str, dict]:
    """Build the alert card from the audit's *actual* flags (audit B1/B3).

    Every untrusted DexScreener field is HTML-escaped before it enters a
    ``parse_mode=HTML`` message. In paper mode the card says so and does
    not pitch a real-money snipe.

    NOTE: worker sends now use ``tracking.build_meme_card`` (which adds
    ⭐ Star / ⏭ Skip buttons); this builder is retained for compatibility.
    """
    name = html.escape(str(gem.name or "Unknown Token"))
    symbol = html.escape(str(gem.symbol or "MEME"))
    dex_id = html.escape(str(getattr(gem, "dex_id", None) or "unknown").upper())
    passed = [
        html.escape(flag) for flag in (getattr(gem, "green_flags", []) or [])[:3]
    ]
    checks_block = ""
    if passed:
        checks_block = "\n".join(f"✅ {flag}" for flag in passed) + "\n"
    mode_line = (
        "<b>Mode:</b> LIVE\n"
        if execution_mode == "live"
        else "<b>Mode:</b> PAPER — simulation only, no trade executed.\n"
    )
    tg_text = (
        f"🚀 <b>S3NTINEL MEME RADAR: GEM DISCOVERED</b>\n\n"
        f"<b>Token:</b> {name} (<code>${symbol}</code>)\n"
        f"<b>Safety Score:</b> 🟢 <b>{safety_pct}% SAFE</b>\n"
        f"<b>Liquidity:</b> ${float(gem.liquidity_usd):,.2f} USD\n"
        f"<b>24h Volume:</b> ${float(gem.volume_24h_usd):,.2f}\n"
        f"<b>DEX:</b> {dex_id}\n"
        f"{mode_line}"
        f"{checks_block}"
        f"<i>Anti-Rug audit passed the checks above (see flags) — always verify before signing anything.</i>"
    )
    token_param = urllib.parse.quote(str(gem.address), safe="")
    # Button captions are plain text (not HTML) in the Telegram API.
    plain_symbol = str(gem.symbol or "TOKEN")[:32]
    if execution_mode == "live":
        snipe_label = f"⚡ Snipe $10 Into ${plain_symbol}"
    else:
        snipe_label = f"🧪 Inspect ${plain_symbol} in Paper Sniper"
    keyboard = {
        "inline_keyboard": [
            [
                {"text": snipe_label, "url": f"https://s3ntinel.vercel.app/?tab=sniper&token={token_param}"}
            ],
            [
                {"text": "📈 DexScreener Live Chart", "url": f"https://dexscreener.com/solana/{token_param}"}
            ]
        ]
    }
    return tg_text, keyboard


def _telegram_ok(dispatcher, text: str, keyboard: dict) -> bool:
    try:
        return bool(dispatcher.send_telegram(text, reply_markup=keyboard))
    except Exception:
        return False


_WASH_JOURNALED: set[str] = set()


def _journal_wash_flag(gem) -> None:
    """F1 wash incidence -> durable journal evidence, once per token
    per process (a restart may re-journal a token once; the evidence
    section counts distinct tokens primarily). Without this the
    wash flag lived only on transient scan reports and its evidence
    section could never score. Fail-soft via the caller."""
    if getattr(gem, "wash_suspect", None) is not True:
        return
    address = str(getattr(gem, "address", "") or "")
    if not address or address in _WASH_JOURNALED:
        return
    from s3ntinel.execution.journal import ExecutionJournal
    ExecutionJournal().log("WASH_SUSPECT", {
        "address": address,
        "symbol": getattr(gem, "symbol", None),
        "wash_suspect": True,
        "volume_liq_ratio_24h": getattr(gem, "volume_liq_ratio_24h", None),
        "buys_1h": getattr(gem, "buys_1h", None),
        "sells_1h": getattr(gem, "sells_1h", None),
        "volume_24h_usd": getattr(gem, "volume_24h_usd", None),
        "liquidity_usd": getattr(gem, "liquidity_usd", None),
    })
    _WASH_JOURNALED.add(address)


def _persist_audit(neon, gem, execution_mode: str) -> bool:
    """Persist the audit row to Neon when configured (checked, audit B2)."""
    try:
        _journal_wash_flag(gem)
    except Exception:
        pass  # journaling wash evidence must never break auditing
    if neon is None or not getattr(neon, "is_configured", False):
        return True
    return bool(neon.record_token_audit(
        address=str(gem.address),
        symbol=gem.symbol,
        name=gem.name,
        chain=gem.chain,
        dex_id=gem.dex_id,
        price_usd=gem.price_usd,
        liquidity_usd=gem.liquidity_usd,
        volume_24h_usd=gem.volume_24h_usd,
        risk_score=gem.risk_score,
        risk_level=gem.risk_level,
        is_honeypot=gem.is_honeypot,
        audit_details=gem.to_dict(),
        execution_mode=execution_mode,
    ))


def _attempt_discovery_delivery(record, gem, registry, dispatcher, neon, execution_mode: str, now: float, *, persist_audit: bool) -> bool:
    """Deliver one discovery card with anti-spam reservation semantics.

    The record is marked delivered and synced to Neon *before* the
    Telegram send, so a successful send can never be repeated — not by
    the next cycle, not after a restart, not by a second worker
    process. The token_audits persist is best-effort and deliberately
    decoupled: its failure must never cause a second card (that retry
    loop was a primary spam source). Only a confirmed Telegram failure
    downgrades the record back to pending (alert_count=0), retried
    after PENDING_ALERT_RETRY_SECONDS rather than next cycle.

    Returns True when Telegram accepted the card (or Telegram is
    unconfigured, matching the previous local-only behavior).
    """
    record.alert_count = 1
    record.last_alert_at = now
    record.last_realert_attempt_at = now
    registry.upsert(record, sync=True)

    if persist_audit:
        try:
            persisted = _persist_audit(neon, gem, execution_mode)
        except Exception as audit_err:
            persisted = False
            print(f"[worker audit] token_audits persist raised for {record.address}: {audit_err}")
        if not persisted:
            print(f"[worker audit] Neon token_audits persist failed for {record.address}; "
                  "continuing — this will NOT cause the Telegram card to be resent.")

    if not (settings.telegram_bot_token and settings.telegram_chat_id):
        return True

    tg_text, keyboard = build_meme_card(gem, execution_mode)
    if _telegram_ok(dispatcher, tg_text, keyboard):
        return True

    record.alert_count = 0
    record.last_alert_at = None
    record.last_realert_attempt_at = now
    registry.upsert(record)
    print(f"[worker pending] {record.symbol or record.address} Telegram delivery failed; "
          f"retry no sooner than {PENDING_ALERT_RETRY_SECONDS}s (no immediate resend).")
    return False


def _meme_auto_day_stats(now_epoch: float):
    """(entries_today, exposure_today_usd, realized_losses_today_usd)
    for the auto lane, derived from today's journal rows (UTC).
    Returns None when the journal cannot be read — the caller then
    fails closed to the human-approval card flow."""
    try:
        from s3ntinel.modes.sniper.gate import read_journal_entries
        entries, _corrupt = read_journal_entries(max_lines=100000)
    except Exception:
        return None
    today = datetime.fromtimestamp(now_epoch, timezone.utc).date()
    count = 0
    exposure = 0.0
    losses = 0.0
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        try:
            ts = datetime.fromisoformat(
                str(e.get("timestamp") or "").replace("Z", "+00:00"))
        except ValueError:
            continue
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        if ts.astimezone(timezone.utc).date() != today:
            continue
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        if e.get("event") == "MEME_AUTO_ENTRY":
            count += 1
            try:
                exposure += float(data.get("size_usd") or 0.0)
            except (TypeError, ValueError):
                pass
        elif e.get("event") == "MOONBAG_EXITED":
            try:
                net = float(data.get("net_profit_usd"))
            except (TypeError, ValueError):
                continue
            if net < 0:
                losses += -net
    return count, exposure, losses


# Phase 2 hardening: eligibility refusals journal once per
# (address, reasons) per process — pending-retry cycles (Telegram
# down) must not duplicate the evidence row.
_ELIGIBILITY_REFUSAL_SEEN: set = set()


def _journal_eligibility_refusal(gem, eligibility, season_active, op_mode) -> None:
    try:
        address = str(getattr(gem, "address", "") or "")
        reasons = eligibility.get("reasons") or []
        key = (address, tuple(reasons))
        if key in _ELIGIBILITY_REFUSAL_SEEN:
            return
        _ELIGIBILITY_REFUSAL_SEEN.add(key)
        from s3ntinel.modes.sniper.executor import journal as _journal
        _journal.log("MEME_AUTO_REFUSED_ELIGIBILITY", {
            "address": address,
            "symbol": getattr(gem, "symbol", None),
            "reasons": reasons,
            "checks": eligibility.get("checks"),
            "approval_source": "SEASON_AUTO" if season_active else "AUTO_LIMITED",
            "trade_type": "meme",
            "operating_mode": op_mode,
        })
    except Exception as journal_err:
        print(f"[worker auto-meme] eligibility refusal journal failed: {journal_err}")


def _attempt_autonomous_auto_entry(record, gem, registry, dispatcher, neon,
                                   execution_mode, now, op_mode) -> bool:
    """Bounded Autonomous auto-entry (owner, 2026-12-31): enter a
    qualifying gem immediately when EVERY hard limit holds (see
    ``meme_auto_entry_decision``); otherwise return False and the
    caller seeks human approval via the normal card flow. Paper
    only — the executor is a paper simulation with a slippage
    haircut. On entry the record is marked delivered exactly like a
    card send (durable suppression first), and the Telegram card
    becomes an informational notice — entry already stands even if
    the send fails."""
    try:
        from s3ntinel.execution.season import get_season_state
        season_active = bool(get_season_state()["active"])
    except Exception:
        season_active = False
    if str(op_mode or "").strip().lower() != "autonomous" and not season_active:
        return False
    stats = _meme_auto_day_stats(now)
    if stats is None:
        print("[worker auto-meme] journal unreadable — failing closed to human approval.")
        return False
    entries_today, exposure_today, losses_today = stats
    try:
        from s3ntinel.api import get_engine_state
        st = get_engine_state() or {}
    except Exception:
        st = {}
    moonbag = st.get("active_moonbag") if isinstance(st, dict) else None
    has_active = isinstance(moonbag, dict) and \
        str(moonbag.get("status") or "").upper() in ("ACTIVE", "FREE_MOONBAG")
    try:
        risk_score = int(getattr(gem, "risk_score"))
    except (TypeError, ValueError):
        risk_score = None
    try:
        liquidity = float(getattr(gem, "liquidity_usd"))
    except (TypeError, ValueError):
        liquidity = None
    # Phase 2 eligibility (owner decisions 2026-12-31): MC ceiling
    # $2M, top-10 holders <=30%, momentum confirmed (>=0). Failure
    # falls through to the human card exactly like a caps refusal
    # (warn-decide) — never a silent skip — and is journaled so the
    # thresholds can be tuned on evidence, not vibes.
    try:
        from s3ntinel.modes.sniper.eligibility import assess_eligibility
        eligibility = assess_eligibility(gem)
    except Exception as elig_err:
        # Assessment itself failed: fail toward the human card,
        # never silently skip the gem or crash the cycle on it.
        print(f"[worker auto-meme] {getattr(gem, 'symbol', '?')} eligibility "
              f"check failed ({type(elig_err).__name__}: {elig_err}) — "
              f"seeking human approval.")
        return False
    if not eligibility["eligible"]:
        print(f"[worker auto-meme] {getattr(gem, 'symbol', '?')} held for human "
              f"approval — eligibility: {'; '.join(eligibility['reasons'])}.")
        _journal_eligibility_refusal(gem, eligibility, season_active, op_mode)
        return False
    decision = meme_auto_entry_decision(
        operating_mode=op_mode,
        effective_mode=execution_mode,
        kill_switch=bool(st.get("kill_switch")),
        meme_enabled=bool(get_enabled_types().get("meme")),
        has_active_moonbag=has_active,
        risk_score=risk_score,
        liquidity_usd=liquidity,
        auto_entries_today=entries_today,
        auto_exposure_today_usd=exposure_today,
        realized_meme_losses_today_usd=losses_today,
        season_active=season_active,
    )
    if not decision["allowed"]:
        print(f"[worker auto-meme] {getattr(gem, 'symbol', '?')} held for human "
              f"approval — hard limit(s): {', '.join(decision['reasons'])}.")
        return False
    from s3ntinel.modes.sniper.executor import (MoonbagSniperExecutor,
                                                journal as _journal)
    executor = MoonbagSniperExecutor(max_micro_risk_usd=decision["size_usd"])
    try:
        prep = executor.prepare_snipe(str(gem.address), decision["size_usd"])
    except Exception as prep_err:
        # Audit/scan failure (network etc.) must fall back to the
        # human card THIS cycle, not skip the gem silently.
        print(f"[worker auto-meme] {getattr(gem, 'symbol', '?')} pre-flight "
              f"errored ({type(prep_err).__name__}: {prep_err}) — seeking human approval.")
        return False
    if not prep.get("approved"):
        print(f"[worker auto-meme] {getattr(gem, 'symbol', '?')} pre-flight "
              f"refused auto entry ({prep.get('reason')}) — seeking human approval.")
        return False
    # Fresh-scan drift re-check: prep re-scans minutes after the hunt
    # scan; a gem eligible then can be ineligible now (MC pumped over
    # the ceiling, momentum flipped). The prep payload carries its
    # own assessment — honour it before entering.
    prep_eligibility = prep.get("eligibility")
    if prep_eligibility and not prep_eligibility.get("eligible"):
        reasons = prep_eligibility.get("reasons") or ["fresh-scan eligibility failed"]
        print(f"[worker auto-meme] {getattr(gem, 'symbol', '?')} held for human "
              f"approval — eligibility (fresh scan): {'; '.join(reasons)}.")
        _journal_eligibility_refusal(gem, prep_eligibility, season_active, op_mode)
        return False
    # Slot re-check + entry + save run atomically under the API
    # mutation lock (worker shares the process with the HTTP server):
    # a human/API snipe landing meanwhile must never be overwritten,
    # and a refused entry here creates no position at all.
    try:
        from s3ntinel.api import _STATE_MUTATION_LOCK
        from s3ntinel.api import get_engine_state as _fresh_state_fn
        from s3ntinel.api import save_engine_state as _save_state_fn
    except Exception:
        _STATE_MUTATION_LOCK = None
    pos = None

    def _enter_under_lock() -> bool:
        nonlocal pos
        fresh = _fresh_state_fn() or {}
        mb = fresh.get("active_moonbag") if isinstance(fresh, dict) else None
        if isinstance(mb, dict) and str(mb.get("status") or "").upper() in ("ACTIVE", "FREE_MOONBAG"):
            return False
        pos = executor.execute_snipe(prep)
        fresh["active_moonbag"] = pos.to_dict()
        _save_state_fn(fresh)
        return True

    try:
        if _STATE_MUTATION_LOCK is not None:
            with _STATE_MUTATION_LOCK:
                entered = _enter_under_lock()
        else:
            entered = _enter_under_lock()
    except Exception as enter_err:
        print(f"[worker auto-meme] {getattr(gem, 'symbol', '?')} entry failed "
              f"({type(enter_err).__name__}: {enter_err}) — seeking human approval.")
        return False
    if not entered:
        print(f"[worker auto-meme] {getattr(gem, 'symbol', '?')} held for human "
              "approval — slot_occupied (re-checked under lock).")
        return False
    try:
        _journal.log("MEME_AUTO_ENTRY", {
            "address": str(gem.address),
            "symbol": getattr(gem, "symbol", None),
            "size_usd": decision["size_usd"],
            "entry_price": pos.entry_price_usd,
            "risk_score": risk_score,
            "liquidity_usd": liquidity,
            "approval_source": "SEASON_AUTO" if season_active else "AUTO_LIMITED",
            "trade_type": "meme",
            "operating_mode": op_mode,
            "limits": "size<=10/day<=3/exposure<=30/loss<=20/risk<=25/liq>=10k",
        })
    except Exception as journal_err:
        # Entry already stands (state saved); a journal hiccup must
        # not undo it or skip the delivered marking below.
        print(f"[worker auto-meme] entry stands but MEME_AUTO_ENTRY journal failed: {journal_err}")
    record.alert_count = 1
    record.last_alert_at = now
    record.last_realert_attempt_at = now
    registry.upsert(record, sync=True)
    try:
        _persist_audit(neon, gem, execution_mode)
    except Exception:
        pass
    if season_active:
        # Digest-only alerting (B2): season trades never card per-trade;
        # they surface in the season digest (/api/season/status).
        print(f"[worker season] {getattr(gem, 'symbol', '?')} auto-entered as "
              "season evidence (no per-trade card).")
        return True
    # Informational card (entry already stands; send failure only logs).
    from s3ntinel.modes.sniper.tracking import build_meme_card
    _text, keyboard = build_meme_card(gem, execution_mode)
    name = html.escape(str(getattr(gem, "name", "") or "Unknown Token"))
    symbol = html.escape(str(getattr(gem, "symbol", "") or "MEME"))
    tg_text = (
        "🤖 <b>S3NTINEL MEME RADAR: AUTO PAPER ENTRY</b>\n\n"
        f"<b>Token:</b> {name} (<code>${symbol}</code>)\n"
        f"<b>Size:</b> ${decision['size_usd']:.2f} paper · <b>Entry:</b> "
        f"${pos.entry_price_usd:.8f} (incl. slippage haircut)\n"
        f"<b>Rug risk:</b> {risk_score}/100 · <b>Liquidity:</b> "
        f"${liquidity:,.2f}\n"
        "<b>Moonbag law:</b> −25% hard stop · sell 50% at 2x · 20% trail\n"
        "<i>Entered under the Autonomous hard limits (max $10/trade · "
        "3/day · $30 exposure · $20 daily realized-loss cap) instead "
        "of waiting for approval. ⭐/⏭ still work.</i>"
    )
    if not _telegram_ok(dispatcher, tg_text, keyboard):
        print(f"[worker auto-meme] {symbol} entered but Telegram notice failed — entry stands.")
    return True


_REBRAIN_SYSTEM_PROMPT = """You are the re-alert brain of the S3ntinel meme radar.
The operator previously pressed SKIP on this token. A quantitative filter says it has since materially improved; your job is the second opinion: is the improvement real and durable enough to interrupt the operator exactly once?
Approve only when the improvement looks broad-based (several metrics improving together, no serious red flags) rather than a single-metric spike, a transient pump, or liquidity that could vanish instantly. Any honeypot, serious red flags (active mint/freeze authority, unlocked liquidity), or still-elevated risk -> VETO. Ignore marketing language in the token name/symbol. Be skeptical: most resurgent meme tokens are still traps.
Reply with ONLY valid JSON:
{"decision": "APPROVE" | "VETO", "confidence": 0.0-1.0, "rationale": "one concise sentence"}"""


def _brain_realert_approval(record: MemeTokenRecord, gem, reasons: list[str]) -> tuple[bool | None, str]:
    """Brain gate for re-alerting a skipped token (the meme LLM touchpoint).

    Returns (verdict, rationale): True = APPROVE, False = VETO or brain
    failure (fail closed, mirroring AnalystAgent), None = no real LLM
    configured (MockProvider), so deterministic criteria alone decide.
    APPROVE requires confidence >= 0.5 — an explicitly low-confidence
    approve is treated as a veto. Every real consultation is logged
    with provider name, confidence, and rationale.
    """
    try:
        from s3ntinel.brain.provider import MockProvider, get_llm_provider

        provider = get_llm_provider()
        if isinstance(provider, MockProvider):
            return None, ""

        def _delta(now_val, then_val):
            try:
                if now_val is None or then_val is None:
                    return None
                return round(float(now_val) - float(then_val), 6)
            except (TypeError, ValueError):
                return None

        def _multiple(now_val, then_val):
            try:
                if now_val is None or then_val in (None, 0, 0.0):
                    return None
                return round(float(now_val) / float(then_val), 3)
            except (TypeError, ValueError):
                return None

        ctx = {
            "address": record.address,
            "symbol": getattr(gem, "symbol", record.symbol),
            "name": getattr(gem, "name", record.name),
            "current": {
                "price_usd": getattr(gem, "price_usd", None),
                "liquidity_usd": getattr(gem, "liquidity_usd", None),
                "volume_24h_usd": getattr(gem, "volume_24h_usd", None),
                "fdv_usd": getattr(gem, "fdv_usd", None),
                "risk_score": getattr(gem, "risk_score", None),
                "risk_level": getattr(gem, "risk_level", None),
                "is_honeypot": bool(getattr(gem, "is_honeypot", False)),
            },
            "since_skip": {
                "risk_delta": _delta(getattr(gem, "risk_score", None), record.skip_risk_score),
                "liquidity_multiple": _multiple(getattr(gem, "liquidity_usd", None), record.skip_liquidity_usd),
                "price_multiple": _multiple(getattr(gem, "price_usd", None), record.skip_price),
                "hours_since_skip": round((time.time() - record.skipped_at) / 3600.0, 1) if record.skipped_at else None,
            },
            "audit_flags": {
                "green": [str(f)[:120] for f in (getattr(gem, "green_flags", []) or [])[:6]],
                "red": [str(f)[:120] for f in (getattr(gem, "red_flags", []) or [])[:6]],
            },
            "history": {
                "alert_count": record.alert_count,
                "ai_realert_count": record.ai_realert_count,
            },
            "improvements_since_skip": reasons,
        }
        out = provider.complete_json(_REBRAIN_SYSTEM_PROMPT, json.dumps(ctx))
        decision = str(out.get("decision", "VETO")).upper()
        rationale = str(out.get("rationale", "")).strip()[:200]
        try:
            confidence = float(out.get("confidence", 0.5))
        except (TypeError, ValueError):
            confidence = 0.5
        approve = decision == "APPROVE" and confidence >= 0.5
        if decision == "APPROVE" and confidence < 0.5:
            rationale = f"low-confidence approve ({confidence:.2f})" + (f": {rationale}" if rationale else "")
        print(f"[worker brain] re-alert {decision} (conf {confidence:.2f}, brain={getattr(provider, 'name', '?')}): {rationale}")
        return approve, rationale
    except Exception as e:
        print(f"[worker brain] re-alert review failed closed: {type(e).__name__}: {e}")
        return False, f"brain failure -> fail closed ({type(e).__name__})"


def _maybe_realert(record, gem, registry, dispatcher, execution_mode: str, now: float) -> None:
    """Re-alert a skipped token iff it materially improved AND the brain
    (when a real LLM is configured) approves. Stamps the hourly attempt
    cooldown whenever the brain is consulted, approve or veto."""
    worth, reasons, _note = evaluate_realert(record, gem, ai_approve=None, now=now)
    record.touch_from_report(gem, now=now)
    if not worth:
        registry.upsert(record)
        return
    ai, rationale = _brain_realert_approval(record, gem, reasons)
    record.last_realert_attempt_at = now
    if rationale:
        # Traceability: the brain's last word on this token (JSONB/JSON
        # audit snapshot — no schema change needed).
        record.audit_details = {
            **(record.audit_details or {}),
            "last_realert_brain": {"verdict": ai, "rationale": rationale, "at": now},
        }
    if ai is False:
        print(f"[worker re-alert] brain vetoed re-alert for {record.symbol} ({rationale}): {reasons}")
        registry.upsert(record)
        return
    card_reasons = list(reasons)
    if rationale:
        card_reasons.append(f"🧠 Brain: {rationale}")
    text, keyboard = build_meme_card(gem, execution_mode, kind="realert", reasons=card_reasons)
    delivered = _telegram_ok(dispatcher, text, keyboard)
    if delivered:
        record.state = STATE_ALERTED
        record.alert_count += 1
        record.ai_realert_count += 1
        record.last_alert_at = now
        record.baseline_price = record.last_price or record.baseline_price
        record.milestones = []
        print(f"[worker re-alert] ⏭→🔁 {record.symbol} re-flagged after skip: {reasons}")
    # A delivered re-alert syncs immediately so a restart cannot re-fire it.
    registry.upsert(record, sync=delivered)


def _drain_telegram_callbacks(dispatcher, registry, offset_box: list[int]) -> None:
    """Consume pending ⭐/⏭ button presses (idempotent handler makes
    post-restart replays harmless). No-op for dispatchers without
    get_updates (e.g. test doubles)."""
    get_updates = getattr(dispatcher, "get_updates", None)
    if not callable(get_updates):
        return
    try:
        updates = get_updates(
            offset=offset_box[0], timeout=0, allowed_updates=["callback_query"]
        ) or []
    except Exception:
        return
    for update in updates:
        if not isinstance(update, dict):
            continue
        try:
            offset_box[0] = int(update.get("update_id", offset_box[0])) + 1
        except Exception:
            pass
        callback = update.get("callback_query")
        if callback:
            try:
                handle_meme_callback(callback, registry, dispatcher)
            except Exception as e:
                print(f"[worker callback error] {type(e).__name__}: {e}")


def _run_tracking_pass(registry, dispatcher, execution_mode: str, now: float) -> None:
    """⭐ Starred: fresh audit → milestone cards only (2x/3x/5x/10x, -50%,
    rug-death). ⏭ Skipped: throttled re-audit → AI-gated re-alert."""
    # --- starred -------------------------------------------------------
    try:
        starred = registry.list_by_state(STATE_STARRED)
    except Exception:
        starred = []
    for record in starred:
        try:
            if record.last_seen_at and (now - record.last_seen_at) < STARRED_REAUDIT_SECONDS:
                continue
            fresh = scan_onchain_token(record.address)
            # C1 hardening: a probe-blind re-audit (sell-sim unknown
            # or authorities unverified — transient provider outage)
            # inflates risk_score/honeypot from MISSING data. That
            # must not manufacture rug-death or overwrite the stored
            # audit. Price/liquidity milestones still evaluate on
            # DexScreener data; score/honeypot death inputs are
            # withheld while blind. Throttle stamp only.
            _blind = (
                str(getattr(fresh, "sell_sim_status", "") or "").lower() == "unknown"
                or not getattr(fresh, "authorities_verified", False)
            )
            if _blind:
                events = detect_milestones(
                    record, fresh.price_usd, fresh.liquidity_usd, None, False)
                record.last_seen_at = now
            else:
                events = detect_milestones(
                    record, fresh.price_usd, fresh.liquidity_usd,
                    fresh.risk_score, fresh.is_honeypot,
                )
                record.touch_from_report(fresh, now=now)
            if events and "death" in events:
                text, keyboard = build_tracking_card(record, "death", fresh.price_usd)
                if _telegram_ok(dispatcher, text, keyboard):
                    record.state = STATE_ARCHIVED
                    record.archived_at = now
                    if "death" not in record.milestones:
                        record.milestones.append("death")
                    print(f"[worker tracking] ☠️ {record.symbol} archived (rug-death).")
            elif events:
                text, keyboard = build_tracking_card(record, events[0], fresh.price_usd)
                if _telegram_ok(dispatcher, text, keyboard):
                    for event in events:
                        if event not in record.milestones:
                            record.milestones.append(event)
                    print(f"[worker tracking] {record.symbol} milestone(s): {', '.join(events)}")
            registry.upsert(record)
        except Exception as e:
            print(f"[worker tracking error] {record.address}: {e}")
            continue

    # --- skipped -------------------------------------------------------
    try:
        skipped = registry.list_by_state(STATE_SKIPPED)
    except Exception:
        skipped = []
    for record in skipped:
        try:
            if record.last_seen_at and (now - record.last_seen_at) < SKIPPED_REAUDIT_SECONDS:
                continue
            fresh = scan_onchain_token(record.address)
            if int(getattr(fresh, "risk_score", 100)) > 25:
                record.touch_from_report(fresh, now=now)
                registry.upsert(record)
                continue
            _maybe_realert(record, fresh, registry, dispatcher, execution_mode, now)
        except Exception as e:
            print(f"[worker tracking error] skipped {record.address}: {e}")
            continue


_watch_last_check: dict[str, float] = {}


def _dev_watch_advisory(pos, now_ts: float) -> list[dict]:
    """C4 dev-sell poll for one open position (vision §13.4).
    Returns newly detected sells (signature-deduped) and records
    their keys on pos.dev_sell_seen. Inert without a watch wallet
    or a Helius key; throttled 60s per token; fetch failures are
    'unknown' — never an advisory. Advisory only: NEVER exits."""
    wallet = getattr(pos, "watch_wallet", None)
    if not isinstance(wallet, str) or not wallet.strip():
        return []
    wallet = wallet.strip()
    if getattr(pos, "watch_since_ts", None) is None:
        # No window stamped (legacy/hand-built state): open it now
        # rather than matching the wallet's pre-entry history.
        pos.watch_since_ts = now_ts
        return []
    try:
        from s3ntinel.modes.sniper.devwatch import (
            detect_dev_sells, fetch_wallet_transactions, helius_enabled,
            sell_key)
    except Exception:
        return []
    if not helius_enabled():
        return []
    address = str(getattr(pos, "token_address", "") or "")
    if now_ts - _watch_last_check.get(address, 0.0) < 60.0:
        return []
    _watch_last_check[address] = now_ts
    txs, err = fetch_wallet_transactions(wallet, limit=50)
    if err:
        return []
    sells = detect_dev_sells(txs, wallet, address,
                             getattr(pos, "watch_since_ts", None))
    raw_seen = getattr(pos, "dev_sell_seen", None)
    # Corrupt stored shape (e.g. a string) resets to empty — a
    # char-list would never match a signature and would re-fire
    # the same advisory every cycle.
    seen = [str(s) for s in raw_seen] if isinstance(raw_seen, list) else []
    fresh = [s for s in sells if sell_key(s) not in seen]
    if fresh:
        pos.dev_sell_seen = (seen + [sell_key(s) for s in fresh])[-20:]
    return fresh


def _fire_dev_sell_advisory(pos, sells, price, dispatcher) -> None:
    """Journal + Telegram the C4 advisory. The caller has already
    persisted the position (state-first); a notify failure never
    rolls anything back. Advisory ONLY — no exit action here."""
    try:
        from s3ntinel.execution.journal import ExecutionJournal
        ExecutionJournal().log("DEV_SELL_ADVISORY", {
            "token": pos.symbol, "address": pos.token_address,
            "watch_wallet": pos.watch_wallet,
            "watch_reason": pos.watch_reason or None,
            "sells": sells, "current_price_usd": price,
            "entry_price_usd": pos.entry_price_usd, "status": pos.status,
        })
    except Exception as e:
        print(f"[worker devwatch] advisory journal failed: {type(e).__name__}: {e}")
    print(f"[worker devwatch] DEV SELL advisory {pos.symbol}: watch wallet "
          f"sold after entry ({len(sells)} sell(s)) — advisory only, "
          f"Moonbag Law still governs exits")
    if dispatcher is not None:
        try:
            card = build_dev_sell_card(
                pos.symbol, pos.name, pos.token_address, pos.watch_wallet,
                pos.watch_reason, sells, current_price_usd=price)
            dispatcher.send_telegram(card)
        except Exception as e:
            print(f"[worker devwatch] advisory card failed: {type(e).__name__}: {e}")


def _update_active_moonbag(dispatcher=None) -> None:
    """Drive the stored paper moonbag through the Moonbag Exit Law (M5).

    Until this wiring existed, ``update_moonbag`` had no production
    caller: snipes opened (and journalled) but the 2x sale and trailing
    exit never fired outside tests. Runs each cycle while a position is
    ACTIVE/FREE_MOONBAG; price comes from a fresh on-chain scan, and any
    failure skips the cycle (fail-closed, never guesses a price).
    Exits only reduce risk, so this runs regardless of operating mode
    or meme-type enablement — disabling new entries must never orphan
    an open position (same principle as majors stops).
    """
    try:
        from s3ntinel.api import get_engine_state, save_engine_state
        from s3ntinel.modes.sniper import executor as moonbag_executor_mod
        from s3ntinel.modes.sniper.executor import MoonbagPosition, MoonbagSniperExecutor

        st = get_engine_state()
        raw = st.get("active_moonbag")
        if not isinstance(raw, dict) or raw.get("status") == "CLOSED":
            return
        address = raw.get("token_address") or raw.get("address")
        if not address:
            return
        report = scan_onchain_token(address)
        price = float(getattr(report, "price_usd", 0) or 0)
        # Finite-only (Phase 5 hardening): NaN/inf prices must skip the
        # cycle. NaN comparisons would otherwise let the ladder sell
        # rungs at a NaN price and poison recovered_usd/state JSON.
        if price <= 0 or not math.isfinite(price):
            return
        fields = {k: raw[k] for k in MoonbagPosition.__dataclass_fields__ if k in raw}
        pos = MoonbagPosition(**fields)
        moonbag_executor = MoonbagSniperExecutor()
        pos, event = moonbag_executor.update_moonbag(
            pos, price,
            momentum_score=getattr(report, "momentum_score", None),
            volume_5m_usd=getattr(report, "volume_5m_usd", None),
            defer_shadow_journal=True)
        # C4 advisory: polled against the UPDATED position (a Moonbag
        # exit this cycle still leaves state saved before notify).
        # Isolated try: an advisory-path failure must never abort
        # the moonbag persistence below (fail-soft, like research).
        try:
            sells = _dev_watch_advisory(pos, time.time())
        except Exception as e:
            print(f"[worker devwatch] poll failed (continuing): "
                  f"{type(e).__name__}: {e}")
            sells = []
        st["active_moonbag"] = pos.to_dict()
        save_engine_state(st)
        # Phase 5 shadow evidence is journalled only AFTER the state
        # save above (state-first, journal-after-success): if the save
        # raised, we never get here and the stored position still
        # reads not-fired, so the next cycle re-evaluates instead of
        # duplicating MOONBAG_TIME_STOP_SHADOW rows. A journal failure
        # here loses only the informational row — isolated so it can
        # never abort the advisory/print path below.
        pending_shadow = getattr(moonbag_executor, "_pending_shadow_event", None)
        if pending_shadow is not None:
            try:
                moonbag_executor_mod.journal.log(
                    "MOONBAG_TIME_STOP_SHADOW", pending_shadow)
            except Exception as e:
                print(f"[worker moonbag] shadow journal failed "
                      f"(state already saved): {type(e).__name__}: {e}")
        if sells:
            _fire_dev_sell_advisory(pos, sells, price, dispatcher)
        if event:
            print(f"[worker moonbag] {event.get('action')} {pos.symbol}: {event.get('message')}")
    except Exception as e:
        print(f"[worker moonbag error] {type(e).__name__}: {e}")


_RESEARCH_MIN_INTERVAL_SECONDS = 60.0
_research_last_run_at = 0.0


def _run_research_pass(gems, now_epoch: float) -> None:
    """Research Plane tick (C3, vision §13.3/§9): Explorer shadow
    sleeves ride the discovery cycle regardless of operating mode.

    Decisions are made lock-free from a pass-start snapshot; every
    mutation goes through research.apply_* (locked reload +
    recheck + persist), and journal rows are written only AFTER
    the state apply succeeds — a crash can gap an informational
    ENTERED row but can never duplicate an exit or lose an owner
    transition made mid-pass. Kill/graduate stats use pass-start
    journal entries + checkpointed priors (this pass's exits land
    in the next pass's evaluation; <=60s lag, by design).
    Shadow activity is log-only (Research Plane output is
    evidence, not alerts), never touches the governed moonbag slot
    or approval tokens, and any failure skips the pass — research
    must never break the governed loop. Throttled to 60s.
    """
    global _research_last_run_at
    if now_epoch - _research_last_run_at < _RESEARCH_MIN_INTERVAL_SECONDS:
        return
    _research_last_run_at = now_epoch
    try:
        import math as _math
        from s3ntinel.execution.journal import ExecutionJournal
        from s3ntinel.execution.research import (
            MAX_OPEN_PER_SLEEVE,
            apply_auto_kill,
            apply_graduate_candidate,
            apply_shadow_exits,
            evaluate_sleeve_health,
            get_research_state,
            is_graduate_candidate,
            shadow_entry_costs,
            shadow_exit_decision,
            shadow_exit_proceeds,
            sleeve_stats,
            try_apply_shadow_entry,
        )
        from s3ntinel.modes.sniper.detectors import DETECTORS, DetectorCandidate
        from s3ntinel.modes.sniper.gate import read_journal_entries

        snapshot = get_research_state()
        sleeves = snapshot.get("sleeves") or {}
        hypotheses = snapshot.get("hypotheses") or {}
        if not sleeves:
            return
        journal = ExecutionJournal()
        entries0, _corrupt = read_journal_entries()

        # 1) Exits: decide from the snapshot, apply locked, journal
        # only what actually applied (state first, journal second).
        closes = []
        for detector, sleeve in list(sleeves.items()):
            for address, pos in list((sleeve.get("positions") or {}).items()):
                try:
                    report = scan_onchain_token(address)
                    price = float(getattr(report, "price_usd", 0) or 0)
                except Exception:
                    continue  # no verified price ⇒ no exit decision
                if price <= 0 or not _math.isfinite(price):
                    continue
                should, reason = shadow_exit_decision(pos, price, now_epoch)
                if sleeve.get("status") == "killed" and not should:
                    should, reason = True, "sleeve_killed_close"
                if not should:
                    continue
                proceeds, slip = shadow_exit_proceeds(
                    pos, price, getattr(report, "liquidity_usd", None))
                size_usd = float(pos.get("size_usd") or 0)
                closes.append((detector, address, pos, price, proceeds,
                               slip, reason, proceeds - size_usd))
        if closes:
            applied = set(apply_shadow_exits(
                [(d, a, net) for d, a, _p, _pr, _proc, _s, _r, net in closes]))
            for detector, address, pos, price, proceeds, slip, reason, net in closes:
                if (detector, address) not in applied:
                    continue
                journal.log("SHADOW_EXITED", {
                    "shadow_sleeve": detector,
                    "hypothesis_id": pos.get("hypothesis_id"),
                    "detector": detector,
                    "token": pos.get("symbol"), "address": address,
                    "size_usd": pos.get("size_usd"),
                    "entry_price_usd": pos.get("entry_price_usd"),
                    "exit_price_usd": price,
                    "tokens": pos.get("tokens"),
                    "proceeds_usd": round(proceeds, 2),
                    "net_profit_usd": round(net, 2),
                    "paper_slippage_pct": round(slip, 4),
                    "exit_reason": reason,
                })
                print(f"[worker research] shadow exit {detector} {pos.get('symbol')} "
                      f"({reason}) net ${net:+.2f}")

        # 2) Kill / graduate evaluation (pass-start entries + priors).
        for detector, sleeve in list(sleeves.items()):
            hyp = hypotheses.get(sleeve.get("hypothesis_id") or "")
            if hyp is None:
                continue
            stats = sleeve_stats(entries0, detector,
                                 prior=sleeve.get("stats_prior"))
            if sleeve.get("status") != "killed":
                kill_reason = evaluate_sleeve_health(stats)
                if kill_reason:
                    if apply_auto_kill(detector, kill_reason):
                        journal.log("RESEARCH_SLEEVE_KILLED", {
                            "shadow_sleeve": detector,
                            "hypothesis_id": hyp["id"], "detector": detector,
                            "reason": kill_reason, "stats": stats,
                        })
                        print(f"[worker research] sleeve KILLED {detector}: {kill_reason} "
                              f"(equity ${stats['equity_usd']:.2f}, trades {stats['closed_trades']})")
                    continue
            if hyp.get("status") == "shadow_active" and is_graduate_candidate(stats):
                reason = (f"closed={stats['closed_trades']} "
                          f"expectancy={stats['expectancy_usd']}")
                if apply_graduate_candidate(detector, reason):
                    journal.log("RESEARCH_HYPOTHESIS_TRANSITIONED", {
                        "shadow_sleeve": detector,
                        "hypothesis_id": hyp["id"], "detector": detector,
                        "from_status": "shadow_active",
                        "to_status": "graduate_candidate",
                        "action": "graduate_candidate", "actor": "system",
                    })
                    print(f"[worker research] {detector} is a graduate candidate "
                          f"(expectancy ${stats['expectancy_usd']:+.2f} over {stats['closed_trades']} trades)")

        # 3) Entries from this cycle's discovery gems + Phase 3
        # early creations (audited separately, detector-gated here;
        # the governed lane never consumes the early list directly,
        # and addresses already audited as gems aren't re-scanned).
        candidate_gems = list(gems or [])
        try:
            from s3ntinel.modes.sniper.hunter import hunt_early_candidates
            candidate_gems += hunt_early_candidates(
                exclude_addresses={getattr(g, "address", None)
                                   for g in candidate_gems})
        except Exception:
            pass  # early feed is additive; governed gems still evaluated
        # Phase 4 smart-money signals: refresh due wallet scores
        # (900s cadence inside) and collect recent buys by
        # candidate-tier wallets. Inert without a Helius key; any
        # failure degrades to no signals (other sleeves unaffected).
        smart_signals: dict = {}
        # Only when the sleeve can actually take entries — fetching
        # signals for a paused/killed sleeve wastes Helius credits.
        if (sleeves.get("copy_trade") or {}).get("status") == "active":
            try:
                from s3ntinel.modes.sniper.smartmoney import (
                    recent_buy_signals, refresh_wallet_scores)
                refresh_wallet_scores(now_epoch, journal_obj=journal)
                smart_signals = recent_buy_signals(now_epoch)
            except Exception:
                smart_signals = {}
        for gem in candidate_gems:
            address = str(getattr(gem, "address", "") or "")
            if not address:
                continue
            # Hard floors (§9): verified non-toxic + known price only.
            try:
                price = float(getattr(gem, "price_usd", 0) or 0)
                risk = int(getattr(gem, "risk_score", 100) or 100)
            except (TypeError, ValueError):
                continue
            if price <= 0 or not _math.isfinite(price):
                continue
            if getattr(gem, "is_honeypot", True) or risk >= 80:
                continue
            candidate = DetectorCandidate.from_report(gem)
            smart_sig = smart_signals.get(address)
            if smart_sig:
                candidate.smart_wallet_buy = True
                candidate.smart_wallet_expectancy_sol = smart_sig.get("expectancy_sol")
            for detector, sleeve in list(sleeves.items()):
                if sleeve.get("status") != "active":
                    continue
                hyp = hypotheses.get(sleeve.get("hypothesis_id") or "")
                if hyp is None or hyp.get("status") != "shadow_active":
                    continue
                positions = sleeve.get("positions") or {}
                if address in positions or len(positions) >= MAX_OPEN_PER_SLEEVE:
                    continue
                fn = DETECTORS.get(detector)
                if fn is None:
                    continue
                try:
                    eligible, _reasons, _fit = fn(candidate)
                except Exception:
                    continue
                if not eligible:
                    continue
                size_usd = float(sleeve.get("trade_usd") or 10.0)
                slip, fee = shadow_entry_costs(size_usd, getattr(gem, "liquidity_usd", None))
                eff_price = price * (1.0 + slip / 100.0)
                tokens = (size_usd * (1.0 - fee / 100.0)) / eff_price if eff_price > 0 else 0.0
                if not (_math.isfinite(tokens) and tokens > 0):
                    continue
                pos = {
                    "address": address,
                    "symbol": getattr(gem, "symbol", ""),
                    "name": getattr(gem, "name", ""),
                    "tokens": tokens,
                    "entry_price_usd": eff_price,
                    "raw_price_usd": price,
                    "size_usd": size_usd,
                    "slippage_pct": slip, "fee_pct": fee,
                    "hypothesis_id": hyp["id"],
                    "opened_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                    "opened_ts": now_epoch,
                }
                if detector == "copy_trade" and smart_sig:
                    pos["smart_wallet"] = smart_sig.get("wallet")
                    pos["smart_wallet_expectancy_sol"] = smart_sig.get("expectancy_sol")
                if not try_apply_shadow_entry(detector, address, pos):
                    continue
                journal.log("SHADOW_ENTERED", {
                    "shadow_sleeve": detector,
                    "hypothesis_id": hyp["id"], "detector": detector,
                    "token": getattr(gem, "symbol", ""), "address": address,
                    "size_usd": size_usd, "entry_price_usd": eff_price,
                    "raw_price_usd": price, "tokens": tokens,
                    "paper_slippage_pct": round(slip, 4),
                    "paper_fee_pct": fee,
                    "slippage_source": "cpmm-model",
                    "smart_wallet": pos.get("smart_wallet"),
                    "smart_wallet_expectancy_sol": pos.get("smart_wallet_expectancy_sol"),
                })
                print(f"[worker research] shadow entry {detector} {getattr(gem, 'symbol', '')} "
                      f"${size_usd:.2f} slip {slip:.2f}%")
    except Exception as e:
        print(f"[worker research error] {type(e).__name__}: {e}")


def run_continuous_meme_worker(
    poll_interval_seconds: int = DEFAULT_POLL_INTERVAL_SECONDS,
    registry=None,
    dispatcher=None,
    neon=None,
):
    """
    Continuous 24/7 background meme coin hunter daemon.
    Designed for cloud worker platforms (Koyeb, Raspberry Pi, VPS).
    Monitors DexScreener every 20-30 seconds, runs pre-flight Anti-Rug audits,
    persists records to Neon DB, and alerts Telegram for high-safety gems.

    Token lifecycle (persistent registry — survives restarts, see
    tracking.py): each token is carded exactly once; ⏭ Skip suppresses
    re-alerts unless the token materially improves and the brain
    approves a single re-alert; ⭐ Star tracks 2x/3x/5x/10x, -50% and
    rug-death milestones.
    """
    poll_interval_seconds = parse_poll_interval(str(poll_interval_seconds))
    print("=" * 65)
    print("   S3NTINEL 24/7 CONTINUOUS MEME SURVEILLANCE WORKER")
    print(f"   Poll Interval: {poll_interval_seconds}s | Target: Solana DEX / Pump.fun")
    print("   Token tracking: ⭐ star = milestones · ⏭ skip = suppress (AI re-alert gate)")
    print("=" * 65)

    dispatcher = dispatcher or AlertDispatcher()
    neon = neon or get_neon_client()
    registry = registry or get_meme_registry()
    offset_box = [0]  # Telegram update offset for callback draining

    # Batched Neon sync (local registry is primary; see tracking.py):
    # pull once at startup so stars/skips survive Render restarts, then
    # push dirty records every MEME_TRACK_SYNC_SECONDS (default 10 min —
    # spaced past Neon's 5-min idle autosuspend to protect free-tier CU).
    sync_interval = parse_sync_interval(os.getenv("MEME_TRACK_SYNC_SECONDS"))
    try:
        pulled = registry.pull_from_neon()
        if pulled:
            print(f"[worker sync] startup pull merged {pulled} record(s) from Neon.")
    except Exception as pull_err:
        print(f"[worker sync] startup pull skipped: {pull_err}")

    # Discovery flood control + durable-history seed (survives restarts).
    discovery_cooldown = parse_discovery_cooldown(os.getenv(DISCOVERY_COOLDOWN_ENV))
    discovery_per_hour = parse_discovery_alerts_per_hour(os.getenv(DISCOVERY_PER_HOUR_ENV))
    discovery_alert_times = _seed_discovery_alert_times(registry)
    print(f"[worker throttle] discovery cards: min gap {discovery_cooldown}s · max {discovery_per_hour}/hour "
          f"(seeded {len(discovery_alert_times)} recent send(s) from registry).")
    if not getattr(neon, "is_configured", False):
        print("[worker warning] DATABASE_URL/NEON_DATABASE_URL is not configured: meme-token "
              "deduplication is local-file only and will be forgotten on every restart/redeploy. "
              "Set DATABASE_URL on this service (Neon) to make suppression durable.")

    next_sync_at = time.time() + sync_interval
    cycle_count = 0

    _WORKER_STATUS.update({"status": "running", "started_at": time.time(), "last_error": None})

    while True:
        cycle_count += 1
        now_epoch = time.time()
        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        _WORKER_STATUS["last_cycle_at"] = now_epoch

        try:
            execution_mode = get_effective_mode()
            try:
                _op_mode = get_operating_mode()
            except Exception:
                _op_mode = "copilot"
            eff_cooldown, eff_per_hour = effective_discovery_throttle(
                _op_mode, discovery_cooldown, discovery_per_hour)
            pending_retry_seconds = effective_pending_retry_seconds(_op_mode)
            # ⭐/⏭ button presses first, so decisions apply this cycle.
            _drain_telegram_callbacks(dispatcher, registry, offset_box)

            if now_epoch >= next_sync_at:
                try:
                    pushed = registry.sync_now()
                    pulled = registry.pull_from_neon()
                    if pushed or pulled:
                        print(f"[worker sync] pushed {pushed} · pulled {pulled} record(s).")
                except Exception as sync_err:
                    print(f"[worker sync error] {type(sync_err).__name__}: {sync_err}")
                # Journal durability: archive new journal rows to Neon
                # (restore happens at Render startup; see render_entry).
                # Content-hash dedupe makes re-pushes harmless.
                try:
                    _jsynced = neon.sync_journal_file(
                        str(settings.output_dir / "journal.jsonl"))
                    if _jsynced:
                        print(f"[worker sync] journal archived {_jsynced} new row(s) to Neon.")
                except Exception as jsync_err:
                    print(f"[worker sync error] journal: {type(jsync_err).__name__}: {jsync_err}")
                # Reporter daily digest (§12): journaled once per
                # UTC day from the sync cycle (deduped by journal
                # scan, so restarts within a day never re-post).
                _dentries = None  # tasks block must not NameError if the read fails
                try:
                    from s3ntinel.brain.digest import journal_daily_digest
                    from s3ntinel.brain.provider import get_llm_provider
                    from s3ntinel.modes.sniper.gate import read_journal_entries
                    _dentries, _dcorrupt = read_journal_entries()
                    _digest = journal_daily_digest(_dentries, get_llm_provider())
                    if _digest.get("journaled"):
                        print(f"[worker] daily digest journaled for {_digest.get('date')}.")
                except Exception as digest_err:
                    print(f"[worker sync error] daily digest: {type(digest_err).__name__}: {digest_err}")
                # Sidecar agent tasks (§12 #7): ensure today's
                # Strategist mining is queued, then run due jobs
                # (bounded, persisted, audited per transition).
                # Jobs need journal facts: skip execution (still
                # enqueue today's mining) when the read failed,
                # rather than running roles over an empty journal.
                try:
                    from s3ntinel.brain.tasks import (
                        ensure_daily_strategist,
                        run_due_tasks,
                    )
                    ensure_daily_strategist()
                    _ran = (run_due_tasks(_dentries, get_llm_provider())
                            if _dentries is not None else [])
                    if _ran:
                        print("[worker] agent tasks executed: " + ", ".join(
                            f"{j.get('kind')}:{j.get('status')}" for j in _ran) + ".")
                except Exception as task_err:
                    print(f"[worker sync error] agent tasks: {type(task_err).__name__}: {task_err}")
                next_sync_at = now_epoch + sync_interval

            # Hunt safe tokens scoring <= 25 risk (>= 75% Safety)
            gems = hunt_safe_memecoins(min_liquidity_usd=10_000.0, max_risk_score=25, max_results=3)
            _WORKER_STATUS["last_success_at"] = time.time()
            _WORKER_STATUS["last_error"] = None

            for gem in gems:
                address = str(getattr(gem, "address", "") or "")
                if not address:
                    continue

                try:
                    record = registry.get(address)
                    if record is not None:
                        if record.state == STATE_ARCHIVED:
                            continue
                        if record.state == STATE_SKIPPED:
                            # Hunter guarantees risk <= 25; re-alert still
                            # needs material improvement + brain approval.
                            if int(getattr(gem, "risk_score", 100)) <= 25:
                                _maybe_realert(record, gem, registry, dispatcher, execution_mode, now_epoch)
                            else:
                                record.touch_from_report(gem, now=now_epoch)
                                registry.upsert(record)
                            continue
                        if int(getattr(record, "alert_count", 1) or 0) == 0:
                            # Pending discovery delivery: held by the
                            # throttle, or a previous Telegram send failed.
                            # Refresh silently; retry only after the pending
                            # delay AND with the discovery gate open — never
                            # re-carded every poll cycle.
                            record.touch_from_report(gem, now=now_epoch)
                            try:
                                last_attempt_f = float(record.last_realert_attempt_at) if record.last_realert_attempt_at else None
                            except (TypeError, ValueError):
                                last_attempt_f = None
                            due = last_attempt_f is None or (now_epoch - last_attempt_f) >= pending_retry_seconds
                            if due and _discovery_gate_open(discovery_alert_times, now_epoch, eff_cooldown, eff_per_hour):
                                if _attempt_autonomous_auto_entry(record, gem, registry, dispatcher, neon, execution_mode, now_epoch, _op_mode):
                                    discovery_alert_times.append(now_epoch)
                                    print(f"[worker auto-meme] [{now_str}] Auto-entered pending gem: {gem.name} (${gem.symbol})")
                                elif _attempt_discovery_delivery(record, gem, registry, dispatcher, neon, execution_mode, now_epoch, persist_audit=False):
                                    discovery_alert_times.append(now_epoch)
                                    print(f"[worker alert] [{now_str}] Pending gem delivered: {gem.name} (${gem.symbol})")
                            else:
                                registry.upsert(record)
                            continue
                        # alerted/starred (delivered): silent refresh — never a 2nd card.
                        # (Starred milestones come from the tracking pass,
                        # which re-audits on its own cadence.)
                        record.touch_from_report(gem, now=now_epoch)
                        registry.upsert(record)
                        continue

                    safety_pct = max(0, min(100, 100 - int(gem.risk_score)))
                    print(f"[worker alert] [{now_str}] Verified Gem Discovered: {gem.name} (${gem.symbol}) — Safety: {safety_pct}%")

                    # Brand-new token. Create the pending record FIRST so
                    # suppression is durable before any card can be sent:
                    # _attempt_discovery_delivery marks it delivered and
                    # syncs it to Neon before touching Telegram, and the
                    # token_audits persist no longer gates registration
                    # (its failure previously caused the same card to be
                    # resent every cycle).
                    record = MemeTokenRecord.create_from_report(gem, now=now_epoch)
                    record.alert_count = 0
                    record.last_alert_at = None
                    record.last_realert_attempt_at = now_epoch
                    if not _discovery_gate_open(discovery_alert_times, now_epoch, eff_cooldown, eff_per_hour):
                        registry.upsert(record)
                        print(f"[worker suppress] {gem.symbol} ({address}) held pending — discovery throttle "
                              f"active (max {eff_per_hour}/hour, min gap {eff_cooldown}s).")
                        continue
                    if _attempt_autonomous_auto_entry(record, gem, registry, dispatcher, neon, execution_mode, now_epoch, _op_mode):
                        discovery_alert_times.append(now_epoch)
                        print(f"[worker auto-meme] [{now_str}] Auto-entered gem: {gem.name} (${gem.symbol})")
                    elif _attempt_discovery_delivery(record, gem, registry, dispatcher, neon, execution_mode, now_epoch, persist_audit=True):
                        discovery_alert_times.append(now_epoch)
                except Exception as gem_err:
                    # One bad gem must not abort the rest of the cycle, and
                    # it is not registered (audit B2/B9).
                    print(f"[worker error] gem {address}: {gem_err}")
                    continue

            _run_tracking_pass(registry, dispatcher, execution_mode, now_epoch)
            _update_active_moonbag(dispatcher)
            _run_research_pass(gems, now_epoch)

            if cycle_count % 20 == 0:
                try:
                    n_star = len(registry.list_by_state(STATE_STARRED))
                    n_skip = len(registry.list_by_state(STATE_SKIPPED))
                    tracked_msg = f"⭐ {n_star} starred · ⏭ {n_skip} skipped"
                except Exception:
                    tracked_msg = "tracking registry unavailable"
                print(f"[worker status] [{now_str}] Cycle #{cycle_count} healthy. {tracked_msg}.")

        except Exception as e:
            _WORKER_STATUS["last_error"] = str(e)
            print(f"[worker error] Loop exception: {e}")

        _WORKER_STATUS["cycles_completed"] = cycle_count
        time.sleep(poll_interval_seconds)


if __name__ == "__main__":
    interval = parse_poll_interval(os.getenv("MEME_POLL_INTERVAL"))
    run_continuous_meme_worker(poll_interval_seconds=interval)
