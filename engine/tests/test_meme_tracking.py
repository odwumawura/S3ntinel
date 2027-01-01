"""Meme-token tracking lifecycle tests (docs/MEME_TOKEN_TRACKING.md).

Covers: milestone detection, the AI-gated re-alert evaluation, the
persistent registry (JSON fallback + Neon row mapping), Telegram
star/skip callbacks (auth, idempotency, message stamps), card
escaping/buttons, and worker-level starred/skipped pass behavior.
Everything is offline — Telegram, the scanner, and the brain are faked.
"""
import io
import json
import sys
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # engine/

from s3ntinel.brain.provider import MockProvider, OpenAICompatibleProvider, get_llm_provider
from s3ntinel.modes.sniper import tracking, worker
from s3ntinel.modes.sniper.tracking import (
    STATE_ALERTED,
    STATE_ARCHIVED,
    STATE_SKIPPED,
    STATE_STARRED,
    MemeTokenRecord,
    MemeTokenRegistry,
    build_meme_card,
    build_tracking_card,
    detect_milestones,
    evaluate_realert,
    handle_meme_callback,
    parse_meme_callback,
    parse_sync_interval,
    quantitative_realert_reasons,
)


def _report(**overrides):
    rep = SimpleNamespace(
        address="AddrABC123",
        name="Good <b>Token</b>",
        symbol="GOOD<",
        chain="solana",
        dex_id="pumpswap",
        pair_address="pair1",
        price_usd=1.0,
        liquidity_usd=20_000.0,
        volume_24h_usd=5_000.0,
        risk_score=10,
        risk_level="SAFE",
        is_honeypot=False,
        green_flags=["Mint Authority Renounced"],
        red_flags=[],
        # C1: sighted modern report by default (probe-blind guard in
        # the tracking pass treats missing fields as blind).
        sell_sim_status="pass",
        authorities_verified=True,
    )
    rep.to_dict = lambda: {"address": rep.address, "symbol": rep.symbol}
    for k, v in overrides.items():
        setattr(rep, k, v)
    return rep


def _record(**overrides):
    rec = MemeTokenRecord(
        address="AddrABC123",
        state=STATE_STARRED,
        name="Good Token",
        symbol="GOOD",
        first_seen_price=1.0,
        baseline_price=1.0,
        last_price=1.0,
        peak_price=1.0,
        first_liquidity_usd=20_000.0,
        last_liquidity_usd=20_000.0,
        first_risk_score=10,
        last_risk_score=10,
        first_seen_at=1000.0,
        last_seen_at=1000.0,
    )
    for k, v in overrides.items():
        setattr(rec, k, v)
    return rec


class _FakeDispatcher:
    def __init__(self):
        self.sent = []
        self.answers = []
        self.edits = []

    def send_telegram(self, text, reply_markup=None):
        self.sent.append((text, reply_markup))
        return True

    def answer_callback_query(self, callback_id, text="", show_alert=False):
        self.answers.append((callback_id, text))
        return True

    def edit_message_text(self, chat_id, message_id, text, reply_markup=None):
        self.edits.append((chat_id, message_id, text, reply_markup))
        return True


def _registry(tmp: str) -> MemeTokenRegistry:
    # Explicitly unconfigured Neon stand-in → JSON fallback regardless of env.
    return MemeTokenRegistry(
        neon_client=SimpleNamespace(is_configured=False),
        local_path=Path(tmp) / "meme_tokens.json",
    )


class TestMilestones(unittest.TestCase):
    def test_2x_hit_once(self):
        rec = _record()
        self.assertEqual(detect_milestones(rec, 2.5, 30_000, 10), ["2x"])
        rec.milestones = ["2x"]
        self.assertEqual(detect_milestones(rec, 2.5, 30_000, 10), [])

    def test_multi_milestone_jump_returns_all_new_highest_first(self):
        rec = _record()
        self.assertEqual(detect_milestones(rec, 5.5, 30_000, 10), ["5x", "3x", "2x"])

    def test_drawdown_50(self):
        rec = _record()
        self.assertEqual(detect_milestones(rec, 0.4, 30_000, 10), ["drawdown_50"])

    def test_death_by_honeypot_risk_and_drain(self):
        self.assertEqual(detect_milestones(_record(), 1.0, 30_000, 10, is_honeypot=True), ["death"])
        self.assertEqual(detect_milestones(_record(), 1.0, 30_000, 85), ["death"])
        # Liquidity drained to <= max($500, 5% of first) from $20k → $900.
        self.assertEqual(detect_milestones(_record(), 1.0, 900, 10), ["death"])
        # Price collapsed to <= 10% of baseline.
        self.assertEqual(detect_milestones(_record(), 0.05, 30_000, 10), ["death"])

    def test_death_is_terminal(self):
        rec = _record(milestones=["death"])
        self.assertEqual(detect_milestones(rec, 10.0, 30_000, 10), [])


class TestRealertGate(unittest.TestCase):
    def _skipped(self, **kw):
        base = dict(
            state=STATE_SKIPPED,
            skip_price=1.0,
            skip_liquidity_usd=10_000.0,
            skip_risk_score=40,
        )
        base.update(kw)
        return _record(**base)

    def test_quantitative_reasons(self):
        gem = _report(price_usd=1.1, liquidity_usd=12_000.0, risk_score=30)
        self.assertEqual(quantitative_realert_reasons(self._skipped(), gem), [])

        gem2 = _report(price_usd=1.1, liquidity_usd=60_000.0, risk_score=38)
        reasons = quantitative_realert_reasons(self._skipped(), gem2)
        self.assertTrue(any("Liquidity" in r for r in reasons))

        gem3 = _report(price_usd=2.2, liquidity_usd=12_000.0, risk_score=38)
        reasons = quantitative_realert_reasons(self._skipped(), gem3)
        self.assertTrue(any("doubled" in r for r in reasons))

        gem4 = _report(price_usd=1.1, liquidity_usd=12_000.0, risk_score=20)
        reasons = quantitative_realert_reasons(self._skipped(), gem4)
        self.assertTrue(any("Rug risk improved" in r for r in reasons))

    def test_evaluate_realert(self):
        now = time.time()
        gem = _report(price_usd=1.1, liquidity_usd=60_000.0, risk_score=38)
        worth, reasons, _ = evaluate_realert(self._skipped(), gem, ai_approve=None, now=now)
        self.assertTrue(worth)
        self.assertTrue(reasons)

        # Brain veto.
        worth, _, note = evaluate_realert(self._skipped(), gem, ai_approve=False, now=now)
        self.assertFalse(worth)
        self.assertEqual(note, "brain veto")

        # Cooldown: attempted 10 minutes ago.
        rec = self._skipped(last_realert_attempt_at=now - 600)
        worth, _, note = evaluate_realert(rec, gem, ai_approve=None, now=now)
        self.assertFalse(worth)
        self.assertEqual(note, "cooldown")

        # No material improvement.
        gem_flat = _report(price_usd=1.05, liquidity_usd=11_000.0, risk_score=39)
        worth, _, note = evaluate_realert(self._skipped(), gem_flat, ai_approve=None, now=now)
        self.assertFalse(worth)
        self.assertEqual(note, "no material improvement")


class TestRegistryJson(unittest.TestCase):
    def test_round_trip_and_restart_persistence(self):
        with TemporaryDirectory() as tmp:
            reg = _registry(tmp)
            rec = _record(state=STATE_ALERTED, milestones=["2x"])
            reg.upsert(rec)

            got = reg.get(rec.address)
            self.assertIsNotNone(got)
            self.assertEqual(got.state, STATE_ALERTED)
            self.assertEqual(got.milestones, ["2x"])
            self.assertAlmostEqual(got.first_seen_price, 1.0)

            # "Restart": a fresh registry over the same file sees it.
            reg2 = _registry(tmp)
            self.assertEqual(reg2.get(rec.address).symbol, "GOOD")
            self.assertEqual([r.address for r in reg2.list_by_state(STATE_ALERTED)], [rec.address])
            self.assertEqual(reg2.list_by_state(STATE_SKIPPED), [])
            self.assertIsNone(reg2.get("nope"))

    def test_neon_row_mapping_round_trip(self):
        with TemporaryDirectory() as tmp:
            reg = _registry(tmp)
            rec = _record(state=STATE_STARRED, milestones=["2x", "drawdown_50"])
            rec.audit_details = {"risk_score": 10}
            params = reg._record_params(rec)
            row = params  # _row_to_record zips _COLUMNS with the row values
            back = reg._row_to_record(row)
            self.assertEqual(back.address, rec.address)
            self.assertEqual(back.state, STATE_STARRED)
            self.assertEqual(back.milestones, ["2x", "drawdown_50"])
            self.assertEqual(back.audit_details, {"risk_score": 10})
            self.assertAlmostEqual(back.first_seen_at, rec.first_seen_at)
            self.assertAlmostEqual(back.baseline_price, 1.0)


class TestCallbacks(unittest.TestCase):
    def _cb(self, action, address="AddrABC123", chat=123, data=None):
        return {
            "id": "cb-1",
            "data": data if data is not None else f"meme:{action}:{address}",
            "message": {
                "message_id": 42,
                "chat": {"id": chat},
                "text": "original card text",
            },
        }

    def test_star_skip_stop_lifecycle(self):
        with TemporaryDirectory() as tmp:
            reg = _registry(tmp)
            reg.upsert(_record(state=STATE_ALERTED, last_price=2.0))
            disp = _FakeDispatcher()
            with mock.patch.object(tracking.settings, "telegram_chat_id", "123"):
                out = handle_meme_callback(self._cb("star"), reg, disp, now=2000.0)
                self.assertTrue(out["ok"])
                rec = reg.get("AddrABC123")
                self.assertEqual(rec.state, STATE_STARRED)
                self.assertEqual(rec.starred_at, 2000.0)
                self.assertEqual(rec.baseline_price, 2.0)  # re-anchored at star price
                self.assertTrue(disp.answers)  # toast sent
                self.assertEqual(len(disp.edits), 1)
                self.assertIn("STARRED", disp.edits[0][2])
                self.assertEqual(disp.edits[0][3], {"inline_keyboard": []})

                # Replay (Telegram re-delivery after restart): harmless,
                # baseline NOT re-anchored again.
                out = handle_meme_callback(self._cb("star"), reg, disp, now=3000.0)
                self.assertTrue(out["ok"])
                self.assertEqual(reg.get("AddrABC123").baseline_price, 2.0)

                out = handle_meme_callback(self._cb("skip"), reg, disp, now=4000.0)
                self.assertTrue(out["ok"])
                rec = reg.get("AddrABC123")
                self.assertEqual(rec.state, STATE_SKIPPED)
                self.assertEqual(rec.skip_price, 2.0)  # snapshot frozen at skip
                self.assertEqual(rec.skipped_at, 4000.0)

                out = handle_meme_callback(self._cb("stop"), reg, disp, now=5000.0)
                self.assertTrue(out["ok"])
                self.assertEqual(reg.get("AddrABC123").state, STATE_ARCHIVED)

    def test_unauthorized_chat_rejected(self):
        with TemporaryDirectory() as tmp:
            reg = _registry(tmp)
            reg.upsert(_record(state=STATE_ALERTED))
            disp = _FakeDispatcher()
            with mock.patch.object(tracking.settings, "telegram_chat_id", "123"):
                out = handle_meme_callback(self._cb("star", chat=999), reg, disp)
            self.assertFalse(out["ok"])
            self.assertEqual(out["reason"], "unauthorized")
            self.assertEqual(reg.get("AddrABC123").state, STATE_ALERTED)

    def test_unknown_token_is_audited_then_starred(self):
        with TemporaryDirectory() as tmp:
            reg = _registry(tmp)
            disp = _FakeDispatcher()
            with mock.patch.object(tracking.settings, "telegram_chat_id", "123"), \
                 mock.patch.object(tracking, "scan_onchain_token", lambda addr: _report(address=addr)):
                out = handle_meme_callback(self._cb("star", address="NewAddr999"), reg, disp)
            self.assertTrue(out["ok"])
            self.assertEqual(reg.get("NewAddr999").state, STATE_STARRED)

    def test_parse_callback_data(self):
        self.assertEqual(parse_meme_callback("meme:star:ABC"), ("star", "ABC"))
        self.assertEqual(parse_meme_callback("meme:skip:ABC"), ("skip", "ABC"))
        self.assertEqual(parse_meme_callback("meme:stop:ABC"), ("stop", "ABC"))
        self.assertIsNone(parse_meme_callback("meme:explode:ABC"))
        self.assertIsNone(parse_meme_callback("other"))
        self.assertIsNone(parse_meme_callback(""))


class TestCards(unittest.TestCase):
    def test_discovery_card_escapes_and_has_buttons(self):
        gem = _report()
        text, keyboard = build_meme_card(gem, "paper")
        self.assertIn("Good &lt;b&gt;Token&lt;/b&gt;", text)
        self.assertNotIn("Good <b>Token</b>", text)
        self.assertIn("PAPER — simulation only", text)
        flat = [b for row in keyboard["inline_keyboard"] for b in row]
        callbacks = [b.get("callback_data") for b in flat if "callback_data" in b]
        self.assertIn("meme:star:AddrABC123", callbacks)
        self.assertIn("meme:skip:AddrABC123", callbacks)
        for cb in callbacks:
            self.assertIsNotNone(parse_meme_callback(cb))

    def test_realert_card_lists_reasons(self):
        text, _ = build_meme_card(_report(), "paper", kind="realert",
                                  reasons=["Liquidity $10,000 → $60,000"])
        self.assertIn("RE-FLAGGED", text)
        self.assertIn("Liquidity $10,000 → $60,000", text)

    def test_tracking_card_headers(self):
        rec = _record(state=STATE_STARRED)
        text, keyboard = build_tracking_card(rec, "2x", 2.5)
        self.assertIn("HIT 2x", text)
        self.assertIn("2.50x", text)
        flat = [b for row in keyboard["inline_keyboard"] for b in row]
        self.assertTrue(any(b.get("callback_data") == "meme:stop:AddrABC123" for b in flat))

        text, _ = build_tracking_card(rec, "death", 0.01)
        self.assertIn("DEAD / RUGGED", text)


class TestWashJournaling(unittest.TestCase):
    """F1 wash incidence becomes durable journal evidence at the
    audit choke point (_persist_audit), once per token per process."""

    def setUp(self):
        worker._WASH_JOURNALED.clear()

    def _gem(self, **kw):
        base = dict(address="AddrWash", symbol="WASH", wash_suspect=True,
                    volume_liq_ratio_24h=150.0, buys_1h=40, sells_1h=38,
                    volume_24h_usd=900000.0, liquidity_usd=6000.0)
        base.update(kw)
        return SimpleNamespace(**base)

    def test_flagged_audit_journals_once_per_token(self):
        logged = []

        class _FakeJournal:
            def log(self, event, data):
                logged.append((event, data))

        with mock.patch("s3ntinel.execution.journal.ExecutionJournal",
                        lambda: _FakeJournal()):
            self.assertTrue(worker._persist_audit(None, self._gem(), "paper"))
            self.assertTrue(worker._persist_audit(None, self._gem(), "paper"))
        self.assertEqual(len(logged), 1)  # deduped within the process
        event, data = logged[0]
        self.assertEqual(event, "WASH_SUSPECT")
        self.assertEqual(data["address"], "AddrWash")
        self.assertIs(data["wash_suspect"], True)
        self.assertEqual(data["volume_liq_ratio_24h"], 150.0)

    def test_unflagged_audit_journals_nothing(self):
        logged = []

        class _FakeJournal:
            def log(self, event, data):
                logged.append((event, data))

        with mock.patch("s3ntinel.execution.journal.ExecutionJournal",
                        lambda: _FakeJournal()):
            worker._persist_audit(None, self._gem(wash_suspect=False), "paper")
            worker._persist_audit(None, self._gem(wash_suspect=None), "paper")
        self.assertEqual(logged, [])


class TestWorkerTrackingPass(unittest.TestCase):
    def _setup(self, tmp):
        reg = _registry(tmp)
        disp = _FakeDispatcher()
        return reg, disp

    def test_starred_milestone_fires_once(self):
        with TemporaryDirectory() as tmp:
            reg, disp = self._setup(tmp)
            now = time.time()
            rec = _record(state=STATE_STARRED, last_seen_at=now - 300)
            reg.upsert(rec)
            fresh = _report(price_usd=2.5, liquidity_usd=30_000.0, risk_score=10)
            with mock.patch.object(worker, "scan_onchain_token", lambda addr: fresh):
                worker._run_tracking_pass(reg, disp, "paper", now)
            self.assertEqual(len(disp.sent), 1)
            self.assertIn("HIT 2x", disp.sent[0][0])
            self.assertEqual(reg.get(rec.address).milestones, ["2x"])

            # Second pass at the same price: milestone already recorded.
            with mock.patch.object(worker, "scan_onchain_token", lambda addr: fresh):
                worker._run_tracking_pass(reg, disp, "paper", now + 300)
            self.assertEqual(len(disp.sent), 1)

    def test_starred_death_archives(self):
        with TemporaryDirectory() as tmp:
            reg, disp = self._setup(tmp)
            now = time.time()
            rec = _record(state=STATE_STARRED, last_seen_at=now - 300)
            reg.upsert(rec)
            fresh = _report(is_honeypot=True)
            with mock.patch.object(worker, "scan_onchain_token", lambda addr: fresh):
                worker._run_tracking_pass(reg, disp, "paper", now)
            self.assertEqual(len(disp.sent), 1)
            self.assertIn("DEAD", disp.sent[0][0])
            after = reg.get(rec.address)
            self.assertEqual(after.state, STATE_ARCHIVED)
            self.assertIn("death", after.milestones)

    def test_skipped_without_improvement_stays_silent(self):
        with TemporaryDirectory() as tmp:
            reg, disp = self._setup(tmp)
            now = time.time()
            rec = _record(state=STATE_SKIPPED, skip_price=1.0,
                          skip_liquidity_usd=10_000.0, skip_risk_score=30,
                          last_seen_at=now - 3600)
            reg.upsert(rec)
            fresh = _report(price_usd=1.1, liquidity_usd=12_000.0, risk_score=24)
            with mock.patch.object(worker, "scan_onchain_token", lambda addr: fresh), \
                 mock.patch.object(worker, "_brain_realert_approval", lambda *a: (None, "")):
                worker._run_tracking_pass(reg, disp, "paper", now)
            self.assertEqual(disp.sent, [])
            self.assertEqual(reg.get(rec.address).state, STATE_SKIPPED)

    def test_skipped_improved_realerts_once(self):
        with TemporaryDirectory() as tmp:
            reg, disp = self._setup(tmp)
            now = time.time()
            rec = _record(state=STATE_SKIPPED, skip_price=1.0,
                          skip_liquidity_usd=10_000.0, skip_risk_score=40,
                          last_seen_at=now - 3600)
            reg.upsert(rec)
            fresh = _report(price_usd=1.2, liquidity_usd=60_000.0, risk_score=10)
            with mock.patch.object(worker, "scan_onchain_token", lambda addr: fresh), \
                 mock.patch.object(worker, "_brain_realert_approval", lambda *a: (None, "")):
                worker._run_tracking_pass(reg, disp, "paper", now)
            self.assertEqual(len(disp.sent), 1)
            self.assertIn("RE-FLAGGED", disp.sent[0][0])
            after = reg.get(rec.address)
            self.assertEqual(after.state, STATE_ALERTED)
            self.assertEqual(after.ai_realert_count, 1)
            self.assertEqual(after.last_realert_attempt_at, now)

    def test_brain_veto_suppresses_realert_but_stamps_cooldown(self):
        with TemporaryDirectory() as tmp:
            reg, disp = self._setup(tmp)
            now = time.time()
            rec = _record(state=STATE_SKIPPED, skip_price=1.0,
                          skip_liquidity_usd=10_000.0, skip_risk_score=40,
                          last_seen_at=now - 3600)
            reg.upsert(rec)
            fresh = _report(price_usd=1.2, liquidity_usd=60_000.0, risk_score=10)
            with mock.patch.object(worker, "scan_onchain_token", lambda addr: fresh), \
                 mock.patch.object(worker, "_brain_realert_approval", lambda *a: (False, "test veto")):
                worker._run_tracking_pass(reg, disp, "paper", now)
            self.assertEqual(disp.sent, [])
            after = reg.get(rec.address)
            self.assertEqual(after.state, STATE_SKIPPED)
            self.assertEqual(after.last_realert_attempt_at, now)


class _FakeLLM:
    """Stand-in for a real LLMProvider (deliberately NOT a MockProvider)."""

    name = "fake-llm"

    def __init__(self, out=None, exc=None):
        self.out = out or {}
        self.exc = exc
        self.calls = []

    def complete_json(self, system, user):
        self.calls.append((system, user))
        if self.exc:
            raise self.exc
        return self.out


class TestBrainRealertApproval(unittest.TestCase):
    """The meme LLM gate: configured-LLM coverage, context quality,
    confidence floor, fail-closed behavior."""

    def _skipped(self):
        return _record(state=STATE_SKIPPED, skip_price=1.0,
                       skip_liquidity_usd=10_000.0, skip_risk_score=40,
                       skipped_at=time.time() - 7200)

    def _gem(self):
        return _report(price_usd=2.0, liquidity_usd=60_000.0, risk_score=10,
                       red_flags=["Liquidity pool mostly unlocked"])

    def _call(self, provider):
        with mock.patch("s3ntinel.brain.provider.get_llm_provider", lambda s=None: provider):
            return worker._brain_realert_approval(
                self._skipped(), self._gem(), ["Liquidity $10,000 → $60,000"])

    def test_mock_provider_means_deterministic_only(self):
        verdict, rationale = self._call(MockProvider())
        self.assertIsNone(verdict)
        self.assertEqual(rationale, "")

    def test_approve_receives_rich_context(self):
        fake = _FakeLLM({"decision": "APPROVE", "confidence": 0.9,
                         "rationale": "broad-based improvement"})
        verdict, rationale = self._call(fake)
        self.assertTrue(verdict)
        self.assertEqual(rationale, "broad-based improvement")
        system, user = fake.calls[0]
        self.assertIn("APPROVE", system)
        ctx = json.loads(user)
        self.assertEqual(ctx["current"]["risk_score"], 10)
        self.assertEqual(ctx["since_skip"]["risk_delta"], -30)
        self.assertEqual(ctx["since_skip"]["liquidity_multiple"], 6.0)
        self.assertEqual(ctx["since_skip"]["price_multiple"], 2.0)
        self.assertIn("Liquidity pool mostly unlocked", ctx["audit_flags"]["red"])
        self.assertIn("Liquidity", ctx["improvements_since_skip"][0])

    def test_low_confidence_approve_is_a_veto(self):
        fake = _FakeLLM({"decision": "APPROVE", "confidence": 0.3, "rationale": "maybe"})
        verdict, rationale = self._call(fake)
        self.assertFalse(verdict)
        self.assertIn("low-confidence", rationale)

    def test_veto_and_provider_failure_fail_closed(self):
        fake = _FakeLLM({"decision": "VETO", "confidence": 0.8, "rationale": "still a trap"})
        verdict, rationale = self._call(fake)
        self.assertFalse(verdict)
        self.assertEqual(rationale, "still a trap")

        fake = _FakeLLM(exc=RuntimeError("provider down"))
        verdict, rationale = self._call(fake)
        self.assertFalse(verdict)
        self.assertIn("fail closed", rationale)

    def test_provider_selection_with_and_without_key(self):
        base = dict(llm_base_url="https://example.invalid/v1", llm_model="m")
        cfg_no_key = SimpleNamespace(llm_provider="deepseek", llm_api_key="", **base)
        self.assertIsInstance(get_llm_provider(cfg_no_key), MockProvider)
        cfg_key = SimpleNamespace(llm_provider="deepseek", llm_api_key="sk-test", **base)
        self.assertIsInstance(get_llm_provider(cfg_key), OpenAICompatibleProvider)
        cfg_explicit_mock = SimpleNamespace(llm_provider="mock", llm_api_key="sk-test", **base)
        self.assertIsInstance(get_llm_provider(cfg_explicit_mock), MockProvider)

    def test_provider_presets_and_custom_env(self):
        # Known providers: preset URL/model when env values are unset.
        for name, url, model in [
            ("openai", "https://api.openai.com/v1", "gpt-4o-mini"),
            ("deepseek", "https://api.deepseek.com/v1", "deepseek-chat"),
        ]:
            cfg = SimpleNamespace(llm_provider=name, llm_api_key="k", llm_base_url="", llm_model="")
            prov = get_llm_provider(cfg)
            self.assertIsInstance(prov, OpenAICompatibleProvider)
            self.assertEqual((prov.base_url, prov.model), (url, model))

        # Custom provider name: pure env control, nothing hardcoded.
        cfg = SimpleNamespace(llm_provider="ollama", llm_api_key="k",
                              llm_base_url="http://localhost:11434/v1", llm_model="llama3.1")
        prov = get_llm_provider(cfg)
        self.assertEqual(prov.base_url, "http://localhost:11434/v1")
        self.assertEqual(prov.model, "llama3.1")
        self.assertEqual(prov.name, "ollama")

        # Env URL/model override presets for known providers too.
        cfg = SimpleNamespace(llm_provider="deepseek", llm_api_key="k",
                              llm_base_url="https://proxy.example/v1", llm_model="deepseek-reasoner")
        prov = get_llm_provider(cfg)
        self.assertEqual((prov.base_url, prov.model), ("https://proxy.example/v1", "deepseek-reasoner"))

    def test_complete_json_retries_without_response_format(self):
        body = json.dumps({"choices": [{"message": {
            "content": '{"decision": "APPROVE", "confidence": 0.9, "rationale": "ok"}'}}]}).encode()

        class _Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        seen = []

        def fake_urlopen(req, timeout=None):
            seen.append(req.data.decode("utf-8") if req.data else "")
            if len(seen) == 1:
                raise urllib.error.URLError("response_format unsupported (simulated 400)")
            return _Resp(body)

        cfg = SimpleNamespace(llm_provider="deepseek", llm_api_key="k",
                              llm_base_url="https://example.invalid/v1", llm_model="m")
        prov = get_llm_provider(cfg)
        with mock.patch.object(urllib.request, "urlopen", fake_urlopen):
            out = prov.complete_json("sys", "{}")
        self.assertEqual(out["decision"], "APPROVE")
        self.assertEqual(len(seen), 2)
        self.assertIn("response_format", seen[0])
        self.assertNotIn("response_format", seen[1])


class TestBrainOnCard(unittest.TestCase):
    """End-to-end through the tracking pass with a fake configured LLM."""

    def _setup_skipped(self, tmp):
        reg = _registry(tmp)
        disp = _FakeDispatcher()
        now = time.time()
        rec = _record(state=STATE_SKIPPED, skip_price=1.0,
                      skip_liquidity_usd=10_000.0, skip_risk_score=40,
                      skipped_at=now - 7200, last_seen_at=now - 3600)
        reg.upsert(rec)
        fresh = _report(price_usd=1.2, liquidity_usd=60_000.0, risk_score=10)
        return reg, disp, now, rec, fresh

    def test_approve_rationale_reaches_card_and_record(self):
        with TemporaryDirectory() as tmp:
            reg, disp, now, rec, fresh = self._setup_skipped(tmp)
            fake = _FakeLLM({"decision": "APPROVE", "confidence": 0.85,
                             "rationale": "liquidity and risk both improved durably"})
            with mock.patch.object(worker, "scan_onchain_token", lambda addr: fresh), \
                 mock.patch("s3ntinel.brain.provider.get_llm_provider", lambda s=None: fake):
                worker._run_tracking_pass(reg, disp, "paper", now)
            self.assertEqual(len(disp.sent), 1)
            self.assertIn("🧠 Brain: liquidity and risk both improved durably", disp.sent[0][0])
            after = reg.get(rec.address)
            self.assertEqual(after.state, STATE_ALERTED)
            self.assertEqual(after.audit_details["last_realert_brain"]["rationale"],
                             "liquidity and risk both improved durably")
            self.assertTrue(after.audit_details["last_realert_brain"]["verdict"])

    def test_veto_via_real_path_suppresses_card(self):
        with TemporaryDirectory() as tmp:
            reg, disp, now, rec, fresh = self._setup_skipped(tmp)
            fake = _FakeLLM({"decision": "VETO", "confidence": 0.9,
                             "rationale": "one-metric spike, likely a trap"})
            with mock.patch.object(worker, "scan_onchain_token", lambda addr: fresh), \
                 mock.patch("s3ntinel.brain.provider.get_llm_provider", lambda s=None: fake):
                worker._run_tracking_pass(reg, disp, "paper", now)
            self.assertEqual(disp.sent, [])
            after = reg.get(rec.address)
            self.assertEqual(after.state, STATE_SKIPPED)
            self.assertFalse(after.audit_details["last_realert_brain"]["verdict"])


class _FakeCursor:
    def __init__(self, conn):
        self._conn = conn
        self._row = None
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        s = " ".join(str(sql).split()).upper()
        store = self._conn.store
        if s.startswith("INSERT"):
            row = tuple(params)
            store[row[0]] = row
        elif "WHERE ADDRESS" in s:
            self._row = store.get(params[0])
        elif "WHERE STATE" in s:
            self._rows = [r for r in store.values() if r[1] == params[0]]
        elif "FROM MEME_TOKEN_TRACKING" in s:
            self._rows = list(store.values())

    def fetchone(self):
        return self._row

    def fetchall(self):
        return self._rows


class _FakeConn:
    def __init__(self, store):
        self.store = store

    def cursor(self):
        return _FakeCursor(self)


class _FakeConnCtx:
    def __init__(self, neon):
        self._neon = neon

    def __enter__(self):
        return _FakeConn(self._neon.store)

    def __exit__(self, *args):
        return False


class _FakeNeon:
    """In-memory Neon stand-in: store maps address -> _COLUMNS-ordered row."""

    is_configured = True

    def __init__(self):
        self._schema_initialized = True
        self.store = {}

    def init_schema(self):
        return True

    def connection(self):
        return _FakeConnCtx(self)


class _BrokenNeon(_FakeNeon):
    def connection(self):
        raise RuntimeError("neon down (simulated)")


def _sync_registry(tmp, neon):
    return MemeTokenRegistry(neon_client=neon, local_path=Path(tmp) / "meme_tokens.json")


class TestBatchedSync(unittest.TestCase):
    """Local-primary registry: instant local writes, batched Neon sync,
    read-through/pull merge, failure tolerance (free-tier protection)."""

    def test_upsert_local_immediate_then_sync_pushes(self):
        with TemporaryDirectory() as tmp:
            neon = _FakeNeon()
            reg = _sync_registry(tmp, neon)
            rec = _record(state=STATE_ALERTED)
            reg.upsert(rec)
            # Local-first: readable instantly, Neon untouched, dirty.
            self.assertIsNotNone(reg.get(rec.address))
            self.assertEqual(neon.store, {})
            self.assertIn(rec.address, reg._dirty)
            # Batched sync pushes exactly the dirty record, once.
            self.assertEqual(reg.sync_now(), 1)
            self.assertIn(rec.address, neon.store)
            self.assertNotIn(rec.address, reg._dirty)
            self.assertEqual(reg.sync_now(), 0)

    def test_sync_true_pushes_immediately(self):
        with TemporaryDirectory() as tmp:
            neon = _FakeNeon()
            reg = _sync_registry(tmp, neon)
            reg.upsert(_record(state=STATE_STARRED), sync=True)
            self.assertIn("AddrABC123", neon.store)
            self.assertEqual(reg._dirty, set())

    def test_get_read_through_backfills_local(self):
        with TemporaryDirectory() as tmp:
            neon = _FakeNeon()
            reg = _sync_registry(tmp, neon)
            remote = _record(state=STATE_SKIPPED)
            neon.store[remote.address] = reg._record_params(remote)
            got = reg.get(remote.address)
            self.assertEqual(got.state, STATE_SKIPPED)
            self.assertIsNotNone(reg._local_get(remote.address))
            self.assertNotIn(remote.address, reg._dirty)

    def test_pull_remote_newer_wins(self):
        with TemporaryDirectory() as tmp:
            neon = _FakeNeon()
            reg = _sync_registry(tmp, neon)
            reg.upsert(_record(state=STATE_ALERTED, last_seen_at=1000.0))
            remote = _record(state=STATE_STARRED, last_seen_at=5000.0, starred_at=5000.0)
            neon.store[remote.address] = reg._record_params(remote)
            self.assertEqual(reg.pull_from_neon(), 1)
            self.assertEqual(reg.get(remote.address).state, STATE_STARRED)
            self.assertNotIn(remote.address, reg._dirty)

    def test_pull_local_newer_kept_and_marked_dirty(self):
        with TemporaryDirectory() as tmp:
            neon = _FakeNeon()
            reg = _sync_registry(tmp, neon)
            local = _record(state=STATE_STARRED, last_seen_at=9000.0, starred_at=9000.0)
            reg.upsert(local)
            remote = _record(state=STATE_ALERTED, last_seen_at=1000.0)
            neon.store[remote.address] = reg._record_params(remote)
            reg._dirty.clear()
            self.assertEqual(reg.pull_from_neon(), 0)
            self.assertEqual(reg.get(remote.address).state, STATE_STARRED)
            self.assertIn(remote.address, reg._dirty)
            self.assertEqual(reg.sync_now(), 1)
            pushed = reg._row_to_record(neon.store[remote.address])
            self.assertEqual(pushed.state, STATE_STARRED)

    def test_sync_failure_keeps_dirty_and_never_raises(self):
        with TemporaryDirectory() as tmp:
            reg = _sync_registry(tmp, _BrokenNeon())
            reg.upsert(_record(), sync=True)  # must not raise
            self.assertIsNotNone(reg.get("AddrABC123"))  # local still works
            self.assertIn("AddrABC123", reg._dirty)
            self.assertEqual(reg.sync_now(), 0)
            self.assertEqual(reg.pull_from_neon(), 0)
            self.assertEqual(reg.list_by_state(STATE_STARRED)[0].address, "AddrABC123")

    def test_decimal_neon_row_does_not_crash_listing(self):
        # Regression (/api/tokens/tracked 500 in production): real
        # psycopg returns Decimal for NUMERIC columns. A Neon-only
        # starred record (fresh deploy, empty local file) crashed
        # list_by_state's local backfill on json.dumps(Decimal).
        from decimal import Decimal
        from s3ntinel.modes.sniper.tracking import _COLUMNS
        with TemporaryDirectory() as tmp:
            neon = _FakeNeon()
            reg = _sync_registry(tmp, neon)
            rec = _record(state=STATE_STARRED)
            params = list(reg._record_params(rec))
            for col in ("first_seen_price", "baseline_price", "last_price",
                        "peak_price", "first_liquidity_usd",
                        "last_liquidity_usd", "skip_price",
                        "skip_liquidity_usd"):
                i = _COLUMNS.index(col)
                if params[i] is not None:
                    params[i] = Decimal(str(params[i]))
            neon.store[rec.address] = tuple(params)
            out = reg.list_by_state(STATE_STARRED)  # must not raise
            self.assertEqual(len(out), 1)
            self.assertIsInstance(out[0].first_seen_price, float)
            self.assertIsInstance(out[0].multiple(), float)
            # Endpoint-shaped payload serializes cleanly.
            json.dumps({"tokens": [{**out[0].to_dict(),
                                     "multiple": out[0].multiple()}]})

    def test_backfill_failure_never_breaks_listing(self):
        with TemporaryDirectory() as tmp:
            neon = _FakeNeon()
            reg = _sync_registry(tmp, neon)
            rec = _record(state=STATE_STARRED)
            neon.store[rec.address] = tuple(reg._record_params(rec))
            with mock.patch.object(reg, "_local_save",
                                   side_effect=OSError("disk full")):
                out = reg.list_by_state(STATE_STARRED)
            self.assertEqual([r.address for r in out], [rec.address])

    def test_list_backfill_is_one_save_not_n(self):
        # Regression: list_by_state backfilled per record (each did a
        # full load + whole-file save -> O(n²) on populated Neon).
        with TemporaryDirectory() as tmp:
            neon = _FakeNeon()
            reg = _sync_registry(tmp, neon)
            recs = [_record(address=f"ADDR{i}", state=STATE_STARRED)
                    for i in range(25)]
            for rec in recs:
                neon.store[rec.address] = tuple(reg._record_params(rec))
            with mock.patch.object(reg, "_local_save",
                                   wraps=reg._local_save) as save:
                out = reg.list_by_state(STATE_STARRED)
            self.assertEqual(len(out), 25)
            self.assertEqual(save.call_count, 1)
            self.assertEqual(len(reg._local_load()), 25)
            # Nothing new to backfill on the next read: no save at all.
            with mock.patch.object(reg, "_local_save",
                                   wraps=reg._local_save) as save2:
                reg.list_by_state(STATE_STARRED)
            self.assertEqual(save2.call_count, 0)

    def test_from_dict_neutralizes_non_finite_numbers(self):
        # #69/#70 audit: int(Decimal('Infinity')) raises OverflowError
        # (uncaught -> read-path crash) and float inf/nan leaked into
        # local JSON as bare Infinity/NaN tokens. All degrade to None.
        from decimal import Decimal
        rec = MemeTokenRecord.from_dict({
            "address": "A1", "state": STATE_STARRED,
            "first_seen_price": Decimal("Infinity"),
            "last_price": Decimal("NaN"),
            "first_risk_score": Decimal("Infinity"),
            "alert_count": Decimal("Infinity"),
            "first_seen_at": Decimal("Infinity"),
        })
        self.assertIsNone(rec.first_seen_price)
        self.assertIsNone(rec.last_price)
        self.assertIsNone(rec.first_risk_score)
        self.assertIsNone(rec.alert_count)
        self.assertIsNone(rec.first_seen_at)
        json.dumps(rec.to_dict(), allow_nan=False)  # strict-JSON clean

    def test_from_dict_preserves_tuple_milestones(self):
        # Some drivers hand back tuples for array-ish columns; the
        # #69 normalizer silently dropped them to []. Preserve.
        rec = MemeTokenRecord.from_dict({
            "address": "A1", "milestones": ("2x", "5x"),
        })
        self.assertEqual(rec.milestones, ["2x", "5x"])

    def test_from_dict_normalizes_types(self):
        from datetime import datetime, timezone
        from decimal import Decimal
        rec = MemeTokenRecord.from_dict({
            "address": "A1", "state": STATE_STARRED,
            "first_seen_price": Decimal("0.25"), "last_price": "2.5",
            "first_risk_score": Decimal(7), "alert_count": "3",
            "first_seen_at": datetime(2026, 12, 31, tzinfo=timezone.utc),
            "milestones": "junk", "audit_details": ["not", "a", "dict"],
        })
        self.assertEqual(rec.first_seen_price, 0.25)
        self.assertEqual(rec.last_price, 2.5)
        self.assertEqual(rec.first_risk_score, 7)
        self.assertEqual(rec.alert_count, 3)
        self.assertIsInstance(rec.first_seen_at, float)
        self.assertEqual(rec.milestones, [])
        self.assertEqual(rec.audit_details, {})
        json.dumps(rec.to_dict())  # serializable end-to-end

    def test_parse_sync_interval(self):
        self.assertEqual(parse_sync_interval(None), 600)
        self.assertEqual(parse_sync_interval("abc"), 600)
        self.assertEqual(parse_sync_interval("0"), 60)
        self.assertEqual(parse_sync_interval("99999"), 3600)
        self.assertEqual(parse_sync_interval("120"), 120)


if __name__ == "__main__":
    unittest.main()
