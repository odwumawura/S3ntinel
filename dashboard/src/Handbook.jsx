import React from 'react';
import {
  BookOpen,
  Printer,
  ArrowLeft,
  CheckCircle2,
  Terminal,
  Shield,
  Zap,
  Radio,
  Lock,
  Flame,
  Activity,
  Layers
} from 'lucide-react';

export default function Handbook({ onBack }) {
  return (
    <div className="min-h-screen bg-[#090d16] text-slate-200 p-4 sm:p-8 lg:p-12 font-sans handbook-page selection:bg-purple-500 selection:text-white">
      <div className="max-w-4xl mx-auto space-y-8">

        {/* Top Control Bar */}
        <div className="no-print flex flex-wrap items-center justify-between gap-4 pb-6 border-b border-slate-800">
          <button
            onClick={onBack}
            className="flex items-center gap-2 px-4 py-2 bg-slate-900 hover:bg-slate-800 border border-slate-700 rounded-xl text-xs font-bold text-slate-300 transition"
          >
            <ArrowLeft className="w-4 h-4" />
            BACK TO TERMINAL
          </button>

          <div className="flex items-center gap-3">
            <span className="text-xs font-mono text-slate-400">Secret Operator Route</span>
            <button
              onClick={() => window.print()}
              className="flex items-center gap-2 px-5 py-2.5 bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-500 hover:to-blue-500 text-white text-xs font-bold rounded-xl shadow-lg shadow-cyan-950/40 transition active:scale-95"
            >
              <Printer className="w-4 h-4" />
              PRINT / SAVE AS PDF
            </button>
          </div>
        </div>

        {/* Document Header */}
        <div className="space-y-3">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/10 border border-cyan-500/30 text-cyan-400 text-xs font-mono font-bold uppercase tracking-wider">
            <Shield className="w-3.5 h-3.5" />
            S3ntinel Official Documentation · Version 1.0
          </div>
          <h1 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
            Master Operator's Handbook & Deployment Manual
          </h1>
          <p className="text-slate-400 text-sm">
            Complete technical guide for running S3ntinel across Phone (PWA), Raspberry Pi (3B/3B+), Windows, GitHub Actions, and VPS.
          </p>
        </div>

        {/* CHAPTER 1 */}
        <section className="space-y-3 pt-6 border-t border-slate-800">
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Zap className="w-5 h-5 text-cyan-400" />
            1. Core Philosophy & Asymmetric Risk Law
          </h2>
          <p className="text-sm text-slate-300 leading-relaxed">
            S3ntinel is built on <b>asymmetric quantitative trend-following</b>. Rather than chasing fragile 90% win rates that blow up during crashes, it targets a <b>30% to 40% win rate</b> with a <b>3:1 to 5:1 payout ratio</b>.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs font-mono">
            <div className="p-3.5 bg-slate-900/60 border border-slate-800 rounded-xl">
              <div className="text-slate-400">1% Risk Law ($R$):</div>
              <div className="text-emerald-400 font-bold mt-1">Every trade risks strictly 1% of equity ($1.00 on $100) using a 2.0x ATR stop distance.</div>
            </div>
            <div className="p-3.5 bg-slate-900/60 border border-slate-800 rounded-xl">
              <div className="text-slate-400">20% Exposure Ceiling:</div>
              <div className="text-cyan-400 font-bold mt-1">Max capital deployed across all active trades cannot exceed 20% ($20 max on $100). 80% safe in USDT.</div>
            </div>
            <div className="p-3.5 bg-slate-900/60 border border-slate-800 rounded-xl">
              <div className="text-slate-400">Breakeven Shield:</div>
              <div className="text-purple-400 font-bold mt-1">At +1.5R profit, stop automatically ratchets to entry + fees (Free Trade: Max Loss = $0.00).</div>
            </div>
            <div className="p-3.5 bg-slate-900/60 border border-slate-800 rounded-xl">
              <div className="text-slate-400">2.5x ATR Trailing Stop:</div>
              <div className="text-amber-400 font-bold mt-1">Profits are never capped; trailing stop follows behind price to capture outlier runs (+3R to +8R).</div>
            </div>
          </div>
        </section>

        {/* CHAPTER 2 */}
        <section className="space-y-3 pt-6 border-t border-slate-800">
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Radio className="w-5 h-5 text-emerald-400" />
            2. Operating S3ntinel from Your Phone
          </h2>
          <div className="space-y-3 text-sm text-slate-300">
            <p><b>A. Mobile PWA Web Terminal:</b></p>
            <ol className="list-decimal pl-5 space-y-1 text-xs text-slate-300">
              <li>Deploy <code>dashboard/</code> to Vercel to get your public HTTPS URL (e.g. <code>https://s3ntinel.vercel.app</code>).</li>
              <li>Open the link on your iPhone (Safari) or Android (Chrome).</li>
              <li>Tap <b>Share</b> (iOS) or <b>Three Dots</b> (Android) ➔ Tap <b>Add to Home Screen</b>.</li>
              <li>S3ntinel launches as a full-screen, responsive native mobile app with zero browser clutter.</li>
            </ol>
            <p><b>B. Copilot 1-Tap Co-Signing on Telegram:</b></p>
            <p className="text-xs text-slate-400">
              In Copilot mode, S3ntinel sends real-time Opportunity Cards to your Telegram with the AI Reasoning Core's rationale, risk math, and entry levels. You tap approve, and the machine enforces the trailing stop.
            </p>
          </div>
        </section>

        {/* CHAPTER 3 */}
        <section className="space-y-3 pt-6 border-t border-slate-800">
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Terminal className="w-5 h-5 text-purple-400" />
            3. Raspberry Pi 3B / 3B+ Setup (Home Hardware)
          </h2>
          <p className="text-sm text-slate-300">
            Your Raspberry Pi 3B or 3B+ draws ~4W of power ($1/year in electricity) and keeps exchange keys inside your home.
          </p>
          <div className="p-4 bg-slate-950/80 border border-slate-800 rounded-2xl text-xs font-mono space-y-2">
            <div className="text-slate-400">// Install on Raspberry Pi OS Lite (64-bit):</div>
            <div>sudo apt update && sudo apt install -y git python3 python3-pip python3-venv systemd-timesyncd zram-tools</div>
            <div className="text-slate-400">// Enable ZRAM compressed swap to protect 1 GB RAM limit:</div>
            <div>echo -e "ALGO=lz4\nPERCENT=50" | sudo tee /etc/default/zramswap && sudo systemctl restart zramswap</div>
            <div className="text-slate-400">// Enable NTP clock sync (Exchanges reject out-of-sync API calls):</div>
            <div>sudo timedatectl set-ntp true</div>
            <div className="text-slate-400">// Clone and launch:</div>
            <div>git clone https://github.com/odwumawura/S3ntinel.git && cd S3ntinel/engine</div>
            <div>python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt</div>
          </div>
        </section>

        {/* CHAPTER 4 */}
        <section className="space-y-3 pt-6 border-t border-slate-800">
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Layers className="w-5 h-5 text-amber-400" />
            4. Windows 1-Click Local Launch
          </h2>
          <p className="text-xs sm:text-sm text-slate-300">
            On your 12 GB Windows PC, double-click <b><code>run_s3ntinel.bat</code></b>. It automatically boots the Python API bridge (port 8000), starts the background daemon, launches the web terminal (port 3000), and opens your browser. To stop, double-click <b><code>stop_s3ntinel.bat</code></b>.
          </p>
        </section>

        {/* CHAPTER 5 */}
        <section className="space-y-3 pt-6 border-t border-slate-800">
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Activity className="w-5 h-5 text-cyan-400" />
            5. GitHub Actions 24/7 Cloud Runner ($0 Hosting)
          </h2>
          <ol className="list-decimal pl-5 space-y-1.5 text-xs text-slate-300">
            <li><b>Make Repository Public:</b> Public repos get <b>unlimited 100% free Actions minutes</b>. Go to Settings ➔ Danger Zone ➔ Change visibility to Public. (Safe: <code>.env</code> is gitignored, keys live in GitHub Secrets).</li>
            <li><b>Add Secrets:</b> Repo Settings ➔ Secrets and variables ➔ Actions ➔ Add <code>TELEGRAM_BOT_TOKEN</code>, <code>TELEGRAM_CHAT_ID</code>, <code>LLM_API_KEY</code>.</li>
            <li><b>Enable Permissions:</b> Settings ➔ Actions ➔ General ➔ Workflow permissions ➔ Select <b>Read and write permissions</b>.</li>
            <li><b>Execution:</b> GitHub Actions wakes up on cron at minute 0 of every hour (<code>0 * * * *</code>) to evaluate breakouts and trailing stops while your PC is off.</li>
          </ol>
        </section>

        {/* CHAPTER 6 */}
        <section className="space-y-3 pt-6 border-t border-slate-800">
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Lock className="w-5 h-5 text-emerald-400" />
            6. Zero-Honeypot Non-Custodial Security
          </h2>
          <ul className="list-disc pl-5 space-y-1 text-xs text-slate-300">
            <li><b>No Central Custody:</b> S3ntinel never holds user funds or private keys. Capital stays on your exchange account.</li>
            <li><b>Withdrawal Hardware Lock:</b> API keys are generated with <b>Withdrawals Strictly Disabled</b> at the exchange.</li>
            <li><b>IP Whitelisting:</b> Keys are bound to your server or proxy IP address. Stolen keys cannot be used from unauthorized IPs.</li>
            <li><b>Illiquid Wash-Trading Defense:</b> S3ntinel only trades liquid top pairs (BTC, ETH, SOL), preventing the 3Commas wash-trading exploit.</li>
          </ul>
        </section>

        {/* CHAPTER 7 */}
        <section className="space-y-3 pt-6 border-t border-slate-800">
          <h2 className="text-xl font-bold text-white flex items-center gap-2">
            <Flame className="w-5 h-5 text-rose-400" />
            7. Operating Modes & Trading Types
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl">
              <span className="font-bold text-white">1. Autonomous Mode (Lite, "Set & Sleep"):</span>
              <p className="text-slate-400 mt-1">Traffic-light posture (Green/Amber/Red), 1-click risk dials, plain-English updates, and emergency kill-switch.</p>
            </div>
            <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl">
              <span className="font-bold text-white">2. Copilot Mode ("Tactical Centaur"):</span>
              <p className="text-slate-400 mt-1">Machine scans and calculates risk; human co-signs entries with 1 tap; software enforces trailing stops.</p>
            </div>
            <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl">
              <span className="font-bold text-white">3. Expert Mode ("Expert Cockpit"):</span>
              <p className="text-slate-400 mt-1">18-source raw telemetry grid, contradiction matrix, interactive strategy sandbox, and execution blotter.</p>
            </div>
            <div className="p-3 bg-slate-900/60 border border-slate-800 rounded-xl">
              <span className="font-bold text-white">4. Sniper (Meme Type, "On-Chain DEX Guard"):</span>
              <p className="text-slate-400 mt-1">Paste any Solana/EVM mint to run an instant Anti-Rug audit and execute micro-bets under the <b>2x Moonbag Exit Law</b>.</p>
            </div>
          </div>
        </section>

        {/* Bottom Back Button */}
        <div className="no-print pt-6 border-t border-slate-800 flex justify-between items-center">
          <button
            onClick={onBack}
            className="flex items-center gap-2 px-5 py-2.5 bg-slate-900 hover:bg-slate-800 border border-slate-700 rounded-xl text-xs font-bold text-slate-300 transition"
          >
            <ArrowLeft className="w-4 h-4" />
            RETURN TO TRADING TERMINAL
          </button>
          <button
            onClick={() => window.print()}
            className="flex items-center gap-2 px-5 py-2.5 bg-gradient-to-r from-cyan-600 to-blue-600 text-white text-xs font-bold rounded-xl transition"
          >
            <Printer className="w-4 h-4" />
            PRINT / SAVE AS PDF
          </button>
        </div>

      </div>
    </div>
  );
}
