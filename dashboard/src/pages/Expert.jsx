import React, { useEffect, useRef, useState } from 'react';
import {
  ArrowUpRight, ArrowDownRight, Bell, Calculator, FlaskConical,
  PenLine, PiggyBank, RefreshCw, TrendingUp, Waves,
} from 'lucide-react';
import { api, errText } from '../api';
import { money, num, pct, signedMoney, timeOfDay } from '../utils/format';
import { ErrorNote, FreshChip, GlossaryTerm, StarBtn, Toggle, btnPrimary, card, chip } from '../components/ui';
import { CandleChart, TfChips } from '../components/charts';

const FAMILIES = [
  ['market', 'Market'], ['derivative', 'Derivatives'], ['macro', 'Macro'],
  ['onchain', 'On-chain & whales'], ['sentiment', 'Sentiment'], ['news', 'News'],
];
const FAMILY_COLORS = {
  market: 'text-cyan-300', derivative: 'text-violet-300', macro: 'text-amber-300',
  onchain: 'text-emerald-300', sentiment: 'text-rose-300', news: 'text-slate-300',
};

function ManualEntryCard({ notify, offline, killOn, refreshAll }) {
  const [pairId, setPairId] = useState('ETHUSDT');
  const [busy, setBusy] = useState(false);
  const [placed, setPlaced] = useState(null);
  const [error, setError] = useState(null);

  async function submit() {
    if (offline) { notify('Engine down — entries paused.'); return; }
    if (killOn) { notify('Kill switch is on — entries paused. Resume trading from the header.'); return; }
    setBusy(true); setError(null); setPlaced(null);
    try {
      const body = await api.manualEntry({ symbol: pairId, trade_type: 'spot' });
      const pos = (body.state?.active_positions || []).find(p => p.symbol === pairId)
        || body.position || body.state?.active_position;
      setPlaced(pos || { symbol: pairId });
      notify(`Paper entry placed: LONG ${pairId} (engine-sized).`);
      refreshAll();
    } catch (e) {
      setError(errText(e, 'Entry refused.'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={`${card} !p-4`}>
      <h2 className="text-xs font-extrabold text-white tracking-widest uppercase px-1 flex items-center gap-1.5">
        <PenLine className="w-4 h-4 text-cyan-300" /> Manual paper entry
      </h2>
      <p className="text-[11px] text-slate-500 px-1 mt-1 leading-relaxed">
        Expert-only. Spot LONG only — the engine sizes the entry from your risk settings and checks
        the kill switch, exposure caps and real prices before filling. Refusals are shown verbatim.
      </p>
      <div className="mt-3 flex flex-wrap gap-1.5 px-1" role="group" aria-label="Pair">
        {['BTCUSDT', 'ETHUSDT', 'SOLUSDT'].map(k => (
          <button key={k} onClick={() => { setPairId(k); setPlaced(null); setError(null); }} aria-pressed={pairId === k}
            className={`min-h-[40px] px-3 rounded-full text-xs font-extrabold num border ${pairId === k ? 'bg-cyan-500 text-slate-950 border-cyan-400' : 'bg-slate-900 text-slate-400 border-slate-700'}`}>
            {k.replace('USDT', '')}
          </button>
        ))}
        <span className={`${chip} bg-emerald-500/10 text-emerald-300 border-emerald-800 ml-auto`}>LONG · spot</span>
      </div>
      {placed && (
        <p className="mt-3 mx-1 rounded-xl border border-emerald-800 bg-emerald-950/40 px-3 py-2.5 text-xs font-bold text-emerald-200 num">
          Filled (paper): LONG {placed.symbol || pairId}
          {placed.entry_price != null ? ` @ ${money(placed.entry_price, 2)}` : ''}
          {placed.current_stop != null ? ` · stop ${money(placed.current_stop, 2)}` : ''}
          {placed.size_usd != null ? ` · ${money(placed.size_usd, 2)}` : ''} — refresh mirrors the engine ledger.
        </p>
      )}
      {error && (
        <div className="mt-3 mx-1"><ErrorNote titleText="Engine refused this entry." body={error} /></div>
      )}
      <button onClick={submit} disabled={offline || busy || killOn}
        className={`${btnPrimary} w-full mt-3 ${offline || busy || killOn ? 'opacity-50 cursor-not-allowed' : ''}`}>
        {busy ? 'Placing…' : `Place paper entry${offline ? ' (offline)' : killOn ? ' (kill switch on)' : ''}`}
      </button>
      {killOn && <p className="mt-2 px-1 text-[11px] font-bold text-rose-300">Kill switch on — entries paused. Resume from the header.</p>}
      <p className="mt-2 px-1 text-[10px] text-slate-600">Switch to Expert mode in Settings if the engine refuses with a mode message.</p>
    </section>
  );
}

function CarryCard({ btcPrice }) {
  const [rate, setRate] = useState(0.018);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  async function run() {
    if (btcPrice == null) { setError('BTC spot price not loaded yet — wait for the watchlist refresh, then retry.'); return; }
    setBusy(true); setError(null);
    try {
      const body = await api.fundingCarry({ funding_rate_8h_pct: rate, spot_price: btcPrice });
      setResult(body.evaluation);
    } catch (e) {
      setError(errText(e, 'Carry simulation failed.'));
    } finally {
      setBusy(false);
    }
  }

  const capital = Number(result?.total_capital_usd) || 0;
  const gross = Number(result?.projected_30d_yield_usd) || 0;
  const feesEst = capital * 0.002 * 4;
  const net = gross - feesEst;

  return (
    <section className={`${card} !p-4`}>
      <h2 className="text-xs font-extrabold text-white tracking-widest uppercase px-1 flex items-center gap-1.5">
        <PiggyBank className="w-4 h-4 text-emerald-300" /> Funding carry <GlossaryTerm term="funding">(sim)</GlossaryTerm>
      </h2>
      <p className="text-[11px] text-slate-500 px-1 mt-1 leading-relaxed">
        Paper rehearsal. The engine sizes it from your paper equity, capped by your exposure limit —
        funding arrives minus fees, and thin rates don’t survive them.
      </p>
      <div className="mt-3 space-y-3 px-1 text-xs">
        <label className="block">
          <span className="flex justify-between font-bold text-slate-300"><span>Funding (% per 8h)</span><span className="num text-white">{rate.toFixed(3)}%</span></span>
          <input type="range" min={0} max={0.1} step={0.002} value={rate} onChange={e => setRate(Number(e.target.value))}
            className="w-full accent-emerald-400 mt-1" aria-label="Funding rate percent per 8 hours" />
        </label>
        {error && <ErrorNote titleText="Simulation failed." body={error} />}
        {result && (
          <div className="rounded-xl bg-slate-950/80 border border-slate-800 p-3 num">
            <p className="flex justify-between"><span className="text-slate-400">Engine verdict</span>
              <b className={result.eligible ? 'text-emerald-300' : 'text-amber-300'}>{result.eligible ? 'Yield clears the bar' : 'Below the bar'}</b></p>
            <p className="flex justify-between mt-1"><span className="text-slate-400">Annualized</span><b className="text-white">{result.annualized_yield_pct != null ? `${num(result.annualized_yield_pct, 1)}%` : '—'}</b></p>
            <p className="flex justify-between mt-1"><span className="text-slate-400">Capital deployed</span><b className="text-white">{money(capital, 2)}</b></p>
            <p className="flex justify-between mt-1"><span className="text-slate-400">Funding received (30d, engine)</span><b className="text-white">{money(gross, 2)}</b></p>
            <p className="flex justify-between mt-1"><span className="text-slate-400">Fees est. (0.2% × 4 round-trips)</span><b className="text-rose-300">−{money(feesEst, 2)}</b></p>
            <p className="flex justify-between mt-1 pt-1 border-t border-slate-800"><span className="text-slate-400">Net (estimate)</span>
              <b className={net >= 0 ? 'text-emerald-300' : 'text-rose-300'}>{signedMoney(net)}</b></p>
          </div>
        )}
        <button onClick={run} disabled={busy} className={`${btnPrimary} w-full ${busy ? 'opacity-50 cursor-not-allowed' : ''}`}>
          {busy ? 'Simulating…' : 'Run simulation'}
        </button>
        <p className="text-[10px] text-slate-500">Try 0.002% — thin funding gets eaten by fees. That’s the lesson this panel rehearses.</p>
      </div>
    </section>
  );
}

const MOVE_LABELS = {
  // E3: free mempool data carries no entity labels, so direction is
  // honestly unknown -- the engine no longer guesses accumulation vs
  // dump risk from transfer size.
  LARGE_TRANSFER_UNKNOWN_DIRECTION: 'large transfer · direction unlabeled',
};

function WhaleCard({ notify }) {
  const [state, setState] = useState({ phase: 'loading', alerts: null, error: null, spot: null });

  async function load() {
    setState(s => ({ ...s, phase: 'loading', error: null }));
    try {
      const body = await api.whales();
      if (body.available === false) {
        setState({ phase: 'error', alerts: [], error: body.error_type || 'unavailable', spot: body.spot_price_usd ?? null });
        return;
      }
      setState({ phase: 'ready', alerts: body.whale_alerts || [], error: null, spot: body.spot_price_usd ?? null });
    } catch (e) {
      setState({ phase: 'error', alerts: [], error: errText(e), spot: null });
    }
  }

  useEffect(() => { load(); }, []);

  return (
    <section className={`${card} !p-4`}>
      <div className="flex items-center gap-1.5 px-1">
        <h2 className="text-xs font-extrabold text-white tracking-widest uppercase flex items-center gap-1.5">
          <Waves className="w-4 h-4 text-cyan-300" /> Whale moves
        </h2>
        <button onClick={load} aria-label="Reload whale data"
          className="ml-auto min-h-[36px] min-w-[36px] rounded-full bg-slate-800 border border-slate-700 text-slate-300 inline-flex items-center justify-center">
          <RefreshCw className={`w-4 h-4 ${state.phase === 'loading' ? 'animate-spin' : ''}`} />
        </button>
      </div>
      {state.phase === 'loading' && (
        <p className="mt-4 px-1 text-xs text-slate-400 inline-flex items-center gap-2">
          <RefreshCw className="w-4 h-4 animate-spin text-cyan-300" /> Checking mempool…
        </p>
      )}
      {state.phase === 'error' && (
        <div className="mt-3 mx-1">
          <ErrorNote titleText="Couldn’t load whale data." body={`Engine reported: ${state.error}. The panel stays empty rather than inventing a whale.`} onRetry={load} />
        </div>
      )}
      {state.phase === 'ready' && state.alerts.length === 0 && (
        <p className="mt-3 mx-1 text-xs text-slate-400 leading-relaxed rounded-xl border border-dashed border-slate-700 bg-slate-950/60 px-3 py-3">
          Mempool quiet — no transfers ≥ 1,000 BTC in the latest block scan.
          {state.spot ? ` (BTC ${money(state.spot, 0)})` : ''} Empty means empty.
        </p>
      )}
      {state.phase === 'ready' && state.alerts.length > 0 && (
        <div className="mt-3 space-y-2 px-1">
          {state.alerts.map(a => (
            <div key={a.alert_id} className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 text-xs">
              <p className="flex justify-between gap-2">
                <b className="text-white num">{a.asset} · {num(a.amount_btc, 0)} BTC</b>
                <b className={`num ${a.sentiment === 'BULLISH' ? 'text-emerald-300' : a.sentiment === 'BEARISH' ? 'text-rose-300' : 'text-slate-300'}`}>
                  {a.value_usd != null ? money(a.value_usd, 0) : 'value unknown'}
                </b>
              </p>
              <p className="text-slate-400 mt-0.5 break-words">
                {MOVE_LABELS[a.movement_type] || a.movement_type} · {a.from_entity} → {a.to_entity}
              </p>
              <p className="text-slate-500 mt-0.5 num">
                {a.sentiment} · impact {String(a.impact_level || '').toLowerCase()} · {timeOfDay(a.timestamp)} UTC
              </p>
            </div>
          ))}
          <button onClick={() => notify('Source: mempool.space largest recent transactions, verified by the engine.')} className="text-[11px] font-bold text-cyan-300">Where does this come from? →</button>
        </div>
      )}
    </section>
  );
}

function BacktestLiveCard() {
  const [state, setState] = useState({ phase: 'loading', result: null, error: null });
  const ran = useRef(false);

  async function run() {
    setState({ phase: 'loading', result: null, error: null });
    try {
      const body = await api.backtest({ symbol: 'ETHUSDT', timeframe: '1h', limit: 200 });
      setState({ phase: 'ready', result: body.result, error: null });
    } catch (e) {
      setState({ phase: 'error', result: null, error: errText(e, 'Backtest failed — market data unavailable.') });
    }
  }

  useEffect(() => { if (!ran.current) { ran.current = true; run(); } }, []);

  const r = state.result;
  const cs = r?.cost_scenarios;
  const csBase = cs?.base || cs?.['1x'] || cs?.base_costs;
  const csStress = cs?.stress || cs?.['2x'] || cs?.stress_costs;

  const barRow = (label, vals, fmt, max) => (
    <div>
      <p className="text-xs font-bold text-slate-300">{label}</p>
      <div className="mt-1.5 space-y-1.5">
        {vals.map(([n, v, c]) => (
          <div key={n} className="flex items-center gap-2 text-[11px]">
            <span className="w-24 sm:w-28 shrink-0 text-slate-400">{n}</span>
            <span className="flex-1 h-2.5 rounded-full bg-slate-800 overflow-hidden block">
              <span className={`block h-full rounded-full ${c}`} style={{ width: `${Math.max(2, Math.min(100, (Math.abs(v) / max) * 100))}%` }} />
            </span>
            <span className="w-[4.25rem] sm:w-20 shrink-0 text-right num font-bold text-white">{fmt(v)}</span>
          </div>
        ))}
      </div>
    </div>
  );

  return (
    <section className={`${card} !p-4`}>
      <div className="flex flex-wrap items-center gap-2 px-1">
        <h2 className="text-xs font-extrabold text-white tracking-widest uppercase flex items-center gap-1.5">
          <FlaskConical className="w-4 h-4 text-violet-300" /> Backtest — live run (ETH 1h)
        </h2>
        <button onClick={run} disabled={state.phase === 'loading'}
          className="ml-auto min-h-[36px] px-3 rounded-full bg-slate-800 border border-slate-700 text-[11px] font-extrabold text-slate-200 inline-flex items-center gap-1.5">
          <RefreshCw className={`w-3.5 h-3.5 ${state.phase === 'loading' ? 'animate-spin' : ''}`} /> Run again
        </button>
      </div>
      {state.phase === 'loading' && <p className="mt-4 px-1 text-xs text-slate-400 inline-flex items-center gap-2"><RefreshCw className="w-4 h-4 animate-spin text-violet-300" /> Running backtest on live candles…</p>}
      {state.phase === 'error' && <div className="mt-3 mx-1"><ErrorNote titleText="Backtest couldn’t run." body={state.error} onRetry={run} /></div>}
      {state.phase === 'ready' && r && (
        <>
          <div className="mt-3 grid gap-4 md:grid-cols-3 px-1">
            {csBase && csStress ? (
              <>
                {barRow('Expectancy per trade', [['Base costs', csBase.expectancy_usd ?? 0, 'bg-emerald-400'], ['2× costs (stress)', csStress.expectancy_usd ?? 0, 'bg-rose-400']], v => signedMoney(v), 2)}
                {barRow('Win rate', [['Base costs', csBase.win_rate_pct ?? 0, 'bg-emerald-400'], ['2× costs (stress)', csStress.win_rate_pct ?? 0, 'bg-rose-400']], v => `${num(v, 1)}%`, 100)}
                {barRow('Max drawdown', [['Base costs', csBase.max_drawdown_pct ?? 0, 'bg-emerald-400'], ['2× costs (stress)', csStress.max_drawdown_pct ?? 0, 'bg-rose-400']], v => `−${num(Math.abs(v), 1)}%`, 15)}
              </>
            ) : (
              <>
                {barRow('Expectancy per trade', [['Live run', r.expectancy_usd ?? 0, r.expectancy_usd >= 0 ? 'bg-emerald-400' : 'bg-rose-400']], v => signedMoney(v), 2)}
                {barRow('Win rate', [['Live run', r.win_rate_pct ?? 0, 'bg-cyan-400']], v => `${num(v, 1)}%`, 100)}
                {barRow('Max drawdown', [['Live run', r.max_drawdown_pct ?? 0, 'bg-rose-400']], v => `−${num(Math.abs(v || 0), 1)}%`, 15)}
              </>
            )}
          </div>
          <div className="mt-3 px-1 grid grid-cols-2 sm:grid-cols-5 gap-2 text-center">
            {[['Trades', r.total_trades ?? '—'], ['Net return', pct(r.net_return_pct)], ['Profit factor', r.profit_factor != null ? num(r.profit_factor, 2) : '—'], ['Expectancy (R)', r.expectancy_r != null ? num(r.expectancy_r, 2) : '—'], ['Sharpe', r.sharpe_ratio != null ? num(r.sharpe_ratio, 2) : '—']].map(([k, v]) => (
              <div key={k} className="rounded-xl bg-slate-950/70 border border-slate-800 py-2">
                <p className="text-[10px] uppercase tracking-widest text-slate-500">{k}</p>
                <p className="text-sm font-extrabold text-white num mt-0.5">{v}</p>
              </div>
            ))}
          </div>
          <p className="mt-3 px-1 text-[11px] text-slate-500 leading-relaxed">
            {r.out_of_sample === false ? 'In-sample run — treat with suspicion. ' : 'Out-of-sample slice. '}
            Always presented after fees and <GlossaryTerm term="slippage">slippage</GlossaryTerm>.
            {!csBase && ' A fee-stress comparison needs an engine knob that doesn’t exist yet, so only the single live run is shown — nothing is simulated twice.'}
            {' '}A strategy that dies under 2× costs never ships.
          </p>
        </>
      )}
    </section>
  );
}

export default function ExpertHome({ U, items, toggleStar, toggleAlert, notify, online, lastSync, now, onRefresh, refreshAll, go }) {
  const [tf, setTf] = useState('1h');
  const [density, setDensity] = useState('comfortable');
  const [hot, setHot] = useState(null);
  const [calc, setCalc] = useState({ risk: 1, entry: 3442.5, stop: 3381.2 });
  const calcTouched = useRef(false);
  const [chart, setChart] = useState({ loading: true, error: null, candles: null });
  const [telemetry, setTelemetry] = useState({ loading: true, error: null, data: null });
  const [learner, setLearner] = useState(null);
  const [labBusy, setLabBusy] = useState(null);
  const [labResetArmed, setLabResetArmed] = useState(false);

  const killOn = !!U.kill_switch;
  const allInsights = learner?.insights || [];
  const proposedInsights = allInsights.filter(i => i.status === 'PROPOSED');
  const adoptedInsights = allInsights.filter(i => i.status === 'ADOPTED');
  const rejectedCount = allInsights.filter(i => i.status === 'REJECTED').length;

  const positions = U.positions || [];
  const memePosition = U.memePosition || null;
  const listingPaper = U.listingPaper || [];
  const futuresPaper = U.futuresPaper || [];
  const summary = U.journalSummary || {};
  const ethSnap = (U.watchlistSnap || []).find(s => s.symbol === 'ETHUSDT');
  const btcSnap = (U.watchlistSnap || []).find(s => s.symbol === 'BTCUSDT');

  useEffect(() => {
    let alive = true;
    setChart(c => ({ ...c, loading: true, error: null }));
    api.chart('ETHUSDT', tf, 80)
      .then(body => {
        if (!alive) return;
        setChart({ loading: false, error: null, candles: body.candles });
        if (!calcTouched.current && body.candles?.length) {
          const last = body.candles[body.candles.length - 1].c;
          setCalc(c => ({ ...c, entry: Math.round(last * 100) / 100, stop: Math.round(last * 0.98 * 100) / 100 }));
        }
      })
      .catch(e => { if (alive) setChart({ loading: false, error: errText(e), candles: null }); });
    return () => { alive = false; };
  }, [tf]);

  const loadLearner = () => api.learner().then(setLearner).catch(() => {});

  async function labAction(key, fn, okMsg) {
    setLabBusy(key);
    try {
      await fn();
      await loadLearner();
      if (okMsg) notify(okMsg);
    } catch (e) {
      notify(`Learning lab refused: ${errText(e)}`);
    } finally {
      setLabBusy(null);
    }
  }

  const toggleLab = () => labAction('toggle',
    () => api.learnerToggle(!learner?.learning_enabled),
    learner?.learning_enabled
      ? 'Learning lab off — adopted lessons no longer shape the brain prompt.'
      : 'Learning lab on — adopted lessons now shape the brain prompt.');

  const analyzeLab = () => labAction('analyze', async () => {
    const r = await api.learnerAnalyze();
    notify(`Journal analyzed — ${(r.insights || []).length} insight(s) on record. Proposed ones need your adoption below.`);
  });

  const adoptInsight = (id) => labAction(`adopt-${id}`, () => api.learnerAdopt(id),
    'Lesson adopted — it shapes the brain prompt while the lab is on.');
  const rejectInsight = (id) => labAction(`reject-${id}`, () => api.learnerReject(id),
    'Lesson rejected — kept in the record, never applied.');

  function tapResetLab() {
    if (!labResetArmed) {
      setLabResetArmed(true);
      setTimeout(() => setLabResetArmed(false), 3500);
      return;
    }
    setLabResetArmed(false);
    labAction('reset', () => api.learnerReset(), 'Lessons reset — pristine baseline restored.');
  }

  useEffect(() => {
    let alive = true;
    api.telemetry().then(d => { if (alive) setTelemetry({ loading: false, error: null, data: d }); })
      .catch(e => { if (alive) setTelemetry({ loading: false, error: errText(e), data: null }); });
    loadLearner();
    return () => { alive = false; };
  }, []);

  const candles = chart.candles;
  const lastCandle = candles?.length ? candles[candles.length - 1] : null;
  const shown = hot || lastCandle;
  const qty = calc.entry > calc.stop && calc.risk > 0 ? calc.risk / (calc.entry - calc.stop) : 0;
  const eCard = `${card} ${density === 'compact' ? '!p-3' : '!p-4'}`;

  const evidence = telemetry.data?.evidence || [];
  const regime = telemetry.data?.regime;
  const regimeName = regime?.name || regime?.label || (typeof regime === 'string' ? regime : null);
  const contradictions = telemetry.data?.contradictions || [];

  return (
    <div className={density === 'compact' ? 'space-y-2' : 'space-y-4'}>
      <div className="flex flex-wrap items-center gap-2 px-1">
        <span className="text-xs text-slate-400 num">Live engine data · Drag the chart sideways to inspect candles</span>
        <span className="ml-auto flex items-center gap-2">
          <FreshChip lastSync={lastSync} now={now} onRefresh={onRefresh} source="live exchange candles + engine telemetry" />
          <span className="inline-flex rounded-full bg-slate-900 border border-slate-700 p-0.5" role="group" aria-label="Density">
            {['comfortable', 'compact'].map(d => (
              <button key={d} onClick={() => setDensity(d)} aria-pressed={density === d}
                className={`min-h-[32px] px-2.5 rounded-full text-[11px] font-extrabold capitalize ${density === d ? 'bg-cyan-500 text-slate-950' : 'text-slate-400'}`}>{d}</button>
            ))}
          </span>
        </span>
      </div>

      <div className="grid gap-4 xl:grid-cols-12">
        <section className={`${eCard} xl:col-span-7`}>
          <div className="flex flex-wrap items-center gap-2 px-1">
            <h2 className="text-xs font-extrabold text-white tracking-widest uppercase">ETHUSDT · candles</h2>
            <TfChips tf={tf} setTf={setTf} />
            <span className="ml-auto flex gap-3 text-[10px] num">
              <span className="text-emerald-300">▲ up</span><span className="text-rose-300">▼ down</span>
            </span>
          </div>
          {chart.loading ? (
            <p className="py-14 text-center text-sm text-slate-400 inline-flex items-center gap-2 w-full justify-center">
              <RefreshCw className="w-4 h-4 animate-spin text-cyan-300" /> Loading candles…
            </p>
          ) : chart.error ? (
            <div className="mt-3"><ErrorNote titleText="Couldn’t load ETH candles." body={chart.error}
              onRetry={() => { setChart(c => ({ ...c, loading: true, error: null })); api.chart('ETHUSDT', tf, 80).then(b => setChart({ loading: false, error: null, candles: b.candles })).catch(e => setChart({ loading: false, error: errText(e), candles: null })); }} /></div>
          ) : (
            <CandleChart candles={candles} height={density === 'compact' ? 170 : 220} onHover={setHot} label="ETHUSDT candlestick chart" />
          )}
          {shown && (
            <div className="flex flex-wrap gap-x-4 gap-y-1 px-1 text-[11px] num text-slate-400">
              <span>O <b className="text-slate-200">{money(shown.o, 2)}</b></span>
              <span>H <b className="text-slate-200">{money(shown.h, 2)}</b></span>
              <span>L <b className="text-slate-200">{money(shown.l, 2)}</b></span>
              <span>C <b className={shown.c >= shown.o ? 'text-emerald-300' : 'text-rose-300'}>{money(shown.c, 2)}</b></span>
              <span className="text-slate-500">{timeOfDay(shown.t)} UTC</span>
              {ethSnap?.ret_24h_pct != null && (
                <span className={`inline-flex items-center gap-1 ${ethSnap.ret_24h_pct >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                  {ethSnap.ret_24h_pct >= 0 ? <ArrowUpRight className="w-3 h-3" /> : <ArrowDownRight className="w-3 h-3" />}{pct(ethSnap.ret_24h_pct)} 24h
                </span>
              )}
            </div>
          )}
        </section>

        <section className={`${eCard} xl:col-span-5`}>
          <div className="flex flex-wrap items-center gap-2 px-1">
            <h2 className="text-xs font-extrabold text-white tracking-widest uppercase">Market radar</h2>
            {regimeName && <span className={`${chip} bg-slate-800 text-slate-200 border-slate-600`}>Regime: {regimeName}</span>}
          </div>
          {telemetry.loading ? (
            <p className="mt-4 px-1 text-xs text-slate-400 inline-flex items-center gap-2"><RefreshCw className="w-4 h-4 animate-spin text-cyan-300" /> Gathering evidence…</p>
          ) : telemetry.error ? (
            <div className="mt-3"><ErrorNote titleText="Radar unavailable." body={telemetry.error} /></div>
          ) : evidence.length === 0 ? (
            <p className="mt-3 px-1 text-xs text-slate-500 leading-relaxed">No evidence rows returned right now — feeds may be cold. Nothing is guessed.</p>
          ) : (
            <div className="mt-3 space-y-3 max-h-[420px] overflow-y-auto pr-1">
              {FAMILIES.map(([fam, label]) => {
                const rows = evidence.filter(e => e.family === fam);
                if (!rows.length) return null;
                return (
                  <div key={fam}>
                    <p className={`text-[11px] font-extrabold uppercase tracking-widest ${FAMILY_COLORS[fam] || 'text-slate-300'}`}>{label}</p>
                    <div className="mt-1.5 space-y-1">
                      {rows.map((e, i) => (
                        <p key={i} className="flex items-baseline gap-2 text-xs rounded-lg bg-slate-950/60 border border-slate-800 px-2.5 py-1.5">
                          <span className="text-slate-400 shrink-0">{e.label}</span>
                          <span className="ml-auto font-bold text-slate-100 num text-right truncate">{e.display}</span>
                        </p>
                      ))}
                    </div>
                  </div>
                );
              })}
              {contradictions.length > 0 && (
                <p className="text-[11px] text-amber-300 leading-relaxed px-1">
                  {contradictions.length} cross-check divergence{contradictions.length === 1 ? '' : 's'} flagged by the engine.
                </p>
              )}
              <button
                type="button"
                onClick={() => go?.('futures')}
                className="w-full min-h-[44px] rounded-xl border border-violet-800 bg-violet-950/30 px-3 py-2 text-[11px] font-bold text-violet-200 flex items-center gap-1.5 text-left hover:border-violet-500"
              >
                <TrendingUp className="w-3.5 h-3.5 shrink-0" />
                Futures paper panels are live — venues, funding, liquidations &amp; evidence{futuresPaper.length ? ` (${futuresPaper.length} open)` : ''}.
              </button>
            </div>
          )}
        </section>
      </div>

      <div className="grid gap-4 xl:grid-cols-12">
        <section className={`${eCard} xl:col-span-4`}>
          <h2 className="text-xs font-extrabold text-white tracking-widest uppercase px-1">Watchlist</h2>
          <div className="mt-2 space-y-1.5">
            {items.map(i => (
              <div key={i.id} className="flex items-center gap-2 rounded-lg bg-slate-950/70 border border-slate-800 px-2.5 py-2 text-xs">
                <StarBtn active={i.star} onToggle={() => toggleStar(i.id)} label={`Star ${i.id}`} />
                <span className="font-bold text-white num flex-1 min-w-0 truncate">{i.id}</span>
                <span className="text-slate-500 hidden md:inline capitalize">{i.kind}</span>
                <span className="ml-auto shrink-0 font-bold num text-slate-200">{i.display || money(i.price)}</span>
                <button onClick={() => toggleAlert(i.id)} aria-pressed={!!i.alert} aria-label={`Price alert for ${i.id}`}
                  className={`min-h-[36px] min-w-[36px] rounded-full inline-flex items-center justify-center border ${i.alert ? 'border-cyan-600 bg-cyan-500/15 text-cyan-300' : 'border-slate-700 text-slate-500'}`}>
                  <Bell className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
          <p className="mt-2 text-[10px] text-slate-500 px-1">★ = on your watchlist everywhere. Bell = device preference (engine alerts arrive via Telegram).</p>

          <h2 className="text-xs font-extrabold text-white tracking-widest uppercase px-1 mt-4">Open positions</h2>
          {positions.length === 0 && !memePosition && !listingPaper.length && !futuresPaper.length ? (
            <p className="text-xs text-slate-500 px-1 mt-1.5">No open trades. Paper ledger is empty — nothing is being hidden.</p>
          ) : (
            <div className="mt-1.5 space-y-1.5">
              {positions.map((p, i) => (
                <p key={i} className="flex flex-wrap justify-between gap-x-3 gap-y-0.5 text-xs rounded-lg bg-slate-950/70 border border-slate-800 px-2.5 py-2">
                  <span className="text-slate-200 num font-bold">{p.symbol} {p.side || ''}</span>
                  <span className="text-slate-400 num">{money(p.size_usd, 2)} · stop {money(p.current_stop, 2)}</span>
                </p>
              ))}
              {memePosition && (
                <p className="flex flex-wrap justify-between gap-x-3 gap-y-0.5 text-xs rounded-lg bg-amber-950/40 border border-amber-800 px-2.5 py-2">
                  <span className="text-amber-200 num font-bold">Meme paper · {memePosition.symbol || memePosition.name || 'token'} {memePosition.status || ''}</span>
                  <span className="text-amber-100/80 num">{money(memePosition.initial_amount_usd)} in · entry {money(memePosition.entry_price_usd)} · trail {money(memePosition.trailing_stop_usd)}</span>
                </p>
              )}
              {listingPaper.map((p, i) => (
                <p key={`l${i}`} className="flex flex-wrap justify-between gap-x-3 gap-y-0.5 text-xs rounded-lg bg-cyan-950/40 border border-cyan-900 px-2.5 py-2">
                  <span className="text-cyan-200 num font-bold">Listing paper · {p.symbol || p.candidate_id} {p.venue || ''}</span>
                  <span className="text-cyan-100/80 num">{money(p.stake_usd)} @ {money(p.effective_entry_price)}</span>
                </p>
              ))}
              {futuresPaper.map((p, i) => (
                <p key={`f${i}`} className="flex flex-wrap justify-between gap-x-3 gap-y-0.5 text-xs rounded-lg bg-violet-950/40 border border-violet-900 px-2.5 py-2">
                  <span className="text-violet-200 num font-bold">Futures paper · {p.instrument} {p.side || ''} {p.leverage ? `${p.leverage}×` : ''}</span>
                  <span className="text-violet-100/80 num">{money(p.margin_usd)} margin @ {money(p.entry_price, 2)}</span>
                </p>
              ))}
            </div>
          )}
        </section>

        <section className={`${eCard} xl:col-span-4`}>
          <h2 className="text-xs font-extrabold text-white tracking-widest uppercase px-1 flex items-center gap-1.5"><Calculator className="w-4 h-4 text-cyan-300" /> Position-size calculator</h2>
          <div className="mt-3 space-y-3 px-1 text-xs">
            {[
              ['Risk this trade ($)', 'risk', 0, 100, 0.5],
              ['Entry price ($)', 'entry', 0, 200000, 0.5],
              ['Stop price ($)', 'stop', 0, 200000, 0.5],
            ].map(([label, key, min, max, step]) => (
              <label key={key} className="block">
                <span className="flex justify-between font-bold text-slate-300"><span>{label}</span><span className="num text-white">{calc[key]}</span></span>
                <input type="range" min={min} max={max} step={step} value={calc[key]}
                  onChange={e => { calcTouched.current = true; setCalc(c => ({ ...c, [key]: Number(e.target.value) })); }}
                  className="w-full accent-cyan-400 mt-1" aria-label={label} />
              </label>
            ))}
            <div className="rounded-xl bg-slate-950/80 border border-slate-800 p-3 num">
              <p className="flex justify-between"><span className="text-slate-400">Size</span><b className="text-white">{qty ? qty.toFixed(4) : '—'}</b></p>
              <p className="flex justify-between mt-1"><span className="text-slate-400 inline-flex items-center">Notional<GlossaryTerm term="notional" /></span><b className="text-white">{qty ? money(qty * calc.entry, 2) : '—'}</b></p>
              <p className="flex justify-between mt-1"><span className="text-slate-400">Planned max loss</span><b className="text-emerald-300">{qty ? money(calc.risk, 2) : '—'}</b></p>
            </div>
          </div>
          <h2 className="text-xs font-extrabold text-white tracking-widest uppercase px-1 mt-4">Learning lab</h2>
          {learner == null ? (
            <p className="text-xs text-slate-400 mt-1 px-1">Loading engine learning state…</p>
          ) : (
            <div className="mt-2 px-1">
              <div className="flex items-center gap-3">
                <Toggle on={!!learner.learning_enabled} disabled={killOn || !!labBusy} onClick={toggleLab} label="Learning lab on or off" />
                <p className="text-xs text-slate-300 leading-relaxed">
                  {learner.learning_enabled ? 'On — adopted lessons shape the brain prompt.' : 'Off — baseline prompt only; adopted lessons stay dormant.'}
                </p>
              </div>
              <p className="text-[11px] text-slate-500 mt-1.5 leading-relaxed num">
                {proposedInsights.length} proposed · {adoptedInsights.length} adopted · {rejectedCount} rejected
                {learner.last_analyzed_trades_count ? ` · last analyzed ${learner.last_analyzed_trades_count} closed trade(s)` : ''}
              </p>
              <p className="text-[11px] text-slate-500 mt-1 leading-relaxed">
                The bot proposes; only you adopt. Nothing rewrites its own rules — adoption only adds prompt lessons while the lab is on.
              </p>
              {killOn && (
                <p className="mt-2 text-[11px] font-bold text-amber-300">
                  Kill switch is on — learning changes are paused until trading resumes.
                </p>
              )}
              <div className="mt-3 flex flex-wrap gap-2">
                <button onClick={analyzeLab} disabled={killOn || !!labBusy}
                  className="min-h-[40px] px-3.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-extrabold inline-flex items-center gap-1.5 border border-slate-700 disabled:opacity-50 disabled:cursor-not-allowed">
                  <RefreshCw className={`w-3.5 h-3.5 ${labBusy === 'analyze' ? 'animate-spin' : ''}`} />
                  {labBusy === 'analyze' ? 'Analyzing…' : 'Analyze journal'}
                </button>
                <button onClick={tapResetLab} disabled={killOn || !!labBusy}
                  className={`min-h-[40px] px-3.5 rounded-xl text-xs font-extrabold border disabled:opacity-50 disabled:cursor-not-allowed ${labResetArmed ? 'bg-rose-500 text-white border-rose-400 animate-pulse' : 'bg-slate-800 text-slate-300 border-slate-700 hover:bg-slate-700'}`}>
                  {labBusy === 'reset' ? 'Resetting…' : labResetArmed ? 'Tap again to erase all lessons' : 'Reset lessons'}
                </button>
              </div>
              {proposedInsights.map(ins => (
                <div key={ins.insight_id} className="mt-2 rounded-xl bg-slate-950/70 border border-slate-800 p-3">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className={`${chip} bg-cyan-500/10 text-cyan-300 border-cyan-800 capitalize`}>{ins.category}</span>
                    <span className="text-[11px] text-slate-500 num">sample {ins.sample_size} · losses {num(ins.loss_rate_pct, 0)}%</span>
                  </div>
                  <p className="mt-1.5 text-sm font-bold text-slate-100">{ins.pattern}</p>
                  <p className="mt-0.5 text-xs text-slate-400 leading-relaxed">{ins.proposed_rule}</p>
                  <div className="mt-2 flex gap-2">
                    <button onClick={() => adoptInsight(ins.insight_id)} disabled={killOn || !!labBusy}
                      className="min-h-[40px] px-3.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xs font-extrabold disabled:opacity-50 disabled:cursor-not-allowed">
                      {labBusy === `adopt-${ins.insight_id}` ? 'Adopting…' : 'Adopt lesson'}
                    </button>
                    <button onClick={() => rejectInsight(ins.insight_id)} disabled={killOn || !!labBusy}
                      className="min-h-[40px] px-3.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold border border-slate-700 disabled:opacity-50 disabled:cursor-not-allowed">
                      {labBusy === `reject-${ins.insight_id}` ? 'Rejecting…' : 'Reject'}
                    </button>
                  </div>
                </div>
              ))}
              {adoptedInsights.length > 0 && (
                <div className="mt-3">
                  <p className="text-[11px] font-extrabold uppercase tracking-widest text-slate-500">Adopted lessons</p>
                  {adoptedInsights.map(ins => (
                    <div key={ins.insight_id} className="mt-1.5 flex items-start gap-2 rounded-xl bg-emerald-950/30 border border-emerald-900 px-3 py-2">
                      <p className="flex-1 min-w-0 break-words text-xs text-emerald-100/90 leading-relaxed">{ins.proposed_rule}
                        <span className="block text-[11px] text-emerald-300/60 num">{ins.category} · {ins.pattern}</span>
                      </p>
                      <button onClick={() => rejectInsight(ins.insight_id)} disabled={killOn || !!labBusy} aria-label="Reject this adopted lesson"
                        className="min-h-[36px] px-2.5 rounded-lg bg-slate-800 text-slate-300 text-[11px] font-bold border border-slate-700 disabled:opacity-50 disabled:cursor-not-allowed">
                        Reject
                      </button>
                    </div>
                  ))}
                </div>
              )}
              {(proposedInsights.length === 0 && adoptedInsights.length === 0) && (
                <p className="mt-2 text-[11px] text-slate-500 leading-relaxed">
                  No lessons yet. Analysis looks for repeat loss patterns (needs at least 2 sampled closed trades) — run it after some paper trades close.
                </p>
              )}
              {rejectedCount > 0 && (
                <p className="mt-2 text-[11px] text-slate-600 num">{rejectedCount} rejected lesson(s) kept for the record.</p>
              )}
              {learner.learning_enabled && learner.prompt_addon ? (
                <details className="mt-3">
                  <summary className="text-[11px] font-bold text-cyan-300 cursor-pointer min-h-[36px] inline-flex items-center px-1">
                    Prompt text the brain will receive
                  </summary>
                  <pre className="mt-1 rounded-xl bg-black/60 border border-slate-800 p-3 text-[10.5px] leading-relaxed text-slate-300 whitespace-pre-wrap break-words num">{learner.prompt_addon}</pre>
                </details>
              ) : null}
            </div>
          )}
        </section>

        <section className={`${eCard} xl:col-span-4`}>
          <h2 className="text-xs font-extrabold text-white tracking-widest uppercase px-1">Paper performance</h2>
          <div className="mt-3 grid grid-cols-3 gap-2 text-center">
            {[['Win rate', summary.win_rate_pct != null && summary.closed_trades ? `${num(summary.win_rate_pct, 1)}%` : '—'],
              ['Closed', summary.closed_trades ?? '—'],
              ['Expectancy', summary.closed_trades ? signedMoney(summary.expectancy_usd) : '—']].map(([k, v]) => (
              <div key={k} className="rounded-xl bg-slate-950/70 border border-slate-800 py-2.5">
                <p className="text-[10px] uppercase tracking-widest text-slate-500">{k}</p>
                <p className="text-base font-extrabold text-white num mt-0.5">{v}</p>
              </div>
            ))}
          </div>
          <p className="mt-2 text-[10px] text-slate-500 px-1 leading-relaxed">
            From the journal summary — majors expectancy after realistic costs.
            {summary.meme_closed_trades ? ` Meme lane: ${summary.meme_closed_trades} closed · ${signedMoney(summary.meme_pnl_usd)}.` : ' No closed trades yet — stats fill in as paper trades close.'}
          </p>

          <h2 className="text-xs font-extrabold text-white tracking-widest uppercase px-1 mt-4">Journal tail</h2>
          <div className="mt-2 rounded-xl bg-black/60 border border-slate-800 p-3 font-mono text-[10.5px] leading-relaxed overflow-x-auto">
            {(U.journal || []).slice(0, 4).map((j, i) => (
              <p key={i} className="whitespace-nowrap">
                <span className="text-cyan-400">{timeOfDay(j.timestamp)}</span>{' '}
                <span className="text-slate-300">{j.event}{j.data?.symbol ? ` · ${j.data.symbol}` : ''}</span>
              </p>
            ))}
            {!U.journal?.length && <p className="text-slate-600">journal empty — nothing happened yet</p>}
            <p className="text-slate-600 num">wallet={money(U.wallet, 2)} positions={positions.length + (memePosition ? 1 : 0) + listingPaper.length + futuresPaper.length} mode={U.operating_mode || '—'}</p>
          </div>
          <p className="mt-2 text-[10px] text-slate-500 px-1">Full record: every closed trade (all modes) lives on the Journal page.{go && <button onClick={() => go('journal')} className="ml-1 underline underline-offset-2 text-cyan-300 font-bold">Open trade history</button>}</p>
        </section>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <ManualEntryCard notify={notify} offline={!online} killOn={killOn} refreshAll={refreshAll} />
        <CarryCard btcPrice={btcSnap?.price} notify={notify} />
        <WhaleCard notify={notify} />
      </div>
      <BacktestLiveCard />
    </div>
  );
}
