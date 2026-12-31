import React, { lazy, Suspense, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  Bell, Bot, Check, ChevronRight, Command, FlaskConical, Flame, Gauge, LayoutDashboard,
  MoreHorizontal, PauseCircle, Radar, RefreshCw, ScrollText, Settings as GearIcon, Shield, ShieldAlert,
  Siren, Sparkles, Star, TrendingUp, UserCheck, Wallet, WifiOff, X,
} from 'lucide-react';
import { api, errText } from './api';
import { cap, money, num } from './utils/format';
import { CHART } from './utils/tokens';
const AutoChat = lazy(() => import('./components/Chat')); // autonomous mode only
import CopilotHome from './pages/Copilot';
/* UI-3 perf: non-default views load on first navigation (Copilot stays
   eager — it is the default home). Chunk sizes in the PR description. */
const ExpertHome = lazy(() => import('./pages/Expert'));
const MemesPage = lazy(() => import('./pages/Memes'));
const ListingPage = lazy(() => import('./pages/Listing'));
const JournalPage = lazy(() => import('./pages/Journal'));
const WatchlistPage = lazy(() => import('./pages/Watchlist'));
const SettingsPage = lazy(() => import('./pages/Settings'));
const ResearchPage = lazy(() => import('./pages/Research'));
const FuturesPage = lazy(() => import('./pages/Futures'));
import { chip } from './components/ui';

const MODE_META = {
  autonomous: { label: 'Autonomous', icon: Bot, accent: 'text-violet-300', desc: 'Chat with S3ntinel — it explains what it’s doing and asks only when it must. Acts within your risk rules.' },
  copilot: { label: 'Co-Pilot', icon: UserCheck, accent: 'text-emerald-300', desc: 'You approve every trade. Charts + rationale + one-tap decisions. The recommended default.' },
  expert: { label: 'Expert', icon: Gauge, accent: 'text-cyan-300', desc: 'Full cockpit: candlesticks, market radar, manual paper entry, calculators, journal tail.' },
};
const MODE_IDS = Object.keys(MODE_META);
const PAIR_NAMES = { BTCUSDT: 'Bitcoin', ETHUSDT: 'Ethereum', SOLUSDT: 'Solana' };

function loadPrefs(key, fallback) {
  try { return { ...fallback, ...(JSON.parse(localStorage.getItem(key) || '{}')) }; } catch { return fallback; }
}

function Palette({ open, onClose, commands }) {
  const [q, setQ] = useState('');
  const [idx, setIdx] = useState(0);
  useEffect(() => { if (open) { setQ(''); setIdx(0); } }, [open]);
  if (!open) return null;
  const list = commands.filter(c => c.label.toLowerCase().includes(q.toLowerCase()));
  const run = c => { c.action?.(); onClose(); };
  return (
    <div className="fixed inset-0 z-50 bg-black/65 backdrop-blur-sm px-4" onClick={onClose} role="dialog" aria-modal="true" aria-label="Quick actions">
      <div className="mx-auto mt-[10vh] max-w-lg rounded-3xl border border-slate-700 bg-panel shadow-2xl overflow-hidden" onClick={e => e.stopPropagation()}>
        <div className="flex items-center gap-2.5 px-4 border-b border-slate-800">
          <Command className="w-5 h-5 text-cyan-300 shrink-0" />
          <input autoFocus value={q} onChange={e => { setQ(e.target.value); setIdx(0); }} placeholder="Jump to a page, switch mode, star ETH…"
            aria-label="Quick action search"
            className="flex-1 min-w-0 min-h-[54px] bg-transparent outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 rounded-lg text-sm text-white placeholder:text-slate-500"
            onKeyDown={e => {
              if (e.key === 'ArrowDown') { e.preventDefault(); setIdx(i => Math.min(list.length - 1, i + 1)); }
              if (e.key === 'ArrowUp') { e.preventDefault(); setIdx(i => Math.max(0, i - 1)); }
              if (e.key === 'Enter' && list[idx]) run(list[idx]);
              if (e.key === 'Escape') onClose();
            }} />
          <kbd className="text-[10px] font-bold text-slate-500 border border-slate-700 rounded px-1.5 py-0.5">ESC</kbd>
        </div>
        <div className="max-h-[46vh] overflow-y-auto p-2">
          {list.length === 0 && <p className="px-3 py-6 text-center text-sm text-slate-500">No matches — try “memes”, “expert” or “star”.</p>}
          {list.map((c, i) => {
            const Icon = c.icon;
            return (
              <button key={c.label} onMouseEnter={() => setIdx(i)} onClick={() => run(c)}
                className={`w-full min-h-[48px] rounded-xl px-3 flex items-center gap-3 text-left text-sm ${i === idx ? 'bg-slate-800 text-white' : 'text-slate-300'}`}>
                <Icon className="w-[18px] h-[18px] text-cyan-300 shrink-0" />
                <span className="font-bold">{c.label}</span>
                {c.hint && <span className="ml-auto text-[11px] text-slate-500">{c.hint}</span>}
              </button>
            );
          })}
        </div>
        <p className="px-4 py-2.5 border-t border-slate-800 text-[11px] text-slate-500">↑↓ navigate · ↵ select · ESC close · desktop shortcut <b className="text-slate-300">⌘K / Ctrl+K</b></p>
      </div>
    </div>
  );
}

function Onboarding({ open, initial, onDone }) {
  const [sel, setSel] = useState(initial);
  useEffect(() => { if (open) setSel(initial); }, [open, initial]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label="Choose how to trade">
      <div className="w-full max-w-2xl rounded-3xl border border-slate-700 bg-panel p-5 sm:p-7 shadow-2xl max-h-[92dvh] overflow-y-auto">
        <p className="text-[11px] font-extrabold tracking-widest uppercase text-cyan-300">Welcome to S3ntinel</p>
        <h2 className="mt-1 text-xl sm:text-2xl font-extrabold text-white">How do you want to trade?</h2>
        <p className="mt-1 text-sm text-slate-400">Pick a style — you can switch any time in Settings. Everything is paper rehearsal in this build; live trading is locked.</p>
        <div className="mt-5 grid gap-3 sm:grid-cols-3">
          {Object.entries(MODE_META).map(([id, m]) => {
            const Icon = m.icon; const active = sel === id;
            return (
              <button key={id} onClick={() => setSel(id)} aria-pressed={active}
                className={`text-left rounded-2xl border p-3.5 ${active ? 'border-cyan-400 bg-cyan-500/10 ring-1 ring-cyan-400/50' : 'border-slate-700 bg-slate-950/70 hover:border-slate-500'}`}>
                <p className="flex items-center gap-2 font-extrabold text-white text-sm"><Icon className={`w-4 h-4 ${m.accent}`} />{m.label}</p>
                {id === 'autonomous' && (
                  <span className="block mt-2 space-y-1.5">
                    <span className="block rounded-lg bg-slate-800 px-2 py-1 text-[10px] text-slate-300">“ETH idea worth your look ↓”</span>
                    <span className="block rounded-lg bg-violet-500/25 px-2 py-1 text-[10px] text-violet-100 ml-6">“Approve”</span>
                  </span>
                )}
                {id === 'copilot' && (
                  <span className="block mt-2">
                    <svg viewBox="0 0 120 36" className="w-full h-9" aria-hidden><polyline points="0,28 20,24 40,26 60,18 80,20 100,10 120,12" fill="none" stroke={CHART.up} strokeWidth="2.5" strokeLinejoin="round" /></svg>
                    <span className="block text-[10px] text-emerald-300 font-bold mt-1">Approve / Dismiss</span>
                  </span>
                )}
                {id === 'expert' && (
                  <span className="block mt-2 grid grid-cols-3 gap-1" aria-hidden>
                    {[0, 1, 2, 3, 4, 5].map(i => <span key={i} className={`h-4 rounded ${i % 3 === 0 ? 'bg-cyan-500/40' : 'bg-slate-800'}`} />)}
                  </span>
                )}
                <span className="block mt-2 text-[11px] leading-relaxed text-slate-400">{m.desc}</span>
              </button>
            );
          })}
        </div>
        <div className="mt-6 flex flex-col-reverse sm:flex-row gap-2 sm:justify-end">
          <button onClick={() => onDone(null)} className="min-h-[48px] rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold text-sm inline-flex items-center justify-center gap-2 px-4 border border-slate-700 sm:min-w-[140px]">Skip intro</button>
          <button onClick={() => onDone(sel)} className="min-h-[48px] rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-extrabold text-sm inline-flex items-center justify-center gap-2 px-4 sm:min-w-[180px]">Start with {MODE_META[sel].label}</button>
        </div>
        <p className="mt-3 text-[11px] text-slate-600 text-center">30 seconds now, zero guessing later. Replay anytime from Settings.</p>
      </div>
    </div>
  );
}

export default function App() {
  const [data, setData] = useState({
    loaded: false, wallet: null, cash: null, equity: null, deployed: null,
    positions: [], pending: null,
    operating_mode: 'copilot', execution_mode: null, simulated: null,
    enabledTypes: {}, riskProfile: null, watchlistSnap: [], tracked: [],
    listing: null, listingReport: null, memeGate: null,
    journal: [], journalSummary: {}, health: null,
    majors_metrics: null,
    kill_switch: false,
    alerts: [],
    memePosition: null, listingPaper: [], futuresPaper: [],
  });
  const [online, setOnline] = useState(false);
  const [firstLoadDone, setFirstLoadDone] = useState(false);
  const [page, setPage] = useState(() => {
    const v = new URLSearchParams(window.location.search).get('view');
    return ['home', 'memes', 'listing', 'journal', 'futures', 'watchlist', 'settings'].includes(v) ? v : 'home';
  });
  const [stopArmed, setStopArmed] = useState(false);
  const [panicArmed, setPanicArmed] = useState(false);
  const [panicking, setPanicking] = useState(false);
  const [now, setNow] = useState(Date.now());
  const [lastSync, setLastSync] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [toast, setToast] = useState(null);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  useEffect(() => {
    if (!moreOpen) return;
    const onKey = (e) => { if (e.key === 'Escape') setMoreOpen(false); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [moreOpen]);
  const [notifs, setNotifs] = useState({ items: [], unread: 0 });
  const [showOnboard, setShowOnboard] = useState(() => {
    try { return !localStorage.getItem('s3ntinel.onboarded'); } catch { return false; }
  });
  const [memesPrefill, setMemesPrefill] = useState(null);
  const [stars, setStars] = useState(() => loadPrefs('s3ntinel.stars', { BTCUSDT: true, ETHUSDT: true }));
  const [alerts, setAlerts] = useState(() => loadPrefs('s3ntinel.alerts', {}));
  /* Measured header height → --hdr-h, so the Autonomous chat card can
     size itself to the space actually left above the bottom nav at any
     header wrap (owner: composer pinned at the bottom, no dead space). */
  const headerRef = useRef(null);
  useLayoutEffect(() => {
    const el = headerRef.current;
    if (!el) return;
    const root = document.documentElement;
    const setVar = () => root.style.setProperty('--hdr-h', `${el.offsetHeight}px`);
    setVar();
    const ro = new ResizeObserver(setVar);
    ro.observe(el);
    return () => { ro.disconnect(); root.style.removeProperty('--hdr-h'); };
  }, []);
  /* Stars are engine-side (survive devices/refreshes); localStorage is
     only a cache + offline fallback. starsRef mirrors the latest map for
     async poll adoption; pendingStarsRef holds ids whose POST is in
     flight so a poll snapshot can't flip a just-toggled star back. */
  const starsRef = useRef(null);
  const pendingStarsRef = useRef(new Set());
  const toastTimer = useRef(null);

  const savePrefs = (key, v) => { try { localStorage.setItem(key, JSON.stringify(v)); } catch { /* ignore */ } };

  const applyStatus = useCallback((st) => {
    if (!st) return;
    /* Open meme moonbag: engine sends gated `meme_position`; fall back
       to raw active_moonbag for safety and gate on open statuses here
       too, so a CLOSED moonbag can never render as open. */
    const memeRaw = st.meme_position ?? st.active_moonbag ?? null;
    const memeOpen = (memeRaw && typeof memeRaw === 'object'
      && ['ACTIVE', 'FREE_MOONBAG'].includes(String(memeRaw.status || '').toUpperCase()))
      ? memeRaw : null;
    /* Spot paper funds (owner bugfix): wallet_balance is now at-cost
       equity incl. realized meme PnL; paper_portfolio.cash_usd is the
       money actually available after open spot stakes. Header/sidebar
       show CASH so an open $10 meme stake visibly deducts; risk
       denominators keep using equity (data.wallet). */
    const pf = (st.paper_portfolio && typeof st.paper_portfolio === 'object')
      ? st.paper_portfolio : null;
    const fin = (v) => (typeof v === 'number' && Number.isFinite(v)) ? v : null;
    setData(prev => ({
      ...prev,
      loaded: true,
      wallet: fin(st.wallet_balance) ?? prev.wallet,
      cash: fin(pf?.cash_usd) ?? prev.cash,
      equity: fin(pf?.equity_usd) ?? fin(st.wallet_balance) ?? prev.equity,
      deployed: fin(pf?.deployed_usd) ?? prev.deployed,
      positions: Array.isArray(st.active_positions) ? st.active_positions : prev.positions,
      pending: st.pending_signal || null,
      operating_mode: MODE_IDS.includes(st.operating_mode) ? st.operating_mode : prev.operating_mode,
      execution_mode: st.execution_mode || prev.execution_mode,
      simulated: typeof st.simulated === 'boolean' ? st.simulated : prev.simulated,
      enabledTypes: st.enabled_types || prev.enabledTypes,
      kill_switch: !!st.kill_switch,
      listing: st.listing_watch || prev.listing,
      majors_metrics: st.majors_tick || prev.majors_metrics,
      memePosition: memeOpen,
      listingPaper: Array.isArray(st.listing_paper_positions) ? st.listing_paper_positions : prev.listingPaper,
      futuresPaper: Array.isArray(st.futures_paper_positions) ? st.futures_paper_positions : prev.futuresPaper,
    }));
  }, []);

  const loadAll = useCallback(async () => {
    const results = await Promise.allSettled([
      api.status(),
      api.watchlistScan(),
      api.trackedTokens(),
      api.listingReport(),
      api.journal(),
      api.memeGate(),
      api.systemHealth(),
      api.riskConfig(),
      api.notifications(),
      api.alerts(),
      api.watchPrefs(),
    ]);
    const [statusR, snapR, trackedR, reportR, journalR, gateR, healthR, riskR, notifR, alertsR, prefsR] = results;
    if (statusR.status === 'fulfilled') {
      applyStatus(statusR.value);
      setOnline(true);
      setLastSync(Date.now());
    } else {
      setOnline(false);
    }
    if (snapR.status === 'fulfilled') {
      setData(prev => ({ ...prev, watchlistSnap: snapR.value.watchlist || [] }));
    }
    if (trackedR.status === 'fulfilled') {
      setData(prev => ({ ...prev, tracked: trackedR.value.tokens || [] }));
    }
    if (reportR.status === 'fulfilled') {
      setData(prev => ({ ...prev, listingReport: reportR.value }));
    }
    if (journalR.status === 'fulfilled') {
      const logs = Array.isArray(journalR.value.logs) ? [...journalR.value.logs].reverse() : [];
      setData(prev => ({ ...prev, journal: logs, journalSummary: journalR.value.summary || {} }));
    }
    if (gateR.status === 'fulfilled') {
      setData(prev => ({ ...prev, memeGate: gateR.value }));
    }
    if (healthR.status === 'fulfilled') {
      setData(prev => ({ ...prev, health: healthR.value }));
    }
    if (riskR.status === 'fulfilled') {
      setData(prev => ({ ...prev, riskProfile: riskR.value }));
    }
    if (notifR.status === 'fulfilled') {
      setNotifs({ items: notifR.value.notifications || [], unread: notifR.value.unread_count || 0 });
    }
    if (alertsR.status === 'fulfilled') {
      setData(prev => ({ ...prev, alerts: alertsR.value.alerts || [] }));
    }
    if (prefsR.status === 'fulfilled') {
      let serverStars = prefsR.value?.stars;
      if (serverStars && typeof serverStars === 'object' && !Array.isArray(serverStars)) {
        /* One-time per-device migration: stars set on this device before
           they lived engine-side are pushed up once. Union of trues only
           — migration never unstars anything another device starred. */
        try {
          if (!localStorage.getItem('s3ntinel.stars.migrated_v1')) {
            const localStars = loadPrefs('s3ntinel.stars', {});
            const missing = Object.keys(localStars)
              .filter(k => localStars[k] === true && serverStars[k] !== true);
            if (missing.length === 0) {
              localStorage.setItem('s3ntinel.stars.migrated_v1', '1');
            } else {
              serverStars = { ...serverStars };
              for (const k of missing) serverStars[k] = true;
              Promise.allSettled(missing.map(k => api.setStar(k, true)))
                .then(results => {
                  if (results.every(r => r.status === 'fulfilled')) {
                    try { localStorage.setItem('s3ntinel.stars.migrated_v1', '1'); } catch { /* ignore */ }
                  }
                })
                .catch(() => { /* retried on the next poll */ });
            }
          }
        } catch { /* storage unavailable — the server map is still adopted below */ }
        /* Preserve toggles whose POST is still in flight: this poll's
           snapshot may predate them landing on the engine. */
        const pending = pendingStarsRef.current;
        const current = starsRef.current || {};
        if (pending.size > 0) {
          serverStars = { ...serverStars };
          for (const id of pending) {
            if (id in current) serverStars[id] = current[id];
          }
        }
        starsRef.current = serverStars;
        setStars(serverStars);
        savePrefs('s3ntinel.stars', serverStars);
      }
    }
    setFirstLoadDone(true);
  }, [applyStatus]);

  const refreshAll = useCallback(() => {
    setRefreshing(true);
    loadAll().finally(() => setTimeout(() => setRefreshing(false), 350));
  }, [loadAll]);

  useEffect(() => { loadAll(); }, [loadAll]);
  useEffect(() => {
    const t = setInterval(() => {
      setNow(Date.now());
      if (!document.hidden) loadAll();
    }, 30000);
    return () => clearInterval(t);
  }, [loadAll]);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t); }, []);

  /* Deep link: ?token=<address> opens Memes with the scan prefilled. */
  useEffect(() => {
    try {
      const tok = new URLSearchParams(window.location.search).get('token');
      if (tok) { setMemesPrefill(tok); setPage('memes'); }
    } catch { /* ignore */ }
  }, []);

  function notify(msg, action) {
    clearTimeout(toastTimer.current);
    setToast({ msg, action: action || null });
    toastTimer.current = setTimeout(() => setToast(null), 5200);
  }

  /* Unified watchlist items: pairs ∪ tracked tokens ∪ listing candidates. */
  const items = useMemo(() => {
    const out = [];
    const seen = new Set();
    for (const sym of Object.keys(PAIR_NAMES)) {
      const snap = (data.watchlistSnap || []).find(s => s.symbol === sym);
      out.push({
        id: sym, name: PAIR_NAMES[sym], kind: 'pair',
        price: snap?.price ?? null, chg: snap?.ret_24h_pct ?? null,
        star: !!stars[sym], alert: !!alerts[sym],
      });
      seen.add(sym);
    }
    for (const t of data.tracked || []) {
      if (!t.address || seen.has(t.address)) continue;
      seen.add(t.address);
      out.push({
        id: t.address, name: t.symbol || t.name || 'Token', kind: 'token',
        price: t.last_price ?? null,
        display: t.multiple != null ? `${num(t.multiple, 2)}×` : null,
        chg: null,
        /* Tracked = starred in Telegram (shared registry), so the
           dashboard default is starred until explicitly unstarred here. */
        star: stars[t.address] !== false,
        alert: !!alerts[t.address],
      });
    }
    for (const c of data.listing?.recent_candidates || []) {
      if (!c.candidate_id || seen.has(c.candidate_id)) continue;
      seen.add(c.candidate_id);
      out.push({
        id: c.candidate_id,
        name: c.symbol || (c.title ? c.title.slice(0, 28) : 'Candidate'),
        kind: 'listing', price: null, chg: null,
        star: !!stars[c.candidate_id], alert: !!alerts[c.candidate_id],
      });
    }
    /* Starred ids whose source list has moved on — a listing candidate
       aged out of the last-8 recent detections, a meme token starred
       from a scan but never tracked — still get an item. Without this
       the star silently vanishes from the count and the Watchlist page
       even though it persisted (owner: "starred 3 but it shows 2"). */
    for (const [id, starred] of Object.entries(stars || {})) {
      if (!starred || seen.has(id)) continue;
      seen.add(id);
      out.push({
        id,
        name: PAIR_NAMES[id] || id.slice(0, 28),
        kind: id.includes(':') ? 'listing' : 'token',
        price: null, chg: null, display: null,
        star: true, alert: !!alerts[id],
      });
    }
    return out;
  }, [data.watchlistSnap, data.tracked, data.listing, stars, alerts]);

  const isStarred = useCallback(id => {
    const item = items.find(i => i.id === id);
    if (item) return item.star;
    return !!stars[id];
  }, [items, stars]);

  function toggleStar(id) {
    /* Effective star (items-aware: Telegram-tracked tokens default on),
       optimistic locally, then persisted engine-side so it survives
       devices and refreshes. localStorage stays as the offline cache. */
    const nextValue = !isStarred(id);
    const next = { ...(starsRef.current || stars), [id]: nextValue };
    starsRef.current = next;
    setStars(next);
    savePrefs('s3ntinel.stars', next);
    pendingStarsRef.current.add(id);
    api.setStar(id, nextValue)
      .then(() => { pendingStarsRef.current.delete(id); })
      .catch(() => {
        pendingStarsRef.current.delete(id);
        notify(`Star ${nextValue ? 'on' : 'off'} for ${id} saved on this device only — engine unreachable.`);
      });
  }

  function toggleAlert(id) {
    setAlerts(prev => {
      const next = { ...prev, [id]: !prev[id] };
      savePrefs('s3ntinel.alerts', next);
      notify(next[id] ? `Price alert on for ${id} (this device)` : `Price alert off for ${id}`);
      return next;
    });
  }

  const mode = MODE_IDS.includes(data.operating_mode) ? data.operating_mode : 'copilot';
  const modeLabel = MODE_META[mode].label;


  async function postOperating(payload) {
    const body = await api.operatingMode(payload);
    if (body?.state) applyStatus(body.state);
    else refreshAll();
    return body;
  }

  async function setModeRequest(next) {
    if (next === mode) return;
    if (!online) { notify('Engine unreachable — mode changes paused.'); return; }
    const prev = mode;
    try {
      await postOperating({ mode: next });
      notify(`Mode set to ${MODE_META[next].label}`, { label: 'Undo', fn: () => setModeRequest(prev) });
    } catch (e) {
      notify(`Engine refused mode change: ${errText(e)}`);
    }
  }

  async function toggleTypesRequest(nextTypes) {
    if (!online) { notify('Engine unreachable — settings changes paused.'); return; }
    try {
      await postOperating({ enabled_types: nextTypes });
      notify('Trading types updated.');
    } catch (e) {
      notify(`Engine refused: ${errText(e)}`);
    }
  }

  async function toggleKill() {
    if (!online) { notify('Engine unreachable — kill-switch changes paused.'); return; }
    const next = !data.kill_switch;
    try {
      const body = await api.killSwitch(next);
      if (body?.state) applyStatus(body.state);
      notify(next
        ? 'Trading stopped — kill switch on. New entries paused; open positions keep their stops.'
        : 'Trading resumed — kill switch off.');
      refreshAll();
    } catch (e) {
      notify(`Engine refused: ${errText(e)}`);
    }
  }

  function tapStop() {
    if (data.kill_switch) { toggleKill(); return; }
    if (!stopArmed) { setStopArmed(true); setTimeout(() => setStopArmed(false), 3500); }
    else { setStopArmed(false); toggleKill(); }
  }

  async function tapPanic() {
    if (!online) { notify('Engine unreachable — panic exit unavailable.'); return; }
    if (!panicArmed) { setPanicArmed(true); setTimeout(() => setPanicArmed(false), 4000); return; }
    setPanicArmed(false);
    setPanicking(true);
    try {
      const body = await api.panicExit();
      if (body?.state) applyStatus(body.state);
      const nClosed = body.closed?.length || 0;
      const nFailed = body.failed?.length || 0;
      if (nFailed) {
        notify(`Panic exit: closed ${nClosed} position(s); ${nFailed} could not be priced and remain OPEN — see Journal.`);
      } else {
        notify(`Panic exit complete — ${nClosed} position(s) closed at market. Trading stopped.`);
      }
      refreshAll();
    } catch (e) {
      notify(`Panic exit refused: ${errText(e)}`);
    } finally {
      setPanicking(false);
    }
  }

  async function markNotifRead(ids) {
    try { await api.notificationsRead({ ids }); } catch { /* optimistic local state below */ }
    setNotifs(prev => {
      const items = prev.items.map(n => (ids.includes(n.id) ? { ...n, read: true } : n));
      return { items, unread: items.filter(n => !n.read).length };
    });
  }

  async function markAllNotifsRead() {
    try { await api.notificationsRead({ all: true }); } catch { /* best effort */ }
    setNotifs(prev => ({ items: prev.items.map(n => ({ ...n, read: true })), unread: 0 }));
  }

  useEffect(() => {
    const h = e => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPaletteOpen(o => !o); }
      if (e.key === 'Escape') { setPaletteOpen(false); setNotifOpen(false); }
    };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, []);

  const go = p => {
    setPage(p);
    try {
      const params = new URLSearchParams(window.location.search);
      params.set('view', p);
      window.history.replaceState(null, '', `${window.location.pathname}?${params.toString()}`);
    } catch { /* history unavailable — in-app navigation still works */ }
  };
  const goHome = () => go('home');
  const starCount = items.filter(i => i.star).length;

  const navItems = [
    ['home', LayoutDashboard, `${modeLabel} home`],
    ['memes', Flame, 'Memes'],
    ['listing', Radar, 'Listings'],
    ['journal', ScrollText, 'Journal'],
    ['futures', TrendingUp, 'Futures'],
    ['research', FlaskConical, 'Research'],
    ['watchlist', Star, 'Watchlist'],
  ];

  const commands = [
    { label: `${modeLabel} home`, icon: LayoutDashboard, hint: 'page', action: goHome },
    { label: 'Go to Memes', icon: Flame, hint: 'page', action: () => go('memes') },
    { label: 'Go to Listings', icon: Radar, hint: 'page', action: () => go('listing') },
    { label: 'Go to Journal', icon: ScrollText, hint: 'page', action: () => go('journal') },
    { label: 'Go to Futures', icon: TrendingUp, hint: 'paper panels', action: () => go('futures') },
    { label: 'Go to Research', icon: FlaskConical, hint: 'shadow sleeves', action: () => go('research') },
    { label: 'Go to Watchlist', icon: Star, hint: `${starCount} starred`, action: () => go('watchlist') },
    { label: 'Go to Settings', icon: GearIcon, hint: 'page', action: () => go('settings') },
    ...MODE_IDS.filter(id => id !== mode).map(id => ({
      label: `Switch to ${MODE_META[id].label}`, icon: MODE_META[id].icon, hint: 'mode',
      action: () => { setModeRequest(id); goHome(); },
    })),
    { label: isStarred('ETHUSDT') ? 'Unstar ETH/USDT' : 'Star ETH/USDT', icon: Star, hint: 'watchlist', action: () => toggleStar('ETHUSDT') },
    { label: isStarred('BTCUSDT') ? 'Unstar BTC/USDT' : 'Star BTC/USDT', icon: Star, hint: 'watchlist', action: () => toggleStar('BTCUSDT') },
    { label: 'Refresh all data', icon: RefreshCw, action: refreshAll },
    { label: 'Scan a token address', icon: Radar, hint: 'memes', action: () => go('memes') },
    { label: data.kill_switch ? 'Resume trading (kill switch off)' : 'Stop all trading', icon: ShieldAlert, hint: data.kill_switch ? 'kill switch on' : 'two-tap safe', action: tapStop },
    { label: 'Replay mode intro', icon: Sparkles, action: () => setShowOnboard(true) },
  ];

  const stopBtn = data.kill_switch ? (
    <button onClick={tapStop}
      className="min-h-[44px] px-3 sm:px-3.5 rounded-xl text-xs font-extrabold inline-flex items-center gap-1.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950">
      <Check className="w-4 h-4" /> Resume trading
    </button>
  ) : (
    <button onClick={tapStop}
      className={`min-h-[44px] px-3 sm:px-3.5 rounded-xl text-xs font-extrabold inline-flex items-center gap-1.5 ${stopArmed ? 'bg-rose-500 text-white animate-pulse' : 'bg-slate-900 border border-rose-800 text-rose-300 hover:bg-rose-950/60'}`}>
      <ShieldAlert className="w-4 h-4" /> {stopArmed ? 'Tap again to stop all' : <span>Stop all<span className="hidden sm:inline"> trading</span></span>}
    </button>
  );

  const openCount = (data.positions || []).length;
  const panicBtn = (
    <button onClick={tapPanic} disabled={!online || panicking}
      aria-label="Panic exit: close all open positions at market and stop trading"
      className={`min-h-[44px] px-3 sm:px-3.5 rounded-xl text-xs font-extrabold inline-flex items-center gap-1.5 border ${panicArmed ? 'bg-rose-600 text-white border-rose-400 animate-pulse' : 'bg-rose-950/60 border-rose-800 text-rose-300 hover:bg-rose-900/60'} disabled:opacity-50 disabled:cursor-not-allowed`}>
      <Siren className="w-4 h-4 shrink-0" /> {panicking ? 'Closing…' : panicArmed ? (openCount ? `Tap again: close ${openCount} + stop` : 'Tap again to stop') : <span>Panic<span className="hidden sm:inline"> exit</span></span>}
    </button>
  );

  const U = data;
  const takeover = firstLoadDone && !data.loaded;

  return (
    <div className="min-h-screen bg-ink text-slate-100 pb-[76px] lg:pb-0">
      <a href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-[60] focus:rounded-xl focus:bg-cyan-500 focus:px-4 focus:py-2 focus:text-sm focus:font-extrabold focus:text-slate-950">
        Skip to main content
      </a>
      {data.kill_switch && (
        <div className="bg-rose-600 text-white text-center text-sm font-extrabold py-2 px-3 flex items-center justify-center gap-2 flex-wrap" role="alert">
          <PauseCircle className="w-4 h-4 shrink-0" />
          <span>Trading stopped — kill switch is ON. New entries paused; open positions keep their stops.</span>
          <button onClick={() => toggleKill()} className="underline underline-offset-2">Resume</button>
        </div>
      )}
      {!online && data.loaded && (
        <div className="bg-rose-950/90 border-b border-rose-800 text-rose-100 text-center text-xs sm:text-sm font-bold py-2 px-3 flex items-center justify-center gap-2 flex-wrap" role="alert">
          <WifiOff className="w-4 h-4 shrink-0" />
          <span>Engine unreachable — showing last-known figures. Approvals paused.</span>
          <button onClick={refreshAll} className="underline underline-offset-2 font-extrabold">Retry now</button>
        </div>
      )}

      <header ref={headerRef} className="sticky top-0 z-20 backdrop-blur bg-bar/95 border-b border-slate-800">
        <div className="max-w-[1760px] mx-auto px-4 sm:px-6 xl:px-8 min-h-[60px] py-2 flex flex-wrap items-center gap-x-2 gap-y-2 sm:gap-x-3">
          <span className="shrink-0 text-base font-black tracking-widest text-white">S3NTINEL</span>
          {/* Operating mode (Autonomous/Co-Pilot/Expert) deliberately NOT
              in the header anymore — it forced a second header row on
              mobile (owner). Mode is chosen in Settings; the current
              mode still names the home views and the ⌘K palette. */}
          <span className="relative ml-auto flex flex-wrap items-center justify-end gap-1.5 sm:gap-2.5">
            <button onClick={() => setPaletteOpen(true)} aria-label="Quick actions (Command K)"
              className="min-h-[44px] px-2.5 sm:px-3 rounded-xl bg-slate-900 border border-slate-700 text-slate-300 text-xs font-bold hidden md:inline-flex items-center gap-1.5 hover:border-cyan-500">
              <Command className="w-4 h-4" /> Quick actions <kbd className="text-[10px] text-slate-500 border border-slate-700 rounded px-1">⌘K</kbd>
            </button>
            <button onClick={refreshAll} aria-label="Refresh data"
              className="min-h-[44px] min-w-[44px] lg:min-h-[48px] lg:min-w-[48px] rounded-xl bg-slate-900 border border-slate-700 text-slate-300 inline-flex items-center justify-center hover:border-cyan-500">
              <RefreshCw className={`w-[18px] h-[18px] lg:w-5 lg:h-5 ${refreshing ? 'animate-spin' : ''}`} />
            </button>
            <button onClick={() => go('watchlist')} aria-label={`Watchlist, ${starCount} starred`}
              className="relative min-h-[44px] min-w-[44px] lg:min-h-[48px] lg:min-w-[48px] rounded-xl bg-slate-900 border border-slate-700 text-amber-300 inline-flex items-center justify-center hover:border-amber-500">
              <Star className={`w-[18px] h-[18px] lg:w-5 lg:h-5 ${starCount ? 'fill-amber-300' : ''}`} />
              {starCount > 0 && <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-amber-400 text-slate-950 text-[10px] font-extrabold inline-flex items-center justify-center num">{starCount > 99 ? '99+' : starCount}</span>}
            </button>
            <button onClick={() => go('journal')} aria-label={`Paper cash ${money(data.cash ?? data.wallet)}${data.deployed ? `, ${money(data.deployed)} in open spot trades` : ''}, equity ${money(data.equity ?? data.wallet)} — open trade history`} title={`Paper cash${data.deployed ? ` · ${money(data.deployed)} in open spot trades` : ''} · equity ${money(data.equity ?? data.wallet)} — tap for trade history`}
              className="min-h-[44px] px-2.5 sm:px-3 rounded-xl bg-slate-900 border border-slate-700 text-slate-200 inline-flex items-center gap-1.5 hover:border-cyan-500">
              <Wallet className="w-4 h-4 text-emerald-300 shrink-0" />
              <span className="text-xs font-extrabold num">{money(data.cash ?? data.wallet)}</span>
            </button>
            <span className="inline-flex">
              <button onClick={() => setNotifOpen(o => !o)} aria-label={`Notifications, ${notifs.unread} unread`} aria-expanded={notifOpen}
                className="relative min-h-[44px] min-w-[44px] lg:min-h-[48px] lg:min-w-[48px] rounded-xl bg-slate-900 border border-slate-700 text-slate-300 inline-flex items-center justify-center hover:border-cyan-500">
                <Bell className="w-[18px] h-[18px] lg:w-5 lg:h-5" />
                {notifs.unread > 0 && <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-rose-500 text-white text-[10px] font-extrabold inline-flex items-center justify-center num">{notifs.unread > 99 ? '99+' : notifs.unread}</span>}
              </button>
              {notifOpen && (
                /* Below lg (phones, landscape, tablets): full width,
                   anchored to the header cluster's right edge with
                   gutters matching the header padding at each size
                   (px-4 → 32px total, px-6 → 48px total). The 330px
                   dropdown is desktop-only (lg+), unchanged there. */
                <span className="absolute right-0 top-full mt-2 z-40 w-[calc(100vw-32px)] sm:w-[calc(100vw-48px)] lg:w-[330px] lg:max-w-[86vw] rounded-3xl border border-slate-700 bg-panel shadow-2xl block overflow-hidden">
                  <span className="flex items-center justify-between px-4 py-3 border-b border-slate-800">
                    <span className="text-sm font-extrabold text-white">Notifications</span>
                    <button onClick={markAllNotifsRead} className="text-[11px] font-bold text-cyan-300 min-h-[36px]">Mark all read</button>
                  </span>
                  <span className="block max-h-[60vh] sm:max-h-[50vh] overflow-y-auto">
                    {notifs.items.length === 0 && <span className="block px-4 py-5 text-xs text-slate-500 text-center">Nothing yet — suggestions, fills, alerts and mode changes land here.</span>}
                    {notifs.items.map(n => (
                      <button key={n.id} onClick={() => { markNotifRead([n.id]); setNotifOpen(false); go(n.page || 'journal'); }}
                        className="w-full text-left px-4 py-3 border-b border-slate-800/70 hover:bg-slate-900 flex gap-2.5">
                        <span className={`mt-1.5 w-2 h-2 rounded-full shrink-0 ${n.read ? 'bg-slate-700' : 'bg-cyan-400'}`} />
                        <span className="min-w-0">
                          <span className="block text-sm font-bold text-white leading-snug">{n.title}</span>
                          <span className="block text-xs text-slate-400 mt-0.5 leading-relaxed">{n.body}</span>
                        </span>
                      </button>
                    ))}
                  </span>
                </span>
              )}
            </span>
            <span className="hidden md:inline-flex items-center" role="status"
              title={online ? 'Engine connected' : 'Engine offline'}>
              <span className={`w-2.5 h-2.5 rounded-full inline-block ${online ? 'bg-emerald-400' : 'bg-rose-400'}`} />
              <span className="sr-only">{online ? 'Engine connected' : 'Engine offline'}</span>
            </span>
            {data.simulated !== false && (
              <span className={`${chip} bg-slate-800 text-slate-200 border-slate-700 hidden sm:inline-flex`}><Shield className="w-3 h-3 text-amber-300" /> Paper trading</span>
            )}
            {data.simulated === false && data.execution_mode && (
              <span className={`${chip} bg-rose-500/15 text-rose-300 border-rose-700 hidden sm:inline-flex`}>{cap(data.execution_mode)}</span>
            )}
            <span className="flex items-center gap-2 basis-full justify-end sm:basis-auto sm:justify-start">{panicBtn}{stopBtn}</span>
          </span>
        </div>
      </header>

      <div className="max-w-[1760px] mx-auto flex items-start pb-24 lg:pb-10">
        <aside className="hidden lg:flex flex-col gap-1 w-60 shrink-0 p-4 sticky top-[65px] h-[calc(100vh-65px)]" aria-label="Main">
          {navItems.map(([id, Icon, label]) => (
            <button key={id} onClick={() => go(id)} aria-current={page === id}
              className={`min-h-[48px] rounded-xl px-3.5 text-sm font-bold inline-flex items-center gap-2.5 text-left ${page === id ? 'bg-slate-800 text-white border border-slate-600' : 'text-slate-400 hover:text-white hover:bg-slate-900 border border-transparent'}`}>
              <Icon className="w-5 h-5" />{label}
              {id === 'watchlist' && starCount > 0 && <span className="ml-auto text-[10px] font-extrabold bg-amber-400 text-slate-950 rounded-full px-1.5 py-0.5 num">{starCount > 99 ? '99+' : starCount}</span>}
              {page === id && starCount === 0 && <span className="ml-auto w-2 h-2 rounded-full bg-cyan-400" />}
              {page === id && id === 'watchlist' && starCount > 0 && <span className="w-2 h-2 rounded-full bg-cyan-400" />}
            </button>
          ))}
          <div className="border-t border-slate-800 my-2" />
          <button onClick={() => go('settings')} aria-current={page === 'settings'}
            className={`min-h-[48px] rounded-xl px-3.5 text-sm font-bold inline-flex items-center gap-2.5 text-left ${page === 'settings' ? 'bg-slate-800 text-white border border-slate-600' : 'text-slate-400 hover:text-white hover:bg-slate-900 border border-transparent'}`}>
            <GearIcon className="w-5 h-5" />Settings
            {page === 'settings' && <span className="ml-auto w-2 h-2 rounded-full bg-cyan-400" />}
          </button>
          <div className="mt-auto rounded-2xl border border-slate-800 bg-slate-900/70 p-3.5">
            <p className="text-xs text-slate-400 flex items-center gap-1.5"><Wallet className="w-3.5 h-3.5" /> Paper cash</p>
            <p className="text-lg font-extrabold text-white num mt-0.5">{money(data.cash ?? data.wallet)}</p>
            <p className="text-[11px] text-slate-500">{data.deployed ? `${money(data.deployed)} in open spot trades · ` : ''}Equity {money(data.equity ?? data.wallet)} · {data.positions?.length || 0} open{data.memePosition ? ' + 1 meme' : ''}{data.listingPaper?.length ? ` + ${data.listingPaper.length} listing` : ''}{data.futuresPaper?.length ? ` + ${data.futuresPaper.length} futures` : ''} · ⌘K quick actions</p>
          </div>
        </aside>

        <main id="main-content" tabIndex={-1} className="flex-1 min-w-0 p-4 sm:p-6 lg:p-8">
          {takeover ? (
            <div className="max-w-lg mx-auto mt-10 rounded-3xl border border-rose-800 bg-rose-950/20 p-8 text-center" role="alert">
              <WifiOff className="w-10 h-10 mx-auto text-rose-400" />
              <h1 className="mt-3 text-xl font-extrabold text-white">Can’t reach the engine</h1>
              <p className="mt-2 text-sm text-slate-300 leading-relaxed">
                S3ntinel shows nothing it can’t verify. The engine may be waking up (free-tier hosting sleeps),
                or its address may be wrong. Check that the Render service is running, then retry.
              </p>
              <button onClick={refreshAll}
                className="mt-5 min-h-[48px] px-6 rounded-xl bg-rose-500 hover:bg-rose-400 text-white font-extrabold text-sm inline-flex items-center gap-2">
                {refreshing ? 'Retrying…' : 'Retry connection'}
              </button>
              <p className="mt-3 text-[11px] text-slate-500">Approvals and settings are paused while the engine is unreachable.</p>
            </div>
          ) : (
            <>
             <Suspense fallback={(
                <div role="status" className="rounded-3xl border border-slate-800 bg-slate-900/80 p-10 text-center">
                  <RefreshCw className="w-5 h-5 mx-auto animate-spin text-slate-400" aria-hidden />
                  <p className="mt-2 text-sm text-slate-400">Loading view…</p>
                </div>
              )}>
              {page === 'home' && mode === 'autonomous' && (
                <AutoChat go={go} notify={notify} isStarred={isStarred} toggleStar={toggleStar}
                  lastSync={lastSync} now={now} onRefresh={refreshAll} online={online} U={U} refreshAll={refreshAll} />
              )}
              {page === 'home' && mode === 'copilot' && (
                <CopilotHome U={U} notify={notify} go={go} isStarred={isStarred} toggleStar={toggleStar}
                  items={items} online={online} lastSync={lastSync} now={now} onRefresh={refreshAll} refreshAll={refreshAll} />
              )}
              {page === 'home' && mode === 'expert' && (
                <ExpertHome U={U} items={items} toggleStar={toggleStar} toggleAlert={toggleAlert}
                  notify={notify} online={online} lastSync={lastSync} now={now} onRefresh={refreshAll} refreshAll={refreshAll} go={go} />
              )}
              {page === 'memes' && (
                <MemesPage U={U} items={items} toggleStar={toggleStar} notify={notify} go={go}
                  online={online} refreshAll={refreshAll} initialAddress={memesPrefill} />
              )}
              {page === 'listing' && (
                <ListingPage U={U} toggleStar={toggleStar} isStarred={isStarred}
                  lastSync={lastSync} now={now} onRefresh={refreshAll} refreshAll={refreshAll} />
              )}
              {page === 'journal' && (
                <JournalPage U={U} lastSync={lastSync} now={now} onRefresh={refreshAll} refreshAll={refreshAll} notify={notify} />
              )}
              {page === 'futures' && (
                <FuturesPage notify={notify} refreshAll={refreshAll} killSwitch={!!data.kill_switch} />
              )}
              {page === 'research' && (
                <ResearchPage notify={notify} />
              )}
              {page === 'watchlist' && (
                <WatchlistPage items={items} toggleStar={toggleStar} go={go} notify={notify} refreshAll={refreshAll} alerts={data.alerts || []} />
              )}
              {page === 'settings' && (
                <SettingsPage U={U} mode={mode} setModeRequest={setModeRequest} toggleTypesRequest={toggleTypesRequest}
                  goHome={goHome} go={go} notify={notify} onReplayTour={() => setShowOnboard(true)} online={online} refreshAll={refreshAll} />
              )}
             </Suspense>

            </>
          )}
        </main>
      </div>

      <nav className="fixed bottom-0 inset-x-0 z-40 lg:hidden bg-panel/95 backdrop-blur border-t border-slate-800" aria-label="Main"
        style={{ paddingBottom: 'env(safe-area-inset-bottom)' }}>
        <div className="flex">
          {navItems.slice(0, 4).map(([id, Icon, label]) => (
            <button key={id} onClick={() => go(id)} aria-current={page === id}
              className={`flex-1 min-w-0 min-h-[62px] py-1.5 px-0.5 flex flex-col items-center justify-center gap-1 text-[10px] font-bold relative ${page === id ? 'text-cyan-300' : 'text-slate-400'}`}>
              <Icon className="w-5 h-5" /><span className="block max-w-full truncate">{label.replace(' home', '')}</span>
              {id === 'home' && <span className="sr-only">{modeLabel}</span>}
            </button>
          ))}
          <button onClick={() => setMoreOpen(true)} aria-haspopup="dialog" aria-expanded={moreOpen}
            aria-label="More sections: Futures, Watchlist, Quick actions, Settings"
            className={`flex-1 min-w-0 min-h-[62px] py-1.5 px-0.5 flex flex-col items-center justify-center gap-1 text-[10px] font-bold relative ${(page === 'futures' || page === 'watchlist' || page === 'settings') ? 'text-cyan-300' : 'text-slate-400'}`}>
            <MoreHorizontal className="w-5 h-5" /><span className="block max-w-full truncate">More</span>
          </button>
        </div>
      </nav>

      {moreOpen && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="More sections">
          <button aria-label="Close more menu" onClick={() => setMoreOpen(false)} className="absolute inset-0 bg-black/60 backdrop-blur-sm" />
          <div className="absolute inset-x-0 bottom-0 rounded-t-3xl border-t border-slate-700 bg-panel shadow-2xl px-3 pt-2"
            style={{ paddingBottom: 'calc(12px + env(safe-area-inset-bottom))' }}>
            <div className="mx-auto mt-1 mb-2 h-1.5 w-10 rounded-full bg-slate-700" aria-hidden />
            <p className="px-2 pb-1 text-[11px] font-extrabold uppercase tracking-widest text-slate-500">More in S3ntinel</p>
            <button onClick={() => { setMoreOpen(false); go('futures'); }} aria-current={page === 'futures'}
              className={`w-full flex items-center gap-3 rounded-2xl px-3 py-3 min-h-[56px] text-left ${page === 'futures' ? 'bg-slate-800' : 'hover:bg-slate-800/60'}`}>
              <TrendingUp className={`w-5 h-5 shrink-0 ${data.futuresPaper?.length ? 'text-violet-300' : 'text-slate-400'}`} />
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-extrabold text-white">Futures paper</span>
                <span className="block text-[11px] text-slate-500 truncate">{data.futuresPaper?.length ? `${data.futuresPaper.length} open — venues, funding, evidence` : 'Paper panels — venues, funding, evidence'}</span>
              </span>
              <ChevronRight className="w-4 h-4 text-slate-500 shrink-0" />
            </button>
            <button onClick={() => { setMoreOpen(false); go('watchlist'); }} aria-current={page === 'watchlist'}
              className={`w-full flex items-center gap-3 rounded-2xl px-3 py-3 min-h-[56px] text-left ${page === 'watchlist' ? 'bg-slate-800' : 'hover:bg-slate-800/60'}`}>
              <Star className={`w-5 h-5 shrink-0 ${starCount ? 'text-amber-300 fill-amber-300' : 'text-slate-400'}`} />
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-extrabold text-white">Watchlist</span>
                <span className="block text-[11px] text-slate-500 truncate">{starCount ? `${starCount > 99 ? '99+' : starCount} starred — pairs, tokens, listings` : 'Everything you star, in one place'}</span>
              </span>
              <ChevronRight className="w-4 h-4 text-slate-500 shrink-0" />
            </button>
            <button onClick={() => { setMoreOpen(false); setPaletteOpen(true); }}
              className="w-full flex items-center gap-3 rounded-2xl px-3 py-3 min-h-[56px] text-left hover:bg-slate-800/60">
              <Command className="w-5 h-5 shrink-0 text-cyan-300" />
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-extrabold text-white">Quick actions</span>
                <span className="block text-[11px] text-slate-500 truncate">Jump anywhere, switch mode, refresh data</span>
              </span>
              <ChevronRight className="w-4 h-4 text-slate-500 shrink-0" />
            </button>
            <button onClick={() => { setMoreOpen(false); go('settings'); }} aria-current={page === 'settings'}
              className={`w-full flex items-center gap-3 rounded-2xl px-3 py-3 min-h-[56px] text-left ${page === 'settings' ? 'bg-slate-800' : 'hover:bg-slate-800/60'}`}>
              <GearIcon className="w-5 h-5 shrink-0 text-slate-300" />
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-extrabold text-white">Settings</span>
                <span className="block text-[11px] text-slate-500 truncate">Mode, risk guardrails, notifications, data feeds</span>
              </span>
              <ChevronRight className="w-4 h-4 text-slate-500 shrink-0" />
            </button>
          </div>
        </div>
      )}

      <Palette open={paletteOpen} onClose={() => setPaletteOpen(false)} commands={commands} />
      <Onboarding open={showOnboard && data.loaded} initial={mode} onDone={sel => {
        setShowOnboard(false);
        try { localStorage.setItem('s3ntinel.onboarded', '1'); } catch { /* ignore */ }
        if (sel) setModeRequest(sel);
      }} />

      {toast && (
        <div className="fixed left-1/2 -translate-x-1/2 bottom-[84px] lg:bottom-8 z-[60] w-[min(92vw,480px)]" role="status" aria-live="polite">
          <div className="toast-in rounded-2xl border border-slate-600 bg-deep/95 backdrop-blur shadow-2xl px-4 py-3 flex items-center gap-3">
            <Check className="w-[18px] h-[18px] text-emerald-300 shrink-0" />
            <p className="flex-1 text-sm font-bold text-white leading-snug">{toast.msg}</p>
            {toast.action && (
              <button onClick={() => { toast.action.fn?.(); setToast(null); }}
                className="min-h-[40px] px-3 rounded-lg bg-cyan-500 text-slate-950 text-xs font-extrabold shrink-0">{toast.action.label}</button>
            )}
            <button onClick={() => setToast(null)} aria-label="Dismiss" className="min-h-[40px] min-w-[40px] rounded-lg text-slate-400 inline-flex items-center justify-center shrink-0"><X className="w-4 h-4" /></button>
          </div>
        </div>
      )}
    </div>
  );
}
