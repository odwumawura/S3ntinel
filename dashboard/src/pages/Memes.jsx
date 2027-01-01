import React, { useEffect, useRef, useState } from 'react';
import { Check, Copy, Flame, RefreshCw, Search, Star } from 'lucide-react';
import { api, errText, huntFallback } from '../api';
import { ago, money, num, shortAddr, signedMoney } from '../utils/format';
import { EmptyNote, ErrorNote, GlossaryTerm, StarBtn, btnPrimary, card, chip, title } from '../components/ui';

const RISK_CLS = {
  SAFE: 'text-emerald-300 border-emerald-800 bg-emerald-500/10',
  CAUTION: 'text-amber-300 border-amber-800 bg-amber-500/10',
  RISKY: 'text-rose-300 border-rose-800 bg-rose-500/10',
  CRITICAL_RUG: 'text-rose-200 border-rose-600 bg-rose-600/20',
};

function StatTile({ k, v }) {
  return (
    <div className="rounded-2xl bg-slate-950/70 border border-slate-800 p-3">
      <p className="text-[10px] uppercase tracking-widest text-slate-500">{k}</p>
      <p className="mt-1 text-sm font-bold text-slate-200 num break-words">{v}</p>
    </div>
  );
}

/* One hunt row for both tabs (profit + trending share the audit
   chips/actions; only the list behind them differs). */
function HuntRow({ t, starred, onStar, onCopy, onScan }) {
  return (
    <div className="flex flex-wrap items-center gap-2.5 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5">
      <StarBtn active={starred} onToggle={onStar} label={`Star ${t.symbol || 'token'} (this device)`} />
      <span className="font-bold text-white num">{t.symbol || '?'}</span>
      <span className="text-xs text-slate-400 hidden sm:inline">{t.name}</span>
      {t.risk_level && <span className={`${chip} ${RISK_CLS[t.risk_level] || 'text-slate-300 border-slate-700'}`}>{t.risk_level.replace(/_/g, ' ')}</span>}
      {t.momentum_score != null && (
        <span className={`${chip} num ${t.momentum_score >= 20 ? 'text-emerald-300 border-emerald-700' : t.momentum_score >= 0 ? 'text-slate-300 border-slate-700' : 'text-rose-300 border-rose-700'}`}>
          {t.momentum_score >= 0 ? '+' : ''}{num(t.momentum_score, 0)} momentum{t.price_change_1h_pct != null ? ` · ${t.price_change_1h_pct >= 0 ? '+' : ''}${num(t.price_change_1h_pct, 0)}% 1h` : ''}
        </span>
      )}
      {t.pair_age_seconds != null && t.pair_age_seconds < 3600 && (
        <span className="text-xs text-cyan-300 num">new · {Math.max(1, Math.round(t.pair_age_seconds / 60))}m</span>
      )}
      <span className="text-xs text-slate-400 num">
        {t.liquidity_usd != null ? `Liq ${money(t.liquidity_usd, 0)}` : ''}
        {t.volume_24h_usd != null ? ` · Vol ${money(t.volume_24h_usd, 0)}` : ''}
      </span>
      <span className="ml-auto flex items-center gap-1.5">
        {t.address && (
          <button onClick={() => onCopy(t.address, t.symbol)} aria-label={`Copy ${t.symbol} address`}
            className="min-h-[40px] min-w-[40px] rounded-full bg-slate-800 border border-slate-700 text-slate-300 inline-flex items-center justify-center"><Copy className="w-4 h-4" /></button>
        )}
        {t.address && (
          <button onClick={() => onScan(t.address)}
            className="min-h-[40px] px-3.5 rounded-xl bg-rose-500/90 hover:bg-rose-400 text-white text-xs font-extrabold">Scan</button>
        )}
      </span>
    </div>
  );
}

export default function MemesPage({ U, items, toggleStar, notify, go, online, refreshAll, initialAddress }) {
  const [address, setAddress] = useState(initialAddress || '');
  const [scan, setScan] = useState({ phase: 'idle', report: null, error: null });
  /* Executor hard cap is $10 micro-risk (owner law). Clamp here so the
     button never promises $50/$100 while the engine quietly fills $10. */
  const clampStake = (v) => Math.min(10, Math.max(0, Number(v) || 0));
  const [stake, setStake] = useState(() => {
    try { return clampStake(Number(localStorage.getItem('s3ntinel.memeStake')) || 10); } catch { return 10; }
  });
  const [approval, setApproval] = useState(null); // {token, expires_in_seconds, address, amount_usd}
  const [busy, setBusy] = useState(false);
  const [executed, setExecuted] = useState(null);
  const [hunt, setHunt] = useState({ phase: 'idle', tokens: [], error: null, viaFallback: false });
  const [huntTab, setHuntTab] = useState('profit');
  const [trend, setTrend] = useState({ phase: 'idle', tokens: [], error: null });
  const [mult, setMult] = useState(1.0);
  const [huntStars, setHuntStars] = useState(() => {
    try { return new Set(JSON.parse(localStorage.getItem('s3ntinel.huntStars') || '[]')); } catch { return new Set(); }
  });

  useEffect(() => { if (initialAddress) setAddress(initialAddress); }, [initialAddress]);

  useEffect(() => {
    try { localStorage.setItem('s3ntinel.huntStars', JSON.stringify([...huntStars])); } catch { /* private mode */ }
  }, [huntStars]);

  /* Owner: only proper (SAFE) coins in the hunt — cautious ones are
     filtered out even when the backup source returns them. */
  const safeHuntTokens = hunt.tokens.filter(t => String(t.risk_level || '').toUpperCase() === 'SAFE');
  const activeHuntPhase = huntTab === 'profit' ? hunt.phase : trend.phase;
  const toggleHuntStar = (id) => setHuntStars(prev => { const n = new Set(prev); if (n.has(id)) n.delete(id); else n.add(id); return n; });
  const trackedDerived = items.filter(i => i.kind === 'token');
  const trackedReal = U.tracked || [];

  async function runScan(addr) {
    const target = (addr ?? address).trim();
    if (!target) { notify('Paste a Solana token address first.'); return; }
    setScan({ phase: 'loading', report: null, error: null });
    setApproval(null); setExecuted(null);
    try {
      const body = await api.sniperScan(target);
      const report = body.report || body.token_report || body;
      if (!report || report.risk_score == null) throw new Error(body.message || body.error || 'Scan returned no report.');
      setScan({ phase: 'done', report, error: null });
    } catch (e) {
      setScan({ phase: 'error', report: null, error: errText(e, 'Scan failed.') });
    }
  }

  async function approve() {
    if (!online) { notify('Engine down — approvals paused.'); return; }
    const report = scan.report;
    if (!report) return;
    setBusy(true);
    try {
      const body = await api.sniperApprove(report.address || address.trim(), clampStake(stake) || 10);
      setApproval({ token: body.approval_token, expires: body.expires_in_seconds, address: body.address, amount: body.amount_usd, eligibility: body.eligibility || null });
      notify(`Approved ${money(body.amount_usd, 2)} paper snipe — executes only when you confirm.`);
    } catch (e) {
      notify(`Engine refused approval: ${errText(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function execute() {
    if (!online || !approval) return;
    setBusy(true);
    try {
      const body = await api.sniperExecute({
        address: approval.address,
        amount_usd: approval.amount,
        approval_token: approval.token,
      });
      setExecuted(body.position || body);
      notify('Paper snipe executed — stake reserved from paper cash; live outcome is on your open-trade card.', {
        label: 'View open trade',
        fn: () => {
          const el = document.getElementById('open-meme-trade');
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
          else if (go) go('journal');
        },
      });
      refreshAll();
    } catch (e) {
      notify(`Execution refused: ${errText(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function runHunt() {
    setHunt({ phase: 'loading', tokens: [], error: null, viaFallback: false });
    try {
      const body = await api.hunt();
      setHunt({ phase: 'done', tokens: body.hunted_tokens || [], error: null, viaFallback: false });
    } catch (engineErr) {
      try {
        const body = await huntFallback();
        setHunt({ phase: 'done', tokens: body.hunted_tokens || body.tokens || [], error: null, viaFallback: true });
      } catch {
        setHunt({ phase: 'error', tokens: [], error: errText(engineErr, 'Hunt failed.'), viaFallback: false });
      }
    }
  }

  /* Owner: auto-load the trending top 5 when the page opens (the
     Hunt button stays as a refresh). Guarded so StrictMode's
     double-mount in dev doesn't fire it twice. */
  const huntKicked = useRef(false);
  useEffect(() => {
    if (huntKicked.current) return;
    huntKicked.current = true;
    runHunt();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* Trending tab (owner: two hunts) loads lazily on first open —
     each load is a fresh set of on-chain audits, paid only when
     asked. No backup source: the tab is the engine's live view. */
  async function runTrending() {
    setTrend({ phase: 'loading', tokens: [], error: null });
    try {
      const body = await api.trending();
      setTrend({ phase: 'done', tokens: body.trending_tokens || [], error: null });
    } catch (e) {
      setTrend({ phase: 'error', tokens: [], error: errText(e, 'Trending failed.') });
    }
  }
  useEffect(() => {
    if (huntTab === 'trending' && trend.phase === 'idle') runTrending();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [huntTab]);

  const copyAddr = (addr, sym) => {
    try { navigator.clipboard?.writeText(addr); } catch { /* clipboard may be unavailable */ }
    notify(`Copied ${sym || 'address'}`);
  };

  const r = scan.report;

  /* Live outcome for the open moonbag card (owner bugfix: the card
     showed entry/stop but never how the trade was doing). Remaining
     value uses the position's own modelled exit costs (legacy
     positions default to the old flat 2.5% / 1%), labelled approx. */
  const mp = U.memePosition;
  const mpNum = (v, d = null) => {
    const n = Number(v);
    return Number.isFinite(n) ? n : d;
  };
  const mpClampPct = (v, d) => {
    const n = mpNum(v, d);
    return Math.min(100, Math.max(0, n));
  };
  const mpMultiple = (mp && mpNum(mp.entry_price_usd, 0) > 0 && mpNum(mp.current_price_usd, 0) > 0)
    ? mpNum(mp.current_price_usd) / mpNum(mp.entry_price_usd) : null;
  const mpRemainingAfterCosts = mp
    ? (mpNum(mp.tokens_remaining, 0) || 0) * (mpNum(mp.current_price_usd, 0) || 0)
      * (1 - mpClampPct(mp.entry_slippage_pct, 2.5) / 100)
      * (1 - mpClampPct(mp.entry_fee_pct, 1.0) / 100)
    : null;
  const mpApproxResult = (mp && mpRemainingAfterCosts != null)
    ? (mpNum(mp.recovered_usd, 0) || 0) + mpRemainingAfterCosts - (mpNum(mp.initial_amount_usd, 0) || 0)
    : null;

  return (
    <div className="space-y-5 max-w-6xl mx-auto">
      <div>
        <h1 className="text-xl font-extrabold text-white">Meme scanner</h1>
        <p className="text-sm text-slate-400 mt-0.5 leading-relaxed">
          Every meme trade needs your approval first. Scans that can’t verify safety are treated as unsafe.
        </p>
      </div>

      <section className={card}>
        <form className="flex flex-col sm:flex-row gap-3" onSubmit={e => { e.preventDefault(); runScan(); }}>
          <label className="flex-1 flex items-center gap-2 rounded-xl bg-slate-950 border border-slate-700 px-3 min-h-[50px]">
            <Search className="w-4 h-4 text-slate-500 shrink-0" />
            <input value={address} onChange={e => { setAddress(e.target.value); setApproval(null); setExecuted(null); if (scan.phase !== 'idle') setScan({ phase: 'idle', report: null, error: null }); }}
              className="bg-transparent flex-1 min-w-0 outline-none text-sm num placeholder:text-slate-600"
              placeholder="Paste a Solana token address…" aria-label="Token address" />
          </label>
          <button type="submit" disabled={scan.phase === 'loading'}
            className="min-h-[50px] px-5 rounded-xl bg-rose-500 hover:bg-rose-400 text-white font-extrabold text-sm inline-flex items-center justify-center gap-2">
            {scan.phase === 'loading' ? <><RefreshCw className="w-4 h-4 animate-spin" /> Scanning…</> : 'Scan'}
          </button>
        </form>

        {scan.phase === 'error' && (
          <div className="mt-4"><ErrorNote titleText="Scan couldn’t complete." body={scan.error} onRetry={() => runScan()} /></div>
        )}
        {scan.phase === 'done' && r && (
          <div className="mt-4 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-extrabold text-white num">{r.symbol || 'Token'}</span>
              <span className="text-sm text-slate-400">{r.name}</span>
              {r.risk_level && <span className={`${chip} ${RISK_CLS[r.risk_level] || 'text-slate-300 border-slate-700'}`}>{r.risk_level.replace(/_/g, ' ')} · {r.risk_score}/100</span>}
              {r.is_honeypot && <span className={`${chip} bg-rose-600/25 text-rose-200 border-rose-600`}>Honeypot flagged</span>}
              {r.token_2022_danger && <span className={`${chip} bg-rose-600/25 text-rose-200 border-rose-600`}>Token-2022 danger</span>}
              <span className="ml-auto">
                <StarBtn active={r.address ? items.some(i => i.id === r.address && i.star) : false}
                  onToggle={() => { if (r.address) toggleStar(r.address); }}
                  label={`Star ${r.symbol || 'token'}`} />
              </span>
            </div>
            <div className="grid gap-3 sm:grid-cols-3">
              <StatTile k="Price" v={r.price_usd != null ? money(r.price_usd, 6) : '—'} />
              <StatTile k="Liquidity" v={r.liquidity_usd != null ? money(r.liquidity_usd, 0) : 'Unknown'} />
              <StatTile k="24h volume" v={r.volume_24h_usd != null ? money(r.volume_24h_usd, 0) : '—'} />
            </div>
            <div className="grid gap-3 sm:grid-cols-2 text-xs">
              <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3">
                <p className="font-extrabold text-rose-300 mb-1.5">Red flags ({r.red_flags?.length || 0})</p>
                {(r.red_flags || []).map((f, i) => <p key={i} className="text-slate-300 leading-relaxed">· {f}</p>)}
                {!r.red_flags?.length && <p className="text-slate-500">None reported by the audit.</p>}
              </div>
              <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3">
                <p className="font-extrabold text-emerald-300 mb-1.5">Green flags ({r.green_flags?.length || 0})</p>
                {(r.green_flags || []).map((f, i) => <p key={i} className="text-slate-300 leading-relaxed">· {f}</p>)}
                {!r.green_flags?.length && <p className="text-slate-500">None reported by the audit.</p>}
              </div>
            </div>
            <p className="text-[11px] text-slate-500 leading-relaxed">
              Authorities: mint {r.mint_authority === null ? 'renounced' : r.mint_authority ? 'active' : 'unknown'} ·
              freeze {r.freeze_authority === null ? 'renounced' : r.freeze_authority ? 'active' : 'unknown'}
              {!r.authorities_verified && ' · ⚠ authority fields absent from the safety report — treated as unverified, which blocks approval.'}
              <br />
              Sell-sim: {r.sell_sim_status || 'unknown'}
              {r.sell_sim_roundtrip_pct != null ? ` · round trip ${Math.round(r.sell_sim_roundtrip_pct)}%` : ''}
              {r.sell_price_impact_pct != null ? ` · sell impact ${Number(r.sell_price_impact_pct).toFixed(1)}%` : ''}
              {' · '}Top-10 holders: {r.top10_holder_pct != null ? `${Math.round(r.top10_holder_pct)}%` : 'unknown'}
              {' · '}Creator: {r.creator_address ? `${String(r.creator_address).slice(0, 6)}… (${r.creator_holdings_pct != null ? `${Number(r.creator_holdings_pct).toFixed(1)}%` : 'share unknown'})` : 'unknown'}
              {r.token_2022_danger == null ? ' · Token-2022 extensions: unknown' : ''}
              <br />
              Perception (evidence only — never scored, never a trigger): social links {r.social_link_count != null ? r.social_link_count : 'unknown'} ·
              {' '}website {r.website_present == null ? 'unknown' : r.website_present ? 'present' : 'none listed'} ·
              {' '}image {r.has_image == null ? 'unknown' : r.has_image ? 'present' : 'none'} ·
              {' '}boosted {r.boost_active == null ? 'unknown' : r.boost_active ? 'active' : 'no'} ·
              {' '}activity pace {r.activity_acceleration != null ? `${Number(r.activity_acceleration).toFixed(2)}× vs 24h avg` : 'unknown'}
              {r.pair_labels?.length ? ` · labels: ${r.pair_labels.join(', ')}` : ''}
              <br />
              {'Unknown is shown as unknown — unverified tokens are blocked, never guessed safe.'}
            </p>

            {executed ? (
              <p className="rounded-xl border border-emerald-800 bg-emerald-950/40 px-4 py-3 text-sm font-bold text-emerald-200 num">
                Paper snipe executed: {executed.symbol || executed.address || 'token'}
                {(executed.initial_amount_usd ?? executed.amount_usd) != null ? ` · ${money(executed.initial_amount_usd ?? executed.amount_usd, 2)} reserved from paper cash` : ''}
                {executed.status ? ` · ${executed.status}` : ''} — live outcome on your open-trade card below; closes land in the Journal & trade history.
              </p>
            ) : approval ? (
              <div className="rounded-xl border border-amber-700 bg-amber-950/30 px-4 py-3">
                <p className="text-sm font-bold text-amber-200 num">
                  Approved {money(approval.amount, 2)} — token expires in {approval.expires ?? '—'}s. Nothing is bought until you execute.
                </p>
                {approval.eligibility && !approval.eligibility.eligible && (
                  <p className="mt-1.5 text-xs text-amber-300 leading-relaxed">
                    Eligibility warnings: {(approval.eligibility.reasons || []).join(' · ')}. You can still execute — your call.
                  </p>
                )}
                <button onClick={execute} disabled={busy || !online} className={`${btnPrimary} mt-2.5 ${busy || !online ? 'opacity-50 cursor-not-allowed' : ''}`}>
                  {busy ? 'Executing…' : `Execute paper snipe (${money(approval.amount, 2)})`}
                </button>
              </div>
            ) : (
              <div className="flex flex-wrap items-center gap-3 rounded-xl bg-slate-950/70 border border-slate-800 px-4 py-3">
                <label className="flex items-center gap-2 text-sm">
                  <span className="text-slate-400 font-bold text-xs">Stake (USD, max $10)</span>
                  <input type="number" min="1" max="10" value={stake}
                    onChange={e => setStake(clampStake(e.target.value))}
                    className="w-20 rounded-lg bg-slate-900 border border-slate-700 px-2.5 py-2 text-sm num font-bold text-white outline-none focus:border-rose-400"
                    aria-label="Paper snipe stake in dollars, maximum 10" />
                </label>
                <button onClick={approve} disabled={busy || !online}
                  className={`min-h-[48px] px-5 rounded-xl bg-rose-500 hover:bg-rose-400 text-white font-extrabold text-sm ml-auto ${busy || !online ? 'opacity-50 cursor-not-allowed' : ''}`}>
                  {busy ? 'Approving…' : `Approve ${money(Number(stake) || 0, 2)} paper snipe`}
                </button>
                {!online && <span className="text-[11px] text-rose-300 font-bold">Engine unreachable — approvals paused.</span>}
              </div>
            )}
          </div>
        )}
      </section>

      <section className={card}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className={title}>Meme hunt</h2>
          {huntTab === 'profit' && hunt.viaFallback && <span className={`${chip} bg-amber-500/10 text-amber-300 border-amber-700`}>backup results</span>}
          <span className="ml-auto flex items-center gap-1.5" role="group" aria-label="Hunt type">
            {[['profit', 'Profit hunt'], ['trending', 'Trending']].map(([id, label]) => (
              <button key={id} onClick={() => setHuntTab(id)} aria-pressed={huntTab === id}
                className={`min-h-[44px] px-3.5 rounded-xl text-xs font-bold border ${huntTab === id ? 'bg-cyan-500 text-slate-950 border-cyan-400' : 'bg-slate-800 text-slate-300 border-slate-700'}`}>{label}</button>
            ))}
          </span>
          <button onClick={huntTab === 'profit' ? runHunt : runTrending} disabled={activeHuntPhase === 'loading'}
            className="min-h-[44px] px-4 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-bold text-slate-200 inline-flex items-center gap-1.5">
            {activeHuntPhase === 'loading' ? <><RefreshCw className="w-4 h-4 animate-spin" /> Hunting…</> : <><Flame className="w-4 h-4 text-rose-300" /> {huntTab === 'profit' ? 'Hunt movers' : 'Load trending'}</>}
          </button>
        </div>
        {huntTab === 'profit' && hunt.phase === 'idle' && <p className="mt-2 text-xs text-slate-500">Only tokens rated SAFE are shown, ranked by how strongly they're moving right now. Momentum is not a profit promise — nothing here is pre-approved, always check a token yourself before acting.</p>}
        {huntTab === 'profit' && hunt.phase === 'error' && <div className="mt-3"><ErrorNote titleText="Hunt failed." body={hunt.error} onRetry={runHunt} /></div>}
        {huntTab === 'profit' && hunt.phase === 'done' && hunt.tokens.length === 0 && (
          <p className="mt-2 text-xs text-slate-500">No tokens passed our safety checks this round. Try again later.</p>
        )}
        {huntTab === 'profit' && hunt.phase === 'done' && hunt.tokens.length > 0 && safeHuntTokens.length === 0 && (
          <p className="mt-2 text-xs text-slate-500">No SAFE tokens this round — only cautious ones came up, so none are shown. Tap Hunt movers to try a fresh round.</p>
        )}
        {huntTab === 'profit' && (
          <div className="mt-3 space-y-2">
            {safeHuntTokens.slice(0, 5).map((t, i) => {
              const id = t.address || t.symbol || `hunt-${i}`;
              return (
                <HuntRow key={id} t={t} starred={huntStars.has(id)} onStar={() => toggleHuntStar(id)}
                  onCopy={copyAddr}
                  onScan={(addr) => { setAddress(addr); runScan(addr); window.scrollTo({ top: 0, behavior: 'smooth' }); }} />
              );
            })}
          </div>
        )}
        {huntTab === 'profit' && safeHuntTokens.length > 0 && <p className="mt-2 text-[11px] text-slate-600">{safeHuntTokens.length > 5 ? 'Showing the top 5 SAFE tokens by momentum. ' : ''}☆ saves a token to your list.</p>}
        {huntTab === 'trending' && (
          <>
            <p className="mt-2 text-xs text-slate-500">DexScreener's trending order — not ranked by us. The risk label is our audit: CAUTION or worse was flagged. Confirmed honeypots never show.</p>
            {trend.phase === 'loading' && <p className="mt-3 text-xs text-slate-400 inline-flex items-center gap-2"><RefreshCw className="w-4 h-4 animate-spin text-cyan-300" /> Auditing trending tokens…</p>}
            {trend.phase === 'error' && <div className="mt-3"><ErrorNote titleText="Trending failed." body={trend.error} onRetry={runTrending} /></div>}
            {trend.phase === 'done' && trend.tokens.length === 0 && (
              <p className="mt-2 text-xs text-slate-500">No auditable trending tokens came back this round. Try again later.</p>
            )}
            <div className="mt-3 space-y-2">
              {trend.tokens.map((t, i) => {
                const id = t.address || t.symbol || `trend-${i}`;
                return (
                  <HuntRow key={id} t={t} starred={huntStars.has(id)} onStar={() => toggleHuntStar(id)}
                    onCopy={copyAddr}
                    onScan={(addr) => { setAddress(addr); runScan(addr); window.scrollTo({ top: 0, behavior: 'smooth' }); }} />
                );
              })}
            </div>
            {trend.tokens.length > 0 && <p className="mt-2 text-[11px] text-slate-600">In trending order. ☆ saves a token to your list.</p>}
          </>
        )}
      </section>

      <div className="grid gap-5 lg:grid-cols-2">
        <section className={card}>
          <h2 className={title}>Tracked tokens</h2>
          <div className="mt-3 space-y-2">
            {trackedReal.length === 0 && trackedDerived.length === 0 && (
              <EmptyNote icon={Star} titleText="Nothing tracked yet"
                body="Star a token or approve a meme trade and it will show up here." />
            )}
            {trackedReal.map(t => {
              const multVal = t.multiple;
              const derived = trackedDerived.find(i => i.id === t.address);
              return (
                <div key={t.address} className="flex items-center gap-2.5 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5">
                  <StarBtn active={derived ? derived.star : true} onToggle={() => toggleStar(t.address)} label={`Star ${t.symbol || 'token'}`} />
                  <span className="font-bold text-white text-sm num min-w-0 truncate">{t.symbol || t.name || shortAddr(t.address)}</span>
                  <span className="text-xs text-slate-400 hidden sm:inline truncate">{t.name}</span>
                  <button onClick={() => copyAddr(t.address, t.symbol)} aria-label="Copy address"
                    className="ml-auto min-h-[36px] min-w-[36px] rounded-full bg-slate-800 border border-slate-700 text-slate-400 inline-flex items-center justify-center shrink-0"><Copy className="w-3.5 h-3.5" /></button>
                  {multVal != null && (
                    <span className={`text-sm font-bold num ${multVal >= 1 ? 'text-emerald-300' : 'text-rose-300'}`}>{num(multVal, 2)}×</span>
                  )}
                  <span className="text-[11px] text-slate-500 num shrink-0">{ago(t.last_seen_at)}</span>
                </div>
              );
            })}
            {trackedReal.length === 0 && trackedDerived.map(t => (
              <div key={t.id} className="flex items-center gap-2.5 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5">
                <StarBtn active={t.star} onToggle={() => toggleStar(t.id)} label={`Star ${t.id}`} />
                <span className="font-bold text-white text-sm num">{t.id}</span>
                <span className="ml-auto text-sm font-bold num text-slate-300">{t.display || money(t.price)}</span>
              </div>
            ))}
          </div>
        </section>

        {U.memePosition && (
          <section id="open-meme-trade" className={`${card} !p-0 overflow-hidden border-amber-700/70 scroll-mt-24`}>
            <div className="px-4 sm:px-5 py-3 border-b border-amber-900/70 bg-amber-950/40 flex flex-wrap items-center gap-2">
              <h2 className="text-sm font-extrabold text-amber-200">Your open meme paper trade</h2>
              <span className={`${chip} bg-amber-500/15 text-amber-300 border-amber-700`}>{U.memePosition.status || 'OPEN'}</span>
            </div>
            <div className="px-4 sm:px-5 py-4 text-sm space-y-1.5">
              <p className="flex flex-wrap justify-between gap-x-3">
                <span className="font-extrabold text-white num">{U.memePosition.symbol || 'Token'} <span className="text-slate-400 font-bold">{U.memePosition.name || ''}</span></span>
                <span className="text-slate-400 num text-xs">{U.memePosition.token_address ? shortAddr(U.memePosition.token_address) : ''}</span>
              </p>
              <p className="flex justify-between text-xs"><span className="text-slate-400">In</span><b className="text-white num">{money(U.memePosition.initial_amount_usd)}</b></p>
              <p className="flex justify-between text-xs"><span className="text-slate-400">Entry → now</span><span className="text-slate-200 num">{money(U.memePosition.entry_price_usd)} → {money(U.memePosition.current_price_usd)}</span></p>
              <p className="flex justify-between text-xs"><span className="text-slate-400">Trailing stop</span><span className="text-slate-200 num">{money(U.memePosition.trailing_stop_usd)}</span></p>
              <p className="flex justify-between text-xs"><span className="text-slate-400">Tokens remaining</span><span className="text-slate-200 num">{num(U.memePosition.tokens_remaining, 2)}</span></p>
              <p className="flex justify-between text-xs"><span className="text-slate-400">Multiple so far</span><span className={`font-bold num ${mpMultiple != null && mpMultiple >= 1 ? 'text-emerald-300' : 'text-rose-300'}`}>{mpMultiple != null ? `${num(mpMultiple, 2)}×` : '—'}</span></p>
              <p className="flex justify-between text-xs"><span className="text-slate-400">Banked back so far</span><span className="text-slate-200 num">{money(mpNum(U.memePosition.recovered_usd, 0) || 0, 2)}</span></p>
              {mpRemainingAfterCosts != null && <p className="flex justify-between text-xs"><span className="text-slate-400">Remaining tokens worth ≈</span><span className="text-slate-200 num">{money(mpRemainingAfterCosts, 2)}</span></p>}
              {mpApproxResult != null && <p className="flex justify-between text-xs"><span className="text-slate-400">Approx result if exited now</span><span className={`font-bold num ${mpApproxResult >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{signedMoney(mpApproxResult)} <span className="text-[10px] text-slate-500 font-normal">(after modelled exit costs)</span></span></p>}
              {U.memePosition.capital_recovered && <p className="text-xs text-emerald-300 font-bold">Stake recovered at 2× — the rest rides free under the trailing stop.</p>}
              {U.memePosition.time_stop_shadow_fired && <p className="text-xs text-amber-300">Time-stop shadow fired{U.memePosition.time_stop_shadow_at ? ` ${U.memePosition.time_stop_shadow_at}` : ''} — this trade went stale; the shadow exit is evidence only, the ladder/stop still govern the real exit.</p>}
              {U.memePosition.entry_time && <p className="text-[11px] text-slate-500">Opened {ago(U.memePosition.entry_time, Date.now())}. Exits follow the moonbag rule — sell half at 2×, trail the rest — and are recorded in your Journal.</p>}
            </div>
          </section>
        )}

        <section className="rounded-3xl border-2 border-dashed border-amber-700/70 bg-amber-950/10 p-5 sm:p-6">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-extrabold text-amber-200 inline-flex items-center">2× moonbag practice simulator <GlossaryTerm term="moonbag" /></h2>
            <span className={`${chip} bg-amber-500/15 text-amber-300 border-amber-700`}>Practice only — no orders</span>
          </div>
          <p className="mt-2 text-sm text-slate-300">See how the “moonbag” rule protects your stake. Drag the price multiple:</p>
          <input type="range" min="0.5" max="3.5" step="0.1" value={mult} onChange={e => setMult(Number(e.target.value))} className="w-full mt-4 accent-amber-400" aria-label="Price multiple" />
          <p className="text-sm font-bold text-white num">{mult.toFixed(1)}× entry</p>
          <p className="text-xs text-slate-400 mt-1 leading-relaxed">
            {mult >= 2 ? `At ${mult.toFixed(1)}× your $10 stake comes back as cash and $${(10 * (mult - 1)).toFixed(2)} of tokens keep riding free.` : mult < 1 ? 'Below entry — the stop rule would cut the loss; no moonbag forms.' : 'In profit, but the 2× rule hasn’t triggered yet.'}
          </p>
          <p className="mt-2 text-[11px] text-slate-500 inline-flex items-center gap-1.5"><Check className="w-3.5 h-3.5 text-amber-300" /> Real moonbag exits are recorded in the Journal when they fire.</p>
        </section>
      </div>
    </div>
  );
}
