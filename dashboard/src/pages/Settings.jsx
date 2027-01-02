import React, { useEffect, useState } from 'react';
import {
  ArrowUpRight, Bot, Check, Database, Flame, Gauge, KeyRound, RefreshCw,
  Sparkles, TrendingUp, UserCheck, X,
} from 'lucide-react';
import { api, apiTokenSource, clearStoredApiToken, errText, setStoredApiToken, storedApiToken } from '../api';
import { ago } from '../utils/format';
import { ErrorNote, Toggle, btnGhost, card, chip, title } from '../components/ui';

const MODES_UI = {
  autonomous: { label: 'Autonomous', icon: Bot, accent: 'text-violet-300', desc: 'Chat with S3ntinel — it explains what it’s doing and asks only when it must. Acts within your risk rules.', home: 'Chat' },
  copilot: { label: 'Co-Pilot', icon: UserCheck, accent: 'text-emerald-300', desc: 'You approve every trade. Charts + rationale + one-tap decisions. The recommended default.', home: 'Decisions' },
  expert: { label: 'Expert', icon: Gauge, accent: 'text-cyan-300', desc: 'Full cockpit: candlesticks, market radar, manual paper entry, calculators, journal tail.', home: 'Cockpit' },
};

const PRESETS = {
  Cautious: { risk_per_trade_pct: 0.5, max_system_exposure_pct: 10, max_daily_loss_pct: 1.5, max_open_positions: 2 },
  Balanced: { risk_per_trade_pct: 1, max_system_exposure_pct: 20, max_daily_loss_pct: 3, max_open_positions: 3 },
  Bold: { risk_per_trade_pct: 2, max_system_exposure_pct: 35, max_daily_loss_pct: 5, max_open_positions: 4 },
};

function RiskSlider({ label, value, setValue, min, max, step, format, hint }) {
  return (
    <div>
      <div className="flex justify-between text-sm">
        <span className="font-bold text-slate-200">{label}</span>
        <span className="num font-extrabold text-white">{format(value)}</span>
      </div>
      <input type="range" min={min} max={max} step={step} value={value ?? min}
        onChange={e => setValue(Number(e.target.value))} className="w-full accent-cyan-400 mt-1" aria-label={label} />
      <p className="text-[11px] text-slate-500">{hint}</p>
    </div>
  );
}

function loadJson(key, fallback) {
  try { const v = JSON.parse(localStorage.getItem(key) || 'null'); return v ?? fallback; } catch { return fallback; }
}

export default function SettingsPage({ U, mode, setModeRequest, toggleTypesRequest, goHome, go, notify, onReplayTour, online, refreshAll }) {
  const clampStake = (v) => Math.min(10, Math.max(0, Number(v) || 0));
  const [stake, setStake] = useState(() => { try { return clampStake(Number(localStorage.getItem('s3ntinel.memeStake')) || 10); } catch { return 10; } });
  const [notifyPrefs, setNotifyPrefs] = useState(() => loadJson('s3ntinel.notifyPrefs', { telegram: true, briefing: true }));
  const [risks, setRisks] = useState(null);
  const [savingRisk, setSavingRisk] = useState(false);
  const [savedPresets, setSavedPresets] = useState(() => loadJson('s3ntinel.riskPresets', []));
  const [feed, setFeed] = useState({ phase: 'idle', data: null, error: null });
  const [season, setSeason] = useState({ phase: 'idle', data: null, error: null, busy: false });
  /* Engine access token (F1): pasted once, kept in this browser's
     localStorage only, tested against the engine on save. The full
     value is never kept in state after saving — only a masked hint. */
  const [tokenInput, setTokenInput] = useState('');
  const [tokenBusy, setTokenBusy] = useState(false);
  const [tokenMsg, setTokenMsg] = useState(null); // { ok: bool, text }
  const [tokenEpoch, setTokenEpoch] = useState(0); // bump to re-read stored token

  async function saveToken() {
    if (!tokenInput.trim()) {
      setTokenMsg({ ok: false, text: 'Nothing to save — paste the token first. (Your saved device token is untouched.)' });
      return;
    }
    const clean = setStoredApiToken(tokenInput);
    setTokenInput('');
    setTokenEpoch((n) => n + 1);
    setTokenBusy(true);
    try {
      await api.systemHealth();
      setTokenMsg({ ok: true, text: 'Connected — the engine accepted this token.' });
      refreshAll();
    } catch (e) {
      setTokenMsg({ ok: false, text: `Saved on this device, but the test failed: ${errText(e, 'engine unreachable or token refused.')} Fix the token or clear it below.` });
    } finally {
      setTokenBusy(false);
    }
  }

  function clearToken() {
    clearStoredApiToken();
    setTokenInput('');
    setTokenEpoch((n) => n + 1);
    setTokenMsg({ ok: true, text: 'Device token cleared. ' + (apiTokenSource() === 'build' ? 'Falling back to the build-provided token.' : 'No token is being sent now.') });
    refreshAll();
  }

  const loadSeason = async () => {
    try {
      const data = await api.seasonStatus();
      setSeason((s) => ({ ...s, phase: 'done', data, error: null }));
    } catch (e) {
      setSeason((s) => ({ ...s, phase: 'error', data: null, error: errText(e, 'Season status failed.') }));
    }
  };

  useEffect(() => { loadSeason(); }, []);

  const seasonAction = async (which) => {
    setSeason((s) => ({ ...s, busy: true, error: null }));
    try {
      if (which === 'start') await api.seasonStart(); else await api.seasonEnd();
      notify?.(which === 'start' ? 'Training Season started — $1,000 virtual sleeve.' : 'Season ended — verdicts frozen from the journal.');
      await loadSeason();
    } catch (e) {
      setSeason((s) => ({ ...s, error: errText(e, 'Season action failed.') }));
    } finally {
      setSeason((s) => ({ ...s, busy: false }));
    }
  };

  const profile = U.riskProfile;
  useEffect(() => {
    if (profile && risks == null) {
      setRisks({
        risk_per_trade_pct: profile.risk_per_trade_pct,
        max_system_exposure_pct: profile.max_system_exposure_pct,
        max_daily_loss_pct: profile.max_daily_loss_pct,
        max_open_positions: profile.max_open_positions,
      });
    }
  }, [profile, risks]);

  useEffect(() => { try { localStorage.setItem('s3ntinel.riskPresets', JSON.stringify(savedPresets)); } catch { /* ignore */ } }, [savedPresets]);

  async function runFeedCheck() {
    setFeed(f => ({ ...f, phase: 'loading', error: null }));
    try {
      const data = await api.feedCheck();
      setFeed({ phase: 'done', data, error: null });
    } catch (e) {
      setFeed({ phase: 'error', data: null, error: errText(e, 'Feed check failed.') });
    }
  }

  useEffect(() => { runFeedCheck(); /* auto-load once; engine caches 2 min */ }, []);

  const types = U.enabledTypes || {};
  const spotOn = types.spot !== false;
  const memeOn = types.meme !== false;
  const health = U.health || {};
  const tick = health.majors_tick || {};
  const listing = health.listing_watch || {};
  const presence = health.env_presence || {};

  const activePreset = risks ? (Object.entries(PRESETS).find(([, v]) =>
    v.risk_per_trade_pct === risks.risk_per_trade_pct &&
    v.max_system_exposure_pct === risks.max_system_exposure_pct &&
    v.max_daily_loss_pct === risks.max_daily_loss_pct &&
    v.max_open_positions === risks.max_open_positions)?.[0] || 'Custom') : '—';
  const set = k => v => setRisks(r => ({ ...r, [k]: v }));

  async function saveRisks() {
    if (!risks) return;
    setSavingRisk(true);
    try {
      await api.riskUpdate(risks);
      notify('Risk guardrails saved on the engine.');
      refreshAll();
    } catch (e) {
      notify(`Engine refused risk update: ${errText(e)}`);
    } finally {
      setSavingRisk(false);
    }
  }

  function changeStake(v) {
    const clamped = clampStake(v);
    setStake(clamped);
    try { localStorage.setItem('s3ntinel.memeStake', String(clamped)); } catch { /* ignore */ }
  }

  function changeNotifyPref(k) {
    setNotifyPrefs(p => {
      const next = { ...p, [k]: !p[k] };
      try { localStorage.setItem('s3ntinel.notifyPrefs', JSON.stringify(next)); } catch { /* ignore */ }
      return next;
    });
  }

  const presenceRows = [
    ['Database (Neon)', presence.database_url],
    ['AI provider key', presence.llm_api_key],
    ['Telegram alerts', presence.telegram],
    ['Listing watcher switch', presence.listing_watch_enabled],
    ['Engine API token (server-side)', presence.api_token_configured],
  ];

  // Re-read on tokenEpoch bumps (save/clear) so the status chip and
  // masked hint always reflect storage, never the (cleared) input.
  const deviceToken = tokenEpoch >= 0 ? storedApiToken() : '';
  const tokenSource = deviceToken ? 'device' : apiTokenSource();

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-start gap-3">
        <div>
          <h1 className="text-xl font-extrabold text-white">Settings</h1>
          <p className="text-sm text-slate-400 mt-0.5">Everything you can configure, in one place.</p>
        </div>
        <button onClick={onReplayTour} className="ml-auto min-h-[44px] px-3.5 rounded-xl bg-slate-800 border border-slate-700 text-xs font-bold text-slate-200 inline-flex items-center gap-1.5">
          <Sparkles className="w-4 h-4 text-violet-300" /> Replay mode intro
        </button>
      </div>

      {!online && (
        <p className="text-xs font-bold text-rose-300 rounded-xl border border-rose-800 bg-rose-950/30 px-3 py-2.5" role="alert">
          Engine unreachable — changes are paused. The values below are the last ones the engine reported.
        </p>
      )}

      <section className={card} aria-label="Engine access token">
        <h2 className={title}><KeyRound className="w-4 h-4 inline-block mr-1.5 -mt-0.5 text-cyan-300" /> Engine access token</h2>
        <p className="text-xs text-slate-500 mt-1 leading-relaxed">
          The engine requires a shared secret on every request (F1). Paste the exact value of the
          engine's <code>S3NTINEL_API_TOKEN</code> env var (Render dashboard → your service → Environment).
          It's stored only in this browser's localStorage on this device — never sent anywhere except
          as a header to your engine — and tested immediately. Rotating the token later means pasting
          the new value here; no redeploy.
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <span className={`${chip} ${deviceToken ? 'border-emerald-700 text-emerald-300' : tokenSource === 'build' ? 'border-amber-700 text-amber-300' : 'border-rose-800 text-rose-300'}`}>
            {deviceToken
              ? `Saved on this device · ••••${deviceToken.slice(-4)}`
              : tokenSource === 'build'
                ? 'Build-provided token in use (legacy)'
                : 'No token on this device'}
          </span>
          <span className="text-[11px] text-slate-500">
            Engine expects a token: {presence.api_token_configured ? <b className="text-emerald-300">yes — token required</b> : <b className="text-slate-300">unknown/unset</b>}
          </span>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <input
            type="password"
            value={tokenInput}
            onChange={(e) => setTokenInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') saveToken(); }}
            placeholder="Paste engine API token"
            autoComplete="off"
            aria-label="Engine API token"
            className="flex-1 min-w-[220px] rounded-xl bg-slate-950 border border-slate-700 px-3.5 min-h-[48px] text-sm num text-white outline-none focus:border-cyan-500"
          />
          <button type="button" onClick={saveToken} disabled={tokenBusy || !tokenInput.trim()}
            className="min-h-[48px] px-5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-sm font-extrabold disabled:opacity-50 disabled:cursor-not-allowed">
            {tokenBusy ? 'Testing…' : 'Save & test'}
          </button>
          {deviceToken && (
            <button type="button" onClick={clearToken} disabled={tokenBusy}
              className={`${btnGhost} min-h-[48px] disabled:opacity-50`}>
              Clear device token
            </button>
          )}
        </div>
        {tokenMsg && (
          <p role={tokenMsg.ok ? 'status' : 'alert'}
            className={`mt-2.5 text-xs leading-relaxed rounded-xl border px-3 py-2.5 ${tokenMsg.ok ? 'border-emerald-800 bg-emerald-950/40 text-emerald-200' : 'border-rose-800 bg-rose-950/40 text-rose-200'}`}>
            {tokenMsg.text}
          </p>
        )}
        <p className="mt-2 text-[11px] text-slate-600 leading-relaxed">
          Honest edges: anyone with access to this unlocked browser/device can read the stored token —
          treat the device like any other credential holder. The legacy build-time token (Vercel env)
          still works as a fallback when no device token is saved; once every device has its own,
          the Vercel env var can be removed so the secret no longer ships in public JS.
        </p>
      </section>

      <section className={card}>
        <h2 className={title}>\uD83C\uDF31 Training Season</h2>
        <p className="text-xs text-slate-500 mt-1 leading-relaxed">
          A 30-day evidence run on a separate $1,000 virtual sleeve (your trading wallet is untouched).
          Majors run Autonomous inside the sleeve, listings auto-run, and memes auto-fire as tagged
          <code> season-evidence</code> — never counted toward the human-approved meme gate. Season trades
          send no per-trade alerts; this card is the digest. Ending the season freezes Day-30 verdicts
          (expectancy · trades · verdict per strategy) from the journal.
        </p>
        {season.phase === 'error' && <p className="text-xs font-bold text-rose-300 mt-2" role="alert">{season.error}</p>}
        {season.data && season.data.available === false && (
          <p className="text-xs text-slate-400 mt-2">Season data unavailable ({season.data.error_type || 'unknown error'}).</p>
        )}
        {season.data?.season && (() => {
          const s = season.data.season;
          const d = season.data.digest || {};
          const fmt = (v) => (v == null ? '—' : `$${Number(v).toFixed(2)}`);
          return (
            <div className="mt-3">
              <dl className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 space-y-1.5 text-xs">
                {[
                  ['Status', s.active ? `Active — Day ${s.day ?? '—'} of ${s.season_length_days} (${s.days_remaining ?? '—'} left)` : (s.ended_at ? 'Ended — verdicts frozen below' : 'Not started')],
                  ['Sleeve equity (virtual)', fmt(d.sleeve_equity_usd)],
                  ['Season P&L', fmt(d.season_pnl_usd)],
                  ['Closed trades / expectancy', `${d.closed_trades ?? '—'} · ${fmt(d.expectancy_usd)}`],
                  ['Per strategy', Object.entries(d.by_strategy || {}).map(([k, v]) => `${k}: ${v}`).join(' · ') || '—'],
                ].map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-3">
                    <dt className="text-slate-500 shrink-0">{k}</dt>
                    <dd className="font-bold text-slate-200 num text-right">{v}</dd>
                  </div>
                ))}
              </dl>
              {s.verdicts?.strategies && (
                <dl className="mt-2 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 space-y-1.5 text-xs">
                  {Object.entries(s.verdicts.strategies).map(([name, v]) => (
                    <div key={name} className="flex justify-between gap-3">
                      <dt className="text-slate-500 shrink-0">{name}</dt>
                      <dd className="font-bold text-slate-200 num text-right">{v.trades} trades · {fmt(v.expectancy_usd)} · <b>{String(v.verdict).replaceAll('_', ' ')}</b></dd>
                    </div>
                  ))}
                </dl>
              )}
              <div className="mt-3 flex gap-2">
                {!s.active && (
                  <button type="button" className={btnGhost} disabled={!online || season.busy} onClick={() => seasonAction('start')}>
                    {season.busy ? 'Working…' : 'Start Training Season'}
                  </button>
                )}
                {s.active && (
                  <button type="button" className={btnGhost} disabled={!online || season.busy} onClick={() => seasonAction('end')}>
                    {season.busy ? 'Working…' : 'End season + freeze verdicts'}
                  </button>
                )}
                <button type="button" className={btnGhost} disabled={season.busy} onClick={loadSeason}>Refresh</button>
              </div>
            </div>
          );
        })()}
      </section>

      <section className={card}>
        <h2 className={title}>Operating mode</h2>
        <p className="text-xs text-slate-500 mt-1 leading-relaxed">This changes your home screen instantly. Meme trades ask for your approval first — except inside the hard limits in Autonomous mode, and automatically as tagged evidence during a Training Season. The engine validates and records every change.</p>
        <div className="mt-4 grid gap-3 md:grid-cols-3" role="radiogroup" aria-label="Operating mode">
          {Object.entries(MODES_UI).map(([id, m]) => {
            const Icon = m.icon;
            const active = mode === id;
            return (
              <button key={id} role="radio" aria-checked={active} disabled={!online} onClick={() => setModeRequest(id)}
                className={`text-left rounded-2xl border p-4 min-h-[44px] transition-colors disabled:opacity-50 ${active ? 'border-cyan-400 bg-cyan-500/10 ring-1 ring-cyan-400/50' : 'border-slate-700 bg-slate-950/70 hover:border-slate-500'}`}>
                <p className="flex items-center gap-2 font-extrabold text-white">
                  <Icon className={`w-5 h-5 ${m.accent}`} />{m.label}
                  {id === 'copilot' && <span className={`${chip} bg-slate-800 text-slate-300 border-slate-700 ml-auto`}>Default</span>}
                  {active && <Check className="w-4 h-4 text-cyan-300 ml-auto" />}
                </p>
                <p className="mt-1.5 text-xs text-slate-400 leading-relaxed">{m.desc}</p>
              </button>
            );
          })}
        </div>
        <button onClick={goHome} className={`${btnGhost} mt-4`}>
          Go to {MODES_UI[mode]?.label || 'Co-Pilot'} home <ArrowUpRight className="w-4 h-4" />
        </button>
      </section>

      <div className="grid gap-5 lg:grid-cols-2">
        <section className={card}>
          <h2 className={title}>Trading types</h2>
          <div className="mt-3 space-y-2">
            <div className="flex items-center gap-3 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-3">
              <TrendingUp className="w-4 h-4 text-cyan-300 shrink-0" />
              <div><p className="text-sm font-bold text-white">Spot majors</p><p className="text-xs text-slate-500">BTC / ETH / SOL suggestions</p></div>
              <span className="ml-auto"><Toggle on={spotOn} disabled={!online} label="Spot majors" onClick={() => toggleTypesRequest({ spot: !spotOn, meme: memeOn })} /></span>
            </div>
            <div className="flex items-center gap-3 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-3">
              <Flame className="w-4 h-4 text-rose-300 shrink-0" />
              <div><p className="text-sm font-bold text-white">Meme scanner</p><p className="text-xs text-slate-500">Always asks before any buy</p></div>
              <span className="ml-auto"><Toggle on={memeOn} disabled={!online} label="Meme scanner" onClick={() => toggleTypesRequest({ spot: spotOn, meme: !memeOn })} /></span>
            </div>
            <div className="flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-3">
              <TrendingUp className="w-4 h-4 text-violet-300 shrink-0" />
              <div className="min-w-0"><p className="text-sm font-bold text-white">Futures paper</p><p className="text-xs text-slate-500">Panels + simulator are live (venues, funding, liquidations, evidence). Governed futures execution stays locked — paper only.</p></div>
              <span className="ml-auto flex items-center gap-2">
                <button type="button" className={btnGhost} onClick={() => go?.('futures')}>Open panels</button>
                <Toggle on={false} disabled label="Futures governed execution (locked)" />
              </span>
            </div>
          </div>

          <label className="block mt-5">
            <span className="text-sm font-bold text-slate-200">Default meme stake (max $10)</span>
            <span className="mt-1.5 flex items-center gap-2 rounded-xl bg-slate-950 border border-slate-700 px-3 min-h-[48px] max-w-[220px]">
              <span className="text-slate-400 font-bold">$</span>
              <input type="number" min="1" max="10" value={stake} onChange={e => changeStake(e.target.value)}
                className="bg-transparent flex-1 min-w-0 outline-none text-sm num font-bold text-white" aria-label="Default meme stake in dollars, maximum 10" />
              <span className="text-[11px] text-slate-500">USD</span>
            </span>
            <span className="text-[11px] text-slate-500">Saved on this device and prefilled in the meme approve flow. $10 is also the server's micro-risk ceiling — larger values are clamped, never silently filled at a different size.</span>
          </label>
        </section>

        <section className={card}>
          <h2 className={title}>Risk guardrails</h2>
          {risks == null ? (
            <p className="mt-3 text-xs text-slate-500 inline-flex items-center gap-2"><RefreshCw className="w-4 h-4 animate-spin text-cyan-300" /> Loading engine risk profile…</p>
          ) : (
            <>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <span className="text-xs text-slate-400 font-bold">Preset:</span>
                {Object.keys(PRESETS).map(name => (
                  <button key={name} onClick={() => { setRisks(PRESETS[name]); notify(`${name} preset loaded — tap Save to apply.`); }} aria-pressed={activePreset === name}
                    className={`min-h-[40px] px-3.5 rounded-full text-xs font-extrabold border ${activePreset === name ? 'bg-cyan-500 text-slate-950 border-cyan-400' : 'bg-slate-800 text-slate-300 border-slate-700'}`}>{name}</button>
                ))}
                <span className="text-[11px] text-slate-500">now: <b className="text-slate-200">{activePreset}</b></span>
                <button onClick={() => { setSavedPresets(prev => [...prev.slice(-2), { name: `My preset ${prev.length + 1}`, values: { ...risks } }]); notify('Preset saved on this device.'); }}
                  className="min-h-[40px] px-3 rounded-full text-[11px] font-bold border border-dashed border-slate-600 text-slate-300 hover:border-cyan-400">+ Save current sliders</button>
                {savedPresets.map((sp, i) => (
                  <span key={i} className="inline-flex items-center gap-1 rounded-full bg-slate-800 border border-slate-600 pl-3 pr-1 py-1 text-[11px] font-bold text-slate-200">
                    <button onClick={() => setRisks(sp.values)} aria-label={`Apply ${sp.name}`}>{sp.name}</button>
                    <button onClick={() => setSavedPresets(prev => prev.filter((_, j) => j !== i))} aria-label={`Remove ${sp.name}`}
                      className="min-h-[28px] min-w-[28px] rounded-full inline-flex items-center justify-center text-slate-400 hover:text-rose-300"><X className="w-3 h-3" /></button>
                  </span>
                ))}
              </div>
              <div className="mt-4 space-y-4">
                <RiskSlider label="Risk per trade" value={risks.risk_per_trade_pct} setValue={set('risk_per_trade_pct')} min={0.25} max={5} step={0.25} format={v => `${Number(v).toFixed(2).replace(/0$/, '')}%`} hint="Allowed range 0.25% – 5% · default 1%" />
                <RiskSlider label="Max exposure" value={risks.max_system_exposure_pct} setValue={set('max_system_exposure_pct')} min={10} max={50} step={1} format={v => `${v}%`} hint="Allowed range 10% – 50% · default 20%" />
                <RiskSlider label="Daily safety limit" value={risks.max_daily_loss_pct} setValue={set('max_daily_loss_pct')} min={1.5} max={10} step={0.5} format={v => `${Number(v).toFixed(1)}%`} hint="Trading pauses for the day past this loss. Range 1.5% – 10%" />
                <RiskSlider label="Max open trades" value={risks.max_open_positions} setValue={set('max_open_positions')} min={1} max={5} step={1} format={v => `${v}`} hint="Range 1 – 5" />
              </div>
              <button onClick={saveRisks} disabled={!online || savingRisk}
                className="mt-4 min-h-[48px] px-5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-sm font-extrabold inline-flex items-center gap-2 disabled:opacity-50">
                {savingRisk ? 'Saving…' : 'Save risk guardrails'}
              </button>
            </>
          )}
          <p className="mt-3 text-[11px] text-slate-500 leading-relaxed">The server enforces hard ceilings — the app can never widen them, and UI hiding is never the security mechanism.</p>

          <h2 className={`${title} mt-6`}>Notifications</h2>
          <div className="mt-2 space-y-2">
            {[['telegram', 'Telegram alerts', 'Suggestions, fills and safety warnings'], ['briefing', 'Morning briefing', 'One summary at 08:00 UTC — routine checks stay silent']].map(([k, name, note]) => (
              <div key={k} className="flex items-center gap-3 rounded-xl border border-slate-800 bg-slate-950/70 px-3 py-3">
                <div><p className="text-sm font-bold text-white">{name}</p><p className="text-xs text-slate-500">{note}</p></div>
                <span className="ml-auto"><Toggle on={!!notifyPrefs[k]} label={name} onClick={() => { changeNotifyPref(k); notify(`${name} preference saved on this device.`); }} /></span>
              </div>
            ))}
          </div>
          <p className="mt-2 text-[11px] text-slate-600 leading-relaxed">Device preferences for honesty's sake: the engine’s Telegram delivery itself is configured on the server (see Technical details). There is intentionally no switch here to flip server delivery.</p>
        </section>
      </div>

      <section className="rounded-3xl border border-slate-800 bg-slate-950/50 p-5 sm:p-6">
        <h2 className="text-sm font-extrabold text-slate-300 tracking-wide flex items-center gap-2"><Database className="w-4 h-4 text-slate-500" /> Technical details</h2>
        <p className="text-xs text-slate-500 mt-1">Everything about servers, schedules and data feeds lives here so the rest of the app can stay in plain words.</p>
        <div className="grid gap-5 lg:grid-cols-2 mt-4">
          <div>
            <h3 className="text-xs font-extrabold uppercase tracking-widest text-slate-500">Connection & reliability</h3>
            <dl className="mt-2 space-y-2 text-sm">
              {[
                ['Build', 'S3ntinel UI-5 · paper rehearsal build — every figure comes straight from the engine', 'text-slate-200'],
                ['App ↔ engine', online ? 'Connected' : 'Unreachable — showing last-known', online ? 'text-emerald-300' : 'text-rose-300'],
                ['Paper/live ceiling', U.simulated ? 'Paper only (simulated) — live locked in this build' : `Mode: ${U.execution_mode || '—'}`, 'text-amber-300'],
                ['Kill switch', U.kill_switch ? 'ON — new entries paused (resume from the header banner)' : 'Off — engine armed', U.kill_switch ? 'text-rose-300' : 'text-emerald-300'],
                ['Majors market check', tick.last_success_at ? `Last ok ${ago(tick.last_success_at)} · every ${tick.interval_seconds ? `${Math.round(tick.interval_seconds / 60)} min` : '—'}` : (U.loaded ? 'No successful check recorded yet' : 'Loading…'), 'text-slate-200'],
                ['Check errors', tick.consecutive_errors ? `${tick.consecutive_errors} in a row (${tick.last_error_type || 'unknown'})` : tick.last_success_at ? 'None recent' : '—', tick.consecutive_errors ? 'text-rose-300' : 'text-slate-200'],
                ['Meme scanner', 'Hosted on the engine (25s cycle when running)', 'text-slate-200'],
                ['Listing watcher', listing.enabled ? `Watching ${(listing.venues || []).join(', ') || 'venues'} every ${listing.poll_interval_seconds || '—'}s` : 'Off — switched on at the server (Render environment), not from this app', listing.enabled ? 'text-emerald-300' : 'text-amber-300'],
              ].map(([k, v, cls]) => (
                <div key={k} className="flex flex-col gap-0.5 sm:flex-row sm:gap-3 rounded-xl bg-slate-900/80 border border-slate-800 px-3 py-2.5">
                  <dt className="text-slate-400 sm:shrink-0 sm:w-36">{k}</dt>
                  <dd className={`font-bold ${cls} leading-relaxed`}>{v}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-2 text-[11px] text-slate-600 leading-relaxed">
              Technically: the resident daemon on Render is primary; the GitHub runner is a health-gated fallback that stands down while Render is fresh and alerts once per 6-hour episode if it ever takes over. Meme/listing workers are Render-resident.
            </p>
            <h3 className="text-xs font-extrabold uppercase tracking-widest text-slate-500 mt-5">Configuration</h3>
            <div className="mt-2 space-y-1.5 text-sm">
              {presenceRows.map(([k, v]) => (
                <p key={k} className="flex items-center gap-2 text-slate-300">
                  {v ? <Check className="w-4 h-4 text-emerald-300" /> : <X className="w-4 h-4 text-slate-500" />}
                  {k}<span className={`ml-auto text-xs font-bold ${v ? 'text-emerald-300' : 'text-slate-500'}`}>{U.loaded ? (v ? 'Set' : 'Not set') : '—'}</span>
                </p>
              ))}
            </div>
            <p className="mt-2 text-[11px] text-slate-600">Present/not-set only — secret values never appear in the app.</p>
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-xs font-extrabold uppercase tracking-widest text-slate-500">Data sources</h3>
              <button onClick={runFeedCheck} disabled={feed.phase === 'loading'}
                className="ml-auto min-h-[36px] px-3 rounded-full bg-slate-800 border border-slate-700 text-[11px] font-bold text-slate-200 inline-flex items-center gap-1.5 disabled:opacity-50">
                <RefreshCw className={`w-3.5 h-3.5 ${feed.phase === 'loading' ? 'animate-spin' : ''}`} /> Run feed check now
              </button>
            </div>
            {feed.phase === 'idle' && <p className="mt-2 text-xs text-slate-500">Not run yet this session.</p>}
            {feed.phase === 'loading' && <p className="mt-2 text-xs text-slate-400 inline-flex items-center gap-2"><RefreshCw className="w-4 h-4 animate-spin text-cyan-300" /> Probing every feed (can take a minute on a cold engine)…</p>}
            {feed.phase === 'error' && <div className="mt-2"><ErrorNote titleText="Feed check failed." body={feed.error} onRetry={runFeedCheck} /></div>}
            {feed.phase === 'done' && feed.data && (
              <>
                <p className="mt-2 text-xs font-bold text-slate-300">
                  {feed.data.ok_count} of {feed.data.total} healthy
                  <span className="text-slate-500 font-normal"> · checked {ago(feed.data.checked_at)} (engine caches 2 min)</span>
                </p>
                <div className="mt-2 space-y-1.5 max-h-[380px] overflow-y-auto pr-1">
                  {(feed.data.probes || []).map(p => (
                    <p key={p.name} className="flex items-center gap-2 rounded-xl bg-slate-900/80 border border-slate-800 px-3 py-2 text-xs">
                      <span className={`w-2 h-2 rounded-full shrink-0 ${p.ok ? 'bg-emerald-400' : 'bg-rose-400'}`} />
                      <span className="text-slate-200 font-semibold truncate">{p.name}</span>
                      <span className={`ml-auto shrink-0 font-bold ${p.ok ? 'text-emerald-300' : 'text-rose-300'}`}>{p.ok ? 'Healthy' : 'Down'}</span>
                    </p>
                  ))}
                </div>
                {(feed.data.probes || []).filter(p => !p.ok).slice(0, 3).map(p => (
                  <p key={`e-${p.name}`} className="mt-1 text-[11px] text-rose-300/80 break-words num">{p.name}: {p.error}</p>
                ))}
              </>
            )}
            <p className="mt-2 text-[11px] text-slate-600 leading-relaxed">Verified on demand here; the scheduled twice-daily probe writes docs/FEED_HEALTH.md in the repo.</p>
          </div>
        </div>
      </section>
      <section className={card}>
        <h2 className={title}>Handbook &amp; docs</h2>
        <p className="mt-1 text-xs text-slate-400 leading-relaxed">
          The long-form principles and plans behind this cockpit, on GitHub. The in-app <span className="text-slate-200 font-bold">?</span> help stays the short version.
        </p>
        <div className="mt-3 space-y-2">
            <a key={'docs/USER_INTENT.md'} href={`https://github.com/odwumawura/S3ntinel/blob/main/docs/USER_INTENT.md`} target="_blank" rel="noreferrer"
              className="flex items-center gap-2 rounded-xl bg-slate-950/70 border border-slate-800 px-3.5 py-3 text-sm font-bold text-slate-200 hover:border-cyan-500 min-h-[48px]">
              User intent &amp; principles
              <ArrowUpRight className="w-4 h-4 ml-auto text-slate-500 shrink-0" />
            </a>
            <a key={'docs/MILESTONE_PLAN.md'} href={`https://github.com/odwumawura/S3ntinel/blob/main/docs/MILESTONE_PLAN.md`} target="_blank" rel="noreferrer"
              className="flex items-center gap-2 rounded-xl bg-slate-950/70 border border-slate-800 px-3.5 py-3 text-sm font-bold text-slate-200 hover:border-cyan-500 min-h-[48px]">
              Milestone plan
              <ArrowUpRight className="w-4 h-4 ml-auto text-slate-500 shrink-0" />
            </a>
            <a key={'docs/UI_REDESIGN_SPEC.md'} href={`https://github.com/odwumawura/S3ntinel/blob/main/docs/UI_REDESIGN_SPEC.md`} target="_blank" rel="noreferrer"
              className="flex items-center gap-2 rounded-xl bg-slate-950/70 border border-slate-800 px-3.5 py-3 text-sm font-bold text-slate-200 hover:border-cyan-500 min-h-[48px]">
              UI redesign spec
              <ArrowUpRight className="w-4 h-4 ml-auto text-slate-500 shrink-0" />
            </a>
            <a key={'docs/FEED_HEALTH.md'} href={`https://github.com/odwumawura/S3ntinel/blob/main/docs/FEED_HEALTH.md`} target="_blank" rel="noreferrer"
              className="flex items-center gap-2 rounded-xl bg-slate-950/70 border border-slate-800 px-3.5 py-3 text-sm font-bold text-slate-200 hover:border-cyan-500 min-h-[48px]">
              Feed health log
              <ArrowUpRight className="w-4 h-4 ml-auto text-slate-500 shrink-0" />
            </a>
        </div>
      </section>

    </div>
  );
}
