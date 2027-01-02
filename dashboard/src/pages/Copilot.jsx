import React, { useEffect, useState } from 'react';
import { ArrowDownRight, ArrowUpRight, Check, RefreshCw, Star } from 'lucide-react';
import { api, errText } from '../api';
import { eventLabel, money, pct, signalSide, timeOfDay } from '../utils/format';
import { Bar, EpochWidgets, ErrorNote, FreshChip, StarBtn, btnGhost, btnPrimary, card, chip, title } from '../components/ui';
import { InteractiveChart, TfChips } from '../components/charts';

const PAIRS = {
  BTCUSDT: { label: 'BTC / USD' },
  ETHUSDT: { label: 'ETH / USD' },
  SOLUSDT: { label: 'SOL / USD' },
};

export default function CopilotHome({ U, notify, go, isStarred, toggleStar, items, online, lastSync, now, onRefresh, refreshAll }) {
  const [pair, setPair] = useState('ETHUSDT');
  const [ins, setIns] = useState({ phase: 'idle', assessing: false, executing: false, assessment: null, message: null, error: null });
  const [tf, setTf] = useState('1h');
  const [decided, setDecided] = useState(null);
  const [busy, setBusy] = useState(false);
  const [chart, setChart] = useState({ loading: true, error: null, candles: null, source: null });

  const pending = U.pending;
  const positions = U.positions || [];
  const memePosition = U.memePosition || null;
  const listingPaper = U.listingPaper || [];
  const futuresPaper = U.futuresPaper || [];
  const snap = (U.watchlistSnap || []).find(s => s.symbol === pair);
  const pendingHere = pending && pending.symbol === pair ? pending : null;
  const side = signalSide(pending);

  /* Fresh suggestion → fresh decision state. */
  useEffect(() => { setDecided(null); }, [pending?.id]);

  /* Live candles for the selected pair/timeframe. */
  useEffect(() => {
    let alive = true;
    setChart(c => ({ ...c, loading: true, error: null }));
    api.chart(pair, tf, 80)
      .then(body => { if (alive) setChart({ loading: false, error: null, candles: body.candles, source: body.source }); })
      .catch(e => { if (alive) setChart({ loading: false, error: errText(e, 'Live candles unavailable right now.'), candles: null, source: null }); });
    return () => { alive = false; };
  }, [pair, tf]);

  const instructAssess = async () => {
    setIns((s) => ({ ...s, assessing: true, error: null, message: null }));
    try {
      const r = await api.instruct({ symbol: pair, side: 'LONG', action: 'assess' });
      setIns((s) => ({ ...s, assessing: false, phase: 'assessed', assessment: r?.assessment ?? null }));
    } catch (e) {
      setIns((s) => ({ ...s, assessing: false, error: errText(e, 'Assessment failed — the engine could not run the checks.') }));
    }
  };

  const instructExecute = async () => {
    setIns((s) => ({ ...s, executing: true, error: null }));
    try {
      const r = await api.instruct({ symbol: pair, side: 'LONG', action: 'execute' });
      setIns((s) => ({ ...s, executing: false, phase: 'done', assessment: r?.assessment ?? s.assessment, message: `Paper ${pair} LONG opened at $${Number(r?.position?.entry_price).toFixed(2)} — strategy UserInstructedEntry, stop $${Number(r?.position?.current_stop).toFixed(2)}.` }));
    } catch (e) {
      setIns((s) => ({ ...s, executing: false, error: errText(e, 'Execution blocked — see the assessment reasons below.') }));
    }
  };

  async function decide(d) {
    if (!online) { notify('Engine down — approvals paused.'); return; }
    if (U.kill_switch) { notify('Kill switch is on — resume trading from the header to approve.'); return; }
    if (!pending || busy) return;
    setBusy(true);
    try {
      if (d === 'approved') {
        await api.copilotApprove({ trade_type: pending.trade_type || 'spot' });
        setDecided('approved');
        notify('Approved — paper trade placed.', { label: 'View journal', fn: () => go('journal') });
      } else {
        await api.copilotDismiss();
        setDecided('dismissed');
        notify('Dismissed — no trade placed.');
      }
      refreshAll();
    } catch (e) {
      notify(`Engine refused: ${errText(e)}`);
    } finally {
      setBusy(false);
    }
  }

  /* Keyboard: A = approve, D = dismiss (when not typing) */
  useEffect(() => {
    const h = e => {
      const tag = (e.target?.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea' || e.metaKey || e.ctrlKey || e.altKey) return;
      if (decided || busy || !pending) return;
      if (e.key.toLowerCase() === 'a') decide('approved');
      if (e.key.toLowerCase() === 'd') decide('dismissed');
    };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [decided, busy, pending, online]);

  const wallet = U.wallet;
  const cash = U.cash ?? wallet;
  const deployed = U.deployed;
  const usedUsd = positions.reduce((s, p) => s + (Number(p.size_usd) || 0), 0);
  const exposurePct = wallet ? (usedUsd / wallet) * 100 : 0;
  const exposureLimit = U.riskProfile?.max_system_exposure_pct;

  return (
    <div className="space-y-5">
      <section className={card}>
        <h3 className="text-base font-extrabold text-slate-100">{"\uD83E\uDD16"} Instruct the engine — {pair} LONG (paper)</h3>
        <p className="mt-2 text-sm text-slate-300">
          Two-step: <strong>Assess</strong> runs the same evidence, contradiction, Brain-review, and risk-law checks the engine runs on its own ideas — nothing is placed. <strong>Execute</strong> re-runs every check fresh and opens the paper LONG only on a real Brain APPROVE with the risk law satisfied. Memes stay human-approved on the Meme lane; this card is spot majors only.
        </p>
        <div className="mt-3 flex gap-2">
          <button type="button" className={btnGhost} onClick={instructAssess} disabled={!online || ins.assessing || ins.executing}>
            {ins.assessing ? 'Assessing…' : 'Assess request'}
          </button>
          <button type="button" className={`${btnPrimary} ${!ins.assessment?.executable || ins.executing || ins.assessing || !online || U.kill_switch ? 'opacity-50 cursor-not-allowed' : ''}`} onClick={instructExecute} disabled={!ins.assessment?.executable || ins.executing || ins.assessing || !online || U.kill_switch}>
            {ins.executing ? 'Executing…' : 'Execute (re-checks first)'}
          </button>
        </div>
        {ins.assessment && (
          <dl className="mt-3 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 space-y-1.5 text-xs">
            {[
              ['Brain verdict', `${ins.assessment.brain?.decision ?? '—'}${ins.assessment.brain?.review_available ? '' : ' (review unavailable)'}`],
              ['Confidence / cross-checks', `${ins.assessment.brain?.confidence != null ? `${Math.round(ins.assessment.brain.confidence * 100)}%` : '—'} · ${ins.assessment.contradiction_status ?? '—'}`],
              ['Regime', ins.assessment.regime ?? '—'],
              ['Risk law', ins.assessment.risk?.approved ? `Approved · $${Number(ins.assessment.risk.size_usd).toFixed(2)} · stop $${Number(ins.assessment.risk.stop_price).toFixed(2)}` : `Refused — ${ins.assessment.risk?.reason ?? '—'}`],
              ['Executable', ins.assessment.executable ? 'Yes' : 'No'],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3">
                <dt className="text-slate-500 shrink-0">{k}</dt>
                <dd className="font-bold text-slate-200 num text-right">{v}</dd>
              </div>
            ))}
            {(ins.assessment.blocked_reasons || []).map((r) => (
              <p key={r} className="text-[11px] text-rose-300">Blocked: {r}</p>
            ))}
            <p className="pt-1 text-[11px] leading-relaxed text-slate-400">{ins.assessment.brain?.rationale}</p>
          </dl>
        )}
        {ins.message && <p className="mt-2 text-sm text-emerald-300">{ins.message}</p>}
        {ins.error && <p className="mt-2 text-sm text-rose-300" role="alert">{ins.error}</p>}
      </section>
      <div className="grid gap-5 lg:grid-cols-3">
        <section className={`${card} lg:col-span-2`}>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className={title}>{PAIRS[pair].label}</h2>
            <StarBtn active={isStarred(pair)} onToggle={() => toggleStar(pair)} label={`Star ${pair} in watchlist`} />
            <TfChips tf={tf} setTf={setTf} />
            <span className="ml-auto flex items-center gap-2">
              {snap?.price != null && <span className="font-extrabold text-white num text-sm">{money(snap.price, 2)}</span>}
              {snap?.ret_24h_pct != null && (
                <span className={`inline-flex items-center gap-1 text-sm font-bold num ${snap.ret_24h_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                  {snap.ret_24h_pct >= 0 ? <ArrowUpRight className="w-4 h-4" /> : <ArrowDownRight className="w-4 h-4" />}
                  {pct(snap.ret_24h_pct)} 24h
                </span>
              )}
            </span>
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5 items-center" role="group" aria-label="Chart pair">
            {Object.keys(PAIRS).map(k => (
              <button key={k} onClick={() => setPair(k)} aria-pressed={pair === k}
                className={`min-h-[36px] px-3 rounded-full text-xs font-extrabold num border ${pair === k ? 'bg-slate-100 text-slate-950 border-slate-100' : 'bg-slate-900 text-slate-400 border-slate-700'}`}>
                {k.replace('USDT', '')}
              </button>
            ))}
            <span className="ml-auto"><FreshChip lastSync={lastSync} now={now} onRefresh={onRefresh} source="live exchange candles via the engine" /></span>
          </div>
          <div className="mt-2">
            {chart.loading ? (
              <p className="py-16 text-center text-sm text-slate-400 inline-flex items-center gap-2 w-full justify-center">
                <RefreshCw className="w-4 h-4 animate-spin text-cyan-300" /> Loading live candles…
              </p>
            ) : chart.error ? (
              <ErrorNote titleText={`Couldn’t load ${pair} candles.`} body={chart.error}
                onRetry={() => { setChart(c => ({ ...c, loading: true, error: null })); api.chart(pair, tf, 80).then(b => setChart({ loading: false, error: null, candles: b.candles, source: b.source })).catch(e => setChart({ loading: false, error: errText(e), candles: null, source: null })); }} />
            ) : (
              <InteractiveChart candles={chart.candles}
                entry={pendingHere ? Number(pendingHere.price) : undefined}
                stop={pendingHere ? Number(pendingHere.stop_loss) : undefined}
                label={`${pair} price chart`} />
            )}
            {chart.source && <p className="mt-1 text-[11px] text-slate-600">Source: {chart.source} · {pair} {tf}</p>}
          </div>
          {pendingHere ? (
            <div className="mt-3 grid gap-2 sm:grid-cols-3 text-xs">
              <p className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2 text-slate-300 flex gap-1.5">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" /><span>{pendingHere.deepseek_rationale || 'Setup flagged by the engine.'}</span>
              </p>
              <p className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2 text-slate-300 flex gap-1.5">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" /><span className="num">Cross-checks: {pendingHere.contradiction_status || '—'}</span>
              </p>
              <p className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2 text-slate-300 flex gap-1.5">
                <Check className="w-4 h-4 text-emerald-400 shrink-0" /><span className="num">{pendingHere.strategy} · {pendingHere.timeframe}</span>
              </p>
              {pendingHere.shadow_review && (
                <p className={`rounded-xl bg-slate-950/70 border px-3 py-2 text-slate-300 flex gap-1.5 sm:col-span-3 ${pendingHere.shadow_review.decision === 'VETO' ? 'border-rose-800' : 'border-cyan-800'}`}>
                  <span className="shrink-0"><span className={`${chip} ${pendingHere.shadow_review.decision === 'VETO' ? 'border-rose-800 text-rose-300' : 'border-cyan-700 text-cyan-300'}`}>Shadow Reviewer · advisory</span></span>
                  <span><b className={pendingHere.shadow_review.decision === 'VETO' ? 'text-rose-300' : 'text-cyan-300'}>{pendingHere.shadow_review.decision}</b>{pendingHere.shadow_review.confidence != null ? <span className="num"> at {Math.round(Number(pendingHere.shadow_review.confidence) * 100)}%</span> : null}{pendingHere.shadow_review.rationale ? <span className="text-slate-400"> — {pendingHere.shadow_review.rationale}</span> : null} <span className="text-slate-600">(S2 display only — not enforced, never blocks this suggestion.)</span></span>
                </p>
              )}
            </div>
          ) : pending ? (
            <p className="mt-3 text-xs text-slate-400 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5">
              A suggestion is waiting for <b className="text-slate-200 num">{pending.symbol}</b> — switch the chart pair to see its entry/stop lines.
            </p>
          ) : (
            <p className="mt-3 text-xs text-slate-500 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5">
              No suggestion for this pair right now. When a setup passes the engine’s checks, its rationale, entry and stop appear here.
            </p>
          )}
          <p className="mt-2 text-[11px] text-slate-500 hidden sm:block">Desktop: press <b className="text-slate-300">A</b> to approve, <b className="text-slate-300">D</b> to dismiss. Decisions are recorded by the engine immediately.</p>
        </section>

        <div className="space-y-5">
          <section className="rounded-3xl border border-emerald-800/60 bg-slate-900/80 p-5 shadow-xl">
            <div className="flex items-center justify-between">
              <h2 className={title}>Needs your OK</h2>
              {pending && !decided && <span className={`${chip} bg-emerald-500/10 text-emerald-300 border-emerald-800`}>1 new</span>}
            </div>
            {decided ? (
              <p className="mt-3 text-sm font-bold text-emerald-300 inline-flex items-center gap-1.5">
                <Check className="w-4 h-4" /> {decided === 'approved' ? 'Approved — paper trade placed.' : 'Dismissed — no trade placed.'}
              </p>
            ) : pending ? (
              <>
                <p className="mt-2 text-sm text-slate-300 num">
                  {pending.symbol}{' '}
                  {side && <b className={side === 'LONG' ? 'text-emerald-300' : 'text-rose-300'}>{side}</b>}{' '}
                  · confidence {pending.deepseek_confidence != null ? `${Math.round(pending.deepseek_confidence)}%` : '—'} · risk {money(pending.risk_usd, 2)}
                </p>
                <details className="mt-3 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5">
                  <summary className="text-xs font-extrabold text-cyan-300 cursor-pointer min-h-[36px] inline-flex items-center">
                    Why this suggestion?
                  </summary>
                  <dl className="mt-2 space-y-1.5 text-xs">
                    {[
                      ['Strategy', [pending.strategy, pending.timeframe].filter(Boolean).join(' · ') || '—'],
                      ['Brain verdict', pending.deepseek_decision ? `${pending.deepseek_decision}${pending.deepseek_confidence != null ? ` at ${Math.round(pending.deepseek_confidence)}% confidence` : ''}` : '—'],
                      ...(pending.shadow_review ? [['Shadow Reviewer (S2 advisory)', `${pending.shadow_review.decision}${pending.shadow_review.confidence != null ? ` at ${Math.round(Number(pending.shadow_review.confidence) * 100)}%` : ''} — display only, not enforced`]] : []),
                      ['Cross-checks', pending.contradiction_status || '—'],
                      ['Entry', pending.price != null ? money(pending.price, 2) : '—'],
                      ['Stop', pending.stop_loss != null ? `${money(pending.stop_loss, 2)}${pending.stop_distance_pct != null ? ` (${pending.stop_distance_pct}% away)` : ''}` : '—'],
                      ['Planned size', pending.size_usd != null ? money(pending.size_usd, 2) : '—'],
                      ['Planned risk', pending.risk_usd != null ? money(pending.risk_usd, 2) : '—'],
                    ].map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-3">
                        <dt className="text-slate-500 shrink-0">{k}</dt>
                        <dd className="font-bold text-slate-200 num text-right">{v}</dd>
                      </div>
                    ))}
                    <p className="pt-1 text-[11px] leading-relaxed text-slate-400">
                      {pending.deepseek_rationale || 'No rationale recorded for this suggestion.'}
                    </p>
                    <p className="text-[10px] leading-relaxed text-slate-600">
                      Every figure comes from the engine's own record for this suggestion — missing values show as —, never invented.
                    </p>
                  </dl>
                </details>
                <div className="mt-3 hidden lg:flex gap-2">
                  <button onClick={() => decide('approved')} disabled={!online || busy || U.kill_switch} className={`${btnPrimary} flex-1 ${!online || busy || U.kill_switch ? 'opacity-50 cursor-not-allowed' : ''}`}>
                    <Check className="w-4 h-4" />{busy ? 'Placing…' : 'Approve'}
                  </button>
                  <button onClick={() => decide('dismissed')} disabled={!online || busy || U.kill_switch} className={`${btnGhost} flex-1 ${!online || busy || U.kill_switch ? 'opacity-50 cursor-not-allowed' : ''}`}>Dismiss</button>
                </div>
                <p className="mt-3 text-[11px] text-slate-500 lg:hidden">{online ? 'Use the buttons pinned at the bottom of your screen.' : 'Approvals paused while the engine is unreachable.'}</p>
                {!online && <p className="mt-2 text-[11px] text-rose-300 font-bold hidden lg:block">Approvals paused — engine unreachable.</p>}
                {U.kill_switch && <p className="mt-2 text-[11px] text-rose-300 font-bold">Kill switch is on — resume trading from the header to approve.</p>}
              </>
            ) : (
              <p className="mt-2 text-sm text-slate-400 leading-relaxed">
                Nothing waiting. The engine prepares a suggestion only when a setup passes its volume and safety checks — you’ll be the one to approve it.
              </p>
            )}
          </section>

          <section className={card}>
            <h2 className={title}>Your money</h2>
            <p className="mt-2 text-2xl font-extrabold text-white num">{money(cash)}</p>
            <p className="text-xs text-slate-400">
              Paper cash{deployed ? ` · ${money(deployed)} in open spot trades · equity ${money(wallet)}` : ''} · {positions.length} open majors trade{positions.length === 1 ? '' : 's'}
              {memePosition ? ` · 1 meme (${memePosition.symbol || 'token'})` : ''}
              {listingPaper.length ? ` · ${listingPaper.length} listing` : ''}
              {futuresPaper.length ? ` · ${futuresPaper.length} futures` : ''}
              {positions.length === 0 && !memePosition && !listingPaper.length && !futuresPaper.length ? ' — all in USDT' : ''}
            </p>
            <div className="mt-3 space-y-1">
              <div className="flex justify-between text-[11px] text-slate-400">
                <span>Exposure used</span>
                <span className="num">{exposureLimit ? `${exposurePct.toFixed(1)}% of ${exposureLimit}% safety limit` : `${exposurePct.toFixed(1)}%`}</span>
              </div>
              <Bar pct={exposureLimit ? (exposurePct / exposureLimit) * 100 : exposurePct} color="bg-emerald-400" />
            </div>
            {positions.map((p, i) => (
              <p key={i} className="mt-2 flex flex-wrap justify-between gap-x-3 gap-y-0.5 text-xs rounded-lg bg-slate-950/70 border border-slate-800 px-3 py-2">
                <span className="text-slate-300 num font-bold">{p.symbol} {p.side || ''}</span>
                <span className="text-slate-400 num">{money(p.size_usd, 2)} · stop {money(p.current_stop, 2)}</span>
              </p>
            ))}
            {memePosition && (
              <p className="mt-2 flex flex-wrap justify-between gap-x-3 gap-y-0.5 text-xs rounded-lg bg-amber-950/40 border border-amber-800 px-3 py-2">
                <span className="text-amber-200 num font-bold">Meme paper · {memePosition.symbol || memePosition.name || 'token'} {memePosition.status || ''}</span>
                <span className="text-amber-100/80 num">{money(memePosition.initial_amount_usd)} in · entry {money(memePosition.entry_price_usd)} · now {money(memePosition.current_price_usd)}</span>
              </p>
            )}
            {listingPaper.map((p, i) => (
              <p key={`l${i}`} className="mt-2 flex flex-wrap justify-between gap-x-3 gap-y-0.5 text-xs rounded-lg bg-cyan-950/40 border border-cyan-900 px-3 py-2">
                <span className="text-cyan-200 num font-bold">Listing paper · {p.symbol || p.candidate_id} {p.venue || ''}</span>
                <span className="text-cyan-100/80 num">{money(p.stake_usd)} @ {money(p.effective_entry_price)}</span>
              </p>
            ))}
            {futuresPaper.map((p, i) => (
              <p key={`f${i}`} className="mt-2 flex flex-wrap justify-between gap-x-3 gap-y-0.5 text-xs rounded-lg bg-violet-950/40 border border-violet-900 px-3 py-2">
                <span className="text-violet-200 num font-bold">Futures paper · {p.instrument} {p.side || ''} {p.leverage ? `${p.leverage}×` : ''}</span>
                <span className="text-violet-100/80 num">{money(p.margin_usd)} margin @ {money(p.entry_price, 2)}</span>
              </p>
            ))}
            {U.riskProfile?.max_daily_loss_pct != null && (
              <p className="mt-2 text-[11px] text-slate-500">Daily safety limit {U.riskProfile.max_daily_loss_pct}% — trading pauses automatically if the day’s losses reach it.</p>
            )}
          </section>

          <EpochWidgets listingReport={U.listingReport} memeGate={U.memeGate} />

          <section className={card}>
            <h2 className={title}>Your watchlist</h2>
            <div className="mt-3 space-y-2">
              {items.filter(i => i.star).slice(0, 4).map(i => (
                <p key={i.id} className="flex items-center gap-2 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2 text-sm">
                  <Star className="w-4 h-4 text-amber-300 fill-amber-300 shrink-0" />
                  <span className="font-bold text-white num flex-1 min-w-0 truncate">{i.id}</span>
                  <span className="ml-auto shrink-0 font-bold num text-white">{i.display || money(i.price)}</span>
                  {i.chg != null && <span className={`text-[11px] font-bold num shrink-0 ${i.chg >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{pct(i.chg)}</span>}
                </p>
              ))}
              {items.filter(i => i.star).length === 0 && <p className="text-xs text-slate-500">Nothing starred yet — tap ☆ anywhere.</p>}
            </div>
          </section>
        </div>
      </div>

      <section className={card}>
        <h2 className={title}>Latest activity</h2>
        <div className="mt-3 space-y-2">
          {(U.journal || []).slice(0, 3).map((j, i) => (
            <p key={i} className="flex gap-3 text-sm rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5">
              <span className="text-slate-500 num w-10 shrink-0">{timeOfDay(j.timestamp)}</span>
              <span className="text-slate-200">{eventLabel(j.event)}{j.data?.symbol ? <span className="text-slate-400"> · {j.data.symbol}</span> : null}</span>
            </p>
          ))}
          {!U.journal?.length && <p className="text-sm text-slate-500">No activity recorded yet — the journal fills as the engine acts.</p>}
        </div>
      </section>

      {pending && !decided && (
        <div className="fixed inset-x-0 lg:hidden z-30 border-t border-slate-700 bg-panel/95 backdrop-blur px-4 py-3 flex gap-2" style={{ bottom: 'calc(62px + env(safe-area-inset-bottom))' }}>
          <button onClick={() => decide('approved')} disabled={!online || busy || U.kill_switch} className={`${btnPrimary} flex-1 ${!online || busy || U.kill_switch ? 'opacity-50 cursor-not-allowed' : ''}`}>
            <Check className="w-4 h-4" />Approve {pending.symbol} {side || ''}
          </button>
          <button onClick={() => decide('dismissed')} disabled={!online || busy || U.kill_switch} className={`${btnGhost} flex-1 ${!online || busy || U.kill_switch ? 'opacity-50 cursor-not-allowed' : ''}`}>Dismiss</button>
        </div>
      )}
      {pending && !decided && <div className="h-20 lg:hidden" aria-hidden />}
    </div>
  );
}
