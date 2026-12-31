import React, { useEffect, useRef, useState } from 'react';
import {
  ArrowUpRight, Bot, Check, Mic, RefreshCw, Send, Sparkles, User, Wallet,
} from 'lucide-react';
import { api, errText } from '../api';
import { ago, cap, eventLabel, money, signalSide, timeOfDay } from '../utils/format';
import { Bar, EpochWidgets, FreshChip, StarBtn, btnGhost, btnPrimary, card, chip, title } from './ui';

/* Autonomous home: a chat over live engine state. Answers are computed
 * from /api/status (never invented); the honest footer says an LLM chat
 * layer arrives later. Approvals call the real Co-Pilot endpoints. */

function SuggestionCard({ pending, decided, busy, onDecide, starred, onStar, offline, killOn }) {
  const side = signalSide(pending);
  const conf = pending.deepseek_confidence;
  const stats = [
    ['Entry', money(pending.price, 2)],
    ['Stop', money(pending.stop_loss, 2)],
    ['Size', money(pending.size_usd, 2)],
    ['Risk', money(pending.risk_usd, 2)],
  ];
  return (
    <div className="rounded-2xl bg-slate-950/80 border border-slate-700 p-4 max-w-md w-full">
      <div className="flex items-center gap-2 flex-wrap">
        <span className="font-extrabold text-white num">{pending.symbol}</span>
        {side && (
          <span className={`${chip} ${side === 'LONG' ? 'bg-emerald-500/15 text-emerald-300 border-emerald-700' : 'bg-rose-500/15 text-rose-300 border-rose-700'}`}>
            {side}
          </span>
        )}
        <span className="text-xs text-slate-400 num">Confidence {conf != null ? `${Math.round(conf)}%` : '—'}</span>
        <span className="ml-auto">
          <StarBtn active={starred} onToggle={onStar} label={`Star ${pending.symbol} in watchlist`} />
        </span>
      </div>
      {pending.deepseek_rationale && (
        <p className="mt-2 text-sm text-slate-300 leading-relaxed flex gap-1.5">
          <Check className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />{pending.deepseek_rationale}
        </p>
      )}
      <p className="mt-1.5 text-xs text-slate-400 num">
        {pending.strategy} · {pending.timeframe} · checks: {pending.contradiction_status || '—'}
      </p>
      <div className="mt-3 grid grid-cols-4 gap-2 text-center text-xs">
        {stats.map(([k, v]) => (
          <div key={k} className="rounded-lg bg-slate-900 border border-slate-800 py-1.5 px-1">
            <p className="text-[10px] uppercase tracking-widest text-slate-500">{k}</p>
            <p className="font-bold text-white num truncate">{v}</p>
          </div>
        ))}
      </div>
      {decided ? (
        <p className="mt-3 text-sm font-bold text-emerald-300 inline-flex items-center gap-1.5">
          <Check className="w-4 h-4" />{' '}
          {decided === 'approved' ? 'Approved — paper entry placed. I’ll watch it for you.' : 'Dismissed — no trade placed.'}
        </p>
      ) : (
        <>
          <div className="mt-3 flex gap-2">
            <button onClick={() => onDecide('approved')} disabled={offline || busy || killOn}
              className={`${btnPrimary} flex-1 ${offline || busy || killOn ? 'opacity-50 cursor-not-allowed' : ''}`}>
              {busy ? 'Placing…' : 'Approve (paper)'}
            </button>
            <button onClick={() => onDecide('dismissed')} disabled={offline || busy || killOn}
              className={`${btnGhost} flex-1 ${offline || busy || killOn ? 'opacity-50 cursor-not-allowed' : ''}`}>Not now</button>
          </div>
          {offline && <p className="mt-2 text-[11px] text-rose-300 font-bold">Approvals paused — engine unreachable.</p>}
          {!offline && killOn && <p className="mt-2 text-[11px] text-rose-300 font-bold">Kill switch is on — resume trading from the header to approve.</p>}
        </>
      )}
    </div>
  );
}

export default function AutoChat({ go, notify, isStarred, toggleStar, lastSync, now, onRefresh, online, U, refreshAll }) {
  const [detail, setDetail] = useState('simple');
  const [msgs, setMsgs] = useState([]);
  const [decided, setDecided] = useState(null);
  const [busy, setBusy] = useState(false);
  const [draft, setDraft] = useState('');
  const [typing, setTyping] = useState(false);
  const scrollRef = useRef(null);
  const seeded = useRef(false);
  const [cardH, setCardH] = useState(null);
  useEffect(() => {
    /* Size the card from measured on-device chrome (sticky header +
       bottom nav + main top padding) instead of viewport-unit
       arithmetic — owner screenshots showed the CSS calc still
       leaving dead space on device. Desktop has no bottom nav
       (offsetHeight 0) and keeps the CSS lg: height. */
    const measure = () => {
      const header = document.querySelector('header');
      const nav = document.querySelector('nav[aria-label="Main"]');
      const main = document.getElementById('main-content');
      if (!header || !main) return;
      const navH = nav ? nav.offsetHeight : 0;
      if (!navH) { setCardH(null); return; }
      const padTop = parseFloat(getComputedStyle(main).paddingTop) || 16;
      const vvH = window.visualViewport?.height ?? window.innerHeight;
      const h = Math.round(vvH - header.offsetHeight - navH - padTop - 12);
      if (h > 280) setCardH(h);
    };
    measure();
    const vv = window.visualViewport;
    window.addEventListener('resize', measure);
    window.addEventListener('orientationchange', measure);
    vv?.addEventListener('resize', measure);
    const header = document.querySelector('header');
    const ro = header ? new ResizeObserver(measure) : null;
    if (header && ro) ro.observe(header);
    return () => {
      window.removeEventListener('resize', measure);
      window.removeEventListener('orientationchange', measure);
      vv?.removeEventListener('resize', measure);
      ro?.disconnect();
    };
  }, []);

  const pending = U.pending;
  const wallet = U.wallet;
  const cash = U.cash ?? wallet;
  const deployed = U.deployed;
  const positions = U.positions || [];
  /* Non-majors open paper positions (owner bug 2026-12-31): these were
     invisible here — an ACTIVE meme moonbag read as "no positions". */
  const memePosition = U.memePosition || null;
  const listingPaper = U.listingPaper || [];
  const futuresPaper = U.futuresPaper || [];
  const openTradeCount = positions.length + (memePosition ? 1 : 0)
    + listingPaper.length + futuresPaper.length;

  const push = (m) => setMsgs(prev => [...prev, m]);
  const scrollSoon = () => setTimeout(() => scrollRef.current?.scrollTo({ top: 99999, behavior: 'smooth' }), 60);

  /* Seed the conversation once real engine state first arrives. */
  useEffect(() => {
    if (seeded.current || !U.loaded) return;
    seeded.current = true;
    const intro = [{ from: 'bot', text: `Here’s where things stand right now${pending ? ', then one idea worth your look' : ''}:` }];
    intro.push({ from: 'bot', card: 'briefing' });
    if (pending) intro.push({ from: 'bot', card: 'suggestion' });
    intro.push({ from: 'bot', text: pending
      ? `Your paper cash is ${money(cash)}${deployed ? ` (${money(deployed)} in open spot trades)` : ''}. Want me to explain the ${pending.symbol} idea, or show your positions?`
      : `Your paper cash is ${money(cash)}${deployed ? ` with ${money(deployed)} in open spot trades` : ''} and ${openTradeCount} open trade${openTradeCount === 1 ? '' : 's'}${memePosition ? ` — including your ${memePosition.symbol || 'meme'} meme paper trade` : ''}. No suggestion is waiting — the engine is still watching the market. Ask me anything below.` });
    setMsgs(intro);
    scrollSoon();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [U.loaded]);

  /* If a fresh suggestion appears later and none was seeded/decided, surface it. */
  useEffect(() => {
    if (!seeded.current || !pending || decided) return;
    setMsgs(prev => {
      if (prev.some(m => m.card === 'suggestion')) return prev;
      return [...prev, { from: 'bot', text: `New suggestion ready — ${pending.symbol} ${signalSide(pending) || ''}:`, }, { from: 'bot', card: 'suggestion' }];
    });
    scrollSoon();
  }, [pending, decided]);

  function stopMathText() {
    const p = pending || positions[0];
    if (!p && memePosition) return [{ from: 'bot', text: `Your ${memePosition.symbol || 'meme'} meme paper trade: ${money(memePosition.initial_amount_usd)} in @ ${money(memePosition.entry_price_usd)} entry, now ${money(memePosition.current_price_usd)}. The moonbag law sells half at 2× to return your stake, then trails the rest — trailing stop is ${money(memePosition.trailing_stop_usd)}${memePosition.capital_recovered ? ' (stake already recovered)' : ''}. The worker manages the exit and journals it.` }];
    if (!p) return [{ from: 'bot', text: 'No suggestion or open trade to do math on right now. When the engine prepares one, ask me again and I’ll show the size and worst-case loss.' }];
    const entry = Number(p.price ?? p.entry_price);
    const stop = Number(p.stop_loss ?? p.current_stop);
    const risk = Number(p.risk_usd) || 0;
    const dist = entry && stop ? Math.abs(entry - stop) : 0;
    const size = dist > 0 && risk > 0 ? risk / dist : Number(p.size_usd) || 0;
    return [{ from: 'bot', text: `Stop-loss math: risking ${money(risk)} with entry ${money(entry, 2)} and stop ${money(stop, 2)} → size ≈ ${size ? size.toFixed(4) : '—'} units (${money(Number(p.size_usd) || size * entry, 2)} notional). If stopped out, the planned loss is ${money(risk)} plus fees/slippage.` }];
  }

  function replyFor(text, det) {
    const t = text.toLowerCase();
    const side = signalSide(pending);
    if (t.includes('stop') || t.includes('math') || t.includes('size') || t.includes('risk')) return stopMathText();
    if (t.includes('why') || t.includes('suggestion') || t.includes('idea')) {
      if (!pending) return [{ from: 'bot', text: 'No suggestion is waiting right now. The engine prepares one only when a setup passes its volume and safety checks — I’ll surface it here the moment it does.' }];
      return det === 'detailed'
        ? [{
            from: 'bot',
            text: `Detailed view: ${pending.strategy} on ${pending.symbol} (${pending.timeframe}). AI review: ${pending.deepseek_decision || '—'} at ${pending.deepseek_confidence != null ? `${Math.round(pending.deepseek_confidence)}%` : '—'} confidence. ${pending.deepseek_rationale || ''} Entry ${money(pending.price, 2)}, stop ${money(pending.stop_loss, 2)} (${pending.stop_distance_pct ?? '—'}% away), planned size ${money(pending.size_usd, 2)}, risk ${money(pending.risk_usd, 2)}. Cross-checks: ${pending.contradiction_status || '—'}.`,
            followups: ['Show stop-loss math', 'Show my positions'],
          }]
        : [{
            from: 'bot',
            text: `${pending.symbol} ${side || ''}: ${pending.deepseek_rationale || 'the engine flagged a setup.'} Planned risk is ${money(pending.risk_usd, 2)} with the stop at ${money(pending.stop_loss, 2)}.`,
            followups: ['Show stop-loss math', 'Show my positions'],
          }];
    }
    if (t.includes('position') || t.includes('portfolio') || t.includes('money') || t.includes('account') || t.includes('balance')) {
      return [{ from: 'bot', text: 'Here is where things stand:', card: 'positions' }];
    }
    if (t.includes('pause') || t.includes('stop trading') || t.includes('stop all')) {
      return [{ from: 'bot', text: 'I can’t pause the engine from here yet — there is no stop endpoint in this build. Your trading-type switches live in Settings, and meme trades always need your approval. Opening Settings:', action: { label: 'Open Settings', page: 'settings' } }];
    }
    if (t.includes('listing')) return [{ from: 'bot', text: `The listing watcher is ${U.listing?.enabled ? 'on' : 'ready but switched off at the server'}. ${U.listing?.recent_candidates?.length ? `Latest detection: ${U.listing.recent_candidates[0].symbol || U.listing.recent_candidates[0].title || 'an announcement'}.` : 'No candidates detected yet.'} Opening it for you:`, action: { label: 'Open Listings', page: 'listing' } }];
    if (t.includes('meme') || t.includes('snipe') || t.includes('token')) return [{ from: 'bot', text: memePosition
      ? `Memes always need your approval first — that rule never switches off. You currently have your ${memePosition.symbol || 'meme'} meme paper trade open (${money(memePosition.initial_amount_usd)} in @ ${money(memePosition.entry_price_usd)}, trailing stop ${money(memePosition.trailing_stop_usd)}). Here's the scanner:`
      : 'Memes always need your approval first — that rule never switches off. Here’s the scanner:', action: { label: 'Open Memes', page: 'memes' } }];
    if (t.includes('watchlist') || t.includes('star')) return [{ from: 'bot', text: 'Your watchlist lives under the ★ button at the top — star any pair or token anywhere and it lands there. Opening it:', action: { label: 'Open Watchlist', page: 'watchlist' } }];
    if (t.includes('journal') || t.includes('activity') || t.includes('history') || t.includes('what happened')) return [{ from: 'bot', text: 'Here’s the plain-English record:', action: { label: 'Open Journal', page: 'journal' } }];
    if (t.includes('hello') || t.includes('hi')) return [{ from: 'bot', text: `Hello. Paper cash ${money(cash)}${deployed ? ` (${money(deployed)} in open spot trades)` : ''}, ${openTradeCount} open trade${openTradeCount === 1 ? '' : 's'}${memePosition ? ` (including your ${memePosition.symbol || 'meme'} meme trade)` : ''}${pending ? ', one suggestion waiting below' : ', nothing needs you right now'}. Ask me about positions, listings, or the suggestion anytime.` }];
    return [{ from: 'bot', text: 'I can explain a suggestion (try “why?”), do stop-loss math, show your positions, or open Listings / Memes / Journal / Watchlist. (Answers come from live engine state — a full AI chat layer arrives in a later phase.)' }];
  }

  async function send(text) {
    const clean = (text ?? draft).trim();
    if (!clean || typing) return;
    push({ from: 'user', text: clean });
    setDraft(''); setTyping(true); scrollSoon();
    if (!online) {
      push({ from: 'bot', text: 'I can’t reach the engine right now, so I can’t check anything new. Figures above are last-known. Use the refresh button to reconnect.' });
      setTyping(false); scrollSoon(); return;
    }
    /* UI-2: AI chat endpoint first (allowlisted engine snapshot);
     * any failure (unconfigured, rate-limited, offline) falls back to
     * the state-based answers below — never to invented content. */
    if (clean.length <= 500) {
      try {
        const body = await api.chat(clean, detail);
        if (body?.reply) { push({ from: 'bot', text: body.reply }); setTyping(false); scrollSoon(); return; }
      } catch { /* fall through to local state answers */ }
    }
    replyFor(clean, detail).forEach(push);
    setTyping(false); scrollSoon();
  }

  async function decide(d) {
    if (!online) { notify('Engine down — approvals paused.'); return; }
    if (U.kill_switch) { notify('Kill switch is on — resume trading from the header to approve.'); return; }
    if (!pending || busy) return;
    setBusy(true);
    try {
      if (d === 'approved') {
        await api.copilotApprove({ trade_type: pending.trade_type || 'spot' });
        setDecided('approved');
        notify('Approved — paper entry placed.', { label: 'View journal', fn: () => go('journal') });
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
      scrollSoon();
    }
  }

  function voice() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { notify('Voice input isn’t available in this browser — type instead.'); return; }
    try {
      const rec = new SR();
      rec.lang = 'en-US';
      rec.onresult = e => send(e.results[0][0].transcript);
      rec.onerror = () => notify('Voice input didn’t catch that — try typing.');
      rec.start();
      notify('Listening… speak now.');
    } catch { notify('Voice input isn’t available here — type instead.'); }
  }

  const bubble = (inner, i) => (
    <div key={i} className="flex gap-2.5">
      <span className="w-8 h-8 rounded-full bg-gradient-to-br from-violet-500 to-cyan-400 flex items-center justify-center shrink-0 mt-0.5"><Bot className="w-4 h-4 text-white" /></span>
      {inner}
    </div>
  );

  const tickAge = U.health?.majors_tick?.last_success_at ? ago(U.health.majors_tick.last_success_at, now) : null;

  return (
    <div className="w-full grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_340px] gap-6 items-start">
      <div style={cardH ? { height: cardH } : undefined} className={`${card} !p-0 overflow-hidden flex flex-col h-[calc(100dvh-var(--hdr-h,140px)-90px-env(safe-area-inset-bottom))] sm:h-[calc(100dvh-var(--hdr-h,140px)-98px-env(safe-area-inset-bottom))] lg:h-[calc(100vh-168px)] min-h-[300px]`}>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 sm:px-5 py-3 border-b border-slate-800 bg-slate-950/60 shrink-0">
          <span className="w-10 h-10 rounded-full bg-gradient-to-br from-violet-500 to-cyan-400 flex items-center justify-center shrink-0"><Bot className="w-5 h-5 text-white" /></span>
          <div className="min-w-0 flex-1 basis-40">
            <p className="font-extrabold text-white leading-tight truncate">S3ntinel <span className="text-violet-300 text-xs font-bold">· Autonomous</span></p>
            <p className={`text-xs truncate ${online ? 'text-emerald-300' : 'text-rose-300'}`} title={online ? 'Watching the market for you' : 'Engine unreachable — last-known figures'}>
              <span className={`w-2 h-2 rounded-full inline-block mr-1.5 align-middle ${online ? 'bg-emerald-400' : 'bg-rose-400'}`} />
              {online ? 'Watching the market for you' : 'Engine unreachable — last-known figures'}
            </p>
          </div>
          <span className="ml-auto flex items-center gap-2 shrink-0">
            <span className="inline-flex rounded-full bg-slate-900 border border-slate-700 p-0.5" role="group" aria-label="Explanation detail">
              {['simple', 'detailed'].map(d => (
                <button key={d} onClick={() => setDetail(d)} aria-pressed={detail === d}
                  className={`min-h-[32px] px-2.5 rounded-full text-[11px] font-extrabold capitalize ${detail === d ? 'bg-violet-500 text-white' : 'text-slate-400'}`}>{d === 'simple' ? 'Simply' : 'Detailed'}</button>
              ))}
            </span>
            <span className="hidden md:inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-bold bg-slate-800 text-slate-300 border-slate-700" title={`Paper cash${deployed ? ` · ${money(deployed)} in open spot trades` : ''} · equity ${money(wallet)}`}>
              <Wallet className="w-3 h-3" /> {money(cash)}
            </span>
          </span>
        </div>

        <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 sm:px-5 py-5 space-y-4">
          {!U.loaded && (
            <p className="text-sm text-slate-400 inline-flex items-center gap-2">
              <RefreshCw className="w-4 h-4 animate-spin text-cyan-300" /> Reaching the engine…
            </p>
          )}
          {msgs.map((m, i) => {
            if (m.from === 'user') return (
              <div key={i} className="flex justify-end gap-2.5">
                <div className="max-w-[88%] sm:max-w-[80%] xl:max-w-[85%] rounded-2xl rounded-br-md bg-emerald-500 text-slate-950 px-4 py-2.5 text-sm font-semibold">{m.text}</div>
                <span className="w-8 h-8 rounded-full bg-slate-700 flex items-center justify-center shrink-0 mt-0.5"><User className="w-4 h-4 text-slate-200" /></span>
              </div>
            );
            if (m.card === 'briefing') return bubble(
              <div className="rounded-2xl bg-slate-950/80 border border-cyan-800/60 p-4 max-w-md w-full">
                <p className="text-[11px] font-extrabold tracking-widest text-cyan-300">
                  BRIEFING · {new Date(now).toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' })}
                </p>
                <ul className="mt-2 space-y-1.5 text-sm text-slate-200">
                  <li>· Paper cash {money(cash)}{deployed ? ` · ${money(deployed)} in open spot trades · equity ${money(wallet)}` : ''} · {positions.length} open majors trade{positions.length === 1 ? '' : 's'}</li>
                  {memePosition && <li>· Meme paper trade open: <b className="text-amber-300">{memePosition.symbol || 'token'}</b> · {money(memePosition.initial_amount_usd)} in</li>}
                  {listingPaper.length > 0 && <li>· Listing paper positions: {listingPaper.length} open</li>}
                  {futuresPaper.length > 0 && <li>· Futures paper positions: {futuresPaper.length} open</li>}
                  {tickAge && <li>· Last market check {tickAge}</li>}
                  <li>· Listing watcher {U.listing?.enabled ? 'on' : 'off (server switch)'} · {U.listing?.candidate_counts?.detected ?? U.listing?.recent_candidates?.length ?? 0} candidates detected</li>
                  <li>· {pending ? `One suggestion waiting for your OK (${pending.symbol})` : 'No suggestion waiting — engine is watching'}</li>
                </ul>
                <button onClick={() => go('journal')} className="mt-3 min-h-[40px] px-3.5 rounded-xl bg-slate-800 border border-slate-700 text-xs font-bold text-cyan-200 inline-flex items-center gap-1.5">See journal <ArrowUpRight className="w-3.5 h-3.5" /></button>
              </div>, i);
            if (m.card === 'suggestion') return pending ? bubble(
              <SuggestionCard pending={pending} decided={decided} busy={busy} onDecide={decide}
                starred={isStarred(pending.symbol)} onStar={() => toggleStar(pending.symbol)} offline={!online} killOn={!!U.kill_switch} />, i)
              : bubble(<p className="text-sm text-slate-400">That suggestion is no longer pending.</p>, i);
            if (m.card === 'positions') return bubble(
              <div className="rounded-2xl bg-slate-950/80 border border-slate-700 p-4 max-w-md w-full text-sm">
                <p className="flex justify-between"><span className="text-slate-400">Paper cash</span><b className="text-white num">{money(cash)}</b></p>
                {deployed ? <p className="flex justify-between mt-1.5 text-xs"><span className="text-slate-400">In open spot trades</span><span className="text-slate-300 num">{money(deployed)}</span></p> : null}
                <p className="flex justify-between mt-1.5"><span className="text-slate-400">Equity (at cost)</span><b className="text-white num">{money(wallet)}</b></p>
                <p className="flex justify-between mt-1.5"><span className="text-slate-400">Open trades</span><b className="text-white num">{openTradeCount}</b></p>
                {positions.map((p, j) => (
                  <p key={j} className="flex justify-between mt-1.5 text-xs">
                    <span className="text-slate-400 num">{p.symbol} {p.side || ''}</span>
                    <span className="text-slate-300 num">{money(p.size_usd, 2)} @ {money(p.entry_price, 2)}</span>
                  </p>
                ))}
                {memePosition && (
                  <>
                    <p className="mt-3 text-[11px] font-extrabold tracking-widest text-amber-300">MEME PAPER POSITION</p>
                    <p className="flex justify-between mt-1.5 text-xs">
                      <span className="text-slate-200 font-bold num">{memePosition.symbol || memePosition.name || 'Meme token'}</span>
                      <span className="text-slate-300 num">{money(memePosition.initial_amount_usd)} in @ {money(memePosition.entry_price_usd)}</span>
                    </p>
                    <p className="flex justify-between mt-1 text-xs">
                      <span className="text-slate-400">Now {money(memePosition.current_price_usd)} · {memePosition.status || ''}{memePosition.capital_recovered ? ' · stake recovered' : ''}</span>
                      <span className="text-slate-400 num">trail stop {money(memePosition.trailing_stop_usd)}</span>
                    </p>
                  </>
                )}
                {listingPaper.length > 0 && (
                  <>
                    <p className="mt-3 text-[11px] font-extrabold tracking-widest text-cyan-300">LISTING PAPER POSITIONS</p>
                    {listingPaper.map((p, j) => (
                      <p key={j} className="flex justify-between mt-1.5 text-xs">
                        <span className="text-slate-300 num">{p.symbol || p.candidate_id} <span className="text-slate-500">{p.venue || ''}</span></span>
                        <span className="text-slate-300 num">{money(p.stake_usd)} @ {money(p.effective_entry_price)}</span>
                      </p>
                    ))}
                  </>
                )}
                {futuresPaper.length > 0 && (
                  <>
                    <p className="mt-3 text-[11px] font-extrabold tracking-widest text-violet-300">FUTURES PAPER POSITIONS</p>
                    {futuresPaper.map((p, j) => (
                      <p key={j} className="flex justify-between mt-1.5 text-xs">
                        <span className="text-slate-300 num">{p.instrument} {p.side || ''} {p.leverage ? `${p.leverage}×` : ''}</span>
                        <span className="text-slate-300 num">{money(p.margin_usd)} margin @ {money(p.entry_price, 2)}</span>
                      </p>
                    ))}
                  </>
                )}
                {U.riskProfile && (
                  <p className="flex justify-between mt-1.5">
                    <span className="text-slate-400">Risk per trade</span>
                    <b className="text-white num">{U.riskProfile.risk_per_trade_pct}%</b>
                  </p>
                )}
              </div>, i);
            return bubble(
              <div className="max-w-[88%] sm:max-w-[80%] xl:max-w-[85%]">
                <div className="rounded-2xl rounded-bl-md bg-slate-800/90 border border-slate-700 px-4 py-2.5 text-sm text-slate-100 leading-relaxed">{m.text}</div>
                {m.action && (
                  <button onClick={() => go(m.action.page)} className="mt-2 min-h-[44px] px-4 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 text-sm font-extrabold inline-flex items-center gap-1.5">
                    <ArrowUpRight className="w-4 h-4" />{m.action.label}
                  </button>
                )}
                {m.followups && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {m.followups.map(f => (
                      <button key={f} onClick={() => send(f)} className="min-h-[36px] px-3 rounded-full bg-slate-800 hover:bg-slate-700 border border-violet-700/60 text-[11px] font-bold text-violet-200 inline-flex items-center gap-1">
                        <Sparkles className="w-3 h-3" />{f}
                      </button>
                    ))}
                  </div>
                )}
              </div>, i);
          })}
          {typing && bubble(
            <span className="rounded-2xl bg-slate-800 border border-slate-700 px-4 py-3 inline-flex gap-1">
              <span className="w-1.5 h-1.5 rounded-full bg-slate-400 animate-bounce" />
              <span className="w-1.5 h-1.5 rounded-full bg-slate-400 animate-bounce" style={{ animationDelay: '0.15s' }} />
              <span className="w-1.5 h-1.5 rounded-full bg-slate-400 animate-bounce" style={{ animationDelay: '0.3s' }} />
            </span>, 'typing')}
        </div>

        <div className="px-4 py-3 border-t border-slate-800 bg-slate-950/60 shrink-0">
          <div className="flex gap-2 mb-3 overflow-x-auto pb-0.5 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden [mask-image:linear-gradient(90deg,black_85%,transparent_100%)] lg:flex-wrap lg:overflow-visible lg:[mask-image:none]">
            {['Show my positions', 'Why this suggestion?', 'Show stop-loss math', 'Open listings', 'Open journal'].map(s => (
              <button key={s} onClick={() => send(s)} className="min-h-[40px] px-3.5 rounded-full bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-bold text-slate-200 inline-flex items-center gap-1.5 whitespace-nowrap shrink-0">
                <Sparkles className="w-3.5 h-3.5 text-violet-300" />{s}
              </button>
            ))}
          </div>
          <form onSubmit={e => { e.preventDefault(); send(); }} className="flex gap-2">
            <button type="button" onClick={voice} aria-label="Voice input" className="min-h-[50px] w-12 rounded-2xl bg-slate-800 border border-slate-700 text-slate-300 flex items-center justify-center shrink-0 hover:border-violet-400"><Mic className="w-5 h-5" /></button>
            <input value={draft} onChange={e => setDraft(e.target.value)} placeholder="Ask S3ntinel anything…" aria-label="Message S3ntinel"
              className="flex-1 min-w-0 min-h-[50px] rounded-2xl bg-slate-900 border border-slate-700 px-4 text-sm outline-none focus:border-violet-400 placeholder:text-slate-500" />
            <button type="submit" aria-label="Send" className="min-h-[50px] w-12 rounded-2xl bg-violet-500 hover:bg-violet-400 text-white flex items-center justify-center shrink-0"><Send className="w-5 h-5" /></button>
          </form>
        </div>
      </div>

      <div className="hidden xl:block space-y-5 sticky top-20">
        <section className={card}>
          <div className="flex items-center justify-between">
            <h2 className={title}>At a glance</h2>
            <FreshChip lastSync={lastSync} now={now} onRefresh={onRefresh} />
          </div>
          <dl className="mt-3 space-y-2 text-sm">
            <div className="flex justify-between"><dt className="text-slate-400">Paper cash</dt><dd className="font-bold text-white num">{money(cash)}</dd></div>
            {deployed ? <div className="flex justify-between text-xs"><dt className="text-slate-400">In open spot trades</dt><dd className="font-bold text-slate-200 num">{money(deployed)}</dd></div> : null}
            <div className="flex justify-between text-xs"><dt className="text-slate-500">Equity (at cost)</dt><dd className="font-bold text-slate-300 num">{money(wallet)}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-400">Open trades</dt><dd className="font-bold text-white num">{openTradeCount}</dd></div>
            {memePosition && <div className="flex justify-between"><dt className="text-amber-300/80">Meme paper</dt><dd className="font-bold text-amber-200 num">{memePosition.symbol || 'token'} · {money(memePosition.initial_amount_usd)}</dd></div>}
            {listingPaper.length > 0 && <div className="flex justify-between"><dt className="text-cyan-300/80">Listing paper</dt><dd className="font-bold text-cyan-200 num">{listingPaper.length} open</dd></div>}
            {futuresPaper.length > 0 && <div className="flex justify-between"><dt className="text-violet-300/80">Futures paper</dt><dd className="font-bold text-violet-200 num">{futuresPaper.length} open</dd></div>}
            <div className="flex justify-between"><dt className="text-slate-400">Waiting for you</dt><dd className={`font-bold num ${pending ? 'text-emerald-300' : 'text-slate-400'}`}>{pending ? `${pending.symbol} suggestion` : 'Nothing'}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-400">Mode</dt><dd className="font-bold text-violet-300">{cap(U.operating_mode || 'copilot')}</dd></div>
          </dl>
          {U.riskProfile && (
            <div className="mt-3 space-y-1">
              <div className="flex justify-between text-[11px] text-slate-400">
                <span>Exposure used</span>
                <span className="num">
                  {wallet ? `${(positions.reduce((s, p) => s + (Number(p.size_usd) || 0), 0) / wallet * 100).toFixed(1)}% of ${U.riskProfile.max_system_exposure_pct}% limit` : '—'}
                </span>
              </div>
              <Bar pct={wallet && U.riskProfile.max_system_exposure_pct
                ? (positions.reduce((s, p) => s + (Number(p.size_usd) || 0), 0) / wallet * 100) / U.riskProfile.max_system_exposure_pct * 100 : 0}
                color="bg-violet-400" />
            </div>
          )}
        </section>
        <EpochWidgets listingReport={U.listingReport} memeGate={U.memeGate} />
        <section className={card}>
          <h2 className={title}>Latest activity</h2>
          <div className="mt-3 space-y-2.5">
            {(U.journal || []).slice(0, 3).map((j, i) => (
              <p key={i} className="text-xs text-slate-300 flex gap-2">
                <span className="text-slate-500 num shrink-0">{timeOfDay(j.timestamp)}</span>
                <span>{eventLabel(j.event)}{j.data?.symbol ? ` · ${j.data.symbol}` : ''}</span>
              </p>
            ))}
            {!U.journal?.length && <p className="text-xs text-slate-500">No activity recorded yet.</p>}
          </div>
          <button onClick={() => go('journal')} className="mt-3 text-xs font-bold text-cyan-300 inline-flex items-center gap-1">Full journal <ArrowUpRight className="w-3.5 h-3.5" /></button>
        </section>
      </div>
    </div>
  );
}
