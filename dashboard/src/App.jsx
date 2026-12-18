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
  ExternalLink
} from 'lucide-react';

export default function App() {
  const [mode, setMode] = useState('lite'); // 'lite' | 'expert'
  const [riskPreset, setRiskPreset] = useState('balanced'); // 'conservative' | 'balanced' | 'aggressive'
  const [killSwitchActive, setKillSwitchActive] = useState(false);
  const [alertNotif, setAlertNotif] = useState(null);

  // Live telemetry state from S3ntinel
  const [telemetry, setTelemetry] = useState({
    btcPrice: 44018,
    drawdownAth: -64.7,
    regime: 'MARKDOWN / BEAR',
    regimeDetail: 'More than 20% below cycle peak and under 200-day moving average.',
    ma200d: 70658,
    ma200w: 65580,
    cycleLow: 44007,
    activePositions: 0,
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

  const triggerKillSwitch = () => {
    setKillSwitchActive(true);
    setAlertNotif('EMERGENCY KILL-SWITCH: All orders canceled. Capital locked in 100% USDT.');
    setTimeout(() => setAlertNotif(null), 6000);
  };

  const resetKillSwitch = () => {
    setKillSwitchActive(false);
    setAlertNotif('System restored: Sentinel risk gate re-armed in monitoring mode.');
    setTimeout(() => setAlertNotif(null), 4000);
  };

  return (
    <div className="min-h-screen bg-[#070a12] text-slate-100 flex flex-col font-sans selection:bg-purple-500 selection:text-white">
      {/* TOP NOTIFICATION TOAST */}
      {alertNotif && (
        <div className="fixed top-4 right-4 z-50 bg-amber-500/90 backdrop-blur-md text-black font-semibold px-5 py-3 rounded-xl shadow-2xl flex items-center gap-3 border border-amber-300 animate-bounce">
          <AlertTriangle className="w-5 h-5 text-black" />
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
                v1.0 ACTIVE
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

        {/* Mode Selector (Lite vs Expert) */}
        <div className="flex items-center gap-2 bg-slate-900 p-1 rounded-xl border border-slate-800">
          <button
            onClick={() => setMode('lite')}
            className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-bold transition-all ${
              mode === 'lite'
                ? 'bg-gradient-to-r from-purple-600 to-indigo-600 text-white shadow-md shadow-purple-900/40'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            <Shield className="w-3.5 h-3.5" />
            LITE MODE
          </button>
          <button
            onClick={() => setMode('expert')}
            className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-bold transition-all ${
              mode === 'expert'
                ? 'bg-gradient-to-r from-cyan-600 to-blue-600 text-white shadow-md shadow-cyan-900/40'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            <Terminal className="w-3.5 h-3.5" />
            EXPERT COCKPIT
          </button>
        </div>
      </header>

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
        {/* LITE MODE VIEW                                                            */}
        {/* ========================================================================= */}
        {mode === 'lite' && (
          <div className="space-y-6">
            {/* The Traffic Light Status Banner */}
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

                {/* Account Summary Card */}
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

              {/* Status Badges */}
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
              {/* Conservative */}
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
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-400">
                      SELECTED
                    </span>
                  )}
                </div>
                <h3 className="font-bold text-lg text-white">Capital Shield</h3>
                <p className="text-xs text-slate-400 mt-1">High skepticism. Only enters when macro yields and on-chain activity are in 100% agreement.</p>
                <div className="mt-4 pt-3 border-t border-slate-800 text-xs font-mono flex justify-between text-slate-300">
                  <span>Risk / Trade:</span>
                  <span className="font-bold text-emerald-400">0.5% ($0.50)</span>
                </div>
              </div>

              {/* Balanced */}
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
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-purple-500/20 text-purple-400">
                      SELECTED
                    </span>
                  )}
                </div>
                <h3 className="font-bold text-lg text-white">Standard Sentinel</h3>
                <p className="text-xs text-slate-400 mt-1">The recommended balanced engine. 1% risk per trade with breakeven shield active at +1.5R.</p>
                <div className="mt-4 pt-3 border-t border-slate-800 text-xs font-mono flex justify-between text-slate-300">
                  <span>Risk / Trade:</span>
                  <span className="font-bold text-purple-400">1.0% ($1.00)</span>
                </div>
              </div>

              {/* Aggressive */}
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
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-cyan-500/20 text-cyan-400">
                      SELECTED
                    </span>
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

            {/* Conversational AI Briefing Card */}
            <div className="rounded-2xl bg-slate-900/80 border border-slate-800 p-6">
              <div className="flex items-center gap-2 mb-3">
                <Cpu className="w-4 h-4 text-purple-400" />
                <span className="text-xs font-bold text-purple-400 uppercase tracking-wider">
                  DeepSeek Analyst Daily Synthesis
                </span>
              </div>
              <p className="text-slate-200 text-sm leading-relaxed">
                "Bitcoin is currently consolidating near $44,000 following a multi-week drawdown. The 200-day moving average sits overhead at $70,658, maintaining a macro bear posture. Funding rates on OKX (+0.0035%) are calm and show zero leverage crowding. S3ntinel's advice: <b>Do not rush entries in choppy sideways ranges</b>. Capital remains protected until a high-volume breakout cleanly invalidates resistance."
              </p>
            </div>

            {/* Emergency Panic Button */}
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
        {/* EXPERT COCKPIT VIEW                                                       */}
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
                {/* 1. BTC Spot */}
                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">BTC Spot</div>
                  <div className="text-sm font-bold text-white font-mono mt-0.5">${telemetry.btcPrice.toLocaleString()}</div>
                  <div className="text-[10px] text-red-400 font-mono mt-1">{telemetry.drawdownAth}% from ATH</div>
                </div>

                {/* 2. 200DMA */}
                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">200-Day MA</div>
                  <div className="text-sm font-bold text-amber-400 font-mono mt-0.5">${telemetry.ma200d.toLocaleString()}</div>
                  <div className="text-[10px] text-slate-500 font-mono mt-1">Trend Benchmark</div>
                </div>

                {/* 3. Fear & Greed */}
                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">Fear & Greed</div>
                  <div className="text-sm font-bold text-red-400 font-mono mt-0.5">{telemetry.fng} / 100</div>
                  <div className="text-[10px] text-red-400 font-mono mt-1">{telemetry.fngLabel}</div>
                </div>

                {/* 4. Funding Rate */}
                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">OKX Funding</div>
                  <div className="text-sm font-bold text-emerald-400 font-mono mt-0.5">+{telemetry.fundingRate}%</div>
                  <div className="text-[10px] text-slate-400 font-mono mt-1">Healthy Basis</div>
                </div>

                {/* 5. Hashrate */}
                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">Hash Rate</div>
                  <div className="text-sm font-bold text-cyan-400 font-mono mt-0.5">{telemetry.hashrate} EH/s</div>
                  <div className="text-[10px] text-emerald-400 font-mono mt-1">+18.1% in 30d</div>
                </div>

                {/* 6. US 10Y Yield */}
                <div className="bg-slate-900/70 border border-slate-800 p-3.5 rounded-xl">
                  <div className="text-[11px] text-slate-400">US 10Y Yield</div>
                  <div className="text-sm font-bold text-purple-400 font-mono mt-0.5">{telemetry.us10y}%</div>
                  <div className="text-[10px] text-amber-400 font-mono mt-1">Macro Threshold: 5.01%</div>
                </div>
              </div>
            </div>

            {/* Contradiction Engine & Strategy Report Matrix */}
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
                    Asymmetric Strategy Lab (Backtest Verification)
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
                        <td className="py-2.5 font-bold text-cyan-400">MomentumBreakout</td>
                        <td className="py-2.5">39.1%</td>
                        <td className="py-2.5">23</td>
                        <td className="py-2.5 text-emerald-400 font-bold">+2.37R</td>
                        <td className="py-2.5 text-red-400">13.5%</td>
                      </tr>
                      <tr>
                        <td className="py-2.5 font-bold text-slate-400">TrendFollowing</td>
                        <td className="py-2.5">28.6%</td>
                        <td className="py-2.5">35</td>
                        <td className="py-2.5 text-emerald-400">+0.64R</td>
                        <td className="py-2.5 text-red-400">14.0%</td>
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
                  <b>Quantitative Takeaway:</b> Mean Reversion had the highest win rate (41.9%) but <b>lost money (-2.44R)</b>. Momentum Breakout wins only 39.1% but produced <b>+2.37R net expectancy</b> due to 2.5x ATR dynamic trailing stops.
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
        <p>S3NTINEL Engine · Non-Custodial Architecture · 1% Fixed Risk Law · Educational Terminal</p>
      </footer>
    </div>
  );
}
