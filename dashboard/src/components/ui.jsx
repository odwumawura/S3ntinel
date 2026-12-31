import React, { useState } from 'react';
import { Star, Clock, Info, RefreshCw, Check } from 'lucide-react';
import { fmtAge } from '../utils/format';
import { CHART } from '../utils/tokens';

/* Shared classes (from the approved v5 prototype design system). */
export const card = 'rounded-3xl bg-slate-900/80 border border-slate-800 p-5 sm:p-6 shadow-xl';
export const title = 'text-sm font-extrabold text-white tracking-wide';
export const chip = 'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-bold';
export const btnPrimary = 'min-h-[48px] rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-extrabold text-sm inline-flex items-center justify-center gap-2 px-4';
export const btnGhost = 'min-h-[48px] rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold text-sm inline-flex items-center gap-2 px-4 border border-slate-700';

export function Bar({ pct, color = 'bg-cyan-400' }) {
  return (
    <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
      <div className={`h-full rounded-full transition-all ${color}`}
        style={{ width: `${Math.max(0, Math.min(100, pct || 0))}%` }} />
    </div>
  );
}

export function EmptyNote({ icon: Icon, titleText, body }) {
  return (
    <div className="rounded-2xl border border-dashed border-slate-700 bg-slate-950/60 p-6 text-center">
      {Icon && <Icon className="w-6 h-6 mx-auto text-slate-500" />}
      <p className="mt-2 text-sm font-bold text-slate-200">{titleText}</p>
      <p className="mt-1 text-xs text-slate-400 max-w-md mx-auto leading-relaxed">{body}</p>
    </div>
  );
}

/* Honest failure surface: the engine's own words, never swallowed. */
export function ErrorNote({ titleText, body, onRetry }) {
  return (
    <div className="rounded-2xl border border-rose-800 bg-rose-950/30 p-4" role="alert">
      <p className="text-sm font-bold text-rose-200">{titleText}</p>
      {body && <p className="text-xs text-rose-200/70 mt-1 leading-relaxed break-words">{body}</p>}
      {onRetry && (
        <button onClick={onRetry}
          className="mt-3 min-h-[40px] px-3.5 rounded-xl bg-rose-500 hover:bg-rose-400 text-white text-xs font-extrabold inline-flex items-center gap-1.5">
          <RefreshCw className="w-4 h-4" /> Retry
        </button>
      )}
    </div>
  );
}

export function Toggle({ on, disabled = false, onClick, label }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label}
      disabled={disabled} onClick={onClick}
      className={`w-12 h-7 rounded-full relative shrink-0 transition-colors ${on ? 'bg-emerald-500' : 'bg-slate-700'} ${disabled ? 'opacity-50 cursor-not-allowed' : ''}`}>
      <span className={`absolute top-1 w-5 h-5 rounded-full bg-white transition-all ${on ? 'right-1' : 'left-1'}`} />
    </button>
  );
}

/* Freshness + provenance: tap the age to see where the number comes from. */
export function FreshChip({ lastSync, now, onRefresh, source = 'the S3ntinel engine' }) {
  const [open, setOpen] = useState(false);
  const age = lastSync ? Math.max(0, (now - lastSync) / 1000) : null;
  const stale = age != null && age > 120;
  return (
    <span className="relative inline-flex" onKeyDown={e => { if (e.key === 'Escape') setOpen(false); }}>
      <button onClick={() => setOpen(o => !o)} aria-label="Data freshness details" aria-expanded={open}
        className={`min-h-[36px] inline-flex items-center gap-1.5 rounded-full border px-3 text-[11px] font-bold ${stale ? 'border-amber-700 bg-amber-500/10 text-amber-300' : 'border-slate-700 bg-slate-800 text-slate-300'}`}>
        <Clock className="w-3.5 h-3.5" /> {age == null ? 'Not loaded yet' : <>Updated {fmtAge(age)}</>}
        <Info className="w-3.5 h-3.5 opacity-70" />
      </button>
      {open && (
        <span className="absolute right-0 top-full mt-2 z-40 w-64 max-w-[calc(100vw-2rem)] rounded-2xl border border-slate-700 bg-panel p-3.5 text-left shadow-2xl block">
          <span className="block text-xs font-extrabold text-white">Where does this come from?</span>
          <span className="block mt-1 text-[11px] leading-relaxed text-slate-400">
            Source: {source}. {age == null ? 'Nothing loaded yet.' : <>Checked {fmtAge(age)}.</>} Figures are
            read-only here — tap refresh to re-check with the engine.
          </span>
          <span className="mt-2 flex gap-2">
            <button onClick={() => { onRefresh?.(); setOpen(false); }}
              className="min-h-[36px] px-3 rounded-lg bg-cyan-500 text-slate-950 text-[11px] font-extrabold inline-flex items-center gap-1">
              <RefreshCw className="w-3.5 h-3.5" /> Refresh now
            </button>
            <button onClick={() => setOpen(false)}
              className="min-h-[36px] px-3 rounded-lg bg-slate-800 text-slate-300 text-[11px] font-bold border border-slate-700">Close</button>
          </span>
        </span>
      )}
    </span>
  );
}

export function StarBtn({ active, onToggle, label }) {
  return (
    <button onClick={onToggle} aria-pressed={active} aria-label={label || 'Star in watchlist'}
      className={`min-h-[40px] min-w-[40px] rounded-full inline-flex items-center justify-center border ${active ? 'border-amber-600 bg-amber-500/15 text-amber-300' : 'border-slate-700 bg-slate-800 text-slate-400 hover:text-amber-200'}`}>
      <Star className={`w-[18px] h-[18px] ${active ? 'fill-amber-300' : ''}`} />
    </button>
  );
}

const GLOSSARY = {
  funding: 'Funding: exchanges periodically pay traders on one side to keep futures prices near spot. This panel rehearses harvesting it on paper — real rates change constantly.',
  moonbag: 'Moonbag: at 2× entry your stake comes back as cash and the remaining tokens keep riding with a trailing stop — upside without risking the stake.',
  shakedown: 'Shakedown: the first 7 days after the meme gate clock starts, proving the paper process works before evidence counts.',
  expectancy: 'Expectancy: average profit per trade after fees and slippage. Above $0 the edge survives costs; below, it does not.',
  notional: 'Notional: the full dollar value of the position (size × price) — different from the cash you would actually lose at the stop.',
  slippage: 'Slippage: the gap between the price you expect and the price you get. Meme paper trades price it from the actual pool — Jupiter route impact for the exact trade size when quotable, otherwise a liquidity-aware estimate scaled to trade size vs pool depth (thin pools cost more).',
};

export function GlossaryTerm({ term, children }) {
  const [open, setOpen] = useState(false);
  return (
    <span className="relative inline-flex items-center gap-1" onKeyDown={e => { if (e.key === 'Escape') setOpen(false); }}>
      {children}
      <button type="button" onClick={() => setOpen(o => !o)} aria-label={`Explain ${term}`} aria-expanded={open}
        className="min-w-[28px] min-h-[28px] rounded-full inline-flex items-center justify-center text-cyan-300 hover:bg-slate-800">
        <Info className="w-3.5 h-3.5" />
      </button>
      {open && (
        <span className="absolute left-0 top-full mt-1 z-40 w-60 max-w-[calc(100vw-2rem)] rounded-2xl border border-slate-600 bg-panel p-3 text-left shadow-2xl block">
          <span className="block text-[11px] leading-relaxed text-slate-300 normal-case tracking-normal font-semibold">{GLOSSARY[term]}</span>
        </span>
      )}
    </span>
  );
}

/* Real sparkline from a closes array (never synthesized). */
export function Sparkline({ data, w = 96, h = 32 }) {
  if (!data || data.length < 2) return null;
  const min = Math.min(...data), max = Math.max(...data), range = max - min || 1;
  const pts = data.map((v, i) =>
    `${(i * w) / (data.length - 1)},${h - 3 - ((v - min) / range) * (h - 6)}`).join(' ');
  const up = data[data.length - 1] >= data[0];
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="shrink-0" style={{ width: w, height: h }} aria-hidden>
      <polyline points={pts} fill="none" stroke={up ? CHART.up : CHART.down} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}

/* Paper rehearsal epochs: M6 listing test + M5 meme gate, live from the
 * engine (listing report + meme gate report). Missing data = "unknown",
 * never zero-filled theatre. */
export function EpochWidgets({ listingReport, memeGate }) {
  const R = 26, C = 2 * Math.PI * R;
  const judge = listingReport?.judge || {};
  const closed6 = judge.closed_trades ?? listingReport?.candidates?.closed_trades;
  const required6 = judge.required_closed_trades ?? 30;
  const phase6 = listingReport?.phase;
  const phase6Text = !listingReport ? 'Loading…' :
    phase6 === 'PASS' ? 'Passed its test'
    : phase6 === 'KILLED' ? 'Killed — expectancy ≤ 0'
    : phase6 === 'COLLECTING' ? 'Collecting paper trades'
    : 'Not started';
  const pct6 = closed6 != null && required6 ? (closed6 / required6) * 100 : 0;

  const gate = memeGate;
  const shakeDays = gate?.days_since_epoch != null ? Math.min(gate.days_since_epoch, gate.shakedown_days_required ?? 7) : null;
  const shakeReq = gate?.shakedown_days_required ?? 7;
  const memeClosed = gate?.counters?.closed_trades;
  const memeExp = gate?.expectancy?.expectancy_usd;
  const gatePhase = gate?.phase;

  return (
    <section className={card}>
      <h2 className={title}>Your paper rehearsals</h2>
      <div className="mt-3 flex items-center gap-4">
        <span className="relative shrink-0" role="img"
          aria-label={`Listing rehearsal: ${closed6 ?? 'unknown'} of ${required6} trades done`}>
          <svg width="68" height="68" viewBox="0 0 68 68">
            <circle cx="34" cy="34" r={R} fill="none" stroke={CHART.grid} strokeWidth="7" />
            <circle cx="34" cy="34" r={R} fill="none" stroke={CHART.focus} strokeWidth="7" strokeLinecap="round"
              strokeDasharray={C} strokeDashoffset={C * (1 - Math.min(1, pct6 / 100))} transform="rotate(-90 34 34)" />
          </svg>
          <span className="absolute inset-0 flex items-center justify-center text-sm font-extrabold text-white num">
            {closed6 == null ? '?' : `${closed6}/${required6}`}
          </span>
        </span>
        <div>
          <p className="text-sm font-bold text-white">New-listing rehearsal</p>
          <p className="text-xs text-slate-400">{phase6Text} · verdict after {required6} closed paper trades</p>
        </div>
      </div>
      <div className="mt-4 space-y-3">
        <div className="flex justify-between text-xs">
          <span className="text-slate-300 font-bold">Meme gate</span>
          <span className={`font-bold ${gatePhase === 'NOT_STARTED' || !gate ? 'text-amber-300' : 'text-cyan-300'}`}>
            {!gate ? 'Loading…' : gatePhase === 'NOT_STARTED' ? 'Not started' : String(gatePhase || '').replace(/_/g, ' ')}
          </span>
        </div>
        <div>
          <div className="flex justify-between text-[11px]">
            <span className="text-slate-400 inline-flex items-center"><GlossaryTerm term="shakedown">Shakedown</GlossaryTerm></span>
            <span className="num text-slate-300">{shakeDays == null ? '—' : `${shakeDays.toFixed(1)} / ${shakeReq} days`}</span>
          </div>
          <div className="mt-1"><Bar pct={shakeDays != null && shakeReq ? (shakeDays / shakeReq) * 100 : 0} color="bg-amber-400" /></div>
        </div>
        <div>
          <div className="flex justify-between text-[11px]">
            <span className="text-slate-400">Closed meme trades</span>
            <span className="num text-slate-300">{memeClosed == null ? '—' : `${memeClosed} / 50 needed`}</span>
          </div>
          <div className="mt-1"><Bar pct={memeClosed != null ? (memeClosed / 50) * 100 : 0} color="bg-amber-400" /></div>
        </div>
        <p className="text-[11px] text-slate-500 flex items-center flex-wrap gap-1">
          <GlossaryTerm term="expectancy">Expectancy</GlossaryTerm>
          <span>: {memeExp == null || !memeClosed ? '— until trades close.' : `${memeExp >= 0 ? '+' : '−'}$${Math.abs(memeExp).toFixed(2)} per closed trade.`} Clock starts at your first approved meme trade.</span>
        </p>
        {gate?.blockers?.[0] && <p className="text-[11px] text-slate-600 leading-relaxed">{gate.blockers[0]}</p>}
      </div>
    </section>
  );
}

export function DoneLine({ children }) {
  return (
    <p className="text-sm font-bold text-emerald-300 inline-flex items-center gap-1.5">
      <Check className="w-4 h-4 shrink-0" /> {children}
    </p>
  );
}
