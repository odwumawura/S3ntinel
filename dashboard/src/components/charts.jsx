import React, { useRef, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { money, timeOfDay } from '../utils/format';
import { CHART } from '../utils/tokens';

export const TIMEFRAMES = ['15m', '1h', '4h', '1d'];

export function TfChips({ tf, setTf }) {
  return (
    <span className="inline-flex rounded-full bg-slate-950 border border-slate-700 p-0.5 gap-0.5" role="group" aria-label="Timeframe">
      {TIMEFRAMES.map(t => (
        <button key={t} onClick={() => setTf(t)} aria-pressed={tf === t}
          className={`min-h-[32px] px-2.5 rounded-full text-[11px] font-extrabold num ${tf === t ? 'bg-cyan-500 text-slate-950' : 'text-slate-400 hover:text-white'}`}>{t}</button>
      ))}
    </span>
  );
}

/* Real candlestick chart: candles = [{t,o,h,l,c,v}] from /api/chart.
 * Optional entry/stop dashed lines (price-scaled, only when inside range). */
export function CandleChart({ candles, height = 220, onHover, entry, stop, label = 'Price chart' }) {
  const [hot, setHot] = useState(null);
  const wrapRef = useRef(null);
  if (!candles?.length) return null;
  const all = candles.flatMap(c => [c.h, c.l]);
  let min = Math.min(...all), max = Math.max(...all);
  if (entry != null) { min = Math.min(min, entry); max = Math.max(max, entry); }
  if (stop != null) { min = Math.min(min, stop); max = Math.max(max, stop); }
  const range = max - min || 1;
  const W = 640, H = 200, pad = 6;
  const x = i => pad + i * ((W - pad * 2) / candles.length);
  const y = v => H - pad - ((v - min) / range) * (H - pad * 2);
  const bw = Math.max(1.5, (W - pad * 2) / candles.length * 0.62);
  const lastClose = candles[candles.length - 1].c;

  const pick = (clientX) => {
    const r = wrapRef.current?.getBoundingClientRect();
    if (!r) return;
    const f = Math.max(0, Math.min(1, (clientX - r.left) / r.width));
    const i = Math.min(candles.length - 1, Math.floor(f * candles.length));
    setHot(i); onHover?.(candles[i]);
  };

  /* Keyboard inspection (UI-3 a11y): arrows/Home/End move the hot candle. */
  const onKeyDown = (e) => {
    let next = null;
    if (e.key === 'Escape') { setHot(null); onHover?.(null); return; }
    if (hot == null) {
      if (e.key === 'ArrowRight' || e.key === 'Home') next = 0;
      else if (e.key === 'ArrowLeft' || e.key === 'End') next = candles.length - 1;
    } else if (e.key === 'ArrowRight') next = Math.min(candles.length - 1, hot + 1);
    else if (e.key === 'ArrowLeft') next = Math.max(0, hot - 1);
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = candles.length - 1;
    if (next != null) { e.preventDefault(); setHot(next); onHover?.(candles[next]); }
  };
  const hotCandle = hot != null ? candles[hot] : null;

  return (
    <div ref={wrapRef} className="kb-focus relative cursor-crosshair touch-pan-y" tabIndex={0} role="group"
      aria-label={`${label} — interactive chart. Focus and use the arrow keys to inspect candles.`}
      onMouseMove={e => pick(e.clientX)} onMouseLeave={() => { setHot(null); onHover?.(null); }}
      onTouchStart={e => pick(e.touches[0].clientX)} onTouchMove={e => pick(e.touches[0].clientX)}
      onKeyDown={onKeyDown}>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full block" style={{ height }} preserveAspectRatio="none"
        role="img" aria-label={label}>
        {[0.25, 0.5, 0.75].map(f => (
          <line key={f} x1={pad} x2={W - pad} y1={H * f} y2={H * f} stroke={CHART.grid} strokeDasharray="3 5" />
        ))}
        <line x1={pad} x2={W - pad} y1={y(lastClose)} y2={y(lastClose)} stroke={CHART.dim} strokeDasharray="2 4" strokeWidth="1" opacity="0.7" />
        {entry != null && (
          <>
            <line x1={pad} x2={W - pad} y1={y(entry)} y2={y(entry)} stroke={CHART.entry} strokeDasharray="6 4" strokeWidth="1.6" />
            <text x={W - pad - 4} y={y(entry) - 5} fill={CHART.entryText} fontSize="13" fontWeight="700" textAnchor="end">Entry {money(entry, 2)}</text>
          </>
        )}
        {stop != null && (
          <>
            <line x1={pad} x2={W - pad} y1={y(stop)} y2={y(stop)} stroke={CHART.down} strokeDasharray="6 4" strokeWidth="1.6" />
            <text x={W - pad - 4} y={y(stop) - 5} fill={CHART.stopText} fontSize="13" fontWeight="700" textAnchor="end">Stop {money(stop, 2)}</text>
          </>
        )}
        {candles.map((c, i) => {
          const up = c.c >= c.o;
          const col = up ? CHART.up : CHART.down;
          const cx = x(i) + bw / 2;
          return (
            <g key={i} opacity={hot == null || hot === i ? 1 : 0.45}>
              <line x1={cx} x2={cx} y1={y(c.h)} y2={y(c.l)} stroke={col} strokeWidth="1.4" />
              <rect x={x(i)} y={y(Math.max(c.o, c.c))} width={bw}
                height={Math.max(1.6, Math.abs(y(c.o) - y(c.c)))} fill={col} rx="1" />
            </g>
          );
        })}
      </svg>
      <span className="sr-only" role="status">
        {hotCandle ? `Candle ${hot + 1} of ${candles.length}: open ${money(hotCandle.o, 2)}, high ${money(hotCandle.h, 2)}, low ${money(hotCandle.l, 2)}, close ${money(hotCandle.c, 2)}.` : ''}
      </span>
      <span className="absolute bottom-1 right-1 text-[10px] text-slate-600 hidden sm:block">hover, drag, or ←/→ keys to inspect</span>
    </div>
  );
}

/* Close-price line chart with entry/stop overlay + crosshair readout. */
export function InteractiveChart({ candles, entry, stop, height = 210, label = 'Price chart' }) {
  const [idx, setIdx] = useState(null);
  const ref = useRef(null);
  if (!candles?.length) return null;
  const closes = candles.map(c => c.c);
  let min = Math.min(...closes), max = Math.max(...closes);
  if (entry != null) { min = Math.min(min, entry); max = Math.max(max, entry); }
  if (stop != null) { min = Math.min(min, stop); max = Math.max(max, stop); }
  const range = (max - min) || 1;
  min -= range * 0.08; max += range * 0.08;
  const W = 640, H = 210;
  const px = i => (i * W) / (closes.length - 1);
  const py = v => H - ((v - min) / (max - min)) * H;
  const path = closes.map((v, i) => `${i === 0 ? 'M' : 'L'}${px(i).toFixed(1)},${py(v).toFixed(1)}`).join(' ');
  const pick = (clientX) => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    const f = Math.max(0, Math.min(1, (clientX - r.left) / r.width));
    setIdx(Math.round(f * (closes.length - 1)));
  };

  /* Keyboard inspection (UI-3 a11y): arrows/Home/End move the cursor. */
  const onKeyDown = (e) => {
    let next = null;
    if (e.key === 'Escape') { setIdx(null); return; }
    if (idx == null) {
      if (e.key === 'ArrowRight' || e.key === 'Home') next = 0;
      else if (e.key === 'ArrowLeft' || e.key === 'End') next = closes.length - 1;
    } else if (e.key === 'ArrowRight') next = Math.min(closes.length - 1, idx + 1);
    else if (e.key === 'ArrowLeft') next = Math.max(0, idx - 1);
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = closes.length - 1;
    if (next != null) { e.preventDefault(); setIdx(next); }
  };
  const hot = idx != null ? candles[idx] : null;

  return (
    <div ref={ref} className="kb-focus relative touch-pan-y cursor-crosshair" tabIndex={0} role="group"
      aria-label={`${label} — interactive chart. Focus and use the arrow keys to inspect prices.`}
      onMouseMove={e => pick(e.clientX)} onMouseLeave={() => setIdx(null)}
      onTouchStart={e => pick(e.touches[0].clientX)} onTouchMove={e => pick(e.touches[0].clientX)}
      onKeyDown={onKeyDown}>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full block" style={{ height }} preserveAspectRatio="none"
        role="img" aria-label={label}>
        {[0.33, 0.66].map(f => (
          <line key={f} x1="0" x2={W} y1={H * f} y2={H * f} stroke={CHART.grid} strokeDasharray="3 5" />
        ))}
        <path d={`${path} L${W},${H} L0,${H} Z`} fill={CHART.fillUpSoft} />
        <path d={path} fill="none" stroke={CHART.up} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
        {entry != null && (
          <>
            <line x1="0" x2={W} y1={py(entry)} y2={py(entry)} stroke={CHART.entry} strokeDasharray="6 4" strokeWidth="1.6" />
            <text x="8" y={py(entry) - 7} fill={CHART.entryText} fontSize="13" fontWeight="700">Entry {money(entry, 2)}</text>
          </>
        )}
        {stop != null && (
          <>
            <line x1="0" x2={W} y1={py(stop)} y2={py(stop)} stroke={CHART.down} strokeDasharray="6 4" strokeWidth="1.6" />
            <text x="8" y={py(stop) - 7} fill={CHART.stopText} fontSize="13" fontWeight="700">Stop {money(stop, 2)}</text>
          </>
        )}
        {hot && (
          <>
            <line x1={px(idx)} x2={px(idx)} y1="0" y2={H} stroke={CHART.dim} strokeWidth="1.2" strokeDasharray="3 3" />
            <circle cx={px(idx)} cy={py(hot.c)} r="5" fill={CHART.panel} stroke={CHART.cursor} strokeWidth="2" />
          </>
        )}
      </svg>
      <span className="sr-only" role="status">
        {hot ? `Point ${idx + 1} of ${closes.length}: ${money(hot.c, 2)} at ${timeOfDay(hot.t)}.` : ''}
      </span>
      {hot && (
        <div className="absolute top-2 rounded-xl bg-slate-950/95 border border-slate-600 px-3 py-1.5 text-xs num pointer-events-none"
          style={{ left: `${Math.min(80, Math.max(2, (idx / (closes.length - 1)) * 100 - 8))}%` }}>
          <b className="text-white">{money(hot.c, 2)}</b>{' '}
          <span className="text-slate-400">· {timeOfDay(hot.t)}</span>
        </div>
      )}
      <span className="absolute bottom-1 right-1 text-[10px] text-slate-600 hidden sm:block">hover, drag, or ←/→ keys to inspect</span>
    </div>
  );
}

/* Cumulative closed-trade PnL curve from /api/journal summary.equity_curve. */
export function EquityChart({ curve }) {
  if (!curve?.length) return null;
  const vals = curve.map(p => Number(p.cum_pnl_usd) || 0);
  const W = 640, H = 180;
  const min = Math.min(0, ...vals), max = Math.max(0, ...vals);
  const range = (max - min) || 1;
  const px = i => (curve.length === 1 ? W / 2 : (i * W) / (curve.length - 1));
  const py = v => H - 8 - ((v - min) / range) * (H - 16);
  const path = curve.map((p, i) => `${i === 0 ? 'M' : 'L'}${px(i).toFixed(1)},${py(vals[i]).toFixed(1)}`).join(' ');
  const last = vals[vals.length - 1];
  const col = last >= 0 ? CHART.up : CHART.down;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full block" style={{ height: 180 }} preserveAspectRatio="none"
      role="img" aria-label={`Cumulative profit curve, ending at ${money(last)}`}>
      <line x1="0" x2={W} y1={py(0)} y2={py(0)} stroke={CHART.axis} strokeDasharray="4 4" />
      <path d={`${path} L${px(curve.length - 1)},${py(0)} L${px(0)},${py(0)} Z`} fill={last >= 0 ? CHART.fillUp : CHART.fillDown} />
      <path d={path} fill="none" stroke={col} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={px(curve.length - 1)} cy={py(last)} r="4" fill={CHART.panel} stroke={col} strokeWidth="2" />
    </svg>
  );
}

/* Pull-to-refresh (Journal / Listings) */
export function usePullRefresh(onRefresh) {
  const [pull, setPull] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const startY = useRef(null);
  return {
    pull, refreshing,
    handlers: {
      onTouchStart: e => { if (window.scrollY <= 0) startY.current = e.touches[0].clientY; },
      onTouchMove: e => {
        if (startY.current == null) return;
        const d = e.touches[0].clientY - startY.current;
        if (d > 0) setPull(Math.min(84, d * 0.55));
      },
      onTouchEnd: () => {
        if (pull > 56) {
          setRefreshing(true);
          setTimeout(() => { onRefresh?.(); setRefreshing(false); }, 650);
        }
        setPull(0); startY.current = null;
      },
    },
    indicator: (pull > 0 || refreshing) && (
      <div className="flex justify-center" aria-live="polite">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-800 border border-slate-700 px-3 py-1.5 text-[11px] font-bold text-cyan-300">
          <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`}
            style={{ transform: refreshing ? undefined : `rotate(${pull * 3}deg)` }} />
          {refreshing ? 'Refreshing…' : pull > 56 ? 'Release to refresh' : 'Pull to refresh'}
        </span>
      </div>
    ),
  };
}
