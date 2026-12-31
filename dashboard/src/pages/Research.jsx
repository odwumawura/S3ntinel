import React, { useCallback, useEffect, useState } from 'react';
import { Check, FlaskConical, Pause, Play, Plus, RefreshCw, Skull, X } from 'lucide-react';
import { api, errText } from '../api';
import { money } from '../utils/format';
import { btnGhost, btnPrimary, chip } from '../components/ui';

/* Research Plane (C3, vision §13.3/§9): the hypothesis ledger +
   Explorer shadow sleeves. Shadow results are evidence for YOUR
   decisions only — they never count toward the meme gate or any
   governed-lane statistic, and adopting a hypothesis here never
   changes trading behaviour by itself (Engine A re-tests first). */

const STATUS_META = {
  proposed: { label: 'Proposed', cls: 'border-slate-600 text-slate-300' },
  shadow_active: { label: 'Shadow running', cls: 'border-cyan-700 text-cyan-300' },
  paused: { label: 'Paused', cls: 'border-amber-700 text-amber-300' },
  graduate_candidate: { label: 'Graduate candidate', cls: 'border-violet-700 text-violet-300' },
  adopted: { label: 'Adopted by owner', cls: 'border-emerald-700 text-emerald-300' },
  rejected: { label: 'Rejected', cls: 'border-slate-700 text-slate-500' },
  killed: { label: 'Killed', cls: 'border-rose-800 text-rose-400' },
};

function signedUsd(v) {
  if (v == null || Number.isNaN(Number(v))) return '—';
  const n = Number(v);
  return `${n > 0 ? '+' : ''}${money(n)}`;
}

function actionsFor(hyp) {
  const acts = [];
  const startLabel = hyp.status === 'paused' ? 'Resume shadow' : 'Start shadow';
  if (hyp.status === 'proposed' || hyp.status === 'paused') {
    if (hyp.detector_available) {
      acts.push({ action: 'start_shadow', label: startLabel, icon: Play, cls: btnPrimary });
    }
    acts.push({ action: 'reject', label: 'Reject', icon: X, cls: btnGhost });
  }
  if (hyp.status === 'shadow_active') {
    acts.push({ action: 'pause', label: 'Pause', icon: Pause, cls: btnGhost });
    acts.push({ action: 'adopt', label: 'Adopt', icon: Check, cls: btnPrimary });
  }
  if (hyp.status === 'graduate_candidate') {
    acts.push({ action: 'adopt', label: 'Adopt', icon: Check, cls: btnPrimary });
    acts.push({ action: 'reject', label: 'Reject', icon: X, cls: btnGhost });
  }
  if (hyp.status === 'adopted') {
    acts.push({ action: 'reject', label: 'Reject', icon: X, cls: btnGhost });
  }
  if (!['rejected', 'killed'].includes(hyp.status)) {
    acts.push({ action: 'kill', label: 'Kill', icon: Skull, cls: btnGhost });
  }
  return acts;
}

export default function ResearchPage({ notify }) {
  const [state, setState] = useState({ phase: 'loading', data: null, error: null });
  const [busyId, setBusyId] = useState(null);
  const [statement, setStatement] = useState('');
  const [detector, setDetector] = useState('');
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.researchStatus();
      if (!res.available) {
        setState({ phase: 'error', data: null, error: `Research status unavailable (${res.error_type || 'engine error'}).` });
        return;
      }
      setState({ phase: 'ready', data: res.research, error: null });
    } catch (e) {
      setState({ phase: 'error', data: null, error: errText(e, 'Research status failed.') });
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const transition = async (hyp, action) => {
    setBusyId(`${hyp.id}:${action}`);
    try {
      await api.researchTransition(hyp.id, action);
      notify(`Hypothesis ${action.replace('_', ' ')} saved.`);
      await load();
    } catch (e) {
      notify(errText(e, `${action} failed.`));
    } finally {
      setBusyId(null);
    }
  };

  const create = async () => {
    if (!statement.trim()) { notify('Write a hypothesis statement first.'); return; }
    setCreating(true);
    try {
      await api.researchCreateHypothesis(statement.trim(), detector);
      setStatement('');
      notify('Hypothesis added to the ledger.');
      await load();
    } catch (e) {
      notify(errText(e, 'Could not add hypothesis.'));
    } finally {
      setCreating(false);
    }
  };

  if (state.phase === 'loading') {
    return (
      <div role="status" className="rounded-3xl border border-slate-800 bg-slate-900/80 p-10 text-center">
        <RefreshCw className="w-5 h-5 mx-auto animate-spin text-slate-400" aria-hidden />
        <p className="mt-2 text-sm text-slate-400">Loading research ledger…</p>
      </div>
    );
  }
  if (state.phase === 'error') {
    return (
      <div className="rounded-3xl border border-rose-900 bg-slate-900/80 p-8 text-center">
        <FlaskConical className="w-6 h-6 mx-auto text-rose-400" aria-hidden />
        <p className="mt-2 text-sm text-slate-300">{state.error}</p>
        <button onClick={load} className={`${btnGhost} mt-4 px-4`}><RefreshCw className="w-4 h-4" /> Retry</button>
      </div>
    );
  }

  const { hypotheses, sleeves, rules } = state.data;

  return (
    <div className="space-y-4">
      <header className="rounded-3xl border border-slate-800 bg-slate-900/80 p-5">
        <div className="flex items-center gap-2">
          <FlaskConical className="w-5 h-5 text-cyan-300" aria-hidden />
          <h2 className="text-lg font-extrabold text-slate-100">Research Plane — hypothesis ledger</h2>
        </div>
        <p className="mt-2 text-sm leading-relaxed text-slate-400">
          Explorer shadow sleeves trade detector ideas on virtual money with realistic costs.
          Their results never count toward the meme gate or wallet stats — they exist so <em>you</em> can
          decide what graduates. Sleeves auto-die on hard rules:
          equity −${rules?.kill_loss_usd ?? 250}, drawdown ≥ {rules?.kill_drawdown_pct ?? 25}%,
          or expectancy ≤ $0 after {rules?.kill_min_trades ?? 20} trades.
          50+ trades with positive expectancy surface here as graduate candidates — adoption is your call,
          and adopting never changes governed trading by itself.
        </p>
      </header>

      {sleeves.length > 0 && (
        <section aria-label="Shadow sleeves" className="grid gap-3 sm:grid-cols-2">
          {sleeves.map((s) => (
            <article key={s.detector} className="rounded-3xl border border-slate-800 bg-slate-900/80 p-4">
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-bold text-slate-100">{s.detector}</h3>
                <span className={`${chip} ${s.status === 'killed' ? 'border-rose-800 text-rose-400' : 'border-cyan-700 text-cyan-300'}`}>
                  {s.status}{s.killed_reason ? ` · ${s.killed_reason}` : ''}
                </span>
              </div>
              <dl className="mt-3 grid grid-cols-3 gap-2 text-center text-sm">
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Equity</dt><dd className="font-bold text-slate-100">{money(s.equity_usd)}</dd></div>
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Expectancy</dt><dd className={`font-bold ${s.expectancy_usd > 0 ? 'text-emerald-300' : s.expectancy_usd < 0 ? 'text-rose-300' : 'text-slate-300'}`}>{signedUsd(s.expectancy_usd)}</dd></div>
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Trades</dt><dd className="font-bold text-slate-100">{s.closed_trades}</dd></div>
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Max drawdown</dt><dd className="font-bold text-slate-100">{s.max_drawdown_pct}%</dd></div>
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Open</dt><dd className="font-bold text-slate-100">{s.open_positions}</dd></div>
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Total PnL</dt><dd className={`font-bold ${s.total_pnl_usd > 0 ? 'text-emerald-300' : s.total_pnl_usd < 0 ? 'text-rose-300' : 'text-slate-300'}`}>{signedUsd(s.total_pnl_usd)}</dd></div>
              </dl>
            </article>
          ))}
        </section>
      )}

      <section aria-label="Hypotheses" className="space-y-3">
        {hypotheses.map((hyp) => {
          const meta = STATUS_META[hyp.status] || STATUS_META.proposed;
          const acts = actionsFor(hyp);
          const lastTransitions = [...(hyp.transitions || [])].slice(-3).reverse();
          return (
            <article key={hyp.id} className="rounded-3xl border border-slate-800 bg-slate-900/80 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className={`${chip} ${meta.cls}`}>{meta.label}</span>
                {hyp.detector && <span className={`${chip} border-slate-700 text-slate-300`}>{hyp.detector}</span>}
                {!hyp.detector_available && hyp.detector && (
                  <span className="text-[11px] text-slate-500">no detector ported — assessment only</span>
                )}
                <span className="ml-auto text-[11px] text-slate-500">{hyp.id}</span>
              </div>
              <p className="mt-2 text-sm text-slate-200">{hyp.statement}</p>
              {hyp.note && <p className="mt-1 text-xs leading-relaxed text-slate-500">{hyp.note}</p>}
              {hyp.sleeve && (
                <p className="mt-2 text-xs text-slate-400">
                  Sleeve: equity {money(hyp.sleeve.equity_usd)} · expectancy {signedUsd(hyp.sleeve.expectancy_usd)} ·{' '}
                  {hyp.sleeve.closed_trades} trades · {hyp.sleeve.open_positions} open
                </p>
              )}
              {lastTransitions.length > 0 && (
                <p className="mt-2 text-[11px] text-slate-600">
                  {lastTransitions.map((t) => `${t.to} ← ${t.from || '—'} (${t.actor})`).join(' · ')}
                </p>
              )}
              {acts.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {acts.map(({ action, label, icon: Icon, cls }) => (
                    <button
                      key={action}
                      className={`${cls} px-3 min-h-[40px] text-xs`}
                      disabled={busyId === `${hyp.id}:${action}`}
                      onClick={() => transition(hyp, action)}
                    >
                      <Icon className="w-3.5 h-3.5" aria-hidden /> {label}
                    </button>
                  ))}
                </div>
              )}
            </article>
          );
        })}
      </section>

      <section aria-label="Add hypothesis" className="rounded-3xl border border-slate-800 bg-slate-900/80 p-4">
        <h3 className="font-bold text-slate-100">Add a hypothesis</h3>
        <p className="mt-1 text-xs text-slate-500">
          Ledger entries are proposals only — nothing runs until you start a shadow sleeve, and only detector-backed ones can run.
        </p>
        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            value={statement}
            onChange={(e) => setStatement(e.target.value)}
            placeholder="e.g. Tokens graduating with >$20k liquidity drift up for an hour"
            className="min-h-[44px] flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100 placeholder:text-slate-600"
          />
          <select
            value={detector}
            onChange={(e) => setDetector(e.target.value)}
            className="min-h-[44px] rounded-xl border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100"
            aria-label="Detector"
          >
            <option value="">No detector (record only)</option>
            <option value="bonding_curve">bonding_curve</option>
            <option value="migration">migration</option>
            <option value="momentum">momentum (assessment)</option>
            <option value="copy_trade">copy_trade (assessment)</option>
          </select>
          <button onClick={create} disabled={creating} className={`${btnPrimary} px-4`}>
            <Plus className="w-4 h-4" aria-hidden /> Add
          </button>
        </div>
      </section>
    </div>
  );
}
