# S3NTINEL: Master Operator's Handbook & Complete Deployment Manual
**The Universal Guide for Running S3ntinel on Phone, Raspberry Pi, Windows, GitHub Actions & VPS**

---

## Table of Contents
1. [Core Philosophy & Asymmetric Risk Law](#1-core-philosophy--asymmetric-risk-law)
2. [Operating S3ntinel from Your Phone](#2-operating-s3ntinel-from-your-phone)
3. [Raspberry Pi 3B / 3B+ Deployment (Home Hardware)](#3-raspberry-pi-3b--3b-deployment-home-hardware)
4. [Windows 1-Click Local Deployment](#4-windows-1-click-local-deployment)
5. [GitHub Actions 24/7 Cloud Runner ($0 Hosting)](#5-github-actions-247-cloud-runner-0-hosting)
6. [Dedicated Linux VPS Deployment (Hetzner / DigitalOcean)](#6-dedicated-linux-vps-deployment)
7. [Serverless Mechanics: AWS Lambda vs. Vercel Crons](#7-serverless-mechanics-aws-lambda-vs-vercel-crons)
8. [Credential Testing & Diagnostics (DeepSeek & Telegram)](#8-credential-testing--diagnostics-deepseek--telegram)
9. [Zero-Honeypot Security & Threat Defenses](#9-zero-honeypot-security--threat-defenses)
10. [The 4 Operating Modes Explained](#10-the-4-operating-modes-explained)

---

## 1. Core Philosophy & Asymmetric Risk Law

S3ntinel is built on **asymmetric quantitative trend-following**:
* **Target Win Rate:** 30% to 40%.
* **Payout Ratio:** 3:1 to 5:1 (Average winner is $+3.5R$ to $+8.0R$; losses are capped at $-1R$).
* **The 1% Risk Law:** Every trade risks exactly 1% of equity ($1.00 on a $100 bankroll) calculated dynamically from a $2.0 \times \text{ATR}$ stop distance.
* **The 20% Exposure Ceiling:** Total capital deployed across all open trades can **never exceed 20% of equity** ($20 on $100), leaving at least 80% safe in USDT reserves.
* **The Breakeven Shield:** Once a trade reaches $+1.5R$ in profit, the stop-loss automatically ratchets to `Entry Price + Round-Trip Fees` (turning it into a **Free Trade: Max Loss = $0.00**).
* **The Trailing Ratchet:** Profits are never capped with arbitrary targets; they trail behind a $2.5 \times \text{ATR}$ volatility channel and only exit when the trend bends.

---

## 2. Operating S3ntinel from Your Phone

You can operate, monitor, and co-sign trades directly from your iOS or Android device without installing app store binaries.

### A. Add Web Dashboard to Your Home Screen (PWA)
1. Deploy your dashboard to Vercel (see Vercel guide below) to get your public HTTPS URL (e.g. `https://s3ntinel.vercel.app`).
2. Open the link in **Safari (iOS)** or **Chrome (Android)**.
3. **iOS:** Tap the **Share** icon (bottom bar) ➔ Tap **Add to Home Screen**.
4. **Android:** Tap the **Three Dots** menu (top right) ➔ Tap **Install App** or **Add to Home Screen**.
5. S3ntinel will now launch as a clean, full-screen native mobile application with zero browser address bars.

### B. Mobile Copilot 1-Tap Co-Signing
1. In **Copilot Mode**, S3ntinel does not trade while you sleep.
2. When a breakout triggers and passes DeepSeek review, an **Opportunity Card** arrives via Telegram:
   > *"S3NTINEL COPILOT: BTCUSDT Bullish Breakout. DeepSeek: APPROVE (+42% volume surge). Risk: $0.97 (-1R) | Stop Loss: $43,240. Tap to co-sign."*
3. You review the card on your phone, tap **Approve**, and the trade executes under the strict trailing-stop law.

---

## 3. Raspberry Pi 3B / 3B+ Deployment (Home Hardware)

A Raspberry Pi 3B or 3B+ plugged into your home router is an ideal 24/7 host: it consumes ~4W of power ($1/year in electricity), keeps API keys inside your home, and runs Linux natively.

### A. Flashing the MicroSD Card
1. Download **Raspberry Pi Imager** on your PC.
2. Under OS, select: **Raspberry Pi OS (other)** ➔ **Raspberry Pi OS Lite (64-bit)** *(Debian 12 Bookworm)*.  
   *(Do NOT install the Desktop GUI version; the GUI wastes 450 MB of your 1 GB RAM!)*
3. In OS Customization (gear icon), set Hostname (`s3ntinel`), Username/Password (`trader`), Wi-Fi credentials, and check **Enable SSH**.
4. Flash the card, insert it into your Pi, and power it on.

### B. 1 GB RAM Optimization (ZRAM & Swap)
SSH into your Pi: `ssh trader@s3ntinel.local` and run:
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y git python3 python3-pip python3-venv htop systemd-timesyncd zram-tools

# Enable compressed RAM swap to protect 1 GB RAM ceiling
echo -e "ALGO=lz4\nPERCENT=50" | sudo tee /etc/default/zramswap
sudo systemctl restart zramswap

# Enable NTP clock sync (Exchanges reject orders if time drifts >1000ms)
sudo timedatectl set-ntp true
```

### C. Install Engine & Launch Systemd Daemon
```bash
git clone https://github.com/odwumawura/S3ntinel.git
cd S3ntinel/engine
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && nano .env
```

Create the permanent 24/7 background service:
```bash
sudo nano /etc/systemd/system/s3ntinel.service
```
Paste:
```ini
[Unit]
Description=S3ntinel Autonomous Trading Engine
After=network.target systemd-timesyncd.service

[Service]
Type=simple
User=trader
WorkingDirectory=/home/trader/S3ntinel/engine
Environment="PYTHONPATH=/home/trader/S3ntinel/engine"
ExecStart=/home/trader/S3ntinel/engine/venv/bin/python /home/trader/S3ntinel/engine/s3ntinel/daemon.py --interval 3600
Restart=always
RestartSec=15
StandardOutput=append:/home/trader/S3ntinel/engine/outputs/daemon.log
StandardError=append:/home/trader/S3ntinel/engine/outputs/daemon.error.log
MemoryHigh=250M
MemoryMax=350M

[Install]
WantedBy=multi-user.target
```

Enable and start:
```bash
sudo systemctl daemon-reload
sudo systemctl enable s3ntinel.service
sudo systemctl start s3ntinel.service
```

---

## 4. Windows 1-Click Local Deployment

If you want to run S3ntinel on your Windows PC:

1. **Clone the repository:**
   ```powershell
   git clone https://github.com/odwumawura/S3ntinel.git
   cd S3ntinel
   ```
2. **Double-Click `run_s3ntinel.bat`:**
   * It automatically builds the virtual environment, installs dependencies, boots the REST API (port 8000), starts the background daemon, launches the web terminal (port 3000), and opens your browser.
3. **To Shut Down:**
   * Double-click **`stop_s3ntinel.bat`** or close the terminal window.

---

## 5. GitHub Actions 24/7 Cloud Runner ($0 Hosting)

GitHub Actions runs S3ntinel inside Microsoft Azure data centers completely free.

### Setup Steps:
1. **Set Repository Visibility to Public:**
   * In GitHub, private repositories have billing limits on Actions minutes. Public repositories get **100% free, unlimited Actions minutes**.
   * Go to **Repo Settings** ➔ **Danger Zone** ➔ **Change repository visibility** ➔ **Make public**.
   * *(S3ntinel is safe to make public because `.env` is gitignored and all secrets live in GitHub Secrets).*
2. **Add Your Secrets:**
   * **Settings** ➔ **Secrets and variables** ➔ **Actions** ➔ **New repository secret**:
     * `TELEGRAM_BOT_TOKEN` : Bot token from `@BotFather`.
     * `TELEGRAM_CHAT_ID` : Your numeric Chat ID from `@userinfobot`.
     * `LLM_API_KEY` : Your DeepSeek API key.
3. **Enable Write Permissions:**
   * **Settings** ➔ **Actions** ➔ **General** ➔ Under **Workflow permissions**, select **Read and write permissions** ➔ Click **Save**.
4. **Trigger Cloud Bot:**
   * Go to the **Actions** tab ➔ Click **S3ntinel 24/7 Cloud Market Runner** ➔ Click **Run workflow**.
   * It will now run automatically at minute 0 of every hour (`0 * * * *`).

---

## 6. Dedicated Linux VPS Deployment (Hetzner / DigitalOcean)

If you want an always-on cloud server with sub-millisecond execution:

```bash
# 1. Connect to VPS via SSH
ssh root@your_vps_ip

# 2. Setup firewall & dependencies
sudo ufw allow OpenSSH
sudo ufw enable
sudo apt update && sudo apt install -y git python3 python3-pip python3-venv htop

# 3. Clone and configure S3ntinel
git clone https://github.com/odwumawura/S3ntinel.git
cd S3ntinel/engine
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && nano .env

# 4. Start API Server and Daemon with systemd (same as Raspberry Pi instructions)
```

---

## 7. Serverless Mechanics: AWS Lambda vs. Vercel Crons

| Feature | AWS Lambda + EventBridge | Vercel Cron Jobs |
|---|---|---|
| **Monthly Cost** | $0.00 (1M free calls/mo) | $0 on Hobby, $20/mo on Pro |
| **Minimum Cron Frequency** | Every 1 minute or hourly | **Once per day on Hobby** (Per-minute on Pro) |
| **State Persistence** | Requires DynamoDB or S3 | Requires Upstash Redis / Supabase |
| **Best Role in S3ntinel** | 24/7 Scheduled Cloud Worker | **Hosting the Web Terminal Dashboard** |

* **Vercel's Best Role:** Deploying `dashboard/` on Vercel gives you an instant, fast, mobile-friendly web terminal.
* **Lambda's Best Role:** Scheduled market ticks if not using GitHub Actions or your home Raspberry Pi.

---

## 8. Credential Testing & Diagnostics (DeepSeek & Telegram)

Run the built-in diagnostic tool before trading:
```bash
cd S3ntinel/engine
python verify_all.py
```
* Tests your DeepSeek API key with a simulated breakout prompt.
* Sends a test alert directly to your Telegram phone app.

---

## 9. Zero-Honeypot Security & Threat Defenses

S3ntinel enforces **4 physical defense walls**:
1. **Home Router NAT:** Local engines on your PC or Pi cannot be scanned or pinged from the public internet.
2. **API Key Authentication:** All REST endpoints require an admin secret key.
3. **Non-Custodial Architecture:** S3ntinel never holds funds. Your money stays on your exchange account.
4. **Hardware Withdrawal Lock:** API keys must be created with **Withdrawals Disabled** and **IP Whitelisted** to your server. Even if a key is stolen, it cannot withdraw money or be used outside your IP.

---

## 10. The 4 Operating Modes Explained

1. **Lite Mode ("Set & Sleep"):** Single traffic-light banner (Green / Amber / Red), 1-click risk presets, plain-English Telegram updates, and a 1-click panic button.
2. **Copilot Mode ("Tactical Centaur"):** The engine discovers setups and verifies risk; you co-sign entries with 1 tap, then the machine strictly enforces the trailing stop.
3. **Expert Cockpit ("Quantitative Terminal"):** 18-source raw telemetry grid, contradiction matrix, and interactive strategy sandbox.
4. **Degen Sniper Mode ("On-Chain Token Guard"):** Paste any Solana/EVM mint address to run an instant Anti-Rug audit (Honeypot, Mint, Freeze, LP Lock), and execute micro-bets under the **2× Moonbag Exit Law** (sell 50% at 2x, trail remaining 50% with 20% stop).
