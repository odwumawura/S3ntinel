import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ArrowDownRight, ArrowUpRight, Lock, RefreshCw, ShieldAlert, TrendingUp, X,
} from 'lucide-react';
import { api, errText } from '../api';
import { ago, money, num, pct, signedMoney } from '../utils/format';
import {
  EmptyNote, ErrorNote, GlossaryTerm, btnGhost, btnPrimary, card, chip, title,
} from '../components/ui';

/* Futures paper panels (D2): verified venue marks (OKX primary,
   Bitget failover) driving the D1 paper simulator — open/close/mark
   controls, funding + liquidation-distance views, and the
   funding-costed evidence loop. Everything here is PAPER: no live
   order path exists, and daemon ticks keep positions marked
   unattended (funding accrual + liquidations) between visits. */

function fmtFundingRate(v) {
  if (v == null || Number.isNaN(Number(v))) return '—';
  return `${Number(v) >= 0 ? '+' : ''}${(Number(v) * 100).toFixed(4)}%`;
}

function fmtBasis(v) {
  if (v == null || Number.isNaN(Number(v))) return '—';
  const n = Number(v);
  return `${n >= 0 ? '+' : ''}${num(n, 1)} bps`;
}

const inputCls = 'min-h-[48px] w-full rounded-xl bg-slate-950 border border-slate-700 px-3 text-sm font-bold text-white outline-none focus-visible:ring-2 focus-visible:ring-cyan-400';

export default function FuturesPage({ notify, refreshAll, killSwitch }) {
  const [state, setState] = useState({ phase: 'loading', data: null, error: null });
  const [busy, setBusy] = useState(null);
  const [instrument, setInstrument] = useState('BTC');
  const [side, setSide] = useState('long');
  const [leverage, setLeverage] = useState('1');
  const [margin, setMargin] = useState('100');
  const loadingRef = useRef(false);
  const mountedRef = useRef(true);

  const load = useCallback(async () => {
    if (loadingRef.current) return;
    loadingRef.current = true;
    try {
      const res = await api.futuresStatus();
      if (!mountedRef.current) return;
      if (!res.available) {
        setState(prev => ({
          phase: prev.data ? 'ready' : 'error',
          data: prev.data,
          error: `Futures status unavailable (${res.error_type || 'engine error'}). Venue numbers are never invented.`,
        }));
        return;
      }
      setState({ phase: 'ready', data: res, error: null });
    } catch (e) {
      if (!mountedRef.current) return;
      setState(prev => ({
        phase: prev.data ? 'ready' : 'error',
        data: prev.data,
        error: errText(e, 'Futures status failed to load.'),
      }));
    } finally {
      loadingRef.current = false;
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    load();
    const t = setInterval(load, 60000);
    return () => { mountedRef.current = false; clearInterval(t); };
  }, [load]);

  const reload = async () => { await load(); refreshAll?.(); };
  const anyBusy = !!busy;

  async function openPaper(e) {
    e.preventDefault();
    if (killSwitch) {
      notify('Kill switch is on — new futures entries are paused. Closing and marking still work.');
      return;
    }
    const marginUsd = Number(margin);
    if (!Number.isFinite(marginUsd) || marginUsd <= 0 || marginUsd > 1000) {
      notify('Margin must be above $0 and at most $1,000 (paper guardrail).');
      return;
    }
    setBusy('open');
    try {
      const res = await api.futuresOpen({
        instrument, side, leverage: Number(leverage), margin_usd: marginUsd,
      });
      const p = res.position || {};
      notify(`Futures paper opened: ${p.instrument || instrument} ${p.side || side} ${p.leverage ?? leverage}× · ${money(p.margin_usd ?? marginUsd)} margin.`);
      await reload();
    } catch (err) {
      notify(errText(err, 'Futures open refused.'));
    } finally {
      setBusy(null);
    }
  }

  async function closePaper(p) {
    setBusy(`close:${p.id}`);
    try {
      const res = await api.futuresClose(p.id);
      const closed = res.position || p;
      const what = closed.close_reason === 'liquidation' ? 'settled at liquidation' : 'closed';
      notify(`${closed.instrument || p.instrument} ${what} · net ${signedMoney(closed.net_pnl_usd)}.`);
      await reload();
    } catch (err) {
      notify(errText(err, 'Futures close refused.'));
    } finally {
      setBusy(null);
    }
  }

  async function markNow() {
    setBusy('mark');
    try {
      const res = await api.futuresMark();
      notify(res.liquidations
        ? `Mark settled ${res.liquidations} liquidation${res.liquidations === 1 ? '' : 's'}.`
        : 'Mark done — funding accrued, no liquidations.');
      await reload();
    } catch (err) {
      notify(errText(err, 'Mark failed.'));
    } finally {
      setBusy(null);
    }
  }

  if (state.phase === 'loading') {
    return (
      <div role="status" className="rounded-3xl border border-slate-800 bg-slate-900/80 p-10 text-center">
        <RefreshCw className="w-5 h-5 mx-auto animate-spin text-slate-400" aria-hidden />
        <p className="mt-2 text-sm text-slate-400">Loading futures venues…</p>
      </div>
    );
  }
  if (state.phase === 'error' && !state.data) {
    return (
      <ErrorNote
        titleText="Futures panels unavailable"
        body={state.error}
        onRetry={load}
      />
    );
  }

  const data = state.data || {};
  const venues = data.venues || {};
  const futures = data.futures || {};
  const evidence = data.evidence || {};
  const opens = futures.open_positions || [];
  const guards = futures.guardrails || {};
  const maxLeverage = guards.max_leverage ?? 3;
  const maxMargin = guards.max_margin_usd ?? 1000;
  const maxOpen = guards.max_open_positions ?? 5;
  const instruments = Object.keys(venues).length ? Object.keys(venues) : ['BTC', 'ETH'];

  return (
    <div className="space-y-5 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-extrabold text-white flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-violet-300 shrink-0" /> Futures paper
          </h1>
          <p className="text-sm text-slate-400 mt-0.5 leading-relaxed max-w-2xl">
            Verified venue marks drive a paper simulator with funding accrual and liquidation
            guardrails. The daemon keeps open positions marked unattended; live futures stay locked.
          </p>
        </div>
        <span className="ml-auto flex gap-2">
          <button type="button" className={btnGhost} disabled={anyBusy} onClick={load}>
            <RefreshCw className="w-4 h-4" /> Refresh
          </button>
          <button type="button" className={btnPrimary} disabled={anyBusy} onClick={markNow}>
            {busy === 'mark' ? 'Marking…' : 'Mark now'}
          </button>
        </span>
      </div>

      {state.error && (
        <p className="rounded-2xl border border-amber-800 bg-amber-950/30 px-4 py-3 text-xs text-amber-200 leading-relaxed" role="alert">
          Showing the last good snapshot — {state.error}
        </p>
      )}
      {killSwitch && (
        <p className="rounded-2xl border border-rose-800 bg-rose-950/30 px-4 py-3 text-xs text-rose-200 leading-relaxed flex items-start gap-2" role="alert">
          <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
          <span>Kill switch is on: new futures entries are paused in this panel. Closing and marking existing paper positions still work.</span>
        </p>
      )}

      <section className={`${card} !p-4 sm:!p-5`} aria-label="Venue snapshots">
        <h2 className={title}>Venue snapshots</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {Object.entries(venues).map(([inst, snap]) => (
            <div key={inst} className="rounded-2xl bg-slate-950/70 border border-slate-800 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-extrabold text-white num">{inst}/USDT perp</span>
                <span className={`${chip} ml-auto ${snap.available ? 'bg-emerald-500/10 text-emerald-300 border-emerald-800' : 'bg-rose-500/10 text-rose-300 border-rose-800'}`}>
                  {snap.available ? 'Mark available' : 'Unavailable'}
                </span>
              </div>
              <dl className="mt-3 space-y-1.5 text-xs">
                <div className="flex justify-between"><dt className="text-slate-500">Mark price</dt><dd className="font-bold text-slate-100 num">{money(snap.price_usd, 2)}</dd></div>
                <div className="flex justify-between"><dt className="text-slate-500"><GlossaryTerm term="funding">Funding rate</GlossaryTerm></dt><dd className="font-bold text-slate-100 num">{fmtFundingRate(snap.funding_rate)}{snap.funding_interval_hours ? ` / ${snap.funding_interval_hours}h` : ''}</dd></div>
                <div className="flex justify-between"><dt className="text-slate-500">Next funding</dt><dd className="font-bold text-slate-100 num">{snap.next_funding_at || '—'}</dd></div>
                <div className="flex justify-between"><dt className="text-slate-500">Open interest</dt><dd className="font-bold text-slate-100 num">{money(snap.open_interest_usd, 0)}</dd></div>
                <div className="flex justify-between"><dt className="text-slate-500">Basis vs spot</dt><dd className="font-bold text-slate-100 num">{fmtBasis(snap.basis_bps)}</dd></div>
              </dl>
              <p className="mt-2 text-[11px] text-slate-500 leading-relaxed">
                Sources — price: {snap.sources?.price || 'unknown'} · funding: {snap.sources?.funding || 'unknown'} · spot: {snap.sources?.spot || 'unknown'}
              </p>
              {snap.errors?.length > 0 && (
                <p className="mt-1 text-[11px] text-amber-300/80 leading-relaxed break-words">{snap.errors.join(' · ')}</p>
              )}
            </div>
          ))}
          {Object.keys(venues).length === 0 && (
            <p className="text-xs text-slate-400 leading-relaxed">No venue snapshots returned — marks are unavailable, never invented.</p>
          )}
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-3">
        <section className={`${card} lg:col-span-2 !p-4 sm:!p-5`} aria-label="Open futures paper positions">
          <h2 className={title}>Open paper positions <span className="text-slate-500 font-bold normal-case">({opens.length} of {maxOpen} max · {money(futures.open_margin_usd, 2)} margin)</span></h2>
          <div className="mt-3 space-y-3">
            {opens.map(p => (
              <article key={p.id} className="rounded-2xl bg-slate-950/70 border border-violet-900/70 p-4">
                <div className="flex flex-wrap items-center gap-2">
                  {p.side === 'short'
                    ? <ArrowDownRight className="w-4 h-4 text-rose-300 shrink-0" aria-hidden />
                    : <ArrowUpRight className="w-4 h-4 text-emerald-300 shrink-0" aria-hidden />}
                  <span className="font-extrabold text-white num">{p.instrument} {p.side} {p.leverage}×</span>
                  <span className={`${chip} bg-violet-500/10 text-violet-200 border-violet-800`}>{p.id}</span>
                  <span className="ml-auto text-[11px] text-slate-500">Opened {ago(p.opened_at)}</span>
                </div>
                <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs sm:grid-cols-3">
                  <div><dt className="text-slate-500">Margin / notional</dt><dd className="font-bold text-slate-100 num mt-0.5">{money(p.margin_usd, 2)} / {money(p.notional_usd, 2)}</dd></div>
                  <div><dt className="text-slate-500">Entry → mark</dt><dd className="font-bold text-slate-100 num mt-0.5">{money(p.entry_price, 2)} → {money(p.mark_price, 2)}</dd></div>
                  <div><dt className="text-slate-500">Liquidation price</dt><dd className="font-bold text-slate-100 num mt-0.5">{money(p.liquidation_price, 2)}</dd></div>
                  <div><dt className="text-slate-500">Liq. distance</dt><dd className={`font-bold num mt-0.5 ${p.liquidation_crossed ? 'text-rose-300' : 'text-slate-100'}`}>{p.liquidation_crossed ? 'CROSSED — settles on next mark' : (p.liq_distance_pct != null ? `${num(p.liq_distance_pct, 1)}%` : '—')}</dd></div>
                  <div><dt className="text-slate-500">Unrealized price P&amp;L</dt><dd className="font-bold num mt-0.5 text-slate-100">{signedMoney(p.unrealized_pnl_usd)}</dd></div>
                  <div><dt className="text-slate-500">Est. funding</dt><dd className="font-bold num mt-0.5 text-slate-100">{signedMoney(p.est_funding_usd)}</dd></div>
                  <div><dt className="text-slate-500">Est. net (fees + funding)</dt><dd className={`font-bold num mt-0.5 ${(p.est_net_pnl_usd ?? 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{signedMoney(p.est_net_pnl_usd)}</dd></div>
                </dl>
                <div className="mt-3 flex justify-end">
                  <button
                    type="button"
                    className={btnGhost}
                    disabled={anyBusy}
                    onClick={() => closePaper(p)}
                    aria-label={`Close ${p.instrument} paper position`}
                  >
                    <X className="w-4 h-4" /> {busy === `close:${p.id}` ? 'Closing…' : 'Close paper'}
                  </button>
                </div>
              </article>
            ))}
            {opens.length === 0 && (
              <EmptyNote
                icon={TrendingUp}
                titleText="No open futures paper positions"
                body="Open one from the paper ticket — it marks unattended on the daemon tick (funding + liquidation checks), and closes here or in the Journal history."
              />
            )}
          </div>
        </section>

        <section className={`${card} !p-4 sm:!p-5`} aria-label="Open a futures paper position">
          <h2 className={title}>Paper ticket</h2>
          <form onSubmit={openPaper} className="mt-3 space-y-3">
            <label className="block">
              <span className="text-xs font-bold text-slate-300">Instrument</span>
              <select className={`${inputCls} mt-1.5`} value={instrument} onChange={e => setInstrument(e.target.value)} aria-label="Instrument">
                {instruments.map(inst => <option key={inst} value={inst}>{inst}/USDT</option>)}
              </select>
            </label>
            <div>
              <span className="text-xs font-bold text-slate-300">Side</span>
              <div className="mt-1.5 grid grid-cols-2 gap-2" role="group" aria-label="Side">
                {[['long', 'Long'], ['short', 'Short']].map(([v, label]) => (
                  <button
                    key={v}
                    type="button"
                    aria-pressed={side === v}
                    onClick={() => setSide(v)}
                    className={`min-h-[48px] rounded-xl border text-sm font-extrabold inline-flex items-center justify-center gap-1.5 ${side === v ? 'bg-violet-500/15 border-violet-500 text-violet-100' : 'bg-slate-950 border-slate-700 text-slate-300 hover:border-slate-500'}`}
                  >
                    {v === 'long' ? <ArrowUpRight className="w-4 h-4" /> : <ArrowDownRight className="w-4 h-4" />} {label}
                  </button>
                ))}
              </div>
            </div>
            <label className="block">
              <span className="text-xs font-bold text-slate-300">Leverage (max {maxLeverage}×)</span>
              <select className={`${inputCls} mt-1.5`} value={leverage} onChange={e => setLeverage(e.target.value)} aria-label="Leverage">
                {[1, 2, 3].filter(v => v <= maxLeverage).map(v => <option key={v} value={v}>{v}×</option>)}
              </select>
            </label>
            <label className="block">
              <span className="text-xs font-bold text-slate-300">Margin (USD, max {money(maxMargin, 0)})</span>
              <input
                type="number" min="1" max={maxMargin} step="10" inputMode="decimal"
                className={`${inputCls} mt-1.5 num`} value={margin}
                onChange={e => setMargin(e.target.value)} aria-label="Margin in dollars"
              />
            </label>
            <button type="submit" className={`${btnPrimary} w-full`} disabled={anyBusy || killSwitch}>
              {busy === 'open' ? 'Opening…' : 'Open paper position'}
            </button>
            <p className="text-[11px] text-slate-500 leading-relaxed">
              Paper only — separate ledger, never spot cash. Guardrails: ≤{maxOpen} open · one per instrument ·
              taker fee {guards.taker_fee_pct_assumed ?? '—'}% assumed per side · funding every {guards.funding_interval_hours ?? 8}h.
            </p>
          </form>
          <div className="mt-4 rounded-2xl border border-rose-800 bg-rose-950/30 p-3">
            <p className="inline-flex items-center gap-1.5 text-xs font-extrabold text-rose-300"><Lock className="w-3.5 h-3.5" /> Live futures: locked</p>
            <p className="mt-1 text-[11px] text-rose-200/70 leading-relaxed">
              No live order path exists in this build. Passing paper evidence only earns the right to ask — live still needs separate written approval.
            </p>
          </div>
        </section>
      </div>

      <section className={card} aria-label="Futures paper evidence">
        <h2 className={title}>Evidence so far <span className="text-slate-500 font-bold normal-case">(funding-costed, expectancy first)</span></h2>
        <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2.5 text-xs sm:grid-cols-4">
          <div><dt className="text-slate-500">Closed trades</dt><dd className="font-extrabold text-white num mt-0.5">{num(evidence.closed_trades ?? 0, 0)}</dd></div>
          <div><dt className="text-slate-500">Expectancy / trade</dt><dd className={`font-extrabold num mt-0.5 ${(evidence.expectancy_usd ?? 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{evidence.closed_trades ? signedMoney(evidence.expectancy_usd) : '—'}</dd></div>
          <div><dt className="text-slate-500">Total net P&amp;L</dt><dd className="font-extrabold num mt-0.5 text-slate-100">{signedMoney(evidence.total_net_pnl_usd)}</dd></div>
          <div><dt className="text-slate-500">Price P&amp;L</dt><dd className="font-extrabold num mt-0.5 text-slate-100">{signedMoney(evidence.total_price_pnl_usd)}</dd></div>
          <div><dt className="text-slate-500">Fees paid</dt><dd className="font-extrabold num mt-0.5 text-slate-100">{money(evidence.total_fees_usd, 2)}</dd></div>
          <div><dt className="text-slate-500"><GlossaryTerm term="funding">Funding received</GlossaryTerm></dt><dd className="font-extrabold num mt-0.5 text-slate-100">{signedMoney(evidence.total_funding_usd)}</dd></div>
          <div><dt className="text-slate-500">Liquidations</dt><dd className="font-extrabold num mt-0.5 text-slate-100">{num(evidence.liquidations ?? 0, 0)}</dd></div>
          <div><dt className="text-slate-500">Win rate</dt><dd className="font-extrabold num mt-0.5 text-slate-100">{evidence.closed_trades ? pct(evidence.win_rate_pct, 1) : '—'}</dd></div>
        </dl>
        {Object.keys(evidence.by_instrument || {}).length > 0 && (
          <p className="mt-3 text-[11px] text-slate-400 leading-relaxed">
            By instrument: {Object.entries(evidence.by_instrument).map(([inst, v]) => `${inst} ${v.closed} closed · net ${signedMoney(v.net_pnl_usd)}`).join(' · ')}
          </p>
        )}
        <p className="mt-2 text-[11px] text-slate-500 leading-relaxed">
          Model {futures.paper_model || 'futures-paper-v1'} · maintenance margin {guards.maintenance_margin_pct_assumed ?? '—'}% assumed ·
          funding accrued at the snapshot rate in 8h steps (labelled simplification) · unattended marks ride the daemon tick.
        </p>
      </section>
    </div>
  );
}
