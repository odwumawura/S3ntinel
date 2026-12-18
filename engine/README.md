# S3ntinel: Autonomous Multi-Source Trading Engine & Intelligence Desk

S3ntinel is an asymmetric quantitative trading engine and multi-dimensional crypto intelligence desk.

## Core Architecture

```text
               18 MULTI-DIMENSIONAL SOURCES
  (On-Chain • Derivatives • Macro • News • Market Telemetry)
                           │
                           ▼
                 CONTRADICTION ENGINE
         (Exposes divergence between price & positioning)
                           │
                           ▼
                 QUANT BREAKOUT ENGINE
      (Momentum Breakout with Volume Spike Confirmation)
                           │
                           ▼
             SKEPTICAL BRAIN ANALYST GATE
     (DeepSeek or Local Mock Brain: APPROVE or VETO)
                           │
                           ▼
             THE LAW: DETERMINISTIC RISK
      (1% Equity Risk via 2x ATR Sizing • 3% Daily Circuit Breaker)
                           │
                           ▼
           EXECUTION & AUDIT JOURNAL / TELEGRAM
```

## Quickstart

### 1. Setup Virtual Environment
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment (Optional)
```bash
cp .env.example .env
```
*Note: S3ntinel runs completely out-of-the-box with **zero API keys** using its built-in rule-based `MockProvider` and free public data feeds.*

### 3. Run S3ntinel
```bash
# 1. Run full suite: Live 18-Source Radar + Backtest + Paper Replay
python main.py --mode all

# 2. Run only the 18-Source Market Radar & Contradiction briefing
python main.py --mode radar

# 3. Run Strategy Backtester on BTCUSDT 1h
python main.py --mode backtest --symbol BTCUSDT --timeframe 1h

# 4. Run Paper Trading Engine
python main.py --mode paper --symbol BTCUSDT
```

## Asymmetric 30% Win-Rate Mechanics
- **Losses are capped:** At 1% of equity ($1 on $100 starting equity) using a dynamic $2.0 \times \text{ATR}$ stop distance.
- **Breakeven Shield:** Once position reaches $+1.5R$, stop loss moves to entry + round-trip fees.
- **Asymmetric Winner Capture:** Trailing stop ratchets upward behind price using a $2.5 \times \text{ATR}$ volatility channel, capturing $+3R$ to $+8R$ trends.
- **Contradiction Filtering:** The brain vetoes breakout entries when positioning is overleveraged, funding is crowded, or US 10-year yields are surging.

## Safety & Non-Custodial Design
- **No Private Keys / Zero Honeypot:** The system is purely non-custodial.
- **Fails Safe:** Brain errors, network disconnects, or malformed responses default strictly to `VETO`.
