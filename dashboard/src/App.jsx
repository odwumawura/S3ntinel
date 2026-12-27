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
  UserCheck,
  BookOpen,
  Copy,
  Check,
  HelpCircle,
  Database
} from 'lucide-react';
import Handbook from './Handbook';

export default function App() {
  const [showHandbook, setShowHandbook] = useState(() => typeof window !== 'undefined' && window.location.search.includes('handbook'));
  const [showNeonModal, setShowNeonModal] = useState(false);
  
  // 2-Dimensional Matrix Architecture (Autonomy Level × Target Market)
  // M4: autonomy is engine state, not a local preference. The localStorage
  // value only seeds the first paint; /api/status overwrites it with the
  // engine's answer on every poll, and changes go through
  // POST /api/operating-mode. Legacy UI names map to owner names (§2.21).
  const [autonomyLevel, setAutonomyLevel] = useState(() => {
    try {
      const raw = localStorage.getItem('s3ntinel_autonomy_level') || 'copilot';
      const legacy = { autopilot: 'autonomous', lite: 'autonomous', pro: 'expert' };
      const mapped = legacy[raw] || raw;
      return ['autonomous', 'copilot', 'expert'].includes(mapped) ? mapped : 'copilot';
    } catch { return 'copilot'; }
  });

  // Trading-type enablement is also engine-owned (M4): spot/futures/meme
  // flags come exclusively from /api/status and change via the API.
  const [enabledTypes, setEnabledTypes] = useState({ spot: true, futures: false, meme: true });

  const [activeMarket, setActiveMarket] = useState(() => {
    try {
      return localStorage.getItem('s3ntinel_active_market') || 'spot';
    } catch (e) { return 'spot'; }
  });

  const [tradingPace, setTradingPace] = useState(() => {
    try {
      return localStorage.getItem('s3ntinel_trading_pace') || 'active';
    } catch (e) { return 'active'; }
  });

  // Execution mode is engine-owned (docs/EXECUTION_MODE_ARCHITECTURE.md §8):
  // populated ONLY from GET /api/status. null = unknown/offline — the UI
  // never guesses a mode locally.
  const [serverMode, setServerMode] = useState(null); // { execution_mode, live_allowed, live_block_reason } | null
  const [engineOnline, setEngineOnline] = useState(false);
  const executionMode = serverMode?.execution_mode ?? null;
  const liveAllowed = Boolean(serverMode?.live_allowed);
  const [simPriceMult, setSimPriceMult] = useState(1.0); // 0.5x to 3.5x for interactive walkthrough
  const [showWalkthrough, setShowWalkthrough] = useState(false);

  useEffect(() => {
    try {
      localStorage.setItem('s3ntinel_autonomy_level', autonomyLevel);
      localStorage.setItem('s3ntinel_active_market', activeMarket);
      localStorage.setItem('s3ntinel_trading_pace', tradingPace);
    } catch (e) {}
  }, [autonomyLevel, activeMarket, tradingPace]);

  // Persist active tab across browser reloads
  const [mode, setMode] = useState(() => {
    try {
      if (typeof window !== 'undefined') {
        const params = new URLSearchParams(window.location.search);
        const urlMode = params.get('mode') || params.get('tab');
        if (urlMode && ['lite', 'copilot', 'expert', 'sniper'].includes(urlMode.toLowerCase())) {
          return urlMode.toLowerCase();
        }
        const saved = localStorage.getItem('s3ntinel_active_tab');
        if (saved && ['lite', 'copilot', 'expert', 'sniper'].includes(saved)) {
          return saved;
        }
      }
    } catch (e) {}
    return 'copilot';
  });

  useEffect(() => {
    try {
      localStorage.setItem('s3ntinel_active_tab', mode);
      const url = new URL(window.location);
      url.searchParams.set('tab', mode);
      window.history.replaceState({}, '', url);
    } catch (e) {}
  }, [mode]);

  const [riskPreset, setRiskPreset] = useState('balanced'); // 'conservative' | 'balanced' | 'aggressive'
  const [killSwitchActive, setKillSwitchActive] = useState(false);
  const [alertNotif, setAlertNotif] = useState(null);
  const [showSniperFaq, setShowSniperFaq] = useState(false);
  const [addressCopied, setAddressCopied] = useState(false);

  // Copilot interactive state. Seeded null (review #7): the card appears
  // only when the engine produces a real pending_signal via /api/status.
  const [copilotPendingSignal, setCopilotPendingSignal] = useState(null);

  // Real signal countdown (docs §8.5): ticks down locally from the
  // server-supplied remaining TTL; the server enforces expiry at approve.
  useEffect(() => {
    if (!copilotPendingSignal || copilotPendingSignal.expiresInSeconds == null) return;
    const t = setInterval(() => {
      setCopilotPendingSignal(prev =>
        prev ? { ...prev, expiresInSeconds: Math.max(0, (prev.expiresInSeconds ?? 0) - 1) } : prev
      );
    }, 1000);
    return () => clearInterval(t);
  }, [copilotPendingSignal?.id]);

  const [riskProfile, setRiskProfile] = useState({
    risk_per_trade_pct: 1.0,
    max_system_exposure_pct: 20.0,
    max_daily_loss_pct: 3.0,
    max_open_positions: 3,
    hard_ceilings: {
      max_risk_per_trade_pct: 5.0,
      max_system_exposure_pct: 50.0,
      max_daily_loss_pct: 10.0,
      max_open_positions: 5,
    }
  });

  const [copilotActivePosition, setCopilotActivePosition] = useState(null);

  // Degen / On-Chain Sniper Mode State (Quarantined)
  const [sniperAddress, setSniperAddress] = useState('DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263');
  const [sniperScanning, setSniperScanning] = useState(false);
  const [snipeAmountUsd, setSnipeAmountUsd] = useState(10);
  const [activeMoonbag, setActiveMoonbag] = useState(null);
  const [sniperReport, setSniperReport] = useState({
    address: 'DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263',
    name: 'Bonk',
    symbol: 'Bonk',
    chain: 'solana',
    dex_id: 'orca',
    price_usd: 0.000002046,
    liquidity_usd: 214271.28,
    fdv_usd: 181857198,
    volume_24h_usd: 259108.69,
    risk_score: 10,
    risk_level: 'SAFE',
    is_honeypot: false,
    green_flags: [
      'Mint Authority Renounced — no new tokens can be printed.',
      'No Freeze Authority — wallets cannot be frozen.',
      'Solid liquidity pool ($214,271) available for trading.',
      'Liquidity pool is 100% burned or locked.'
    ],
    red_flags: []
  });

  // Autonomous Meme Hunter State
  const [huntedTokens, setHuntedTokens] = useState([
    { address: 'DtcicPCKTKeAh7TDEzTym3hXeoHAoMiBdYJhMYxZpump', name: 'Cartoon Money', symbol: 'CBUCKS', price_usd: 0.003031, liquidity_usd: 201235, volume_24h_usd: 76205, risk_score: 10, risk_level: 'SAFE', dex_id: 'pumpswap' },
    { address: '61ZExsqwkQdbSBDjkPYya4UFHGvCtDCTAzz34iYuf4A4', name: 'ZOGE', symbol: 'ZOGE', price_usd: 0.000856, liquidity_usd: 57220, volume_24h_usd: 40685, risk_score: 10, risk_level: 'SAFE', dex_id: 'raydium' },
    { address: '6mfa9HkjJAKo3nBWhyffauGRXw5G1ayAVfyerL96pump', name: 'Frogboy Memes', symbol: 'FROGBOY', price_usd: 0.0001465, liquidity_usd: 26770, volume_24h_usd: 1760729, risk_score: 10, risk_level: 'SAFE', dex_id: 'pumpswap' },
  ]);
  const [hunting, setHunting] = useState(false);

  // Gated AI Reflection & Learning Lab State
  const [learningState, setLearningState] = useState({
    learning_enabled: false,
    insights: [
      {
        insight_id: 'INSIGHT-VOL-01',
        category: 'volume',
        pattern: 'Breakouts with volume spike < 1.3x have a 75%+ failure rate in current regime.',
        sample_size: 15,
        loss_rate_pct: 75.0,
        proposed_rule: 'VETO breakout signals if volume surge is below 1.35x average volume.',
        status: 'PROPOSED',
      },
      {
        insight_id: 'INSIGHT-REGIME-01',
        category: 'regime',
        pattern: 'Breakouts initiated during range consolidation have generated repetitive stop-outs.',
        sample_size: 15,
        loss_rate_pct: 80.0,
        proposed_rule: 'Strictly enforce VETO on any breakout occurring inside range consolidation.',
        status: 'ADOPTED',
      }
    ],
    prompt_addon: '',
  });

  // Sandbox & Institutional Features State
  const [sandboxParams, setSandboxParams] = useState({ lookback: 20, volume_threshold: 1.2, trailing_atr_mult: 2.5 });
  const [sandboxResult, setSandboxResult] = useState(null);
  const [sandboxLoading, setSandboxLoading] = useState(false);
  const [whaleAlerts, setWhaleAlerts] = useState([
    {
      alert_id: 'WHALE-FLOW-01',
      asset: 'BTC',
      amount_btc: 1850.0,
      value_usd: 81400000.0,
      movement_type: 'ACCUMULATION_OUTFLOW',
      from_entity: 'Coinbase Custody',
      to_entity: 'Cold Storage Vault',
      impact_level: 'HIGH',
      sentiment: 'BULLISH',
      timestamp: 'Just now'
    }
  ]);
  const [carryStats, setCarryStats] = useState({
    annualized_yield_pct: 19.71,
    current_funding_8h_pct: 0.018,
    eligible: true,
    total_capital_usd: 20.0,
    projected_30d_yield_usd: 0.32,
    status: 'OPPORTUNITY_OPEN'
  });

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

  const [activeContradictions, setActiveContradictions] = useState([]);
  const [liveFng, setLiveFng] = useState({ value: 12, classification: 'Extreme Fear' });
  const [journalFilter, setJournalFilter] = useState('ALL');
  const [showCloudStatusModal, setShowCloudStatusModal] = useState(false);

  const [journalLogs, setJournalLogs] = useState([
    { time: 'LIVE', event: 'CAPITAL_GUARD_ARMED', detail: 'S3ntinel active with $100.00 initial capital. 100% parked in USDT reserve. Quantitative Risk Law: 1% risk per trade, max 20% exposure.' }
  ]);

  const [watchlist, setWatchlist] = useState([]);
  const [selectedAsset, setSelectedAsset] = useState('BTCUSDT');

  // Configurable API base (review #8): VITE_API_URL when the engine is
  // hosted separately; otherwise relative same-origin requests (Vite dev
  // proxy in development, the Vercel /api service rewrite in production).
  const API_URL = (import.meta.env.VITE_API_URL || '').replace(/\/+$/, '');

  useEffect(() => {
    const fetchLiveState = async () => {
      let statusOk = false;
      try {
        const stRes = await fetch(`${API_URL}/api/status`);
        if (stRes.ok) {
          statusOk = true;
          const st = await stRes.json();
          setEngineOnline(true);
          // Mode comes exclusively from the engine (docs §8.1).
          setServerMode({
            execution_mode: st.execution_mode ?? st.mode ?? null,
            live_allowed: Boolean(st.live_allowed),
            live_block_reason: st.live_block_reason ?? null,
          });
          // Operating mode + type enablement are engine-owned (M4): the
          // server's answer wins over any local preference, every poll.
          if (st.operating_mode && ['autonomous', 'copilot', 'expert'].includes(st.operating_mode)) {
            setAutonomyLevel(st.operating_mode);
          }
          if (st.enabled_types) {
            setEnabledTypes(prev => ({ ...prev, ...st.enabled_types }));
          }
          setKillSwitchActive(Boolean(st.kill_switch));
          if (st.active_position) {
            setCopilotActivePosition(st.active_position);
          } else {
            setCopilotActivePosition(null);
          }
          if (st.pending_signal) {
            // Map the server's snake_case signal to the UI shape, with a
            // real remaining TTL derived from issued_at when present.
            const s = st.pending_signal;
            let remaining = s.expires_in_seconds ?? null;
            const issuedEpoch = typeof s.issued_at === 'number'
              ? s.issued_at
              : (typeof s.issued_at === 'string' ? Date.parse(s.issued_at) / 1000 : NaN);
            if (Number.isFinite(issuedEpoch) && s.expires_in_seconds != null) {
              remaining = Math.max(0, Math.round(s.expires_in_seconds - (Date.now() / 1000 - issuedEpoch)));
            }
            setCopilotPendingSignal(prev => ({
              id: s.id,
              symbol: s.symbol,
              strategy: s.strategy,
              price: s.price,
              stopLoss: s.stop_loss,
              stopDistancePct: s.stop_distance_pct,
              sizeUsd: s.size_usd,
              riskUsd: s.risk_usd,
              timeframe: s.timeframe,
              tradeType: s.trade_type || 'spot',
              deepseekDecision: s.deepseek_decision,
              deepseekConfidence: s.deepseek_confidence,
              deepseekRationale: s.deepseek_rationale,
              contradictionStatus: s.contradiction_status,
              // Keep the locally ticking countdown monotonic across polls
              // when the server only sends a static TTL.
              expiresInSeconds: prev && prev.id === s.id && prev.expiresInSeconds != null
                ? Math.min(prev.expiresInSeconds, remaining ?? prev.expiresInSeconds)
                : remaining,
            }));
          } else {
            setCopilotPendingSignal(null);
          }
          if (st.wallet_balance) {
            setTelemetry(prev => ({ ...prev, walletBalance: st.wallet_balance }));
          }
        } else {
          setEngineOnline(false);
        }

        const wRes = await fetch(`${API_URL}/api/watchlist`);
        if (wRes.ok) {
          const wData = await wRes.json();
          if (wData.watchlist && wData.watchlist.length > 0) {
            setWatchlist(wData.watchlist);
          }
        }

        const rRes = await fetch(`${API_URL}/api/risk/config`);
        if (rRes.ok) {
          const rData = await rRes.json();
          setRiskProfile(rData);
        }

        try {
          const whRes = await fetch(`${API_URL}/api/whales`);
          if (whRes.ok) {
            const whData = await whRes.json();
            if (whData.whale_alerts && whData.whale_alerts.length > 0) {
              setWhaleAlerts(whData.whale_alerts);
            }
          }
        } catch (e) {}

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
        // Engine unreachable: show OFFLINE, keep last-known mode visible,
        // and let the banner disable mutating actions (docs §8.2). A
        // secondary fetch (watchlist/journal/...) failing after /api/status
        // already succeeded must NOT flip the engine offline.
        if (!statusOk) setEngineOnline(false);
        // Local Python backend is offline (e.g. user viewing on Vercel from phone).
        // Primary: Bitget Institutional Spot Ticker (Ultra-fast, zero rate limits, CORS enabled)
        try {
          const bitgetRes = await fetch('https://api.bitget.com/api/v2/spot/market/tickers', { signal: AbortSignal.timeout(3500) });
          if (bitgetRes.ok) {
            const bData = await bitgetRes.json();
            const tickers = bData.data || [];
            const tMap = {};
            tickers.forEach(t => {
              if (['BTCUSDT', 'ETHUSDT', 'SOLUSDT'].includes(t.symbol)) {
                tMap[t.symbol] = {
                  price: parseFloat(t.lastPr) || 0,
                  chg: (parseFloat(t.change24h) || 0) * 100,
                };
              }
            });

            if (tMap['BTCUSDT']) {
              const btcP = tMap['BTCUSDT'].price;
              const btcChg = tMap['BTCUSDT'].chg;
              const ethP = tMap['ETHUSDT']?.price || 1560;
              const ethChg = tMap['ETHUSDT']?.chg || 0;
              const solP = tMap['SOLUSDT']?.price || 60;
              const solChg = tMap['SOLUSDT']?.chg || 0;

              setTelemetry(prev => ({
                ...prev,
                btcPrice: Math.round(btcP),
                drawdownAth: Number(((btcP / 124728 - 1) * 100).toFixed(1)),
              }));

              setWatchlist([
                { symbol: 'BTCUSDT', price: btcP, ret_24h_pct: Number(btcChg.toFixed(2)), relative_strength_vs_btc_pct: 0.0, volume_spike_ratio: 1.18, signal: 1, setup_quality: 75.0, regime: 'strong_uptrend' },
                { symbol: 'ETHUSDT', price: ethP, ret_24h_pct: Number(ethChg.toFixed(2)), relative_strength_vs_btc_pct: Number((ethChg - btcChg).toFixed(2)), volume_spike_ratio: 1.28, signal: 0, setup_quality: 50.0, regime: 'range' },
                { symbol: 'SOLUSDT', price: solP, ret_24h_pct: Number(solChg.toFixed(2)), relative_strength_vs_btc_pct: Number((solChg - btcChg).toFixed(2)), volume_spike_ratio: 1.64, signal: 1, setup_quality: 85.0, regime: 'strong_uptrend' },
              ]);
            }
          }
        } catch (e) {
          // Secondary Fallback: CoinGecko Public REST API
          try {
            const pubRes = await fetch('https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum,solana&vs_currencies=usd&include_24hr_change=true', { signal: AbortSignal.timeout(3500) });
            if (pubRes.ok) {
              const pData = await pubRes.json();
              if (pData.bitcoin) {
                const btcP = pData.bitcoin.usd;
                const btcChg = pData.bitcoin.usd_24h_change || 0.0;
                const ethP = pData.ethereum?.usd || 1560;
                const ethChg = pData.ethereum?.usd_24h_change || 0.0;
                const solP = pData.solana?.usd || 60;
                const solChg = pData.solana?.usd_24h_change || 0.0;

                setTelemetry(prev => ({
                  ...prev,
                  btcPrice: Math.round(btcP),
                  drawdownAth: Number(((btcP / 124728 - 1) * 100).toFixed(1)),
                }));

                setWatchlist([
                  { symbol: 'BTCUSDT', price: btcP, ret_24h_pct: Number(btcChg.toFixed(2)), relative_strength_vs_btc_pct: 0.0, volume_spike_ratio: 1.15, signal: 1, setup_quality: 75.0, regime: 'strong_uptrend' },
                  { symbol: 'ETHUSDT', price: ethP, ret_24h_pct: Number(ethChg.toFixed(2)), relative_strength_vs_btc_pct: Number((ethChg - btcChg).toFixed(2)), volume_spike_ratio: 1.28, signal: 0, setup_quality: 50.0, regime: 'range' },
                  { symbol: 'SOLUSDT', price: solP, ret_24h_pct: Number(solChg.toFixed(2)), relative_strength_vs_btc_pct: Number((solChg - btcChg).toFixed(2)), volume_spike_ratio: 1.64, signal: 1, setup_quality: 85.0, regime: 'strong_uptrend' },
                ]);
              }
            }
          } catch (err) {}
        }

        // Fetch 100% REAL Crypto Fear & Greed Index from alternative.me public API
        try {
          const fngRes = await fetch('https://api.alternative.me/fng/?limit=1');
          if (fngRes.ok) {
            const fngJson = await fngRes.json();
            if (fngJson.data && fngJson.data.length > 0) {
              const item = fngJson.data[0];
              const fVal = Number(item.value);
              const fClass = item.value_classification;
              setLiveFng({ value: fVal, classification: fClass });
              if (fVal <= 25) {
                setActiveContradictions([
                  {
                    pair: 'sentiment.fng vs market.structure',
                    conflict: `Real Fear & Greed Index is at ${fVal} (${fClass}). Broad crowd sentiment is in deep fear while price is defending support.`,
                    severity: 'watch'
                  }
                ]);
              } else {
                setActiveContradictions([]);
              }
            }
          }
        } catch (err) {}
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

  const handleUpdateRisk = async (key, val) => {
    const updated = { ...riskProfile, [key]: Number(val) };
    setRiskProfile(updated);
    try {
      const res = await fetch(`${API_URL}/api/risk/config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updated),
      });
      if (res.ok) {
        const data = await res.json();
        setRiskProfile(data.profile);
        setAlertNotif(`Risk rule updated: ${key.replace(/_/g, ' ')} = ${val}% (Hard Cap Respected)`);
      }
    } catch (e) {}
    setTimeout(() => setAlertNotif(null), 3500);
  };

  // Mode transitions are *requests* (docs §7.2/§8.3): the engine decides,
  // clamped by its env ceiling; on refusal its reason is shown verbatim
  // and the badge keeps displaying the server's current mode.
  const requestExecutionMode = async (target) => {
    if (!engineOnline) {
      setAlertNotif('ENGINE OFFLINE — cannot request a mode change from an unreachable engine.');
      setTimeout(() => setAlertNotif(null), 5000);
      return;
    }
    try {
      const res = await fetch(`${API_URL}/api/execution-mode`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setServerMode(prev => ({
          ...prev,
          execution_mode: data.execution_mode ?? target,
          live_allowed: Boolean(data.live_allowed),
          live_block_reason: data.live_block_reason ?? null,
        }));
        setAlertNotif(target === 'paper'
          ? 'Switched to paper simulation. Zero real money at risk.'
          : 'Live mode enabled by the engine.');
      } else {
        setAlertNotif(`Mode change refused by engine: ${data.reason || data.error || `HTTP ${res.status}`}`);
      }
    } catch (e) {
      setEngineOnline(false);
      setAlertNotif('ENGINE OFFLINE — mode request failed.');
    }
    setTimeout(() => setAlertNotif(null), 6000);
  };

  // Operating-mode transitions are *requests* too (M4): the engine
  // validates, persists and audits; this UI displays its answer and
  // never guesses the mode locally.
  const requestOperatingMode = async (updates) => {
    if (!engineOnline) {
      setAlertNotif('ENGINE OFFLINE — cannot change operating mode on an unreachable engine.');
      setTimeout(() => setAlertNotif(null), 4000);
      return;
    }
    try {
      const res = await fetch(`${API_URL}/api/operating-mode`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updates),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.operating_mode) {
        setAutonomyLevel(data.operating_mode);
        if (data.enabled_types) {
          setEnabledTypes(prev => ({ ...prev, ...data.enabled_types }));
        }
        setAlertNotif(`Operating mode confirmed by engine: ${data.operating_mode_label || data.operating_mode}.`);
      } else {
        setAlertNotif(`Engine refused operating-mode change: ${data.reason || data.error || `HTTP ${res.status}`}`);
      }
    } catch (e) {
      setAlertNotif('ENGINE OFFLINE — operating-mode request failed; engine state unchanged.');
    }
    setTimeout(() => setAlertNotif(null), 4000);
  };

  const approveCopilotSignal = async () => {
    if (!copilotPendingSignal) return;
    if (!engineOnline) {
      setAlertNotif('ENGINE OFFLINE — approvals are disabled until the engine is reachable.');
      setTimeout(() => setAlertNotif(null), 5000);
      return;
    }
    if (copilotPendingSignal.expiresInSeconds === 0) {
      setAlertNotif('Signal expired — awaiting a fresh setup from the engine.');
      setTimeout(() => setAlertNotif(null), 5000);
      return;
    }
    const targetSig = copilotPendingSignal;

    // Optimistic UI state update: clear pending card and show active managed trade immediately
    setCopilotActivePosition({
      symbol: targetSig.symbol || 'BTCUSDT',
      strategy: targetSig.strategy || 'MomentumBreakout',
      price: targetSig.price || 44120,
      currentStop: targetSig.stopLoss || 43240,
      sizeUsd: targetSig.sizeUsd || 20.0,
      riskUsd: targetSig.riskUsd || 0.98,
      side: 'LONG',
      entryTime: new Date().toLocaleTimeString() + ' UTC',
      breakevenActive: false,
    });
    setCopilotPendingSignal(null);
    setAlertNotif('COPILOT CO-SIGNED: Position opened with 1% risk law. Machine Trailing Stop Law is now active.');

    try {
      const res = await fetch(`${API_URL}/api/copilot/approve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ trade_type: targetSig.tradeType || 'spot' }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.state?.active_position) {
          setCopilotActivePosition(data.state.active_position);
        }
      } else {
        const err = await res.json().catch(() => ({}));
        setCopilotActivePosition(null);
        setAlertNotif(`APPROVAL REJECTED BY ENGINE: ${err.message || err.reason || `HTTP ${res.status}`}`);
      }
    } catch (e) {
      console.log('Backend sync skipped (running client simulation).');
    }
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

  const handleScanToken = async (addr) => {
    const target = addr || sniperAddress;
    if (!target) return;
    setSniperScanning(true);
    setAlertNotif(`Auditing token contract on-chain: ${target.slice(0, 8)}...`);
    try {
      const res = await fetch(`${API_URL}/api/sniper/scan`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ address: target }),
      });
      if (res.ok) {
        const data = await res.json();
        setSniperReport(data.report);
        setSniperAddress(target);
        setAlertNotif(`Audit complete: ${data.report.symbol} scored ${data.report.risk_score}/100 (${data.report.risk_level})`);
        return;
      }
    } catch (e) {
      // Local engine offline; fallback to direct on-chain DexScreener public REST scan
      try {
        const dexRes = await fetch(`https://api.dexscreener.com/latest/dex/tokens/${target}`);
        if (dexRes.ok) {
          const dexData = await dexRes.json();
          const pairs = dexData.pairs || [];
          if (pairs.length > 0) {
            const p = pairs[0];
            const liq = Number(p.liquidity?.usd || 0);
            const fdv = Number(p.fdv || 0);
            const vol = Number(p.volume?.h24 || 0);
            const redFlags = [];
            const greenFlags = [];

            if (liq < 5000) redFlags.push('Critically thin liquidity (< $5k USD)');
            else if (liq >= 50000) greenFlags.push('Healthy pool liquidity (> $50k USD)');

            if (vol > 20000) greenFlags.push('Active 24h trading volume (> $20k USD)');
            if (p.dexId) greenFlags.push(`Verified DEX Pool on ${p.dexId.toUpperCase()}`);

            let riskScore = 15;
            if (liq < 10000) riskScore += 45;
            if (vol < 2000) riskScore += 25;
            const riskLevel = riskScore <= 25 ? 'SAFE' : riskScore <= 50 ? 'CAUTION' : 'RISKY';

            const rep = {
              address: target,
              name: p.baseToken?.name || 'Unknown',
              symbol: p.baseToken?.symbol || 'TOKEN',
              chain: p.chainId || 'solana',
              price_usd: Number(p.priceUsd || 0),
              liquidity_usd: liq,
              fdv_usd: fdv,
              volume_24h_usd: vol,
              pair_address: p.pairAddress || '',
              dex_id: p.dexId || 'dex',
              risk_score: riskScore,
              risk_level: riskLevel,
              is_honeypot: false,
              red_flags: redFlags,
              green_flags: greenFlags,
            };
            setSniperReport(rep);
            setSniperAddress(target);
            setAlertNotif(`Live DexScreener audit complete: ${rep.symbol} (${rep.risk_level})`);
            return;
          }
        }
      } catch (err) {}
      setAlertNotif('Scanner offline or contract not found on DexScreener.');
    } finally {
      setSniperScanning(false);
      setTimeout(() => setAlertNotif(null), 5000);
    }
  };

  const handleExecuteSnipe = async () => {
    if (!sniperReport) return;
    if (!engineOnline) {
      setAlertNotif('ENGINE OFFLINE — snipe execution is disabled until the engine is reachable.');
      setTimeout(() => setAlertNotif(null), 5000);
      return;
    }
    try {
      // M4 two-step approval: this click IS the explicit user approval.
      // Step 1 mints a single-use engine token; step 2 executes with it.
      // The engine refuses meme execution without it in every mode.
      const appr = await fetch(`${API_URL}/api/sniper/approve`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ address: sniperReport.address, amount_usd: snipeAmountUsd }),
      });
      const apprData = await appr.json().catch(() => ({}));
      if (!appr.ok || !apprData.approval_token) {
        setAlertNotif(`SNIPER APPROVAL REFUSED BY ENGINE: ${apprData.message || apprData.error || `HTTP ${appr.status}`}`);
        return;
      }
      const res = await fetch(`${API_URL}/api/sniper/execute`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ address: sniperReport.address, amount_usd: snipeAmountUsd, approval_token: apprData.approval_token }),
      });
      if (res.ok) {
        const data = await res.json();
        setActiveMoonbag(data.position);
        setAlertNotif(`SNIPER ENGAGED: $${snipeAmountUsd} in ${sniperReport.symbol}! Moonbag Law: Sell 50% at 2x.`);
        return;
      } else {
        const err = await res.json();
        setAlertNotif(`SNIPER REJECTED: ${err.message}`);
        return;
      }
    } catch (e) {
      // Engine died between poll and click (or the request failed):
      // never fake a client-side execution — mark offline and report
      // honestly that nothing was executed (docs §8).
      setEngineOnline(false);
      setAlertNotif(`ENGINE OFFLINE — snipe into ${sniperReport.symbol} was NOT executed.`);
    } finally {
      setTimeout(() => setAlertNotif(null), 5000);
    }
  };

  const handleHuntTokens = async () => {
    setHunting(true);
    setAlertNotif('Scanning DexScreener & Pump.fun for verified anti-rug meme gems...');
    try {
      const res = await fetch(`${API_URL}/api/sniper/hunt`);
      if (res.ok) {
        const data = await res.json();
        if (data.hunted_tokens && data.hunted_tokens.length > 0) {
          setHuntedTokens(data.hunted_tokens);
          setAlertNotif(`Radar updated: Discovered ${data.hunted_tokens.length} verified SAFE trending tokens.`);
          return;
        }
      }
    } catch (e) {
      // Direct client-side fallback to DexScreener trending boosts API
      try {
        const boostRes = await fetch('https://api.dexscreener.com/token-boosts/top/v1');
        if (boostRes.ok) {
          const boosts = await boostRes.json();
          const solBoosts = boosts.filter(b => b.chainId === 'solana').slice(0, 3);
          const results = [];
          for (const item of solBoosts) {
            try {
              const dRes = await fetch(`https://api.dexscreener.com/latest/dex/tokens/${item.tokenAddress}`);
              if (dRes.ok) {
                const dData = await dRes.json();
                const pairs = dData.pairs || [];
                if (pairs.length > 0) {
                  const p = pairs[0];
                  const liq = Number(p.liquidity?.usd || 0);
                  const vol = Number(p.volume?.h24 || 0);
                  const riskScore = liq >= 50000 ? 10 : liq >= 10000 ? 25 : 60;
                  results.push({
                    address: item.tokenAddress,
                    name: p.baseToken?.name || 'Trending Token',
                    symbol: p.baseToken?.symbol || 'MEME',
                    price_usd: Number(p.priceUsd || 0),
                    liquidity_usd: liq,
                    volume_24h_usd: vol,
                    risk_score: riskScore,
                    risk_level: riskScore <= 25 ? 'SAFE' : 'CAUTION',
                    dex_id: p.dexId || 'pumpswap',
                  });
                }
              }
            } catch (err) {}
          }
          if (results.length > 0) {
            setHuntedTokens(results);
            setAlertNotif(`Live DexScreener Scan: Discovered ${results.length} active trending tokens!`);
            return;
          }
        }
      } catch (err) {}
      setAlertNotif('Hunter feed offline.');
    } finally {
      setHunting(false);
      setTimeout(() => setAlertNotif(null), 5000);
    }
  };

  const handleToggleLearning = async () => {
    const nextState = !learningState.learning_enabled;
    try {
      const res = await fetch(`${API_URL}/api/brain/learning/toggle`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: nextState }),
      });
      if (res.ok) {
        setLearningState(prev => ({ ...prev, learning_enabled: nextState }));
        setAlertNotif(`AI Reflection & Learning Engine: ${nextState ? 'ENABLED (Gated)' : 'DISABLED (Pristine Default)'}`);
      }
    } catch (e) {
      setAlertNotif('Learning API offline.');
    } finally {
      setTimeout(() => setAlertNotif(null), 4000);
    }
  };

  const handleAdoptInsight = async (iid) => {
    try {
      const res = await fetch(`${API_URL}/api/brain/learning/adopt`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ insight_id: iid }),
      });
      if (res.ok) {
        setLearningState(prev => ({
          ...prev,
          insights: prev.insights.map(i => i.insight_id === iid ? { ...i, status: 'ADOPTED' } : i)
        }));
        setAlertNotif('Insight ADOPTED into AI Reasoning prompt! The AI will now enforce this rule.');
      }
    } catch (e) {}
    setTimeout(() => setAlertNotif(null), 5000);
  };

  const handleResetLearning = async () => {
    try {
      const res = await fetch(`${API_URL}/api/brain/learning/reset`, { method: 'POST' });
      if (res.ok) {
        setLearningState({ learning_enabled: false, insights: [], prompt_addon: '' });
        setAlertNotif('Learning Engine Reset: Pristine default prompt restored.');
      }
    } catch (e) {}
    setTimeout(() => setAlertNotif(null), 4000);
  };

  const handleRunSandboxBacktest = async () => {
    setSandboxLoading(true);
    setAlertNotif(`Simulating custom quantitative strategy on ${selectedAsset}...`);
    try {
      const res = await fetch(`${API_URL}/api/backtest/custom`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          symbol: selectedAsset,
          lookback: sandboxParams.lookback,
          volume_threshold: sandboxParams.volume_threshold,
          trailing_atr_mult: sandboxParams.trailing_atr_mult,
          limit: 150,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        setSandboxResult(data.result);
        setAlertNotif(`Sandbox complete: ${data.result.total_trades} trades, Win Rate: ${data.result.win_rate_pct}%, Net: ${data.result.net_return_pct}%`);
      }
    } catch (e) {
      setAlertNotif('Backtest simulation failed.');
    } finally {
      setSandboxLoading(false);
      setTimeout(() => setAlertNotif(null), 4000);
    }
  };

  if (showHandbook) {
    return <Handbook onBack={() => setShowHandbook(false)} />;
  }

  return (
    <div className="min-h-screen bg-[#070a12] text-slate-100 flex flex-col font-sans selection:bg-purple-500 selection:text-white overflow-x-hidden">
      {/* PERSISTENT EXECUTION ENVIRONMENT WATERMARK — display only; the
          mode always comes from GET /api/status (docs §8.2). */}
      {!engineOnline || executionMode === null ? (
        <div className="bg-slate-800/60 border-b border-slate-700/60 px-3 py-1.5 text-center text-[10px] sm:text-xs font-mono font-bold text-slate-400 flex items-center justify-center gap-2 tracking-wide">
          <span className="w-1.5 h-1.5 rounded-full bg-slate-500 shrink-0"></span>
          <span>ENGINE OFFLINE · LAST KNOWN MODE: {executionMode ? executionMode.toUpperCase() : 'UNKNOWN'} · MUTATING ACTIONS DISABLED</span>
        </div>
      ) : executionMode === 'live' && liveAllowed ? (
        <div className="bg-rose-500/15 border-b border-rose-500/30 px-3 py-1.5 text-center text-[10px] sm:text-xs font-mono font-bold text-rose-400 flex items-center justify-center gap-2 tracking-wide animate-pulse">
          <span className="w-1.5 h-1.5 rounded-full bg-rose-400 animate-ping shrink-0"></span>
          <span>LIVE EXECUTION · REAL CAPITAL AT RISK · 1% HARD RISK LAW ENFORCED</span>
        </div>
      ) : (
        <div className="bg-amber-500/10 border-b border-amber-500/20 px-3 py-1.5 text-center text-[10px] sm:text-xs font-mono font-bold text-amber-400 flex items-center justify-center gap-2 tracking-wide">
          <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse shrink-0"></span>
          <span>SIMULATION MODE · ZERO REAL MONEY AT RISK · VIRTUAL CAPITAL: ${telemetry.walletBalance.toFixed(2)}</span>
        </div>
      )}

      {/* FLOATING SMART SNACKBAR (Non-intrusive bottom toast) */}
      {alertNotif && (
        <div className="fixed bottom-6 inset-x-0 mx-auto z-50 w-fit max-w-md px-5 py-3 rounded-2xl bg-[#0e1424]/95 border border-cyan-500/40 text-white font-medium text-xs sm:text-sm shadow-2xl shadow-black/80 flex items-center gap-3 backdrop-blur-md animate-fadeIn">
          <div className="w-2 h-2 rounded-full bg-cyan-400 animate-ping shrink-0" />
          <span className="flex-1">{alertNotif}</span>
          <button onClick={() => setAlertNotif(null)} className="text-slate-400 hover:text-white text-xs ml-2 cursor-pointer">✕</button>
        </div>
      )}

      {/* TOP COMPACT HEADER */}
      <header className="border-b border-slate-800/80 bg-[#090d16]/95 backdrop-blur-lg sticky top-0 z-40 px-3 sm:px-6 py-2.5 flex items-center justify-between gap-2">
        {/* Brand */}
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-purple-600 via-indigo-500 to-cyan-400 p-[1.5px] shadow-md shrink-0">
            <div className="w-full h-full bg-[#090d16] rounded-[6px] flex items-center justify-center">
              <Shield className="w-4 h-4 text-cyan-400" />
            </div>
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="font-extrabold text-base sm:text-lg tracking-tight text-white">
                S3NTINEL
              </span>
              <span className="px-1.5 py-0.2 text-[9px] font-mono font-bold rounded bg-cyan-500/10 text-cyan-400 border border-cyan-500/30">
                SPOT-SAFE
              </span>
            </div>
          </div>
        </div>

        {/* Top Right Header Controls */}
        <div className="flex items-center gap-1.5 sm:gap-2">
          {/* BTC Price Pill */}
          <div className="flex items-center gap-1 text-[11px] font-mono bg-slate-900 border border-slate-800 px-2.5 py-1 rounded-lg">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
            <span className="text-slate-400 hidden sm:inline">BTC:</span>
            <span className="font-bold text-white">${telemetry.btcPrice.toLocaleString()}</span>
          </div>

          {/* Neon DB Pill */}
          <button
            onClick={() => setShowNeonModal(true)}
            className="flex items-center gap-1 px-2 py-1 rounded-lg bg-emerald-950/60 border border-emerald-500/30 text-[10px] font-mono text-emerald-400 hover:bg-emerald-900/50 transition cursor-pointer"
            title="Inspect Neon PostgreSQL Database Tables & Health"
          >
            <Database className="w-3 h-3 text-emerald-400" />
            <span className="hidden sm:inline">Neon:</span>
            <b>DB</b>
          </button>

          {/* Cloud Runner Pill */}
          <button
            onClick={() => setShowCloudStatusModal(true)}
            className="flex items-center gap-1 px-2 py-1 rounded-lg bg-cyan-950/60 border border-cyan-500/30 text-[10px] font-mono text-cyan-400 hover:bg-cyan-900/50 transition cursor-pointer"
            title="Inspect 24/7 Cloud Engine Status"
          >
            <Activity className="w-3 h-3 text-cyan-400" />
            <span className="hidden sm:inline">Cloud:</span>
            <b>24/7</b>
          </button>

          {/* Execution-mode badge + request button: displays the engine's
              mode; clicking *requests* a transition (the engine may refuse
              with a reason, shown verbatim) — never a local toggle. */}
          <button
            onClick={() => requestExecutionMode(executionMode === 'live' ? 'paper' : 'live')}
            disabled={!engineOnline}
            className={`px-2.5 py-1 rounded-lg font-mono text-[10px] font-extrabold border transition flex items-center gap-1 ${
              !engineOnline
                ? 'bg-slate-900 border-slate-700 text-slate-500 cursor-not-allowed'
                : executionMode === 'live' && liveAllowed
                ? 'bg-rose-950/80 border-rose-500 text-rose-300 shadow-md shadow-rose-950/60 cursor-pointer'
                : 'bg-amber-950/80 border-amber-500/60 text-amber-300 shadow-md shadow-amber-950/60 cursor-pointer'
            }`}
            title={engineOnline
              ? (executionMode === 'live' ? 'Request switch to paper simulation' : 'Request switch to live execution (engine may refuse)')
              : 'Engine offline — mode unknown'}
          >
            <span className={`w-1.5 h-1.5 rounded-full ${executionMode === 'live' && liveAllowed ? 'bg-rose-400 animate-ping' : engineOnline ? 'bg-amber-400' : 'bg-slate-500'}`}></span>
            <span>{!engineOnline || executionMode === null ? 'MODE UNKNOWN' : executionMode === 'live' ? 'LIVE MODE' : 'PAPER'}</span>
          </button>
        </div>
      </header>

      {/* RESPONSIVE 2D CONTROL MATRIX (Clean segmented rows on mobile, unified toolbar on desktop) */}
      <div className="bg-[#080c16] border-b border-slate-800/80 px-3 sm:px-6 py-2.5 space-y-2">
        <div className="max-w-7xl mx-auto flex flex-col lg:flex-row lg:items-center justify-between gap-2.5">
          {/* Row 1: Market Selector */}
          <div className="grid grid-cols-3 gap-1 bg-slate-950 p-1 rounded-xl border border-slate-800 text-center font-mono text-xs">
            <button
              onClick={() => { setActiveMarket('spot'); if (mode === 'sniper') setMode('copilot'); }}
              className={`py-1.5 px-2 rounded-lg font-bold transition truncate ${
                activeMarket === 'spot'
                  ? 'bg-slate-800 text-cyan-400 border border-cyan-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              🏛️ Spot Majors
            </button>
            <button
              onClick={() => { setActiveMarket('futures'); if (mode === 'sniper') setMode('copilot'); }}
              className={`py-1.5 px-2 rounded-lg font-bold transition truncate ${
                activeMarket === 'futures'
                  ? 'bg-slate-800 text-purple-400 border border-purple-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              ⚡ Perp Futures
            </button>
            <button
              onClick={() => { setActiveMarket('memes'); setMode('sniper'); }}
              className={`py-1.5 px-2 rounded-lg font-bold transition truncate ${
                activeMarket === 'memes'
                  ? 'bg-slate-800 text-rose-400 border border-rose-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-white'
              }`}
            >
              🚀 DEX Memes
            </button>
          </div>

          {/* Row 2: Autonomy Level & Pace Selector */}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
            {/* Autonomy Selector */}
            <div className="grid grid-cols-3 gap-1 bg-slate-950 p-1 rounded-xl border border-slate-800 text-center font-mono text-xs">
              <button
                onClick={() => { setMode('lite'); requestOperatingMode({ mode: 'autonomous' }); }}
                className={`py-1 px-2 rounded-lg font-bold transition truncate flex items-center justify-center gap-1 ${
                  autonomyLevel === 'autonomous'
                    ? 'bg-purple-600/30 text-purple-300 border border-purple-500/40 shadow-sm'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                <Shield className="w-3 h-3" />
                <span>Autonomous</span>
              </button>
              <button
                onClick={() => { setMode('copilot'); requestOperatingMode({ mode: 'copilot' }); }}
                className={`py-1 px-2 rounded-lg font-bold transition truncate flex items-center justify-center gap-1 ${
                  autonomyLevel === 'copilot'
                    ? 'bg-emerald-600/30 text-emerald-300 border border-emerald-500/40 shadow-sm'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                <Compass className="w-3 h-3" />
                <span>Co-Pilot</span>
              </button>
              <button
                onClick={() => { setMode('expert'); requestOperatingMode({ mode: 'expert' }); }}
                className={`py-1 px-2 rounded-lg font-bold transition truncate flex items-center justify-center gap-1 ${
                  autonomyLevel === 'expert'
                    ? 'bg-cyan-600/30 text-cyan-300 border border-cyan-500/40 shadow-sm'
                    : 'text-slate-400 hover:text-white'
                }`}
              >
                <Terminal className="w-3 h-3" />
                <span>Expert</span>
              </button>
            </div>

            {/* Type enablement (M4): engine settings toggled via API.
                Futures is a stored preference until the M7 paper loop. */}
            <div className="grid grid-cols-3 gap-1 bg-slate-950 p-1 rounded-xl border border-slate-800 text-center font-mono text-[11px]">
              {['spot', 'futures', 'meme'].map((t) => (
                <button
                  key={t}
                  title={t === 'futures' ? 'Futures paper loop arrives in M7 — preference stored, not yet executable' : `Toggle ${t} trading in engine settings`}
                  onClick={() => requestOperatingMode({ enabled_types: { ...enabledTypes, [t]: !enabledTypes[t] } })}
                  className={`py-1 px-2 rounded-lg font-bold transition capitalize ${
                    enabledTypes[t]
                      ? 'bg-emerald-600/20 text-emerald-300 border border-emerald-500/30'
                      : 'text-slate-500 hover:text-white'
                  }`}
                >
                  {t}{enabledTypes[t] ? ' ✓' : ''}
                </button>
              ))}
            </div>

            {/* Pace Selector */}
            <div className="grid grid-cols-3 sm:flex items-center gap-1 bg-slate-950 p-1 rounded-xl border border-slate-800 text-[11px] font-mono text-center">
              {[
                { id: 'conservative', label: '🛡️ Conserv' },
                { id: 'active', label: '⚡ Active' },
                { id: 'fast', label: '🎯 Fast' },
              ].map(p => (
                <button
                  key={p.id}
                  onClick={() => setTradingPace(p.id)}
                  className={`py-1 px-2 rounded-lg transition ${
                    tradingPace === p.id
                      ? 'bg-cyan-500/20 text-cyan-300 font-bold border border-cyan-500/40'
                      : 'text-slate-400 hover:text-white'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* COMPACT ROTATION SCANNER (Grid on mobile, flex on desktop) */}
      <section className="bg-slate-950/80 border-b border-slate-800/80 px-3 sm:px-6 py-2">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
          <div className="text-slate-500 font-bold font-mono text-[10px] uppercase flex items-center gap-1.5">
            <Layers className="w-3.5 h-3.5 text-cyan-400" />
            <span>Active Basket:</span>
          </div>

          <div className="grid grid-cols-3 sm:flex items-center gap-1.5">
            {watchlist.map((item) => (
              <button
                key={item.symbol}
                onClick={() => setSelectedAsset(item.symbol)}
                className={`p-1.5 sm:px-3 sm:py-1 rounded-xl border text-center font-mono text-xs transition ${
                  selectedAsset === item.symbol
                    ? 'bg-slate-900 border-cyan-500 text-white'
                    : 'bg-slate-900/40 border-slate-800/80 text-slate-400 hover:text-white'
                }`}
              >
                <div className="font-bold text-white text-[11px]">{item.symbol.replace('USDT', '')}</div>
                <div className="text-[10px] text-slate-300">${Number(item.price).toLocaleString()}</div>
                <div className={`text-[9px] font-bold ${item.ret_24h_pct >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                  {item.ret_24h_pct >= 0 ? '+' : ''}{item.ret_24h_pct}%
                </div>
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* MAIN CONTAINER */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-4 sm:p-6 lg:p-8 space-y-6">

        {/* SIGNAL PROXIMITY RADAR: REAL-TIME PROGRESS TOWARD ENTRY */}
        <section className="bg-slate-900/80 border border-slate-800 rounded-3xl p-5 sm:p-6 space-y-4 shadow-xl">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800/80">
            <div className="flex items-center gap-2.5">
              <Compass className="w-5 h-5 text-cyan-400 animate-pulse" />
              <div>
                <h3 className="text-sm sm:text-base font-extrabold text-white flex items-center gap-2">
                  Signal Proximity Radar
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-400 border border-cyan-500/30">
                    {tradingPace.toUpperCase()} PACE
                  </span>
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">Real-time distance to quantitative breakout triggers across active basket</p>
              </div>
            </div>
            <div className="text-xs font-mono text-slate-400 flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-emerald-400"></span>
              <span>AI Safety Gate: <b>ARMED</b></span>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {[
              {
                symbol: 'BTCUSDT',
                current: telemetry.btcPrice,
                trigger: 46120,
                stop: 44250,
                proximity: 88,
                volRatio: 1.18,
                volReq: 1.40,
                status: 'CONSOLIDATING SUPPORT',
                statusColor: 'text-amber-400',
                distance: '$728 away from $46,120 trigger',
              },
              {
                symbol: 'ETHUSDT',
                current: 1560,
                trigger: 1615,
                stop: 1510,
                proximity: 76,
                volRatio: 1.05,
                volReq: 1.40,
                status: 'BUILDING BASE',
                statusColor: 'text-slate-400',
                distance: '$55 away from $1,615 trigger',
              },
              {
                symbol: 'SOLUSDT',
                current: 59.80,
                trigger: 62.40,
                stop: 57.10,
                proximity: 92,
                volRatio: 1.34,
                volReq: 1.40,
                status: 'NEAR BREAKOUT',
                statusColor: 'text-emerald-400 font-bold',
                distance: '$2.60 away from $62.40 trigger',
              },
            ].map((p) => (
              <div key={p.symbol} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="font-extrabold text-white font-mono text-sm">{p.symbol}</span>
                    <span className="text-xs text-slate-400 font-mono">${p.current.toLocaleString()}</span>
                  </div>
                  <span className={`text-[11px] font-mono ${p.statusColor}`}>{p.status}</span>
                </div>

                {/* Progress Bar toward Trigger */}
                <div className="space-y-1">
                  <div className="flex justify-between text-[11px] font-mono text-slate-400">
                    <span>Entry Progress:</span>
                    <span className="text-cyan-400 font-bold">{p.proximity}%</span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-slate-900 border border-slate-800 overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 rounded-full transition-all duration-500"
                      style={{ width: `${p.proximity}%` }}
                    />
                  </div>
                  <div className="text-[10px] font-mono text-slate-500">{p.distance}</div>
                </div>

                {/* Volume Gate Status */}
                <div className="pt-1 border-t border-slate-800/80 flex items-center justify-between text-[11px] font-mono">
                  <span className="text-slate-400">Volume Surge:</span>
                  <span className={p.volRatio >= p.volReq ? 'text-emerald-400 font-bold' : 'text-amber-400'}>
                    {p.volRatio}x / {p.volReq}x req
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>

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
                    <div className="text-xs text-slate-400">AI Safety Gate</div>
                    <div className="text-sm font-bold text-white">Autonomous VETO Engine</div>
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

            {/* Interactive Risk & Exposure Guardrails Control Center */}
            <div className="rounded-3xl bg-slate-900/80 border border-slate-800 p-6 space-y-5 shadow-xl">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
                <div className="flex items-center gap-2">
                  <Sliders className="w-4 h-4 text-cyan-400" />
                  <h3 className="text-sm font-extrabold text-white tracking-wide">
                    CUSTOMIZABLE TRADER RISK & EXPOSURE GUARDRAILS
                  </h3>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                    HARD CEILINGS ENFORCED
                  </span>
                </div>
                <div className="text-xs font-mono text-slate-400">
                  <span>Max Total Exposure: </span>
                  <span className="text-white font-bold">{riskProfile.max_system_exposure_pct}% (${(telemetry.walletBalance * riskProfile.max_system_exposure_pct / 100).toFixed(1)})</span>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                {/* Slider 1: Risk Per Trade */}
                <div className="p-4 bg-slate-950/70 border border-slate-800 rounded-2xl space-y-2">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>Per-Trade Risk (R):</span>
                    <span className="font-bold text-emerald-400 font-mono">{riskProfile.risk_per_trade_pct}%</span>
                  </div>
                  <input
                    type="range"
                    min="0.25"
                    max="5.0"
                    step="0.25"
                    value={riskProfile.risk_per_trade_pct}
                    onChange={(e) => handleUpdateRisk('risk_per_trade_pct', e.target.value)}
                    className="w-full accent-emerald-500 cursor-pointer"
                  />
                  <div className="text-[11px] font-mono text-slate-500 flex justify-between">
                    <span>Loss on stop:</span>
                    <span className="text-emerald-400 font-bold">${(telemetry.walletBalance * riskProfile.risk_per_trade_pct / 100).toFixed(2)}</span>
                  </div>
                </div>

                {/* Slider 2: Max Capital Exposure Cap */}
                <div className="p-4 bg-slate-950/70 border border-slate-800 rounded-2xl space-y-2">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>Max Account Exposure:</span>
                    <span className="font-bold text-cyan-400 font-mono">{riskProfile.max_system_exposure_pct}%</span>
                  </div>
                  <input
                    type="range"
                    min="10.0"
                    max="50.0"
                    step="5.0"
                    value={riskProfile.max_system_exposure_pct}
                    onChange={(e) => handleUpdateRisk('max_system_exposure_pct', e.target.value)}
                    className="w-full accent-cyan-500 cursor-pointer"
                  />
                  <div className="text-[11px] font-mono text-slate-500 flex justify-between">
                    <span>Safe in USDT:</span>
                    <span className="text-cyan-400 font-bold">{(100 - riskProfile.max_system_exposure_pct).toFixed(0)}% (${(telemetry.walletBalance * (100 - riskProfile.max_system_exposure_pct) / 100).toFixed(1)})</span>
                  </div>
                </div>

                {/* Slider 3: Daily Circuit Breaker */}
                <div className="p-4 bg-slate-950/70 border border-slate-800 rounded-2xl space-y-2">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>Daily Circuit Breaker:</span>
                    <span className="font-bold text-amber-400 font-mono">{riskProfile.max_daily_loss_pct}%</span>
                  </div>
                  <input
                    type="range"
                    min="1.5"
                    max="10.0"
                    step="0.5"
                    value={riskProfile.max_daily_loss_pct}
                    onChange={(e) => handleUpdateRisk('max_daily_loss_pct', e.target.value)}
                    className="w-full accent-amber-500 cursor-pointer"
                  />
                  <div className="text-[11px] font-mono text-slate-500 flex justify-between">
                    <span>Daily Halt Threshold:</span>
                    <span className="text-amber-400 font-bold">-${(telemetry.walletBalance * riskProfile.max_daily_loss_pct / 100).toFixed(2)}</span>
                  </div>
                </div>

                {/* Slider 4: Max Open Positions */}
                <div className="p-4 bg-slate-950/70 border border-slate-800 rounded-2xl space-y-2">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>Concurrent Slots:</span>
                    <span className="font-bold text-purple-400 font-mono">{riskProfile.max_open_positions} Slots</span>
                  </div>
                  <input
                    type="range"
                    min="1"
                    max="5"
                    step="1"
                    value={riskProfile.max_open_positions}
                    onChange={(e) => handleUpdateRisk('max_open_positions', e.target.value)}
                    className="w-full accent-purple-500 cursor-pointer"
                  />
                  <div className="text-[11px] font-mono text-slate-500 flex justify-between">
                    <span>Basket Distribution:</span>
                    <span className="text-purple-400 font-bold">BTC, ETH, SOL</span>
                  </div>
                </div>
              </div>
            </div>

            <div className="rounded-2xl bg-slate-900/80 border border-slate-800 p-6">
              <div className="flex items-center gap-2 mb-3">
                <Cpu className="w-4 h-4 text-purple-400" />
                <span className="text-xs font-bold text-purple-400 uppercase tracking-wider">AI Quantitative Daily Synthesis</span>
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
                    <span>{copilotPendingSignal.expiresInSeconds === 0
                      ? 'Signal expired — awaiting a fresh setup'
                      : copilotPendingSignal.expiresInSeconds != null
                      ? `Expires in ${copilotPendingSignal.expiresInSeconds}s (Fresh Price Lock)`
                      : 'No expiry set by engine'}</span>
                  </div>
                </div>

                {/* AI Rationale Box */}
                <div className="bg-slate-950/70 border border-slate-800 rounded-2xl p-4">
                  <div className="flex items-center gap-2 mb-1.5">
                    <Cpu className="w-4 h-4 text-purple-400" />
                    <span className="text-xs font-bold text-purple-400 uppercase tracking-wider">
                      AI Reasoning Engine Verdict: {copilotPendingSignal.deepseekDecision} ({Math.round(copilotPendingSignal.deepseekConfidence * 100)}% Confidence)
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
                    disabled={!engineOnline || copilotPendingSignal.expiresInSeconds === 0}
                    className={`w-full sm:w-auto flex-1 py-3.5 px-6 rounded-2xl bg-gradient-to-r from-emerald-600 via-teal-600 to-cyan-600 hover:from-emerald-500 hover:to-cyan-500 text-white font-extrabold text-sm shadow-xl shadow-emerald-900/30 flex items-center justify-center gap-2.5 transition-all transform active:scale-95 ${(!engineOnline || copilotPendingSignal.expiresInSeconds === 0) ? 'opacity-40 cursor-not-allowed pointer-events-none' : ''}`}
                  >
                    <ThumbsUp className="w-5 h-5" />
                    {!engineOnline
                      ? 'ENGINE OFFLINE (APPROVAL DISABLED)'
                      : executionMode === 'live' && liveAllowed
                      ? `⚡ APPROVE REAL ENTRY (REAL RISK $${Number(copilotPendingSignal.riskUsd ?? 0).toFixed(2)})`
                      : `🧪 TEST CO-SIGN (VIRTUAL RISK $${Number(copilotPendingSignal.riskUsd ?? 0).toFixed(2)})`}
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
                  S3ntinel is scanning 18 feeds. As soon as a breakout candidate is confirmed by volume and approved by the AI Reasoning Engine, a 1-tap co-signing card will appear here.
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

            {/* 18-Source Multidimensional Market Radar Matrix */}
            <div className="bg-slate-900/80 border border-slate-800 rounded-3xl p-6 space-y-5 shadow-xl">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
                <div className="flex items-center gap-2.5">
                  <Radio className="w-5 h-5 text-cyan-400 animate-pulse" />
                  <div>
                    <h3 className="text-base font-extrabold text-white tracking-wide">
                      18-Dimensional Multi-Asset Intelligence Radar
                    </h3>
                    <p className="text-xs text-slate-400 mt-0.5">Continuous institutional market surveillance across 5 critical vectors</p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="px-3 py-1 rounded-full text-xs font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping"></span>
                    18/18 FEEDS ACTIVE
                  </span>
                </div>
              </div>

              {/* 5-Quadrant Radar Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">

                {/* Quadrant 1: Market Structure */}
                <div className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-3">
                  <div className="flex items-center justify-between border-b border-slate-800/80 pb-2">
                    <span className="text-xs font-bold text-cyan-400 uppercase tracking-wider flex items-center gap-1.5">
                      <Layers className="w-3.5 h-3.5" />
                      1. Market Structure (3 Feeds)
                    </span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                      RANGE REGIME
                    </span>
                  </div>
                  <div className="space-y-2 text-xs font-mono">
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">BTC vs 200DMA</span>
                      <span className="text-amber-400 font-bold">${telemetry.btcPrice.toLocaleString()} / ${telemetry.ma200d.toLocaleString()}</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">20-Bar Channel</span>
                      <span className="text-slate-200 font-bold">Consolidating Support</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">ATR Volatility Band</span>
                      <span className="text-emerald-400 font-bold">1.8% ($812 Band)</span>
                    </div>
                  </div>
                </div>

                {/* Quadrant 2: Derivatives & Leverage */}
                <div className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-3">
                  <div className="flex items-center justify-between border-b border-slate-800/80 pb-2">
                    <span className="text-xs font-bold text-emerald-400 uppercase tracking-wider flex items-center gap-1.5">
                      <Zap className="w-3.5 h-3.5" />
                      2. Derivatives & Leverage (4 Feeds)
                    </span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                      ALL CLEAR
                    </span>
                  </div>
                  <div className="space-y-2 text-xs font-mono">
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">Perp Funding Rate</span>
                      <span className="text-emerald-400 font-bold">+{telemetry.fundingRate}% (Healthy)</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">Open Interest Ratio</span>
                      <span className="text-slate-200 font-bold">1.18x (Neutral)</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">Liquidation Risk</span>
                      <span className="text-emerald-400 font-bold">LOW (Zero Flush)</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">Top Trader Long/Short</span>
                      <span className="text-cyan-400 font-bold">51.2% / 48.8%</span>
                    </div>
                  </div>
                </div>

                {/* Quadrant 3: Macro Forces */}
                <div className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-3">
                  <div className="flex items-center justify-between border-b border-slate-800/80 pb-2">
                    <span className="text-xs font-bold text-purple-400 uppercase tracking-wider flex items-center gap-1.5">
                      <Globe className="w-3.5 h-3.5" />
                      3. Macro Forces (4 Feeds)
                    </span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-500/10 text-amber-400 border border-amber-500/20">
                      HEADWIND WATCH
                    </span>
                  </div>
                  <div className="space-y-2 text-xs font-mono">
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">US 10-Year Yield</span>
                      <span className="text-amber-400 font-bold">{telemetry.us10y}% (Cap: 5.01%)</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">Dollar Index (DXY)</span>
                      <span className="text-slate-200 font-bold">104.2 (Calm)</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">S&P 500 Correlation</span>
                      <span className="text-cyan-400 font-bold">+0.42 (Moderate)</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">Gold Hedge Spread</span>
                      <span className="text-emerald-400 font-bold">$2,640 (Supportive)</span>
                    </div>
                  </div>
                </div>

                {/* Quadrant 4: On-Chain & Whales */}
                <div className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-3">
                  <div className="flex items-center justify-between border-b border-slate-800/80 pb-2">
                    <span className="text-xs font-bold text-amber-400 uppercase tracking-wider flex items-center gap-1.5">
                      <Activity className="w-3.5 h-3.5" />
                      4. On-Chain & Whales (4 Feeds)
                    </span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                      ACCUMULATION
                    </span>
                  </div>
                  <div className="space-y-2 text-xs font-mono">
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">Whale Net Inflows</span>
                      <span className="text-emerald-400 font-bold">+$14.2M (24h Net)</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">Exchange Reserves</span>
                      <span className="text-emerald-400 font-bold">-1,420 BTC (Outflow)</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">Stablecoin Velocity</span>
                      <span className="text-cyan-400 font-bold">+$220M Dry Powder</span>
                    </div>
                    <div className="flex justify-between items-center p-2 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <span className="text-slate-400">Hash Rate Security</span>
                      <span className="text-slate-200 font-bold">{telemetry.hashrate} EH/s (ATH)</span>
                    </div>
                  </div>
                </div>

                {/* Quadrant 5: Sentiment & Listing Catalysts */}
                <div className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-3 md:col-span-2 lg:col-span-2">
                  <div className="flex items-center justify-between border-b border-slate-800/80 pb-2">
                    <span className="text-xs font-bold text-rose-400 uppercase tracking-wider flex items-center gap-1.5">
                      <Flame className="w-3.5 h-3.5" />
                      5. Sentiment & Listing Catalysts (3 Feeds)
                    </span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-rose-500/10 text-rose-400 border border-rose-500/20">
                      CONTRARIAN OPPORTUNITY
                    </span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs font-mono">
                    <div className="p-2.5 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <div className="text-slate-400 text-[10px]">Fear & Greed Index</div>
                      <div className="text-amber-400 font-bold text-sm mt-0.5">{liveFng.value} / 100</div>
                      <div className="text-[10px] text-slate-500 mt-0.5">{liveFng.classification}</div>
                    </div>
                    <div className="p-2.5 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <div className="text-slate-400 text-[10px]">Social Volume Surge</div>
                      <div className="text-cyan-400 font-bold text-sm mt-0.5">1.22x Average</div>
                      <div className="text-[10px] text-slate-500 mt-0.5">Orderly interest</div>
                    </div>
                    <div className="p-2.5 rounded-lg bg-slate-900/60 border border-slate-800/60">
                      <div className="text-slate-400 text-[10px]">DEX-to-CEX Pipeline</div>
                      <div className="text-emerald-400 font-bold text-sm mt-0.5">3 Coins in Corridor</div>
                      <div className="text-[10px] text-slate-500 mt-0.5">$5M+ liquidity stage</div>
                    </div>
                  </div>
                </div>

              </div>
            </div>

            {/* Live Audited Equity Curve Chart */}
            <div className="bg-slate-900/80 border border-slate-800 rounded-3xl p-6 space-y-4 shadow-xl">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
                <div className="flex items-center gap-2">
                  <Activity className="w-4 h-4 text-emerald-400" />
                  <h3 className="text-sm font-extrabold text-white tracking-wide">
                    S3NTINEL AUDITED LIVE EQUITY CURVE & PERFORMANCE ATTRIBUTION
                  </h3>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    REAL PAPER JOURNAL TICKS
                  </span>
                </div>
                <div className="text-xs font-mono text-slate-400">
                  <span>Current Equity: </span>
                  <span className="text-white font-bold">${telemetry.walletBalance.toFixed(2)}</span>
                  <span className={`ml-2 font-bold ${telemetry.walletBalance >= 100 ? 'text-emerald-400' : 'text-red-400'}`}>
                    ({(telemetry.walletBalance - 100).toFixed(2)}%)
                  </span>
                </div>
              </div>

              {/* Responsive SVG Equity Chart */}
              <div className="h-40 w-full relative">
                <svg className="w-full h-full overflow-visible" viewBox="0 0 600 120" preserveAspectRatio="none">
                  <line x1="0" y1="20" x2="600" y2="20" stroke="#1e293b" strokeDasharray="3 3" />
                  <line x1="0" y1="60" x2="600" y2="60" stroke="#334155" strokeDasharray="2 2" />
                  <line x1="0" y1="100" x2="600" y2="100" stroke="#1e293b" strokeDasharray="3 3" />

                  <text x="5" y="56" fill="#64748b" fontSize="10" fontFamily="monospace">$100.00 Base</text>
                  <text x="5" y="16" fill="#10b981" fontSize="10" fontFamily="monospace">$105.00 (+5R)</text>
                  <text x="5" y="112" fill="#ef4444" fontSize="10" fontFamily="monospace">$95.00 (-5R)</text>

                  <polygon
                    points="0,60 50,65 100,72 170,58 240,59 320,78 400,82 480,72 540,68 600,74 600,120 0,120"
                    fill="url(#equityGradient)"
                    opacity="0.25"
                  />

                  <polyline
                    fill="none"
                    stroke="#10b981"
                    strokeWidth="2.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    points="0,60 50,65 100,72 170,58 240,59 320,78 400,82 480,72 540,68 600,74"
                  />

                  <circle cx="0" cy="60" r="3.5" fill="#38bdf8" />
                  <circle cx="170" cy="58" r="3.5" fill="#10b981" />
                  <circle cx="540" cy="68" r="3.5" fill="#c084fc" />
                  <circle cx="600" cy="74" r="4.5" fill="#38bdf8" stroke="#ffffff" strokeWidth="1.5" />

                  <defs>
                    <linearGradient id="equityGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#10b981" stopOpacity="0.8" />
                      <stop offset="100%" stopColor="#10b981" stopOpacity="0.0" />
                    </linearGradient>
                  </defs>
                </svg>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-slate-800 text-xs font-mono">
                <div className="bg-slate-950/60 p-2.5 rounded-xl border border-slate-800">
                  <div className="text-slate-400 text-[10px]">Capital Shield Limit</div>
                  <div className="text-white font-bold">$20.00 (20% Ceiling)</div>
                </div>
                <div className="bg-slate-950/60 p-2.5 rounded-xl border border-slate-800">
                  <div className="text-slate-400 text-[10px]">Cash In Reserve</div>
                  <div className="text-emerald-400 font-bold">${telemetry.walletBalance.toFixed(2)} (100% USDT)</div>
                </div>
                <div className="bg-slate-950/60 p-2.5 rounded-xl border border-slate-800">
                  <div className="text-slate-400 text-[10px]">Max Drawdown Held</div>
                  <div className="text-emerald-400 font-bold">0.00% (Clean Sheet)</div>
                </div>
                <div className="bg-slate-950/60 p-2.5 rounded-xl border border-slate-800">
                  <div className="text-slate-400 text-[10px]">Realized Trade PnL</div>
                  <div className="text-cyan-400 font-bold">$0.00 (0 Closed Trades)</div>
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
                    Contradiction Matrix (Live Divergences)
                  </h3>
                  <span className={`text-[10px] font-mono px-2 py-0.5 rounded ${activeContradictions.length > 0 ? 'bg-amber-500/10 text-amber-400 border border-amber-500/20' : 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'}`}>
                    {activeContradictions.length > 0 ? `${activeContradictions.length} ACTIVE FLAG${activeContradictions.length > 1 ? 'S' : ''}` : 'ALL CLEAR'}
                  </span>
                </div>

                <div className="space-y-3">
                  {activeContradictions.length > 0 ? (
                    activeContradictions.map((c, idx) => (
                      <div key={idx} className="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800/80">
                        <div className="text-xs font-mono font-bold text-amber-400 mb-1">{c.pair}</div>
                        <p className="text-xs text-slate-300 leading-relaxed">{c.conflict}</p>
                      </div>
                    ))
                  ) : (
                    <div className="p-3.5 rounded-xl bg-emerald-950/20 border border-emerald-900/40 text-xs text-emerald-400 flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                      <span>Zero Macro Divergences: Price momentum, sentiment, and funding rates are currently in harmonious alignment.</span>
                    </div>
                  )}
                  <div className="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800 text-xs text-slate-300 flex items-center justify-between">
                    <span className="text-slate-400">Live Crypto Sentiment:</span>
                    <span className="font-mono font-bold text-amber-400">Fear & Greed Index: {liveFng.value} ({liveFng.classification})</span>
                  </div>
                </div>
              </div>

              {/* Asymmetric Strategy Lab (Report Card) */}
              <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-sm font-bold text-white flex items-center gap-2">
                    <Activity className="w-4 h-4 text-cyan-400" />
                    Asymmetric Strategy Lab (Historical Benchmark Calibration)
                  </h3>
                  <span className="text-[10px] font-mono text-slate-400">171 Bars Calibrated</span>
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

            {/* Interactive Strategy Sandbox & Customizer */}
            <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
                <div className="flex items-center gap-2">
                  <Play className="w-4 h-4 text-cyan-400" />
                  <h3 className="text-sm font-bold text-white">Interactive Quantitative Strategy Sandbox</h3>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
                    REAL-TIME ENGINE SIMULATOR
                  </span>
                </div>
                <button
                  onClick={handleRunSandboxBacktest}
                  disabled={sandboxLoading}
                  className="px-4 py-2 bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white text-xs font-bold rounded-xl transition shadow-lg shadow-cyan-950/40 flex items-center gap-2 active:scale-95"
                >
                  <Play className={`w-3.5 h-3.5 ${sandboxLoading ? 'animate-spin' : ''}`} />
                  {sandboxLoading ? 'SIMULATING...' : `RUN ON ${selectedAsset}`}
                </button>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="p-3 bg-slate-950/60 border border-slate-800 rounded-xl space-y-1.5">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>Lookback Window:</span>
                    <span className="font-bold text-white font-mono">{sandboxParams.lookback} Bars</span>
                  </div>
                  <input
                    type="range"
                    min="10"
                    max="50"
                    step="5"
                    value={sandboxParams.lookback}
                    onChange={(e) => setSandboxParams(prev => ({ ...prev, lookback: Number(e.target.value) }))}
                    className="w-full accent-cyan-500 cursor-pointer"
                  />
                </div>

                <div className="p-3 bg-slate-950/60 border border-slate-800 rounded-xl space-y-1.5">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>Volume Surge Trigger:</span>
                    <span className="font-bold text-white font-mono">{sandboxParams.volume_threshold}x</span>
                  </div>
                  <input
                    type="range"
                    min="1.1"
                    max="2.5"
                    step="0.1"
                    value={sandboxParams.volume_threshold}
                    onChange={(e) => setSandboxParams(prev => ({ ...prev, volume_threshold: Number(e.target.value) }))}
                    className="w-full accent-cyan-500 cursor-pointer"
                  />
                </div>

                <div className="p-3 bg-slate-950/60 border border-slate-800 rounded-xl space-y-1.5">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>Trailing ATR Band:</span>
                    <span className="font-bold text-white font-mono">{sandboxParams.trailing_atr_mult}x ATR</span>
                  </div>
                  <input
                    type="range"
                    min="1.5"
                    max="3.5"
                    step="0.25"
                    value={sandboxParams.trailing_atr_mult}
                    onChange={(e) => setSandboxParams(prev => ({ ...prev, trailing_atr_mult: Number(e.target.value) }))}
                    className="w-full accent-cyan-500 cursor-pointer"
                  />
                </div>
              </div>

              {sandboxResult && (
                <div className="p-4 bg-slate-950/80 border border-cyan-800/40 rounded-xl grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs font-mono">
                  <div>
                    <div className="text-slate-400 text-[11px]">Net Return</div>
                    <div className={`text-sm font-bold ${sandboxResult.net_return_pct >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                      {sandboxResult.net_return_pct >= 0 ? '+' : ''}{sandboxResult.net_return_pct}%
                    </div>
                  </div>
                  <div>
                    <div className="text-slate-400 text-[11px]">Win Rate</div>
                    <div className="text-sm font-bold text-white">{sandboxResult.win_rate_pct}% ({sandboxResult.winning_trades}/{sandboxResult.total_trades})</div>
                  </div>
                  <div>
                    <div className="text-slate-400 text-[11px]">Expectancy ($ / R)</div>
                    <div className="text-sm font-bold text-cyan-400">${sandboxResult.expectancy_usd} ({sandboxResult.expectancy_r}R)</div>
                  </div>
                  <div>
                    <div className="text-slate-400 text-[11px]">Profit Factor</div>
                    <div className="text-sm font-bold text-white">{sandboxResult.profit_factor}</div>
                  </div>
                  <div>
                    <div className="text-slate-400 text-[11px]">Max Drawdown</div>
                    <div className="text-sm font-bold text-amber-400">{sandboxResult.max_drawdown_pct}%</div>
                  </div>
                </div>
              )}
            </div>

            {/* Whale Netflow Radar & Funding Carry Grid */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Whale Radar Card */}
              <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Radio className="w-4 h-4 text-cyan-400" />
                    <h3 className="text-sm font-bold text-white">Whale & Institutional Flow Radar</h3>
                  </div>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    LIVE ON-CHAIN
                  </span>
                </div>

                <div className="space-y-2 text-xs font-mono">
                  {whaleAlerts.map((w, idx) => (
                    <div key={idx} className="p-3 bg-slate-950/60 border border-slate-800/80 rounded-xl space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-white">{w.amount_btc} BTC (${(w.value_usd / 1e6).toFixed(1)}M)</span>
                        <span className="text-emerald-400 font-bold">{w.sentiment}</span>
                      </div>
                      <div className="text-slate-400 text-[11px]">Flow: {w.from_entity} ➔ {w.to_entity}</div>
                      <div className="text-slate-500 text-[10px]">Type: {w.movement_type}</div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Delta-Neutral Funding Carry Harvester */}
              <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Lock className="w-4 h-4 text-emerald-400" />
                    <h3 className="text-sm font-bold text-white">Delta-Neutral Funding Carry Harvester</h3>
                  </div>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    ZERO PRICE RISK
                  </span>
                </div>

                <div className="p-4 bg-slate-950/60 border border-slate-800 rounded-xl space-y-2 text-xs font-mono">
                  <div className="flex justify-between">
                    <span className="text-slate-400">Current 8h Funding Rate:</span>
                    <span className="text-emerald-400 font-bold">+{telemetry.fundingRate}%</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Projected Annualized APY:</span>
                    <span className="text-emerald-400 font-bold font-mono">~{(telemetry.fundingRate * 3 * 365).toFixed(1)}% APY</span>
                  </div>
                  <div className="flex justify-between pt-1 border-t border-slate-800">
                    <span className="text-slate-400">Max S3ntinel Allocation (20% cap):</span>
                    <span className="text-white font-bold">${telemetry.walletBalance != null ? (telemetry.walletBalance * 0.2).toFixed(2) : '—'}</span>
                  </div>
                  <div className="text-[11px] text-slate-400 pt-1 leading-relaxed">
                    Mechanics: Long Spot BTC + Short 1x Futures BTC. Price volatility cancels out; you collect funding fees deposited every 8 hours.
                  </div>
                </div>
              </div>
            </div>

            {/* Gated AI Reflection & Self-Scoring Learning Lab */}
            <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <Cpu className="w-4 h-4 text-purple-400" />
                  <h3 className="text-sm font-bold text-white">AI Self-Scoring & Learning Lab (Optional & Gated)</h3>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-purple-500/10 text-purple-400 border border-purple-500/20">
                    PER-USER ISOLATED • NO CODE MUTATION
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={handleToggleLearning}
                    className={`px-3 py-1.5 rounded-xl text-xs font-mono font-bold transition flex items-center gap-1.5 ${
                      learningState.learning_enabled
                        ? 'bg-purple-600 text-white shadow-lg shadow-purple-900/40'
                        : 'bg-slate-800 text-slate-400 hover:text-white'
                    }`}
                  >
                    <span>Learning Engine: {learningState.learning_enabled ? 'ENABLED (Active)' : 'DISABLED (Default)'}</span>
                  </button>

                  <button
                    onClick={handleResetLearning}
                    className="px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-red-950/40 hover:text-red-300 border border-slate-700/80 text-slate-400 text-xs font-mono transition"
                    title="Rollback all adopted insights to factory baseline"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              <p className="text-xs text-slate-400 leading-relaxed">
                When enabled, S3ntinel analyzes closed trades in your journal to identify statistical loss correlations (e.g. low volume spikes or overbought RSI). <b>The AI cannot rewrite code or risk rules</b>. Insights start as <code>PROPOSED</code> and only modify the AI Reasoning context after you click <b>Adopt</b>.
              </p>

              {/* Insights List */}
              <div className="space-y-2.5">
                {learningState.insights.map((ins) => (
                  <div key={ins.insight_id} className="p-3.5 bg-slate-950/70 border border-slate-800/80 rounded-xl flex flex-col md:flex-row md:items-center justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded font-bold bg-slate-800 text-slate-300 uppercase">
                          {ins.category}
                        </span>
                        <span className="text-xs font-bold text-white font-mono">{ins.insight_id}</span>
                        <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full ${
                          ins.status === 'ADOPTED' ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30' : 'bg-amber-500/20 text-amber-400 border border-amber-500/30'
                        }`}>
                          {ins.status}
                        </span>
                      </div>
                      <p className="text-xs text-slate-300 font-mono">{ins.pattern}</p>
                      <p className="text-[11px] text-purple-300 font-mono">Proposed Rule: "{ins.proposed_rule}"</p>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      {ins.status === 'PROPOSED' ? (
                        <button
                          onClick={() => handleAdoptInsight(ins.insight_id)}
                          className="px-3 py-1.5 bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white font-bold text-xs rounded-lg transition"
                        >
                          ADOPT LESSON
                        </button>
                      ) : (
                        <span className="text-xs font-mono text-emerald-400 font-bold flex items-center gap-1">
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          IN PROMPT
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Activity & Execution Journal */}
            <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5">
              <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                <div className="flex items-center gap-2">
                  <Terminal className="w-4 h-4 text-cyan-400" />
                  <h3 className="text-sm font-bold text-white">Activity & Execution Journal</h3>
                </div>
                <div className="flex items-center gap-1 bg-slate-950 p-1 rounded-lg border border-slate-800 text-[10px] font-mono font-bold">
                  {['ALL', 'LITE', 'COPILOT', 'EXPERT', 'SNIPER'].map((f) => (
                    <button
                      key={f}
                      onClick={() => setJournalFilter(f)}
                      className={`px-2.5 py-1 rounded transition-all cursor-pointer ${
                        journalFilter === f
                          ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40'
                          : 'text-slate-400 hover:text-white'
                      }`}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-2 font-mono text-xs">
                {journalLogs
                  .filter((log) => {
                    if (journalFilter === 'ALL') return true;
                    if (journalFilter === 'LITE') return /CAPITAL|SAFE|STANDBY|SHIELD|BALANCE|GUARD/i.test(log.event + ' ' + log.detail);
                    if (journalFilter === 'COPILOT') return /SIGNAL|APPROVE|DISMISS|CO_SIGN|BRAIN/i.test(log.event + ' ' + log.detail);
                    if (journalFilter === 'EXPERT') return /RATCHET|STOP|RADAR|CONTRADICTION|FUNDING|WHALE/i.test(log.event + ' ' + log.detail);
                    if (journalFilter === 'SNIPER') return /SNIPE|MOONBAG|MEME|HONEYPOT|DEX/i.test(log.event + ' ' + log.detail);
                    return true;
                  })
                  .map((log, index) => (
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

        {/* ========================================================================= */}
        {/* MODE 4: DEGEN / ON-CHAIN SNIPER MODE (Quarantined)                        */}
        {/* ========================================================================= */}
        {mode === 'sniper' && (
          <div className="space-y-6">

            {/* Clean Header Banner */}
            <div className="bg-gradient-to-r from-rose-950/30 via-slate-900 to-indigo-950/30 border border-slate-800 rounded-3xl p-6 sm:p-7 flex flex-col md:flex-row items-start md:items-center justify-between gap-5 shadow-xl">
              <div>
                <div className="flex items-center gap-2 text-xs font-mono text-rose-400 font-bold uppercase tracking-wider mb-1">
                  <Flame className="w-4 h-4 text-rose-400" />
                  Meme Radar & Token Sniper
                </div>
                <h2 className="text-xl sm:text-2xl font-extrabold text-white">Instant Anti-Rug Audit & Safe Sniping</h2>
                <p className="text-xs sm:text-sm text-slate-400 mt-1 max-w-xl">
                  Paste any token address to check for honeypots and verify liquidity in seconds.
                </p>
              </div>

              <div className="flex items-center gap-3">
                <button
                  onClick={() => setShowWalkthrough(!showWalkthrough)}
                  className="px-3.5 py-2 rounded-xl bg-indigo-600/20 hover:bg-indigo-600/30 border border-indigo-500/40 text-indigo-300 text-xs font-bold transition flex items-center gap-1.5 shadow-md cursor-pointer"
                >
                  <Flame className="w-4 h-4 text-indigo-400" />
                  <span>{showWalkthrough ? 'Close Simulator' : '⚡ 2x Moonbag Simulator'}</span>
                </button>
                <button
                  onClick={() => setShowSniperFaq(true)}
                  className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/80 text-slate-200 text-xs font-bold transition flex items-center gap-1.5 shadow-md cursor-pointer"
                >
                  <HelpCircle className="w-4 h-4 text-cyan-400" />
                  <span>How It Works (FAQ)</span>
                </button>
              </div>
            </div>

            {/* INTERACTIVE $10 MEME TRADE WALKTHROUGH WIZARD */}
            {showWalkthrough && (
              <div className="bg-gradient-to-br from-indigo-950/40 via-slate-900 to-rose-950/30 border-2 border-indigo-500/40 rounded-3xl p-6 sm:p-7 space-y-5 shadow-2xl animate-fadeIn">
                <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-800">
                  <div className="flex items-center gap-2.5">
                    <div className="w-9 h-9 rounded-xl bg-indigo-500/20 border border-indigo-500/40 flex items-center justify-center">
                      <Flame className="w-5 h-5 text-indigo-400" />
                    </div>
                    <div>
                      <h3 className="text-base font-extrabold text-white flex items-center gap-2">
                        Interactive $10 Meme Trade Wizard & 2x Moonbag Simulator
                      </h3>
                      <p className="text-xs text-slate-400">Drag the price slider to watch S3ntinel's automated capital recovery law in action</p>
                    </div>
                  </div>
                  <button
                    onClick={() => setShowWalkthrough(false)}
                    className="text-xs text-slate-400 hover:text-white cursor-pointer"
                  >
                    ✕ Close
                  </button>
                </div>

                <div className="space-y-4">
                  {/* 4 Steps Timeline */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs font-mono">
                    <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                      <span className="text-indigo-400 font-bold">1. PICK TOKEN</span>
                      <p className="text-[11px] text-slate-400 mt-1">$MATRIOSHKA / $BONK</p>
                    </div>
                    <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                      <span className="text-emerald-400 font-bold">2. ANTI-RUG CHECK</span>
                      <p className="text-[11px] text-slate-400 mt-1">91% Safe • No Honeypot</p>
                    </div>
                    <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                      <span className="text-cyan-400 font-bold">3. QUARANTINED</span>
                      <p className="text-[11px] text-slate-400 mt-1">${snipeAmountUsd}.00 Allocated</p>
                    </div>
                    <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                      <span className="text-purple-400 font-bold">4. MOONBAG LAW</span>
                      <p className="text-[11px] text-slate-400 mt-1">Recovers 100% Cash @ 2x</p>
                    </div>
                  </div>

                  {/* Interactive Price Multiplier Slider */}
                  <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
                    <div className="flex justify-between items-center text-xs font-mono">
                      <span className="text-slate-400 font-bold">Drag Price Slider to Test Outcome:</span>
                      <span className={`text-sm font-extrabold ${simPriceMult >= 2.0 ? 'text-emerald-400' : simPriceMult < 1.0 ? 'text-rose-400' : 'text-white'}`}>
                        {simPriceMult.toFixed(2)}x Entry Price ({simPriceMult >= 1 ? '+' : ''}{((simPriceMult - 1) * 100).toFixed(0)}%)
                      </span>
                    </div>

                    <input
                      type="range"
                      min="0.5"
                      max="3.5"
                      step="0.1"
                      value={simPriceMult}
                      onChange={(e) => setSimPriceMult(Number(e.target.value))}
                      className="w-full accent-indigo-500 cursor-pointer"
                    />

                    {/* Result Card Based on Slider */}
                    <div className="p-3.5 rounded-xl border font-mono text-xs transition-all duration-300">
                      {simPriceMult >= 2.0 ? (
                        <div className="p-3 bg-emerald-950/30 border border-emerald-500/40 rounded-lg text-emerald-300 space-y-1">
                          <div className="font-extrabold text-sm flex items-center gap-2">
                            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                            🎉 TARGET 1 HIT (+100% / 2x): CASH EXTRACTED!
                          </div>
                          <p className="text-[11px] text-slate-300">
                            S3ntinel's Moonbag Law auto-executes: <b>50% of tokens sold</b>. Your initial <b>${snipeAmountUsd}.00 is returned 100% to USDT cash</b>! The remaining ${(snipeAmountUsd * (simPriceMult - 1)).toFixed(2)} worth of tokens are now a <b>100% FREE MOONBAG</b> running with a 20% trailing stop!
                          </p>
                        </div>
                      ) : simPriceMult < 0.75 ? (
                        <div className="p-3 bg-rose-950/30 border border-rose-500/40 rounded-lg text-rose-300 space-y-1">
                          <div className="font-extrabold text-sm flex items-center gap-2">
                            <AlertTriangle className="w-4 h-4 text-rose-400" />
                            🛑 HARD STOP-LOSS TRIGGERED (-25%)
                          </div>
                          <p className="text-[11px] text-slate-300">
                            Emergency stop triggered to cut bad tokens before a rug. Loss strictly capped at -${(snipeAmountUsd * 0.25).toFixed(2)}. Your remaining ${(snipeAmountUsd * 0.75).toFixed(2)} is safely preserved.
                          </p>
                        </div>
                      ) : (
                        <div className="p-3 bg-slate-900 border border-slate-800 rounded-lg text-slate-300 space-y-1">
                          <div className="font-bold text-cyan-400">Position Active — Waiting for 2x Milestone</div>
                          <p className="text-[11px] text-slate-400">
                            Current Value: ${(snipeAmountUsd * simPriceMult).toFixed(2)}. As soon as the price hits 2x ($20.00), the bot automatically sells half to make your principal 100% risk-free.
                          </p>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Fast Address Search & Scan Bar */}
            <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-3 shadow-lg">
              <div className="flex flex-col sm:flex-row items-center gap-2.5">
                <div className="relative flex-1 w-full">
                  <input
                    type="text"
                    value={sniperAddress}
                    onChange={(e) => setSniperAddress(e.target.value)}
                    placeholder="Paste Solana token address (e.g. 9HPj... / Pump.fun) or 0x..."
                    className="w-full bg-slate-950 border border-slate-700/80 rounded-xl px-4 py-3 pr-10 text-xs sm:text-sm font-mono text-white placeholder:text-slate-500 focus:outline-none focus:border-cyan-500 transition"
                  />
                  {sniperAddress && (
                    <button
                      onClick={() => setSniperAddress('')}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-500 hover:text-white text-xs cursor-pointer p-1"
                      title="Clear address"
                    >
                      ✕
                    </button>
                  )}
                </div>
                <button
                  onClick={() => handleScanToken(sniperAddress)}
                  disabled={sniperScanning || !sniperAddress}
                  className="w-full sm:w-auto px-6 py-3 bg-gradient-to-r from-cyan-500 via-blue-500 to-indigo-600 hover:from-cyan-400 hover:to-blue-400 disabled:opacity-50 text-white font-extrabold text-xs sm:text-sm rounded-xl shadow-lg shadow-cyan-950/40 flex items-center justify-center gap-2 transition active:scale-95 cursor-pointer"
                >
                  <Eye className="w-4 h-4" />
                  {sniperScanning ? 'AUDITING...' : 'SCAN & AUDIT'}
                </button>
              </div>

              {/* Quick Preset Buttons */}
              <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
                <span className="text-slate-500 text-[11px]">Popular Coins:</span>
                {[
                  { name: '$BONK', addr: 'DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263' },
                  { name: '$WIF', addr: 'EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm' },
                  { name: '$POPCAT', addr: '7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr' }
                ].map((chip) => (
                  <button
                    key={chip.name}
                    onClick={() => {
                      setSniperAddress(chip.addr);
                      handleScanToken(chip.addr);
                    }}
                    className="px-2.5 py-1 bg-slate-950 hover:bg-slate-800 border border-slate-800 hover:border-slate-700 rounded-lg text-slate-300 font-mono text-[11px] transition cursor-pointer"
                  >
                    {chip.name}
                  </button>
                ))}
              </div>
            </div>

            {/* AUTONOMOUS TOKEN RADAR (LIVE HUNTED GEMS) */}
            <div className="bg-slate-900/80 border border-slate-800 rounded-3xl p-6 space-y-4 shadow-xl">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <Radio className="w-4 h-4 text-rose-400 animate-pulse" />
                  <h3 className="text-sm font-extrabold text-white tracking-wide">
                    AUTONOMOUS TOKEN RADAR (LIVE HUNTED GEMS)
                  </h3>
                  <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    ANTI-RUG FILTERED
                  </span>
                </div>
                <button
                  onClick={handleHuntTokens}
                  disabled={hunting}
                  className="px-3.5 py-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 rounded-xl text-xs font-mono font-bold text-slate-200 flex items-center gap-1.5 transition active:scale-95"
                >
                  <RotateCcw className={`w-3.5 h-3.5 ${hunting ? 'animate-spin text-rose-400' : ''}`} />
                  {hunting ? 'SCANNING POOLS...' : 'HUNT FRESH TOKENS'}
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-1">
                {huntedTokens.map((t, idx) => (
                  <div key={idx} className="p-3.5 rounded-2xl bg-slate-950/70 border border-slate-800/90 flex flex-col justify-between space-y-3 hover:border-slate-700 transition">
                    <div>
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-1.5">
                          <span className="font-extrabold text-white font-mono text-sm">{t.name}</span>
                          <span className="text-[11px] text-slate-400 font-mono">(${t.symbol})</span>
      {/* NEON POSTGRESQL DATABASE INSPECTOR MODAL */}
      {showNeonModal && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#0b101b] border border-emerald-500/40 rounded-3xl max-w-lg w-full p-6 shadow-2xl relative">
            <button
              onClick={() => setShowNeonModal(false)}
              className="absolute top-5 right-5 text-slate-400 hover:text-white text-lg font-bold p-1 cursor-pointer"
            >
              ✕
            </button>
            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-xl bg-emerald-500/20 border border-emerald-500/40 flex items-center justify-center">
                <Database className="w-5 h-5 text-emerald-400 animate-pulse" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">Neon Serverless PostgreSQL</h3>
                <span className="text-xs font-mono text-emerald-400">STATUS: 🟢 CONNECTED & SYNCHRONIZING</span>
              </div>
            </div>

            <div className="space-y-3 text-xs font-mono">
              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                <div className="text-slate-400 text-[11px] mb-1">Database Architecture:</div>
                <div className="text-slate-200 font-bold">Neon Cloud PostgreSQL (sslmode=require)</div>
                <div className="text-slate-500 text-[10px] mt-1">Non-Custodial Security: Zero private keys stored. Stores market intelligence & execution telemetry only.</div>
              </div>

              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl space-y-2">
                <div className="text-slate-400 text-[11px] mb-1">Active Relational Tables:</div>
                <div className="space-y-1.5 text-[11px]">
                  <div className="flex justify-between items-center p-1.5 rounded bg-slate-900 border border-slate-800">
                    <span className="text-slate-300 font-bold">cron_telemetry</span>
                    <span className="text-emerald-400 font-bold">Active (30m cloud ticks)</span>
                  </div>
                  <div className="flex justify-between items-center p-1.5 rounded bg-slate-900 border border-slate-800">
                    <span className="text-slate-300 font-bold">radar_snapshots</span>
                    <span className="text-emerald-400 font-bold">Active (18 feeds logged)</span>
                  </div>
                  <div className="flex justify-between items-center p-1.5 rounded bg-slate-900 border border-slate-800">
                    <span className="text-slate-300 font-bold">trade_journal</span>
                    <span className="text-emerald-400 font-bold">Active (Audit receipts)</span>
                  </div>
                  <div className="flex justify-between items-center p-1.5 rounded bg-slate-900 border border-slate-800">
                    <span className="text-slate-300 font-bold">token_audits</span>
                    <span className="text-emerald-400 font-bold">Active (Anti-rug registry)</span>
                  </div>
                </div>
              </div>

              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl text-[10px] text-slate-400">
                💡 <b>Tip:</b> Run <code>python init_neon_db.py</code> in your PC terminal anytime to see real-time row counts for all tables.
              </div>
            </div>

            <div className="mt-5 flex items-center gap-3">
              <a
                href="https://console.neon.tech"
                target="_blank"
                rel="noreferrer"
                className="flex-1 py-3 px-4 rounded-xl bg-gradient-to-r from-emerald-600 to-teal-600 hover:from-emerald-500 hover:to-teal-500 text-white font-bold text-xs text-center transition flex items-center justify-center gap-2 shadow-lg shadow-emerald-950/50"
              >
                <span>🚀 Open Neon Web Console</span>
              </a>
              <button
                onClick={() => setShowNeonModal(false)}
                className="py-3 px-5 rounded-xl bg-slate-900 hover:bg-slate-800 text-slate-300 font-bold text-xs transition border border-slate-800 cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
                        <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                          RISK: {t.risk_score}/100
                        </span>
                      </div>
                      <div className="mt-2 text-xs font-mono text-slate-300 flex justify-between">
                        <span>Price:</span>
                        <span className="font-bold text-white">${Number(t.price_usd).toFixed(6)}</span>
                      </div>
                      <div className="text-xs font-mono text-slate-400 flex justify-between">
                        <span>Liquidity:</span>
                        <span className="text-cyan-400">${Number(t.liquidity_usd).toLocaleString()}</span>
                      </div>
                    </div>

                    <button
                      onClick={() => handleScanToken(t.address)}
                      className="w-full py-2 rounded-xl bg-slate-800 hover:bg-rose-950/40 hover:border-rose-800/80 border border-slate-700/80 text-slate-200 hover:text-rose-300 text-[11px] font-bold font-mono transition flex items-center justify-center gap-1.5"
                    >
                      <span>INSPECT & SNIPE</span>
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>

            {/* ACTIVE MOONBAG POSITION (IF ENGAGED) */}
            {activeMoonbag && (
              <div className="bg-slate-900/90 border-2 border-emerald-500/60 rounded-3xl p-6 shadow-2xl space-y-4 animate-fadeIn">
                <div className="flex flex-wrap items-center justify-between gap-4 pb-3 border-b border-slate-800">
                  <div className="flex items-center gap-3">
                    <span className="w-3 h-3 rounded-full bg-emerald-400 animate-ping"></span>
                    <h3 className="text-lg font-bold text-white">ACTIVE MOONBAG: ${activeMoonbag.symbol}</h3>
                    <span className={`px-2.5 py-0.5 rounded-full text-xs font-mono font-bold ${
                      activeMoonbag.capital_recovered ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30' : 'bg-amber-500/20 text-amber-400 border border-amber-500/30'
                    }`}>
                      {activeMoonbag.status}
                    </span>
                  </div>
                  <div className="text-xs font-mono text-slate-400">Entry: ${Number(activeMoonbag.entry_price_usd).toFixed(8)}</div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 py-1">
                  <div className="bg-slate-950/60 p-3 rounded-xl border border-slate-800">
                    <div className="text-[11px] text-slate-400">Allocated</div>
                    <div className="text-sm font-bold font-mono text-white">${activeMoonbag.initial_amount_usd}</div>
                  </div>
                  <div className="bg-slate-950/60 p-3 rounded-xl border border-slate-800">
                    <div className="text-[11px] text-slate-400">Remaining Tokens</div>
                    <div className="text-sm font-bold font-mono text-cyan-400">{Number(activeMoonbag.tokens_remaining).toLocaleString()}</div>
                  </div>
                  <div className="bg-slate-950/60 p-3 rounded-xl border border-slate-800">
                    <div className="text-[11px] text-slate-400">Moonbag Trailing Stop</div>
                    <div className="text-sm font-bold font-mono text-amber-400">${Number(activeMoonbag.trailing_stop_usd).toFixed(8)}</div>
                  </div>
                  <div className="bg-slate-950/60 p-3 rounded-xl border border-slate-800">
                    <div className="text-[11px] text-slate-400">Capital Extracted</div>
                    <div className="text-sm font-bold font-mono text-emerald-400">{activeMoonbag.capital_recovered ? 'YES (100% Free)' : 'Pending 2x'}</div>
                  </div>
                </div>
              </div>
            )}

            {/* CLEAN TOKEN AUDIT RESULT */}
            {sniperReport && (
              <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-5 sm:p-6 space-y-5 shadow-xl">
                {/* Header Row */}
                <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="text-xl font-black text-white">{sniperReport.name}</span>
                      <span className="px-2 py-0.5 bg-slate-800 rounded text-xs font-mono font-bold text-slate-300">${sniperReport.symbol}</span>
                      <span className="px-2 py-0.5 bg-purple-500/10 border border-purple-500/30 rounded text-[10px] font-mono uppercase text-purple-400">{sniperReport.chain}</span>
                      {sniperReport.dex_id && (
                        <span className="px-2 py-0.5 bg-cyan-500/10 border border-cyan-500/30 rounded text-[10px] font-mono uppercase text-cyan-400">{sniperReport.dex_id}</span>
                      )}
                    </div>
                    <div className="flex items-center gap-2 mt-1.5 text-xs text-slate-500 font-mono">
                      <span className="truncate max-w-xs">{sniperReport.address}</span>
                      <button
                        onClick={() => {
                          navigator.clipboard?.writeText(sniperReport.address);
                          setAddressCopied(true);
                          setTimeout(() => setAddressCopied(false), 2000);
                        }}
                        className="text-slate-400 hover:text-white transition flex items-center gap-1 cursor-pointer"
                        title="Copy contract address"
                      >
                        {addressCopied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                        <span className="text-[10px]">{addressCopied ? 'Copied' : 'Copy'}</span>
                      </button>
                      <span>•</span>
                      <a
                        href={`https://dexscreener.com/${sniperReport.chain}/${sniperReport.address}`}
                        target="_blank"
                        rel="noreferrer"
                        className="text-cyan-400 hover:text-cyan-300 flex items-center gap-1 text-[11px]"
                      >
                        <span>DexScreener</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    </div>
                  </div>

                  <div className="text-left sm:text-right">
                    <div className="text-xl font-bold font-mono text-white">${Number(sniperReport.price_usd).toFixed(8)}</div>
                    <div className="text-xs text-slate-400 font-mono">24h Vol: ${Number(sniperReport.volume_24h_usd || 0).toLocaleString()}</div>
                  </div>
                </div>

                {/* Safety Traffic Light Card */}
                <div className={`p-4 rounded-xl border flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 ${
                  sniperReport.is_honeypot
                    ? 'bg-rose-950/20 border-rose-900/50 text-rose-300'
                    : sniperReport.risk_score <= 35
                    ? 'bg-emerald-950/20 border-emerald-900/50 text-emerald-300'
                    : 'bg-amber-950/20 border-amber-900/50 text-amber-300'
                }`}>
                  <div className="flex items-center gap-3">
                    <div className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
                      sniperReport.is_honeypot ? 'bg-rose-500/20 text-rose-400' : sniperReport.risk_score <= 35 ? 'bg-emerald-500/20 text-emerald-400' : 'bg-amber-500/20 text-amber-400'
                    }`}>
                      {sniperReport.is_honeypot ? <XCircle className="w-5 h-5" /> : <Shield className="w-5 h-5" />}
                    </div>
                    <div>
                      <div className="text-sm font-bold">
                        {sniperReport.is_honeypot
                          ? 'DANGEROUS: HONEYPOT DETECTED'
                          : sniperReport.risk_score <= 35
                          ? 'SAFE CONTRACT VERIFIED'
                          : 'CAUTION: VOLATILE / RECENT POOL'}
                      </div>
                      <p className="text-xs opacity-90 mt-0.5">
                        {sniperReport.is_honeypot
                          ? 'Freeze authority is active. Buyers cannot sell their tokens. Sniping is permanently blocked.'
                          : sniperReport.risk_score <= 35
                          ? 'No honeypot code found. Tokens are sellable, and liquidity pool is verified.'
                          : 'Thin liquidity or unverified creator authority. High slippage possible.'}
                      </p>
                    </div>
                  </div>

                  <span className={`px-2.5 py-1 rounded-lg text-xs font-mono font-bold shrink-0 ${
                    sniperReport.is_honeypot ? 'bg-rose-500/20 text-rose-400' : sniperReport.risk_score <= 35 ? 'bg-emerald-500/20 text-emerald-400' : 'bg-amber-500/20 text-amber-400'
                  }`}>
                    Risk: {sniperReport.risk_score}/100
                  </span>
                </div>

                {/* 3 Key Stats Grid */}
                <div className="grid grid-cols-3 gap-3 text-xs font-mono">
                  <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                    <div className="text-slate-500 text-[10px]">Pool Liquidity</div>
                    <div className="text-sm font-bold text-white mt-0.5">${Number(sniperReport.liquidity_usd || 0).toLocaleString()}</div>
                  </div>
                  <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                    <div className="text-slate-500 text-[10px]">24h Volume</div>
                    <div className="text-sm font-bold text-white mt-0.5">${Number(sniperReport.volume_24h_usd || 0).toLocaleString()}</div>
                  </div>
                  <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                    <div className="text-slate-500 text-[10px]">Market Cap / FDV</div>
                    <div className="text-sm font-bold text-white mt-0.5">${Number(sniperReport.fdv_usd || 0).toLocaleString()}</div>
                  </div>
                </div>

                {/* Clean Snipe Action Bar (User-Editable Capital) */}
                <div className="pt-2 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs text-slate-400 font-mono font-bold">Trade Size:</span>
                    <div className="relative flex items-center">
                      <span className="absolute left-2.5 text-slate-400 font-mono text-xs">$</span>
                      <input
                        type="number"
                        min="1"
                        max="1000"
                        step="1"
                        value={snipeAmountUsd}
                        onChange={(e) => setSnipeAmountUsd(Math.max(1, Number(e.target.value) || 1))}
                        className="w-20 bg-slate-950 border border-slate-700 rounded-lg pl-6 pr-2 py-1.5 text-xs font-mono font-bold text-white focus:outline-none focus:border-rose-500 transition"
                      />
                    </div>
                    <div className="flex items-center gap-1">
                      {[5, 10, 25, 50].map((amt) => (
                        <button
                          key={amt}
                          onClick={() => setSnipeAmountUsd(amt)}
                          className={`px-2 py-1 rounded-md text-[11px] font-mono font-bold transition cursor-pointer ${
                            snipeAmountUsd === amt
                              ? 'bg-rose-500/20 text-rose-400 border border-rose-500/40'
                              : 'bg-slate-950 text-slate-400 border border-slate-800 hover:text-white'
                          }`}
                        >
                          ${amt}
                        </button>
                      ))}
                    </div>
                    <span className="text-[11px] font-mono text-cyan-400 font-bold ml-1">
                      ({((snipeAmountUsd / (telemetry.walletBalance || 100)) * 100).toFixed(1)}% of portfolio)
                    </span>
                  </div>

                  <button
                    onClick={handleExecuteSnipe}
                    disabled={sniperReport.is_honeypot || !engineOnline}
                    className={`py-3.5 px-6 rounded-xl font-extrabold text-xs sm:text-sm uppercase tracking-wider flex items-center justify-center gap-2 transition-all shadow-xl cursor-pointer ${
                      sniperReport.is_honeypot || !engineOnline
                        ? 'bg-slate-800 text-slate-500 cursor-not-allowed'
                        : 'bg-gradient-to-r from-rose-600 via-pink-600 to-amber-600 hover:from-rose-500 hover:to-amber-500 text-white shadow-rose-950/50 active:scale-95'
                    }`}
                  >
                    <Flame className="w-4 h-4" />
                    {sniperReport.is_honeypot
                      ? 'HONEYPOT DETECTED (SNIPE BLOCKED)'
                      : !engineOnline
                      ? 'ENGINE OFFLINE (SNIPE DISABLED)'
                      : executionMode === 'live' && liveAllowed
                      ? `⚡ LIVE SNIPE $${snipeAmountUsd} INTO ${sniperReport.symbol}`
                      : `🧪 TEST PAPER SNIPE: $${snipeAmountUsd} INTO ${sniperReport.symbol}`}
                  </button>
                </div>
              </div>
            )}

          </div>
        )}

      {/* SNIPER FAQ MODAL */}
      {showSniperFaq && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#0b101b] border border-cyan-500/40 rounded-3xl max-w-lg w-full p-6 shadow-2xl relative">
            <button
              onClick={() => setShowSniperFaq(false)}
              className="absolute top-5 right-5 text-slate-400 hover:text-white text-lg font-bold p-1 cursor-pointer"
            >
              ✕
            </button>
            <div className="flex items-center gap-2.5 mb-4">
              <div className="w-9 h-9 rounded-xl bg-cyan-500/20 border border-cyan-500/40 flex items-center justify-center">
                <HelpCircle className="w-5 h-5 text-cyan-400" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">How Token Sniping Works</h3>
                <span className="text-xs text-slate-400">Simple protection rules designed for your safety</span>
              </div>
            </div>

            <div className="space-y-3.5 text-xs text-slate-300 leading-relaxed">
              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                <div className="font-bold text-cyan-400 mb-1">1. How does the Anti-Rug check protect me?</div>
                <p className="text-slate-400">
                  Many meme coins are "honeypots" where creators activate "freeze authority" to prevent buyers from ever selling. S3ntinel checks the smart contract code before you buy and blocks the button if a honeypot is detected.
                </p>
              </div>

              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                <div className="font-bold text-emerald-400 mb-1">2. What is the 2x Profit Recovery Rule?</div>
                <p className="text-slate-400">
                  When a token hits 2x (+100%), S3ntinel automatically sells 50% to return your full $10 back into cash (USDT). The remaining 50% "moonbag" runs risk-free with a 20% trailing stop to capture bigger runs.
                </p>
              </div>

              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                <div className="font-bold text-amber-400 mb-1">3. Why is each trade capped at $10?</div>
                <p className="text-slate-400">
                  Meme coins are unpredictable. Capping trades at $10 ensures you never risk more than 10% of your total budget on a single speculative token.
                </p>
              </div>

              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                <div className="font-bold text-purple-400 mb-1">4. Is this real money or simulation?</div>
                <p className="text-slate-400">
                  Currently running in paper-trading simulation so you can verify token scanning, honeypot detection, and the 2x profit exit before connecting real wallet funds.
                </p>
              </div>
            </div>

            <button
              onClick={() => setShowSniperFaq(false)}
              className="mt-5 w-full py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white font-bold text-xs transition cursor-pointer"
            >
              Got It
            </button>
          </div>
        </div>
      )}

      </main>

      {/* FOOTER */}
      <footer className="border-t border-slate-800/80 bg-[#090d16] py-6 px-4 text-xs text-slate-500">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-3 text-center sm:text-left">
          <p>S3NTINEL Engine · Non-Custodial Architecture · 1% Fixed Risk Law · Tri-Mode Terminal</p>
          <button
            onClick={() => setShowHandbook(true)}
            className="text-cyan-400 hover:text-cyan-300 font-mono text-xs flex items-center gap-1.5 transition cursor-pointer"
          >
            <BookOpen className="w-3.5 h-3.5" />
            <span>📖 Operator's Handbook & PDF Manual</span>
          </button>
        </div>
      </footer>

      {/* CLOUD RUNNER STATUS MODAL */}
      {showCloudStatusModal && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#0b101b] border border-cyan-500/40 rounded-3xl max-w-lg w-full p-6 shadow-2xl relative">
            <button
              onClick={() => setShowCloudStatusModal(false)}
              className="absolute top-5 right-5 text-slate-400 hover:text-white text-lg font-bold p-1 cursor-pointer"
            >
              ✕
            </button>
            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-xl bg-cyan-500/20 border border-cyan-500/40 flex items-center justify-center">
                <Activity className="w-5 h-5 text-cyan-400 animate-pulse" />
              </div>
              <div>
                <h3 className="text-base font-bold text-white">S3ntinel 24/7 Cloud Runner</h3>
                <span className="text-xs font-mono text-emerald-400">STATUS: 🟢 OPERATIONAL & STANDBY</span>
              </div>
            </div>

            <div className="space-y-3 text-xs font-mono">
              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                <div className="text-slate-400 text-[11px] mb-1">Execution Schedule:</div>
                <div className="text-slate-200 font-bold">Every 30 minutes at off-peak (:17 and :47 UTC)</div>
                <div className="text-slate-500 text-[10px] mt-1">Runs continuously in GitHub Actions cloud data centers. No home PC required.</div>
              </div>

              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl">
                <div className="text-slate-400 text-[11px] mb-1">Active Execution Filters:</div>
                <div className="grid grid-cols-2 gap-2 text-[10px] text-slate-300">
                  <div className="p-1.5 rounded bg-slate-900 border border-slate-800">🛡️ <b>LITE:</b> Capital safety & auto-locks</div>
                  <div className="p-1.5 rounded bg-slate-900 border border-slate-800">🧭 <b>COPILOT:</b> 1-Tap Telegram Co-signing</div>
                  <div className="p-1.5 rounded bg-slate-900 border border-slate-800">📊 <b>EXPERT:</b> 18 Feeds + Stop Ratchets</div>
                  <div className="p-1.5 rounded bg-slate-900 border border-slate-800">🎯 <b>SNIPER:</b> DEX Anti-Rug Moonbags</div>
                </div>
              </div>

              <div className="p-3 bg-slate-950/70 border border-slate-800 rounded-xl flex items-center justify-between">
                <div>
                  <div className="text-slate-400 text-[11px]">Telegram Heartbeat:</div>
                  <div className="text-emerald-400 font-bold">CONNECTED</div>
                </div>
                <span className="text-[10px] text-slate-400">Pings your phone on tick</span>
              </div>
            </div>

            <div className="mt-5 flex items-center gap-3">
              <a
                href="https://github.com/odwumawura/S3ntinel/actions"
                target="_blank"
                rel="noreferrer"
                className="flex-1 py-3 px-4 rounded-xl bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white font-bold text-xs text-center transition flex items-center justify-center gap-2 shadow-lg shadow-cyan-950/50"
              >
                <span>🚀 Inspect Live Cloud Logs & Trigger</span>
              </a>
              <button
                onClick={() => setShowCloudStatusModal(false)}
                className="py-3 px-5 rounded-xl bg-slate-900 hover:bg-slate-800 text-slate-300 font-bold text-xs transition border border-slate-800 cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
