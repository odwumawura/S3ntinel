"""LLM layer (Deepseek by default, pluggable provider interface) — HARDENED.

Design goal: a misconfigured key, an exhausted balance, or a rate limit must
NEVER burn quota or spam the provider. Layers of protection:

  1. Call reduction — narrative runs ONLY for strategy-eligible candidates
     (engine reorders evaluation), and results are cached per token
     (in-memory + reuse of recent reports across restarts, TTL-configured).
  2. Daily budget — `llm.max_calls_per_day` counts successful API calls
     (risk_state, UTC day roll); past budget ⇒ calls skip until midnight.
  3. Circuit breaker — auth failures (401/403) disable permanently until the
     key changes (env hot-reload rebuilds the engine); 402 (balance) disables
     until UTC midnight; 429 disables for a cooldown window; 5xx/timeouts get
     exponential backoff and their own disable window. Disabled state makes
     every call a no-op (zero HTTP).
  4. Once-only logging — state transitions log once, not per scan cycle.
"""
from __future__ import annotations

import json
import time
from typing import Dict, Optional, Tuple

import requests

from ..config import Config
from ..db import get_risk, set_risk, set_llm_state as _persist_llm_state
from ..log import logger
from ..models import TokenCandidate

SYSTEM_NARRATIVE = """You are a crypto-narrative analyst for a meme-coin screener.
Given token metadata and on-chain stats, judge the NARRATIVE QUALITY:
- coherent story? (meme, cultural moment, trend) vs random/copied name
- fresh vs stale (a dying trend)
- plausible organic community vs obvious bot/farm pattern
Answer ONLY with compact JSON:
{"narrative_score": 0.0-1.0, "hype_vs_organic": "organic|hype|discordant",
 "notes": "one sentence max"}
Scores: 0.9+ strong fresh narrative; 0.5 generic; <0.3 noise/copycat.
If on-chain data contradicts the story (e.g. huge single holder while claiming
organic), call it "discordant" and score below 0.4."""

SYSTEM_RATIONALE = """You write the trade-brief for a disciplined meme-coin
trading bot. Input: candidate stats, safety check results, scores, strategy
match. Output 2-3 short sentences for a Telegram alert: WHY it passed, the
KEY risk, and the exit plan (TP ladder + moon bag + stop). No hype language,
no emojis, factual tone. Never invent numbers that are not in the input."""


class LLMProvider:
    """OpenAI-compatible chat client with a failure circuit breaker."""

    name = "openai-compatible"

    STATE_OK = "ok"
    STATE_AUTH = "auth_disabled"        # key invalid — needs a new key
    STATE_QUOTA = "budget_exhausted"    # balance empty — until UTC midnight
    STATE_COOLING = "cooling"           # 429 / persistent 5xx — timed window

    def __init__(self, base_url: str, api_key: str, model: str,
                 timeout: int = 30,
                 auth_failures_to_disable: int = 2,
                 rate_limit_cooldown_minutes: float = 60.0,
                 transient_backoff_seconds: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.session = requests.Session()
        # breaker state
        self._auth_fails = 0
        self._auth_threshold = max(1, int(auth_failures_to_disable))
        self._transient_fails = 0
        self._next_allowed_ts = 0.0
        self._state = self.STATE_OK
        self._reason = ""
        self._rate_limit_cooldown = float(rate_limit_cooldown_minutes) * 60
        self._transient_backoff = float(transient_backoff_seconds)
        self.on_state_change = None   # callback(state, reason, until) — set by engine

    # ------------------------------------------------------------ #
    # HTTP (extracted for testability — tests stub this)
    # ------------------------------------------------------------ #
    def _post(self, path: str, headers: dict, body: dict) -> Tuple[int, str]:
        r = self.session.post(f"{self.base_url}{path}", headers=headers,
                              json=body, timeout=self.timeout)
        return r.status_code, r.text

    def chat(self, system: str, user: str, json_mode: bool = False,
             max_tokens: int = 400) -> Optional[str]:
        """Returns content string, or None (breaker open / any failure).
        Never raises. Zero HTTP when the breaker is open."""
        if not self.api_key:
            return None
        if self._state != self.STATE_OK:
            if self._state == self.STATE_COOLING and time.time() >= self._next_allowed_ts:
                self._set_state(self.STATE_OK, "cooldown elapsed — retrying")
            else:
                return None   # open breaker: no call, no log spam
        if time.time() < self._next_allowed_ts:
            return None       # transient backoff window (state still OK)

        headers = {"Authorization": f"Bearer {self.api_key}",
                   "Content-Type": "application/json"}
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "max_tokens": max_tokens,
            "temperature": 0.3,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}

        try:
            status, text = self._post("/chat/completions", headers, body)
        except Exception as e:
            self._on_transient(str(e)[:120])
            return None

        if status == 200:
            self._reset_failures()
            try:
                return json.loads(text)["choices"][0]["message"]["content"]
            except Exception:
                return None
        if status in (401, 403):
            self._on_auth(status)
        elif status == 402:
            self._set_state(self.STATE_QUOTA, "provider balance exhausted (402)")
        elif status == 429:
            self._set_state(self.STATE_COOLING,
                            f"rate limited (429) — cooling {self._rate_limit_cooldown/60:.0f}min",
                            until=time.time() + self._rate_limit_cooldown)
        else:
            self._on_transient(f"HTTP {status}: {text[:120]}")
        return None

    # ------------------------------------------------------------ #
    def _on_auth(self, status: int) -> None:
        self._auth_fails += 1
        if self._auth_fails >= self._auth_threshold:
            self._set_state(self.STATE_AUTH,
                            f"auth rejected ({status}) x{self._auth_fails} — "
                            f"LLM disabled until the key is fixed")
        else:
            logger.warning("llm: auth failure %d/%d (HTTP %d)",
                           self._auth_fails, self._auth_threshold, status)

    def _on_transient(self, detail: str) -> None:
        self._transient_fails += 1
        backoff = min(self._transient_backoff * (2 ** (self._transient_fails - 1)),
                      900)
        if self._transient_fails >= 5:
            self._set_state(self.STATE_COOLING,
                            f"persistent provider errors ({detail}) — "
                            f"cooling {self._rate_limit_cooldown/60:.0f}min",
                            until=time.time() + self._rate_limit_cooldown)
            self._transient_fails = 0
        else:
            self._next_allowed_ts = time.time() + backoff
            logger.warning("llm: transient failure (%s) — backing off %.0fs",
                           detail, backoff)

    def _reset_failures(self) -> None:
        self._auth_fails = 0
        self._transient_fails = 0
        self._next_allowed_ts = 0.0
        if self._state != self.STATE_OK:
            self._set_state(self.STATE_OK, "provider healthy again")

    def _set_state(self, state: str, reason: str, until: float = 0.0) -> None:
        if state != self._state or reason != self._reason:
            level = logger.warning if state != self.STATE_OK else logger.info
            level("llm breaker: %s — %s", state, reason)
        self._state = state
        self._reason = reason
        self._next_allowed_ts = max(self._next_allowed_ts, until)
        if self.on_state_change:
            try:
                self.on_state_change(state, reason, until)
            except Exception:  # never let persistence break the breaker
                pass

    def status(self) -> Dict:
        return {
            "state": self._state,
            "reason": self._reason,
            "next_allowed_ts": self._next_allowed_ts,
            "auth_fails": self._auth_fails,
        }


class NarrativeEngine:
    def __init__(self, config: Config, conn=None):
        self.config = config
        self.conn = conn
        self.enabled = bool(config.get("llm", "enabled", default=True)) and \
            bool(config.secrets.get("DEEPSEEK_API_KEY"))
        if not config.secrets.get("DEEPSEEK_API_KEY"):
            logger.info("llm: no DEEPSEEK_API_KEY — narrative engine disabled "
                        "(bot runs fine without it)")
        self.llm = LLMProvider(
            config.secrets.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            config.secrets.get("DEEPSEEK_API_KEY", ""),
            config.secrets.get("DEEPSEEK_MODEL", "deepseek-chat"),
            auth_failures_to_disable=int(
                config.get("llm", "auth_failures_to_disable", default=2)),
            rate_limit_cooldown_minutes=float(
                config.get("llm", "rate_limit_cooldown_minutes", default=60)),
            transient_backoff_seconds=float(
                config.get("llm", "transient_backoff_seconds", default=30)),
        )
        self.narrative_weight = float(
            config.get("llm", "narrative_weight", default=0.6))
        self.cache_ttl_hours = float(
            config.get("llm", "cache_ttl_hours", default=6))
        self.max_calls_per_day = int(
            config.get("llm", "max_calls_per_day", default=150))
        self._cache: Dict[str, Tuple[float, Dict]] = {}
        self._budget_logged = False
        if conn is not None:
            # persist breaker transitions so the dashboard can display them
            self.llm.on_state_change = lambda s, r, u=0.0: _persist_llm_state(
                conn, s, r, u)

    # ------------------------------------------------------------ #
    # budget (successful API calls per UTC day, persisted)
    # ------------------------------------------------------------ #
    def _budget_key(self) -> str:
        return f"llm_calls_{time.strftime('%Y%m%d', time.gmtime())}"

    def _calls_today(self) -> int:
        if not self.conn:
            return 0
        # implicit day roll: old keys simply stop being incremented
        return int(get_risk(self.conn, self._budget_key(), 0))

    def _bump_budget(self) -> None:
        if self.conn:
            set_risk(self.conn, self._budget_key(), self._calls_today() + 1)

    def _budget_ok(self) -> bool:
        if self._calls_today() < self.max_calls_per_day:
            self._budget_logged = False
            return True
        if not self._budget_logged:
            logger.warning("llm: daily budget reached (%d calls) — no more "
                           "LLM calls until UTC midnight", self.max_calls_per_day)
            self._budget_logged = True
        return False

    # ------------------------------------------------------------ #
    # narrative cache: memory first, then recent reports (restart-proof)
    # ------------------------------------------------------------ #
    def _cached_narrative(self, c: TokenCandidate) -> Optional[Dict]:
        now = time.time()
        ttl = self.cache_ttl_hours * 3600
        hit = self._cache.get(c.key)
        if hit and now - hit[0] < ttl:
            return dict(hit[1], cached=True)
        if self.conn:
            row = self.conn.execute(
                "SELECT narrative_score, created_at FROM reports "
                "WHERE chain=? AND address=? AND narrative_score IS NOT NULL "
                "ORDER BY created_at DESC LIMIT 1",
                (c.chain.value, c.address)).fetchone()
            if row and now - (row["created_at"] or 0) < ttl:
                return {"narrative_score": float(row["narrative_score"]),
                        "hype_vs_organic": "cached", "notes": "reused recent report",
                        "cached": True}
        return None

    # ------------------------------------------------------------ #
    def _candidate_brief(self, c: TokenCandidate) -> str:
        return json.dumps({
            "symbol": c.symbol, "name": c.name, "chain": c.chain.value,
            "dex": c.dex, "mcap_usd": c.market_cap, "liq_usd": c.liquidity_usd,
            "vol_24h": c.volume_24h, "vol_5m": c.volume_5m,
            "buys_5m": c.buys_5m, "sells_5m": c.sells_5m,
            "price_change_1h_pct": c.price_change_1h_pct,
            "age_hours": round(c.age_seconds / 3600, 1),
            "socials": [s.split("//")[-1][:40] for s in c.socials][:4],
            "top_holder_pct": c.extra.get("top_holder_pct"),
            "holders_top10_pct": c.extra.get("holders_top10_pct"),
        })

    def narrative(self, c: TokenCandidate) -> Optional[Dict]:
        """Returns {narrative_score, hype_vs_organic, notes} or None.
        Order of guards (cheapest first): enabled → breaker → budget → cache."""
        if not self.enabled or not self.config.get(
                "llm", "use_for_narrative", default=True):
            return None
        st = self.llm.status()
        if st["state"] != LLMProvider.STATE_OK:
            return None
        if not self._budget_ok():
            return None
        cached = self._cached_narrative(c)
        if cached:
            return cached

        raw = self.llm.chat(SYSTEM_NARRATIVE, self._candidate_brief(c),
                            json_mode=True, max_tokens=200)
        if not raw:
            return None
        self._bump_budget()
        try:
            data = json.loads(raw)
            score = float(data.get("narrative_score", -1))
            if not 0.0 <= score <= 1.0:
                return None
            result = {
                "narrative_score": score,
                "hype_vs_organic": data.get("hype_vs_organic", "unknown"),
                "notes": (data.get("notes") or "")[:200],
            }
            self._cache[c.key] = (time.time(), result)
            return result
        except Exception:
            logger.debug("llm narrative: unparseable response")
            return None

    def rationale(self, brief: Dict) -> Optional[str]:
        """Human-readable 2-3 sentence trade brief. Called once per real
        entry only (engine wiring), so it cannot loop."""
        if not self.enabled or not self.config.get(
                "llm", "use_for_reasoning", default=True):
            return None
        st = self.llm.status()
        if st["state"] != LLMProvider.STATE_OK or not self._budget_ok():
            return None
        raw = self.llm.chat(SYSTEM_RATIONALE, json.dumps(brief), max_tokens=220)
        if not raw:
            return None
        self._bump_budget()
        return (raw or "").strip() or None

    def breaker_status(self) -> Dict:
        st = self.llm.status()
        st["calls_today"] = self._calls_today()
        st["budget"] = self.max_calls_per_day
        st["enabled"] = self.enabled
        return st
