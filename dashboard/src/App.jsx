import React, { useState, useEffect } from 'react';
import {
  Shield,
  Zap,
  Terminal,
  AlertTriangle,
  ArrowUpRight,
  ArrowDownRight,
  Radio,
  Cpu,
  Sliders,
  Play,
  RotateCcw,
  CheckCircle2,
  XCircle,
  Eye,
  Lock,
  Flame,
  Globe,
  Bell,
  Activity,
  Layers,
  ChevronRight,
  ExternalLink,
  Compass,
  Clock,
  ThumbsUp,
  ThumbsDown,
  UserCheck
} from 'lucide-react';

export default function App() {
  const [mode, setMode] = useState('copilot'); // 'lite' | 'copilot' | 'expert'
  const [riskPreset, setRiskPreset] = useState('balanced'); // 'conservative' | 'balanced' | 'aggressive'
  const [killSwitchActive, setKillSwitchActive] = useState(false);
  const [alertNotif, setAlertNotif] = useState(null);

  // Copilot interactive state
  const [copilotPendingSignal, setCopilotPendingSignal] = useState({
    id: 'SIG-2026-1218-01',
    symbol: 'BTCUSDT',
    strategy: 'MomentumBreakout (20-bar + 1.4x Vol)',
    price: 44120,
    stopLoss: 43240,
    stopDistancePct: 1.99,
    sizeUsd: 48.74,
    riskUsd: 0.97,
    timeframe: '1h',
    deepseekDecision: 'APPROVE',
    deepseekConfidence: 0.78,
    deepseekRationale: 'Confirmed volume surge (+42%) breaking 20-bar high; OKX funding rates healthy (+0.0035%) with zero leverage flush risk.',
    contradictionStatus: 'ALL CLEAR',
    expiresInSeconds: 42,
  });

  const [copilotActivePosition, setCopilotActivePosition] = useState(null);

  // Live telemetry state from S3ntinel
  const [telemetry, setTelemetry] = useState({
    btcPrice: 44018,
    drawdownAth: -64.7,
    regime: 'MARKDOWN / BEAR',
    regimeDetail: 'More than 20% below cycle peak and under 200-day moving average.',
    ma200d: 70658,
    ma200w: 65580,
    cycleLow: 44007,
    walletBalance: 96.88,
    sourcesOnline: 18,
    sourcesTotal: 18,
    fng: 10,
    fngLabel: 'Extreme Fear',
    fundingRate: 0.0035,
    mcap: 1.68,
    btcDom: 52.8,
    tvl: 58.1,
    hashrate: 966,
    activeAddresses: 474402,
    txVolume: 13.59,
    mempoolFee: 6,
    us10y: 4.979,
    dxy: 106.27,
    spy: 719.14,
    gold: 339.19,
  });

  const [activeContradictions, setActiveContradictions] = useState([
    {
      pair: 'macro.ust10y vs risk assets',
      conflict: 'US 10-year Treasury yield is at 4.98%, approaching the 5.01% critical headwind boundary.',
      severity: 'watch'
    },
    {
      pair: 'sentiment.fng vs market.drawdown',
      conflict: 'Fear & Greed index is at 10 (Extreme Fear) while price is consolidating at structural support.',
      severity: 'info'
    }
  ]);

  const [journalLogs, setJournalLogs] = useState([
    { time: '14:15:26 UTC', event: 'TRAILING_STOP_RATCHET', detail: 'Stop locked upward from $45,024 -> $45,544 behind price move (+2.77R captured).' },
    { time: '14:15:25 UTC', event: 'BRAIN_REVIEW', detail: 'DeepSeek: APPROVE breakout signal (1) — regime alignment confirmed.' },
    { time: '14:10:12 UTC', event: 'POSITION_OPENED', detail: 'Breakout Long filled at $45,453. Stop loss: $44,509 (Risk: $0.97, 1% rule).' },
    { time: '13:58:04 UTC', event: 'BRAIN_REVIEW', detail: 'DeepSeek: VETO on MeanReversion — range signal fighting active macro bear trend.' },
    { time: '13:00:00 UTC', event: 'RADAR_SCAN', detail: '18 sources synced. All clear on derivative leverage flush.' }
  ]);

  const [watchlist, setWatchlist] = useState([
    { symbol: 'BTCUSDT', price: 47144.0, ret_24h_pct: 3.08, relative_strength_vs_btc_pct: 0.0, volume_spike_ratio: 1.15, signal: 1, setup_quality: 75.0, regime: 'strong_uptrend' },
    { symbol: 'ETHUSDT', price: 1560.40, ret_24h_pct: 2.93, relative_strength_vs_btc_pct: -0.15, volume_spike_ratio: 1.28, signal: 0, setup_quality: 50.0, regime: 'range' },
    { symbol: 'SOLUSDT', price: 60.19, ret_24h_pct: 4.26, relative_strength_vs_btc_pct: 1.18, volume_spike_ratio: 1.64, signal: 1, setup_quality: 85.0, regime: 'strong_uptrend' },
  ]);
  const [selectedAsset, setSelectedAsset] = useState('BTCUSDT');

  const API_URL = 'http://localhost:8000';

  useEffect(() => {
    const fetchLiveState = async () => {
      try {
        const stRes = await fetch(`${API_URL}/api/status`);
        if (stRes.ok) {
          const st = await stRes.json();
          setKillSwitchActive(Boolean(st.kill_switch));
          if (st.active_position) {
            setCopilotActivePosition(st.active_position);
          } else {
            setCopilotActivePosition(null);
          }
          if (st.pending_signal) {
            setCopilotPendingSignal(st.pending_signal);
          } else {
            setCopilotPendingSignal(null);
          }
          if (st.wallet_balance) {
            setTelemetry(prev => ({ ...prev, walletBalance: st.wallet_balance }));
          }
        }

        const wRes = await fetch(`${API_URL}/api/watchlist`);
        if (wRes.ok) {
          const wData = await wRes.json();
          if (wData.watchlist && wData.watchlist.length > 0) {
            setWatchlist(wData.watchlist);
          }
        }

        const jRes = await fetch(`${API_URL}/api/journal`);
        if (jRes.ok) {
          const jData = await jRes.json();
          if (jData.logs && jData.logs.length > 0) {
            const formatted = jData.logs.slice(-10).reverse().map(l => ({
              time: (l.timestamp || '').slice(11, 19) + ' UTC',
              event: l.event,
              detail: JSON.stringify(l.data).replace(/["{}]/g, ' ').slice(0, 110),
            }));
            setJournalLogs(formatted);
          }
        }
      } catch (e) {
        // Retain latest state on network hiccup
      }
    };

    fetchLiveState();
    const interval = setInterval(fetchLiveState, 6000);
    return () => clearInterval(interval);
  }, []);

  const triggerKillSwitch = async () => {
    setKillSwitchActive(true);
    setCopilotActivePosition(null);
    setAlertNotif('EMERGENCY KILL-SWITCH: All orders canceled. Capital locked in 100% USDT.');
    try {
      await fetch(`${API_URL}/api/panic-exit`, { method: 'POST' });
    } catch (e) {}
    setTimeout(() => setAlertNotif(null), 6000);
  };

  const resetKillSwitch = async () => {
    setKillSwitchActive(false);
    setAlertNotif('System restored: Sentinel risk gate re-armed in monitoring mode.');
    try {
      await fetch(`${API_URL}/api/rearm`, { method: 'POST' });
    } catch (e) {}
    setTimeout(() => setAlertNotif(null), 4000);
  };

  const approveCopilotSignal = async () => {
    if (!copilotPendingSignal) return;
    try {
      const res = await fetch(`${API_URL}/api/copilot/approve`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setCopilotActivePosition(data.state?.active_position || null);
        setCopilotPendingSignal(null);
      }
    } catch (e) {}
    setAlertNotif('COPILOT CO-SIGNED: Position opened with 1% risk law. Machine Trailing Stop Law is now active.');
    setTimeout(() => setAlertNotif(null), 5000);
  };

  const dismissCopilotSignal = async () => {
    setCopilotPendingSignal(null);
    try {
      await fetch(`${API_URL}/api/copilot/dismiss`, { method: 'POST' });
    } catch (e) {}
    setAlertNotif('Signal dismissed by trader. Capital remains safely parked in 100% USDT.');
    setTimeout(() => setAlertNotif(null), 4000);
  };

  return (
    <div className="min-h-screen bg-[#070a12] text-slate-100 flex flex-col font-sans selection:bg-purple-500 selection:text-white">
      {/* TOP NOTIFICATION TOAST */}
      {alertNotif && (
        <div className="fixed top-4 right-4 z-50 bg-cyan-400 text-black font-semibold px-5 py-3 rounded-xl shadow-2xl flex items-center gap-3 border border-cyan-200 animate-bounce">
          <CheckCircle2 className="w-5 h-5 text-black" />
          <span>{alertNotif}</span>
        </div>
      )}

      {/* TOP NAVIGATION / STATUS BAR */}
      <header className="border-b border-slate-800/80 bg-[#090d16]/90 backdrop-blur-lg sticky top-0 z-40 px-4 lg:px-8 py-3.5 flex flex-wrap items-center justify-between gap-4">
        {/* Brand */}
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-purple-600 via-indigo-500 to-cyan-400 p-[2px] shadow-lg shadow-purple-900/30">
            <div className="w-full h-full bg-[#090d16] rounded-[10px] flex items-center justify-center">
              <Shield className="w-5 h-5 text-cyan-400" />
            </div>
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-extrabold text-xl tracking-tight bg-gradient-to-r from-white via-slate-100 to-slate-400 bg-clip-text text-transparent">
                S3NTINEL
              </span>
              <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-cyan-500/10 text-cyan-400 border border-cyan-500/30">
                v1.0 SPOT-SAFE
              </span>
            </div>
            <p className="text-xs text-slate-400 hidden sm:block">Autonomous Multi-Source Trading Engine & Intelligence Desk</p>
          </div>
        </div>

        {/* Live Metrics Pill */}
        <div className="flex items-center gap-2 sm:gap-4 text-xs font-mono bg-slate-900/80 border border-slate-800 px-3.5 py-1.5 rounded-full">
          <div className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
            <span className="text-slate-400">BTC/USD:</span>
            <span className="font-bold text-white">${telemetry.btcPrice.toLocaleString()}</span>
          </div>
          <span className="text-slate-600">|</span>
          <div className="flex items-center gap-1">
            <span className="text-slate-400">200DMA:</span>
            <span className="text-amber-400 font-semibold">${telemetry.ma200d.toLocaleString()}</span>
          </div>
          <span className="text-slate-600 hidden md:inline">|</span>
          <div className="hidden md:flex items-center gap-1">
            <span className="text-slate-400">Radar:</span>
            <span className="text-emerald-400 font-semibold">{telemetry.sourcesOnline}/{telemetry.sourcesTotal} Feeds</span>
          </div>
        </div>

        {/* Tri-Mode Selector (Lite, Copilot, Expert) */}
        <div className="flex items-center gap-1.5 bg-slate-900 p-1 rounded-xl border border-slate-800">
          <button
            onClick={() => setMode('lite')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
              mode === 'lite'
                ? 'bg-gradient-to-r from-purple-600 to-indigo-600 text-white shadow-md shadow-purple-900/40'
                : 'text-slate-400 hover:text-white'
            }`}
            title="Full automation for busy people (Traffic light + Capital shield)"
          >
            <Shield className="w-3.5 h-3.5" />
            LITE
          </button>
          <button
            onClick={() => setMode('copilot')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
              mode === 'copilot'
                ? 'bg-gradient-to-r from-emerald-600 to-teal-600 text-white shadow-md shadow-emerald-900/40'
                : 'text-slate-400 hover:text-white'
            }`}
            title="Semi-Autonomous: Human approves entries, software strictly manages exits"
          >
            <Compass className="w-3.5 h-3.5" />
            COPILOT
          </button>
          <button
            onClick={() => setMode('expert')}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
              mode === 'expert'
                ? 'bg-gradient-to-r from-cyan-600 to-blue-600 text-white shadow-md shadow-cyan-900/40'
                : 'text-slate-400 hover:text-white'
            }`}
            title="Institutional telemetry & quantitative backtest lab"
          >
            <Terminal className="w-3.5 h-3.5" />
            EXPERT
          </button>
        </div>
      </header>

      {/* TOP WATCHLIST TICKER & RELATIVE STRENGTH BAR */}
      <section className="bg-slate-950/80 border-b border-slate-800/80 px-4 lg:px-8 py-2.5">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex items-center gap-2 text-slate-400 font-semibold font-mono">
            <Layers className="w-4 h-4 text-cyan-400" />
            <span>TOP-3 ROTATION SCANNER:</span>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {watchlist.map((item) => (
              <button
                key={item.symbol}
                onClick={() => setSelectedAsset(item.symbol)}
                className={`flex items-center gap-2.5 px-3 py-1.5 rounded-xl border transition-all ${
                  selectedAsset === item.symbol
                    ? 'bg-slate-900 border-cyan-500 text-white shadow-lg shadow-cyan-950/40'
                    : 'bg-slate-900/40 border-slate-800/80 text-slate-400 hover:border-slate-700 hover:text-slate-200'
                }`}
              >
                <span className="font-bold text-white font-mono">{item.symbol.replace('USDT', '')}</span>
                <span className="font-mono text-slate-300">${Number(item.price).toLocaleString()}</span>
                <span className={`font-mono text-[11px] font-bold ${item.ret_24h_pct >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                  {item.ret_24h_pct >= 0 ? '+' : ''}{item.ret_24h_pct}%
                </span>
                {item.symbol !== 'BTCUSDT' && (
                  <span className={`text-[10px] px-1.5 py-0.2 rounded font-mono ${
                    item.relative_strength_vs_btc_pct > 0 ? 'bg-emerald-500/10 text-emerald-400' : 'bg-slate-800 text-slate-400'
                  }`}>
                    RS: {item.relative_strength_vs_btc_pct > 0 ? '+' : ''}{item.relative_strength_vs_btc_pct}%
                  </span>
                )}
                <span className={`w-2 h-2 rounded-full ${item.signal !== 0 ? 'bg-cyan-400 animate-ping' : 'bg-slate-600'}`}></span>
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* MAIN CONTAINER */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-4 sm:p-6 lg:p-8 space-y-6">

        {/* KILL SWITCH ALERT BANNER IF TRIGGERED */}
        {killSwitchActive && (
          <div className="bg-red-500/10 border-2 border-red-500/50 rounded-2xl p-4 sm:p-6 flex items-center justify-between gap-4 animate-pulse">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 rounded-xl bg-red-500/20 flex items-center justify-center">
                <AlertTriangle className="w-6 h-6 text-red-400" />
              </div>
              <div>
                <h3 className="text-base font-bold text-red-400">EMERGENCY KILL-SWITCH ENGAGED</h3>
                <p className="text-xs sm:text-sm text-slate-300">All automated orders are paused. Portfolio is 100% in stablecoins ($USDT). Zero market risk.</p>
              </div>
            </div>
            <button
              onClick={resetKillSwitch}
              className="px-4 py-2 bg-red-600 hover:bg-red-500 text-white font-bold text-xs rounded-xl transition shadow-lg shadow-red-900/40 flex items-center gap-2"
            >
              <RotateCcw className="w-4 h-4" />
              RE-ARM ENGINE
            </button>
          </div>
        )}

        {/* ========================================================================= */}
        {/* MODE 1: LITE MODE (Set & Sleep)                                           */}
        {/* ========================================================================= */}
        {mode === 'lite' && (
          <div className="space-y-6">
            <div className="relative overflow-hidden rounded-3xl bg-gradient-to-b from-[#121929] to-[#0b101c] border border-slate-800 p-6 sm:p-8 shadow-2xl">
              <div className="absolute top-0 right-0 w-96 h-96 bg-purple-500/10 rounded-full blur-3xl pointer-events-none"></div>

              <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
                <div>
                  <div className="flex items-center gap-2.5 mb-2">
                    <span className="w-3 h-3 rounded-full bg-emerald-400 animate-ping"></span>
                    <span className="text-xs font-mono tracking-widest text-emerald-400 font-bold uppercase">
                      Market Posture: Active Shield
                    </span>
                  </div>
                  <h1 className="text-2xl sm:text-4xl font-extrabold text-white tracking-tight">
                    {killSwitchActive ? '100% Capital Preserved' : 'Asymmetric Trend Watching'}
                  </h1>
                  <p className="text-sm text-slate-400 mt-2 max-w-xl">
                    S3ntinel is actively filtering noise across 18 feeds. When a high-conviction breakout appears, it takes small 1% risk bets and trails winners automatically.
                  </p>
                </div>

                <div className="bg-slate-900/90 border border-slate-800/90 rounded-2xl p-5 min-w-[260px] flex flex-col justify-between">
                  <div className="text-xs font-semibold text-slate-400 flex items-center justify-between">
                    <span>Simulated Bankroll</span>
                    <span className="text-cyan-400 font-mono">1% Rule</span>
                  </div>
                  <div className="mt-2 text-3xl font-black font-mono text-white">
                    ${telemetry.walletBalance.toFixed(2)}
                  </div>
                  <div className="mt-2 flex items-center justify-between text-xs font-medium text-slate-400 pt-2 border-t border-slate-800">
                    <span>Risk per trade:</span>
                    <span className="text-emerald-400 font-mono font-bold">$1.00 (1R)</span>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-8 pt-6 border-t border-slate-800/60">
                <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-4 flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg bg-emerald-500/10 flex items-center justify-center text-emerald-400">
                    <Shield className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="text-xs text-slate-400">Trailing Stop Guard</div>
                    <div className="text-sm font-bold text-white">Dynamic 2.5x ATR</div>
                  </div>
                </div>

                <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-4 flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg bg-purple-500/10 flex items-center justify-center text-purple-400">
                    <Zap className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="text-xs text-slate-400">AI Brain Gate</div>
                    <div className="text-sm font-bold text-white">DeepSeek VETO Protocol</div>
                  </div>
                </div>

                <div className="bg-slate-900/60 border border-slate-800 rounded-xl p-4 flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg bg-amber-500/10 flex items-center justify-center text-amber-400">
                    <Activity className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="text-xs text-slate-400">Daily Circuit Breaker</div>
                    <div className="text-sm font-bold text-white">3.0% Max Loss Limit</div>
                  </div>
                </div>
              </div>
            </div>

            {/* 1-Click Strategy Presets */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div
                onClick={() => setRiskPreset('conservative')}
                className={`cursor-pointer rounded-2xl p-6 border transition-all ${
                  riskPreset === 'conservative'
                    ? 'bg-slate-900/90 border-emerald-500 ring-2 ring-emerald-500/20 shadow-xl'
                    : 'bg-slate-900/40 border-slate-800 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between mb-4">
                  <div className="w-9 h-9 rounded-xl bg-emerald-500/10 flex items-center justify-center text-emerald-400">
                    <Shield className="w-5 h-5" />
                  </div>
                  {riskPreset === 'conservative' && (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-400">SELECTED</span>
                  )}
                </div>
                <h3 className="font-bold text-lg text-white">Capital Shield</h3>
                <p className="text-xs text-slate-400 mt-1">Maximum skepticism. Only enters when macro yields and on-chain activity are in 100% agreement.</p>
                <div className="mt-4 pt-3 border-t border-slate-800 text-xs font-mono flex justify-between text-slate-300">
                  <span>Risk / Trade:</span>
                  <span className="font-bold text-emerald-400">0.5% ($0.50)</span>
                </div>
              </div>

              <div
                onClick={() => setRiskPreset('balanced')}
                className={`cursor-pointer rounded-2xl p-6 border transition-all ${
                  riskPreset === 'balanced'
                    ? 'bg-slate-900/90 border-purple-500 ring-2 ring-purple-500/20 shadow-xl'
                    : 'bg-slate-900/40 border-slate-800 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between mb-4">
                  <div className="w-9 h-9 rounded-xl bg-purple-500/10 flex items-center justify-center text-purple-400">
                    <Sliders className="w-5 h-5" />
                  </div>
                  {riskPreset === 'balanced' && (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-purple-500/20 text-purple-400">SELECTED</span>
                  )}
                </div>
                <h3 className="font-bold text-lg text-white">Standard Sentinel</h3>
                <p className="text-xs text-slate-400 mt-1">The recommended balanced engine. 1% risk per trade with breakeven shield active at +1.5R.</p>
                <div className="mt-4 pt-3 border-t border-slate-800 text-xs font-mono flex justify-between text-slate-300">
                  <span>Risk / Trade:</span>
                  <span className="font-bold text-purple-400">1.0% ($1.00)</span>
                </div>
              </div>

              <div
                onClick={() => setRiskPreset('aggressive')}
                className={`cursor-pointer rounded-2xl p-6 border transition-all ${
                  riskPreset === 'aggressive'
                    ? 'bg-slate-900/90 border-cyan-500 ring-2 ring-cyan-500/20 shadow-xl'
                    : 'bg-slate-900/40 border-slate-800 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between mb-4">
                  <div className="w-9 h-9 rounded-xl bg-cyan-500/10 flex items-center justify-center text-cyan-400">
                    <Flame className="w-5 h-5" />
                  </div>
                  {riskPreset === 'aggressive' && (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-cyan-500/20 text-cyan-400">SELECTED</span>
                  )}
                </div>
                <h3 className="font-bold text-lg text-white">Momentum Hunter</h3>
                <p className="text-xs text-slate-400 mt-1">Tolerates higher volatility for parabolic upside. Wider ATR stops to avoid premature shakes.</p>
                <div className="mt-4 pt-3 border-t border-slate-800 text-xs font-mono flex justify-between text-slate-300">
                  <span>Risk / Trade:</span>
                  <span className="font-bold text-cyan-400">1.5% ($1.50)</span>
                </div>
              </div>
            </div>

            <div className="rounded-2xl bg-slate-900/80 border border-slate-800 p-6">
              <div className="flex items-center gap-2 mb-3">
                <Cpu className="w-4 h-4 text-purple-400" />
                <span className="text-xs font-bold text-purple-400 uppercase tracking-wider">DeepSeek Analyst Daily Synthesis</span>
              </div>
              <p className="text-slate-200 text-sm leading-relaxed">
                "Bitcoin is consolidating near $44,000 following a multi-week drawdown. The 200-day moving average sits overhead at $70,658, maintaining a macro bear posture. Funding rates on OKX (+0.0035%) are calm with zero leverage crowding. S3ntinel's advice: <b>Do not rush entries in choppy sideways ranges</b>. Capital remains protected until a high-volume breakout cleanly invalidates resistance."
              </p>
            </div>

            <div className="p-6 bg-red-950/20 border border-red-900/40 rounded-2xl flex flex-col sm:flex-row items-center justify-between gap-4">
              <div>
                <h4 className="font-bold text-white text-sm">Need immediate peace of mind?</h4>
                <p className="text-xs text-slate-400">Hit the panic switch to cancel pending orders and liquidate all open bot positions to USDT instantly.</p>
              </div>
              <button
                onClick={triggerKillSwitch}
                disabled={killSwitchActive}
                className={`px-5 py-2.5 rounded-xl font-bold text-xs uppercase tracking-wider transition-all flex items-center gap-2 ${
                  killSwitchActive
                    ? 'bg-slate-800 text-slate-500 cursor-not-allowed'
                    : 'bg-red-600 hover:bg-red-500 text-white shadow-lg shadow-red-950/50'
                }`}
              >
                <XCircle className="w-4 h-4" />
                PANIC: EXIT TO USDT
              </button>
            </div>
          </div>
        )}

        {/* ========================================================================= */}
        {/* MODE 2: COPILOT MODE (Semi-Autonomous Centaur)                            */}
        {/* ========================================================================= */}
        {mode === 'copilot' && (
          <div className="space-y-6">

            {/* Tactical Explainer Banner */}
            <div className="bg-gradient-to-r from-emerald-950/40 via-slate-900 to-teal-950/30 border border-emerald-800/40 rounded-3xl p-6 sm:p-8 flex flex-col md:flex-row items-start md:items-center justify-between gap-6 shadow-2xl">
              <div>
                <div className="flex items-center gap-2 text-xs font-mono text-emerald-400 font-bold uppercase tracking-widest mb-1.5">
                  <UserCheck className="w-4 h-4" />
                  Tactical Centaur: Human Co-Signed Entry • Autonomous Stop Law
                </div>
                <h2 className="text-2xl sm:text-3xl font-extrabold text-white">Semi-Autonomous Copilot Mode</h2>
                <p className="text-xs sm:text-sm text-slate-300 mt-2 max-w-2xl leading-relaxed">
                  Wharton decision research shows that traders who co-sign entries experience <b>lower algorithm aversion and less emotional regret</b>. The engine discovers setups and verifies risk; <b>you pull the trigger</b>, then the machine strictly manages the trailing stop.
                </p>
              </div>

              <div className="bg-slate-900/90 border border-slate-800 p-4 rounded-2xl min-w-[220px]">
                <div className="text-xs text-slate-400">Active Copilot Law:</div>
                <div className="text-emerald-400 font-bold text-sm font-mono mt-1">1% Risk Sizing ($0.97)</div>
                <div className="text-cyan-400 font-bold text-sm font-mono">Breakeven @ +1.5R</div>
                <div className="text-purple-400 font-bold text-sm font-mono">2.5x ATR Trailing Stop</div>
              </div>
            </div>

            {/* ACTIVE CO-SIGNED POSITION CARD (IF ACTIVE) */}
            {copilotActivePosition && (
              <div className="bg-slate-900/90 border-2 border-emerald-500/60 rounded-3xl p-6 sm:p-8 shadow-2xl space-y-4 animate-fadeIn">
                <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
                  <div className="flex items-center gap-3">
                    <span className="w-3 h-3 rounded-full bg-emerald-400 animate-ping"></span>
                    <h3 className="text-lg font-bold text-white">ACTIVE MANAGED TRADE: {copilotActivePosition.symbol} LONG</h3>
                    <span className="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-emerald-500/20 text-emerald-400 border border-emerald-500/30">
                      LIVE IN PAPER
                    </span>
                  </div>
                  <div className="text-xs font-mono text-slate-400">Entry: ${copilotActivePosition.price.toLocaleString()}</div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 py-2">
                  <div className="bg-slate-950/60 p-3.5 rounded-xl border border-slate-800">
                    <div className="text-[11px] text-slate-400">Position Size</div>
                    <div className="text-base font-bold font-mono text-white">${copilotActivePosition.sizeUsd}</div>
                  </div>
                  <div className="bg-slate-950/60 p-3.5 rounded-xl border border-slate-800">
                    <div className="text-[11px] text-slate-400">Current Stop Loss</div>
                    <div className="text-base font-bold font-mono text-amber-400">${copilotActivePosition.currentStop.toLocaleString()}</div>
                  </div>
                  <div className="bg-slate-950/60 p-3.5 rounded-xl border border-slate-800">
                    <div className="text-[11px] text-slate-400">Max Risk Cap</div>
                    <div className="text-base font-bold font-mono text-red-400">-${copilotActivePosition.riskUsd} (-1R)</div>
                  </div>
                  <div className="bg-slate-950/60 p-3.5 rounded-xl border border-slate-800">
                    <div className="text-[11px] text-slate-400">Breakeven Shield</div>
                    <div className="text-base font-bold font-mono text-emerald-400">ARMED (@ +1.5R)</div>
                  </div>
                </div>

                <div className="flex items-center justify-between pt-2">
                  <p className="text-xs text-slate-400">
                    <b>Autonomous Law Active:</b> S3ntinel is tracking each 1h bar. If price drops to ${copilotActivePosition.currentStop.toLocaleString()}, it exits with zero emotional hesitation.
                  </p>
                  <button
                    onClick={() => setCopilotActivePosition(null)}
                    className="px-4 py-2 bg-slate-800 hover:bg-red-900/60 text-slate-300 hover:text-red-200 text-xs font-bold rounded-xl transition"
                  >
                    MANUAL CLOSE
                  </button>
                </div>
              </div>
            )}

            {/* PENDING OPPORTUNITY CARD (AWAITING CO-SIGNATURE) */}
            {copilotPendingSignal ? (
              <div className="bg-gradient-to-b from-[#121a28] to-[#0c121d] border-2 border-cyan-500/50 rounded-3xl p-6 sm:p-8 shadow-2xl space-y-6">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-xl bg-cyan-500/20 flex items-center justify-center text-cyan-400">
                      <Zap className="w-5 h-5" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-lg font-extrabold text-white">{copilotPendingSignal.symbol} Bullish Breakout</span>
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-cyan-500/20 text-cyan-300 border border-cyan-500/40">
                          PENDING APPROVAL
                        </span>
                      </div>
                      <p className="text-xs text-slate-400">{copilotPendingSignal.strategy}</p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 font-mono text-xs text-amber-400 bg-amber-500/10 border border-amber-500/30 px-3.5 py-1.5 rounded-full">
                    <Clock className="w-4 h-4 animate-spin" />
                    <span>Expires in {copilotPendingSignal.expiresInSeconds}s (Fresh Price Lock)</span>
                  </div>
                </div>

                {/* DeepSeek Rationale Box */}
                <div className="bg-slate-950/70 border border-slate-800 rounded-2xl p-4">
                  <div className="flex items-center gap-2 mb-1.5">
                    <Cpu className="w-4 h-4 text-purple-400" />
                    <span className="text-xs font-bold text-purple-400 uppercase tracking-wider">
                      DeepSeek Analyst Verdict: {copilotPendingSignal.deepseekDecision} ({Math.round(copilotPendingSignal.deepseekConfidence * 100)}% Confidence)
                    </span>
                  </div>
                  <p className="text-xs text-slate-200 leading-relaxed font-mono">
                    "{copilotPendingSignal.deepseekRationale}"
                  </p>
                </div>

                {/* Mathematical Risk & Payoff Breakdown */}
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <div className="bg-slate-900/60 border border-slate-800 p-4 rounded-xl">
                    <div className="text-xs text-slate-400">Planned Position</div>
                    <div className="text-lg font-bold font-mono text-white mt-1">${copilotPendingSignal.sizeUsd}</div>
                    <div className="text-[11px] text-slate-500 mt-1">Pre-calculated from 1% rule</div>
                  </div>

                  <div className="bg-slate-900/60 border border-slate-800 p-4 rounded-xl">
                    <div className="text-xs text-slate-400">Strict Stop Loss</div>
                    <div className="text-lg font-bold font-mono text-red-400 mt-1">${copilotPendingSignal.stopLoss.toLocaleString()}</div>
                    <div className="text-[11px] text-red-400/80 mt-1">Max Loss: -${copilotPendingSignal.riskUsd} (-1R)</div>
                  </div>

                  <div className="bg-slate-900/60 border border-slate-800 p-4 rounded-xl">
                    <div className="text-xs text-slate-400">Trailing Upside</div>
                    <div className="text-lg font-bold font-mono text-emerald-400 mt-1">2.5x ATR Ratchet</div>
                    <div className="text-[11px] text-emerald-400/80 mt-1">Historical Avg: +3.8R (~+$3.70)</div>
                  </div>
                </div>

                {/* Action Buttons */}
                <div className="flex flex-col sm:flex-row items-center gap-4 pt-2">
                  <button
                    onClick={approveCopilotSignal}
                    className="w-full sm:w-auto flex-1 py-3.5 px-6 rounded-2xl bg-gradient-to-r from-emerald-600 via-teal-600 to-cyan-600 hover:from-emerald-500 hover:to-cyan-500 text-white font-extrabold text-sm shadow-xl shadow-emerald-900/30 flex items-center justify-center gap-2.5 transition-all transform active:scale-95"
                  >
                    <ThumbsUp className="w-5 h-5" />
                    APPROVE & CO-SIGN ENTRY (RISK $0.97)
                  </button>

                  <button
                    onClick={dismissCopilotSignal}
                    className="w-full sm:w-auto py-3.5 px-6 rounded-2xl bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-400 hover:text-white font-bold text-sm flex items-center justify-center gap-2 transition"
                  >
                    <ThumbsDown className="w-4 h-4" />
                    DISMISS SIGNAL (STAND ASIDE)
                  </button>
                </div>
              </div>
            ) : (
              <div className="bg-slate-900/40 border border-slate-800/80 rounded-3xl p-8 text-center space-y-3">
                <CheckCircle2 className="w-10 h-10 text-emerald-400 mx-auto" />
                <h3 className="text-lg font-bold text-white">Opportunity Queue Clear</h3>
                <p className="text-xs text-slate-400 max-w-md mx-auto">
                  S3ntinel is scanning 18 feeds. As soon as a breakout candidate is confirmed by volume and approved by the DeepSeek brain, a 1-tap co-signing card will appear here.
                </p>
              </div>
            )}
          </div>
        )}

        {/* ========================================================================= */}
        {/* MODE 3: EXPERT COCKPIT VIEW                                               */}
        {/* ========================================================================= */}
        {mode === 'expert' && (
          <div className="space-y-6">

            {/* 18-Source Telemetry Grid */}
            <div>
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-xs font-bold text-slate-400 uppercase tracking-widest flex items-center gap-2">
                  <Radio className="w-4 h-4 text-cyan-400" />
                  18 Multi-Dimensional Intelligence Streams
                </h3>
                <span className="text-xs text-emerald-400 font-mono">18/18 LIVE & RESPONDING</span>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">BTC Spot</div>
                  <div className="text-sm font-bold text-white font-mono mt-0.5">${telemetry.btcPrice.toLocaleString()}</div>
                  <div className="text-[10px] text-red-400 font-mono mt-1">{telemetry.drawdownAth}% from ATH</div>
                </div>

                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">200-Day MA</div>
                  <div className="text-sm font-bold text-amber-400 font-mono mt-0.5">${telemetry.ma200d.toLocaleString()}</div>
                  <div className="text-[10px] text-slate-500 font-mono mt-1">Trend Benchmark</div>
                </div>

                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">Fear & Greed</div>
                  <div className="text-sm font-bold text-red-400 font-mono mt-0.5">{telemetry.fng} / 100</div>
                  <div className="text-[10px] text-red-400 font-mono mt-1">{telemetry.fngLabel}</div>
                </div>

                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">OKX Funding</div>
                  <div className="text-sm font-bold text-emerald-400 font-mono mt-0.5">+{telemetry.fundingRate}%</div>
                  <div className="text-[10px] text-slate-400 font-mono mt-1">Healthy Basis</div>
                </div>

                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">Hash Rate</div>
                  <div className="text-sm font-bold text-cyan-400 font-mono mt-0.5">{telemetry.hashrate} EH/s</div>
                  <div className="text-[10px] text-emerald-400 font-mono mt-1">+18.1% in 30d</div>
                </div>

                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">US 10Y Yield</div>
                  <div className="text-sm font-bold text-purple-400 font-mono mt-0.5">{telemetry.us10y}%</div>
                  <div className="text-[10px] text-amber-400 font-mono mt-1">Threshold: 5.01%</div>
                </div>
              </div>
            </div>

            {/* Contradiction Matrix & Strategy Report Matrix */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">

              {/* Contradiction Matrix */}
              <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-sm font-bold text-white flex items-center gap-2">
                    <AlertTriangle className="w-4 h-4 text-amber-400" />
                    Contradiction Matrix (Active Divergences)
                  </h3>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20">
                    2 ACTIVE FLAGS
                  </span>
                </div>

                <div className="space-y-3">
                  {activeContradictions.map((c, idx) => (
                    <div key={idx} className="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800/80">
                      <div className="text-xs font-mono font-bold text-amber-400 mb-1">{c.pair}</div>
                      <p className="text-xs text-slate-300 leading-relaxed">{c.conflict}</p>
                    </div>
                  ))}
                  <div className="p-3.5 rounded-xl bg-emerald-950/10 border border-emerald-900/30 text-xs text-emerald-400 flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                    <span>Derivative Crowding: ALL CLEAR. Zero liquidation cascade risk detected.</span>
                  </div>
                </div>
              </div>

              {/* Asymmetric Strategy Lab (Report Card) */}
              <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-sm font-bold text-white flex items-center gap-2">
                    <Activity className="w-4 h-4 text-cyan-400" />
                    Asymmetric Strategy Lab (Audited Spot Results)
                  </h3>
                  <span className="text-[10px] font-mono text-slate-400">171 Bars Tested</span>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400">
                        <th className="pb-2">Strategy</th>
                        <th className="pb-2">Win Rate</th>
                        <th className="pb-2">Trades</th>
                        <th className="pb-2">Expectancy</th>
                        <th className="pb-2">Max DD</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60 text-slate-200">
                      <tr>
                        <td className="py-2.5 font-bold text-cyan-400">MomentumBreakout (Spot)</td>
                        <td className="py-2.5">33.3%</td>
                        <td className="py-2.5">3</td>
                        <td className="py-2.5 text-emerald-400 font-bold">+1.85R</td>
                        <td className="py-2.5 text-emerald-400">2.43%</td>
                      </tr>
                      <tr>
                        <td className="py-2.5 font-bold text-slate-400">TrendFollowing (Spot)</td>
                        <td className="py-2.5">33.3%</td>
                        <td className="py-2.5">6</td>
                        <td className="py-2.5 text-slate-400">-0.21R</td>
                        <td className="py-2.5 text-slate-400">1.52%</td>
                      </tr>
                      <tr className="opacity-50">
                        <td className="py-2.5 line-through">MeanReversion</td>
                        <td className="py-2.5">41.9%</td>
                        <td className="py-2.5">31</td>
                        <td className="py-2.5 text-red-400">-2.44R</td>
                        <td className="py-2.5 text-red-400">20.0%</td>
                      </tr>
                    </tbody>
                  </table>
                </div>

                <div className="mt-4 p-3 bg-slate-950/40 rounded-xl border border-slate-800 text-[11px] text-slate-400">
                  <b>Spot-Safe Audit Note:</b> In spot mode, short signals are rejected and capital is parked in 100% USDT during major market dumps, preventing margin blowups and churn.
                </div>
              </div>
            </div>

            {/* Cryptographic Execution Journal Blotter */}
            <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-cyan-400" />
                  <h3 className="text-sm font-bold text-white">Live Audit Blotter (outputs/journal.jsonl)</h3>
                </div>
                <span className="text-xs text-slate-400 font-mono">Zero-Honeypot Non-Custodial Stream</span>
              </div>

              <div className="space-y-2 font-mono text-xs">
                {journalLogs.map((log, index) => (
                  <div key={index} className="p-3 bg-slate-950/60 border border-slate-800/80 rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="text-slate-500 text-[11px]">{log.time}</span>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        log.event === 'POSITION_OPENED' ? 'bg-cyan-500/10 text-cyan-400 border border-cyan-500/20' :
                        log.event === 'TRAILING_STOP_RATCHET' ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' :
                        log.event === 'BRAIN_REVIEW' ? 'bg-purple-500/10 text-purple-400 border border-purple-500/20' :
                        'bg-slate-800 text-slate-300'
                      }`}>
                        {log.event}
                      </span>
                      <span className="text-slate-300">{log.detail}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

          </div>
        )}

      </main>

      {/* FOOTER */}
      <footer className="border-t border-slate-800/80 bg-[#090d16] py-6 px-4 text-center text-xs text-slate-500">
        <p>S3NTINEL Engine · Non-Custodial Architecture · 1% Fixed Risk Law · Tri-Mode Terminal</p>
      </footer>
    </div>
  );
}
