import React, { useEffect, useState } from 'react';
import { Download, RefreshCw, ScrollText } from 'lucide-react';
import { HISTORY_KINDS, dateTimeOf, eventGroup, eventLabel, kindLabel, money, num, reasonLabel, signedMoney, timeOfDay } from '../utils/format';
import { api, errText } from '../api';
import { EmptyNote, ErrorNote, FreshChip, GlossaryTerm, card } from '../components/ui';
import { EquityChart, usePullRefresh } from '../components/charts';

const TAG_CLS = {
  Decision: 'text-cyan-300',
  Trade: 'text-emerald-300',
  Update: 'text-slate-400',
};

function rowDetail(j) {
  const d = j.data || {};
  const parts = [];
  if (d.symbol) parts.push(d.symbol);
  if (d.venue) parts.push(String(d.venue).toLowerCase());
  if (d.title) parts.push(String(d.title).length > 60 ? `${String(d.title).slice(0, 60)}…` : String(d.title));
  if (d.side) parts.push(d.side);
  if (d.amount_usd != null) parts.push(money(d.amount_usd, 2));
  if (d.pnl_usd != null) parts.push(`PnL ${signedMoney(d.pnl_usd)}`);
  if (d.net_profit_usd != null) parts.push(`PnL ${signedMoney(d.net_profit_usd)}`);
  if (d.reason) parts.push(String(d.reason));
  return parts.join(' · ');
}


function fmtHold(seconds) {
  if (seconds == null) return '—';
  const m = Math.round(seconds / 60);
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  if (h < 48) return `${h}h ${m % 60}m`;
  return `${Math.floor(h / 24)}d ${h % 24}h`;
}

const KIND_CLS = {
  majors: 'text-cyan-300',
  meme: 'text-amber-300',
  listing: 'text-violet-300',
  futures: 'text-sky-300',
  shadow: 'text-slate-400',
};

// Price formatting that survives meme-scale numbers (no $0.00 lies).
function px(v) {
  if (v == null) return '—';
  const a = Math.abs(v);
  return money(v, a < 0.01 ? 8 : a < 1 ? 4 : 2);
}

function tradeDetail(t) {
  const parts = [];
  if (t.entry_price != null && t.exit_price != null) {
    parts.push(`${px(t.entry_price)} → ${px(t.exit_price)}`);
  } else if (t.exit_price != null) {
    parts.push(`exit ${px(t.exit_price)}`);
  }
  if (t.size_usd != null) parts.push(`${money(t.size_usd, 2)} size`);
  if (t.kind === 'futures') {
    if (t.leverage != null) parts.push(`${num(t.leverage, 1)}×`);
    if (t.margin_usd != null) parts.push(`${money(t.margin_usd, 2)} margin`);
    if (t.fees_usd != null) parts.push(`fees ${money(t.fees_usd, 2)}`);
    if (t.funding_usd != null) parts.push(`funding ${signedMoney(t.funding_usd)}`);
    if (t.liquidation) parts.push('liquidated');
  }
  if (t.kind === 'shadow' && t.sleeve) parts.push(`sleeve ${String(t.sleeve)}`);
  if (t.season) parts.push('season evidence');
  if (t.venue) parts.push(String(t.venue).toLowerCase());
  const r = reasonLabel(t.reason);
  if (r) parts.push(r);
  return parts.join(' · ');
}

/* S4 Reflector narration states, in the engine's own words. */
const NARRATION_REASONS = {
  no_llm_provider: 'no LLM provider configured (the deterministic mock brain abstains by design)',
  role_disabled: 'the Reflector role is kill-switched off (S3NTINEL_DISABLE_ROLES)',
  no_closed_trades: 'no closed trades to narrate yet',
  provider_error: 'the LLM provider could not be reached',
  validator_failed: 'the draft narration contained numbers not in the journal facts, so it was withheld',
  bad_payload: 'the LLM returned an unusable response',
  bad_report: 'reflection report unavailable',
  internal_error: 'narration failed internally',
};

/* Phase A2: deterministic reflection — postmortems + weekly digest
 * computed engine-side from journal rows only. S4 adds labelled AI
 * commentary over those same facts (numbers pinned + validated). */
function ReflectionCard() {
  const [state, setState] = useState({ phase: 'loading', data: null, error: null });
  const load = () => {
    setState(s => ({ ...s, phase: 'loading', error: null }));
    api.reflection()
      .then(data => setState({ phase: 'ready', data, error: null }))
      .catch(e => setState({ phase: 'error', data: null, error: errText(e, 'Reflection report unavailable.') }));
  };
  useEffect(() => { load(); }, []);
  const d = state.data;
  const sum = d?.summary;
  const closed = sum?.closed_trades || 0;
  return (
    <section className={card}>
      <h2 className="text-sm font-extrabold text-white tracking-wide">Reflection — what your trades teach</h2>
      <p className="mt-0.5 text-[11px] text-slate-500">Computed deterministically from the journal — every number traces to a recorded trade. Nothing is estimated.</p>
      {state.phase === 'loading' && <p className="mt-3 text-xs text-slate-400 inline-flex items-center gap-2"><RefreshCw className="w-4 h-4 animate-spin text-cyan-300" /> Building reflection report from the journal…</p>}
      {state.phase === 'error' && <div className="mt-3"><ErrorNote titleText="Reflection report unavailable." body={state.error} onRetry={load} /></div>}
      {state.phase === 'ready' && d && d.available === false && <div className="mt-3"><ErrorNote titleText="Reflection report unavailable." body={d.error || d.error_type || 'The engine could not build the report.'} onRetry={load} /></div>}
      {state.phase === 'ready' && d?.available && (
        closed === 0 ? (
          <p className="mt-3 text-xs text-slate-500 leading-relaxed">No closed trades yet — postmortems and the weekly digest build themselves from real closes as paper trades happen. Nothing is seeded.</p>
        ) : (
          <>
            <ul className="mt-3 space-y-1">
              {(d.digest_lines || []).map((line, i) => (
                <li key={i} className="text-sm text-slate-300 leading-relaxed">· {line}</li>
              ))}
            </ul>
            {d.narration && (
              <div className="mt-3 rounded-xl bg-slate-950/70 border border-slate-800 py-2 px-3">
                <p className="flex items-center gap-2 text-[10px] font-extrabold uppercase tracking-widest text-sky-400">
                  <Sparkles className="w-3 h-3" /> AI commentary
                  {d.narration.available && d.narration.cached && <span className="normal-case tracking-normal text-slate-500">· cached</span>}
                </p>
                {d.narration.available ? (
                  <>
                    <p className="mt-1.5 text-sm text-slate-200 leading-relaxed">{d.narration.narration}</p>
                    {d.narration.takeaways?.length > 0 && (
                      <ul className="mt-1.5 space-y-0.5">
                        {d.narration.takeaways.map((t, i) => (
                          <li key={i} className="text-xs text-slate-400 leading-relaxed">· {t}</li>
                        ))}
                      </ul>
                    )}
                    <p className="mt-1.5 text-[10px] leading-relaxed text-slate-500">
                      Numbers pinned to journal facts and machine-validated{d.narration.provider ? ` · provider ${d.narration.provider}` : ''}. Commentary only — it never changes a trade.
                    </p>
                  </>
                ) : (
                  <p className="mt-1.5 text-[11px] text-slate-500 leading-relaxed">
                    AI narration unavailable: {NARRATION_REASONS[d.narration.reason] || d.narration.reason || 'unknown reason'}. The deterministic report above is unaffected.
                  </p>
                )}
              </div>
            )}
            <div className="mt-3 grid grid-cols-2 sm:grid-cols-4 gap-2 text-center">
              {[
                ['Avg expectancy', sum.expectancy_r != null ? `${sum.expectancy_r >= 0 ? '+' : ''}${num(sum.expectancy_r, 2)}R` : '—'],
                ['Best trade', d.best_trade ? `${d.best_trade.symbol} ${d.best_trade.pnl_r >= 0 ? '+' : ''}${num(d.best_trade.pnl_r, 2)}R` : '—'],
                ['Worst trade', d.worst_trade ? `${d.worst_trade.symbol} ${num(d.worst_trade.pnl_r, 2)}R` : '—'],
                ['Losing streak', String(sum.longest_losing_streak ?? '—')],
              ].map(([k, v]) => (
                <div key={k} className="rounded-xl bg-slate-950/70 border border-slate-800 py-2 px-1">
                  <p className="text-[10px] uppercase tracking-widest text-slate-500">{k}</p>
                  <p className="text-sm font-extrabold text-white num mt-0.5 truncate">{v}</p>
                </div>
              ))}
            </div>
            {d.by_exit_reason?.length > 0 && (
              <div className="mt-3 space-y-1.5">
                {d.by_exit_reason.map(r => (
                  <p key={r.reason} className="flex justify-between gap-3 text-xs rounded-lg bg-slate-950/70 border border-slate-800 px-3 py-2">
                    <span className="text-slate-300 capitalize">{String(r.reason).replace(/_/g, ' ')} <span className="text-slate-500">×{r.trades}</span></span>
                    <span className={`num font-bold ${r.total_pnl_usd >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{signedMoney(r.total_pnl_usd)}</span>
                  </p>
                ))}
              </div>
            )}
            <h3 className="mt-4 text-[11px] font-extrabold uppercase tracking-widest text-slate-500">Latest postmortems</h3>
            <div className="mt-2 space-y-1.5">
              {(d.postmortems || []).slice(0, 5).map((p, i) => (
                <div key={i} className="rounded-lg bg-slate-950/70 border border-slate-800 px-3 py-2 text-xs">
                  <p className="flex flex-wrap justify-between gap-x-3 gap-y-0.5">
                    <span className="font-bold text-slate-200 num">{p.symbol} {p.side || ''}</span>
                    <span className={`num font-bold ${p.pnl_r != null ? (p.pnl_r >= 0 ? 'text-emerald-300' : 'text-rose-300') : 'text-slate-400'}`}>
                      {p.pnl_r != null ? `${p.pnl_r >= 0 ? '+' : ''}${num(p.pnl_r, 2)}R` : (p.pnl_usd != null ? signedMoney(p.pnl_usd) : '—')}
                    </span>
                  </p>
                  <p className="mt-0.5 text-slate-500 num">
                    {p.entry_price != null ? money(p.entry_price, 2) : '—'} → {p.exit_price != null ? money(p.exit_price, 2) : '—'}
                    {p.exit_reason ? ` · ${String(p.exit_reason).replace(/_/g, ' ')}` : ''}
                    {` · held ${fmtHold(p.hold_seconds)}`}
                    {p.signals_prepared_during_hold != null ? ` · ${p.signals_prepared_during_hold} signal${p.signals_prepared_during_hold === 1 ? '' : 's'} while open` : ''}
                  </p>
                  {p.similar_cases?.length > 0 && (
                    <p className="mt-0.5 text-[11px] text-slate-600 num">
                      Similar past: {p.similar_cases.map(c => `${c.symbol} ${c.side || ''} ${c.pnl_r != null ? `${c.pnl_r >= 0 ? '+' : ''}${num(c.pnl_r, 2)}R` : (c.pnl_usd != null ? signedMoney(c.pnl_usd) : '—')}${c.exit_reason ? ` (${String(c.exit_reason).replace(/_/g, ' ')})` : ''}`).join(' · ')}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </>
        )
      )}
    </section>
  );
}

export default function JournalPage({ U, lastSync, now, onRefresh, refreshAll, notify }) {
  const [filter, setFilter] = useState('ALL');
  const [kindFilter, setKindFilter] = useState('ALL');
  const [hist, setHist] = useState(null);
  const [histError, setHistError] = useState(null);
  const loadHist = () => {
    setHistError(null);
    api.tradeHistory()
      .then(h => { setHist(h); setHistError(null); })
      .catch(e => setHistError(errText(e, 'Trade history unavailable.')));
  };
  useEffect(() => { loadHist(); }, []);
  const pull = usePullRefresh(refreshAll);
  const rows = (U.journal || []).filter(j => filter === 'ALL' || eventGroup(j.event) === filter.replace('Decisions', 'Decision').replace('Trades', 'Trade').replace('System', 'Update'));
  const s = U.journalSummary || {};
  const curve = s.equity_curve || [];
  const totalPnl = (Number(s.total_pnl_usd) || 0) + (Number(s.meme_pnl_usd) || 0);
  const closedAll = (s.closed_trades || 0) + (s.meme_closed_trades || 0);
  const histTrades = hist?.trades || [];
  const histAggs = hist?.aggregates || {};
  const histKinds = Object.keys(HISTORY_KINDS).filter(k => histAggs[k]);
  const shownTrades = (kindFilter === 'ALL' ? histTrades : histTrades.filter(t => t.kind === kindFilter)).slice(0, 100);

  function exportMd() {
    const lines = (U.journal || []).map(j =>
      `- ${dateTimeOf(j.timestamp)} [${eventGroup(j.event)}] ${eventLabel(j.event, j.data)}${rowDetail(j) ? ` — ${rowDetail(j)}` : ''} (${j.event})`);
    const md = `# S3ntinel journal — exported ${new Date(now).toUTCString()}\n\n` +
      (hist
        ? `Closed trades (all modes): ${hist.total_trades} · Total PnL (all modes): ${signedMoney(hist.total_net_pnl_usd)} · Expectancy/trade (majors): ${s.closed_trades ? signedMoney(s.expectancy_usd) : '—'}\n\n`
        : `Closed (majors + meme): ${closedAll} · Total PnL (majors + meme): ${signedMoney(totalPnl)} · Expectancy/trade (majors): ${s.closed_trades ? signedMoney(s.expectancy_usd) : '—'}\n\n`) +
      (lines.length ? lines.join('\n') : 'No entries yet.');
    const url = URL.createObjectURL(new Blob([md], { type: 'text/markdown' }));
    const a = document.createElement('a');
    a.href = url; a.download = 's3ntinel-journal.md'; a.click();
    URL.revokeObjectURL(url);
    notify('Journal exported (.md)');
  }

  return (
    <div className="space-y-5 max-w-5xl mx-auto" {...pull.handlers}>
      {pull.indicator}
      <div className="flex flex-wrap items-center gap-3">
        <div>
          <h1 className="text-xl font-extrabold text-white">Journal</h1>
          <p className="text-sm text-slate-400 mt-0.5">Plain-English record of what S3ntinel did and why. <span className="text-slate-500">Pull down to refresh.</span></p>
        </div>
        <span className="ml-auto flex items-center gap-2">
          <FreshChip lastSync={lastSync} now={now} onRefresh={onRefresh} source="engine execution journal" />
          <button onClick={exportMd} className="min-h-[44px] px-3.5 rounded-xl bg-slate-800 border border-slate-700 text-xs font-bold text-slate-200 inline-flex items-center gap-1.5">
            <Download className="w-4 h-4" /> Export
          </button>
        </span>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 text-center">
        {[['Closed (majors + meme)', closedAll ? String(closedAll) : '0'],
          ['Expectancy / trade (majors)', s.closed_trades ? signedMoney(s.expectancy_usd) : '—'],
          ['Win rate (majors)', s.closed_trades ? `${num(s.win_rate_pct, 1)}%` : '—'],
          ['Total PnL (majors + meme)', closedAll ? signedMoney(totalPnl) : '—']].map(([k, v]) => (
          <div key={k} className="rounded-2xl bg-slate-900/80 border border-slate-800 py-3 px-2">
            <p className="text-[10px] uppercase tracking-widest text-slate-500 inline-flex items-center">
              {k.startsWith('Expectancy') ? <><GlossaryTerm term="expectancy">Expectancy</GlossaryTerm><span className="-ml-1">/ trade (majors)</span></> : k}
            </p>
            <p className="text-lg font-extrabold text-white num mt-0.5">{v}</p>
          </div>
        ))}
      </div>
      {(s.meme_closed_trades > 0 || s.max_drawdown_usd > 0) && (
        <p className="text-[11px] text-slate-500 num">
          {s.meme_closed_trades ? `Meme lane: ${s.meme_closed_trades} closed · ${signedMoney(s.meme_pnl_usd)} · expectancy ${signedMoney(s.meme_expectancy_usd)}. ` : ''}
          {s.max_drawdown_usd > 0 ? `Worst peak-to-trough dip (majors): ${money(s.max_drawdown_usd, 2)}.` : ''}
        </p>
      )}

      <section className={card}>
        <h2 className="text-sm font-extrabold text-white tracking-wide">Equity curve <span className="text-slate-500 font-bold">(majors + meme, cumulative)</span></h2>
        {curve.length > 0 ? (
          <div className="mt-3">
            <EquityChart curve={curve} />
            <p className="mt-1 text-[11px] text-slate-500 num">{curve.length} closed trade{curve.length === 1 ? '' : 's'} · ends at {signedMoney(curve[curve.length - 1].cum_pnl_usd)}</p>
          </div>
        ) : (
          <p className="mt-3 text-xs text-slate-500 leading-relaxed">
            The curve appears after the first closed paper trade — it is drawn only from real closes, never seeded.
          </p>
        )}
      </section>

      <section className={card}>
        <h2 className="text-sm font-extrabold text-white tracking-wide">Trade history — all modes</h2>
        <p className="mt-0.5 text-[11px] text-slate-500 leading-relaxed">
          Every closed trade the bot has taken — majors, meme, listing, futures paper and shadow research.
          Shadow trades are paper research only; they never count toward live-trading gates.
          {hist && hist.available ? ` · ${hist.total_trades} closed · net ${signedMoney(hist.total_net_pnl_usd)} (all modes)` : ''}
        </p>
        {hist === null && !histError && <p className="mt-3 text-xs text-slate-400 inline-flex items-center gap-2"><RefreshCw className="w-4 h-4 animate-spin text-cyan-300" /> Loading trade history…</p>}
        {histError && <div className="mt-3"><ErrorNote titleText="Trade history unavailable." body={histError} onRetry={loadHist} /></div>}
        {hist && !histError && hist.available === false && <div className="mt-3"><ErrorNote titleText="Trade history unavailable." body="The engine could not read the journal." onRetry={loadHist} /></div>}
        {hist && hist.available && hist.total_trades === 0 && (
          <p className="mt-3 text-xs text-slate-500 leading-relaxed">No closed trades yet in any mode — this list builds itself from real closes as paper trades finish. Nothing is seeded.</p>
        )}
        {hist && hist.available && hist.total_trades > 0 && (
          <>
            <div className="mt-3 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2 text-center">
              {histKinds.map(k => {
                const a = histAggs[k];
                return (
                  <div key={k} className="rounded-xl bg-slate-950/70 border border-slate-800 py-2 px-1">
                    <p className={`text-[10px] uppercase tracking-widest font-bold ${KIND_CLS[k] || 'text-slate-400'}`}>{kindLabel(k)}</p>
                    <p className="text-sm font-extrabold text-white num mt-0.5">{a.count} closed</p>
                    <p className={`text-xs font-bold num ${a.net_pnl_usd >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{signedMoney(a.net_pnl_usd)}</p>
                    <p className="text-[10px] text-slate-500 num">avg {signedMoney(a.avg_pnl_usd)}</p>
                  </div>
                );
              })}
            </div>
            <div className="mt-3 flex flex-wrap gap-1.5" role="group" aria-label="Trade history filter">
              {['ALL', ...histKinds].map(k => (
                <button key={k} onClick={() => setKindFilter(k)} aria-pressed={kindFilter === k}
                  className={`min-h-[44px] px-4 rounded-full text-xs font-bold border ${kindFilter === k ? 'bg-cyan-500 text-slate-950 border-cyan-400' : 'bg-slate-800 text-slate-300 border-slate-700'}`}>
                  {k === 'ALL' ? 'All modes' : kindLabel(k)}
                </button>
              ))}
            </div>
            <div className="mt-3 space-y-2">
              {shownTrades.map((t, i) => (
                <div key={i} className="flex gap-3 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-3">
                  <span className="text-xs text-slate-500 num w-10 shrink-0 pt-0.5">{timeOfDay(t.closed_at)}</span>
                  <span className={`text-[10px] font-extrabold uppercase tracking-wider w-[70px] shrink-0 pt-0.5 ${KIND_CLS[t.kind] || 'text-slate-400'}`}>{kindLabel(t.kind)}</span>
                  <span className="flex-1 min-w-0">
                    <span className="block text-sm font-bold text-slate-100 num truncate">{t.symbol}{t.side ? <span className="text-slate-400 font-semibold"> · {String(t.side).toLowerCase()}</span> : null}</span>
                    <span className="block text-xs text-slate-500 num leading-relaxed">{tradeDetail(t) || '—'}</span>
                  </span>
                  <span className="text-right shrink-0">
                    <span className={`block text-sm font-extrabold num ${t.pnl_usd >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>{signedMoney(t.pnl_usd)}</span>
                    <span className="block text-[10px] text-slate-500 num">{dateTimeOf(t.closed_at)}</span>
                  </span>
                </div>
              ))}
            </div>
            {shownTrades.length < (kindFilter === 'ALL' ? hist.total_trades : (histAggs[kindFilter]?.count || 0)) && (
              <p className="mt-2 text-[11px] text-slate-500">Showing the latest {shownTrades.length} — export the journal (.md) above for the full record.</p>
            )}
          </>
        )}
      </section>

      <ReflectionCard />

      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Journal filter">
        {['ALL', 'Decisions', 'Trades', 'System'].map(f => (
          <button key={f} onClick={() => setFilter(f)} aria-pressed={filter === f}
            className={`min-h-[44px] px-4 rounded-full text-xs font-bold border ${filter === f ? 'bg-cyan-500 text-slate-950 border-cyan-400' : 'bg-slate-800 text-slate-300 border-slate-700'}`}>{f}</button>
        ))}
      </div>

      <section className={card}>
        <h2 className="text-sm font-extrabold text-white tracking-wide">Activity log</h2>
        <p className="mt-0.5 mb-3 text-[11px] text-slate-500 leading-relaxed">Raw engine events, newest first — decisions, trades and system updates, not just closes.</p>
        <div className="space-y-2">
          {rows.length === 0 && <EmptyNote icon={ScrollText} titleText="Nothing in this view" body="The journal only shows things that actually happened." />}
          {rows.map((j, i) => {
            const grp = eventGroup(j.event);
            const detail = rowDetail(j);
            return (
              <div key={i} className="flex gap-3 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-3">
                <span className="text-xs text-slate-500 num w-10 shrink-0 pt-0.5">{timeOfDay(j.timestamp)}</span>
                <span className={`text-[10px] font-extrabold uppercase tracking-wider w-16 shrink-0 pt-0.5 ${TAG_CLS[grp]}`}>{grp}</span>
                <span className="flex-1 min-w-0 text-sm text-slate-200 leading-relaxed">
                  {eventLabel(j.event, j.data)}
                  {detail && <span className="text-slate-400 num"> · {detail}</span>}
                </span>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
