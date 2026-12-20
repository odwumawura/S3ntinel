# S3ntinel: Raspberry Pi 3B / 3B+ Deployment Guide
**Latest Researched Tutorial for Running S3ntinel 24/7 on 1 GB RAM ARM64 Hardware**

---

## 1. Hardware Reality & Architecture Constraints (Pi 3B vs 3B+)

| Hardware Spec | Raspberry Pi 3 Model B (2016) | Raspberry Pi 3 Model B+ (2018) | Impact on S3ntinel |
|---|---|---|---|
| **CPU** | 1.2 GHz Quad-Core ARM Cortex-A53 (64-bit) | 1.4 GHz Quad-Core ARM Cortex-A53 (64-bit) | Sufficient for 1h/15m candle math & JSON parsing (~3s per tick) |
| **RAM** | **1 GB LPDDR2** | **1 GB LPDDR2** | **The Hard Ceiling.** Requires OS Lite & ZRAM swap |
| **Ethernet** | 100 Mbps | 300 Mbps (Gigabit over USB 2.0) | More than enough for exchange API calls (~50 KB/tick) |
| **Power Draw** | ~3.0W – 4.5W (0.6A – 0.9A @ 5V) | ~3.5W – 5.0W (0.7A – 1.0A @ 5V) | Costs less than $1.00/year in electricity |
| **Storage** | MicroSD (Class 10 / A1 recommended) | MicroSD / USB SSD | High random writes degrade SD cards; log rotation required |

### The Golden Rule of 1 GB RAM:
S3ntinel’s Python engine (`s3ntinel/daemon.py` + `api.py`) consumes only **~85 MB to 120 MB of RAM**. It runs smoothly on a Pi 3B. However, you **must not run a desktop GUI or heavy Node.js development servers (`npm run dev`) on the Pi itself**. 
* **The Pi’s Job:** Runs the Python 24/7 Intelligence Engine, the API bridge, and Telegram alerts.
* **The Dashboard's Job:** Hosted for free on **Vercel** or built as static files (`npm run build`) served by lightweight Nginx.

---

## 2. Step 1: Flashing the MicroSD Card (Headless Setup)

1. Download and open the official **Raspberry Pi Imager** on your Windows PC.
2. Under **Device**, select **Raspberry Pi 3**.
3. Under **Operating System**, choose:
   * **Raspberry Pi OS (other)** ➔ **Raspberry Pi OS Lite (64-bit)** *(Debian 12 Bookworm)*.
   * *Critical:* Do NOT install the Desktop version; the GUI consumes 450 MB of your 1 GB RAM!
4. Under **Storage**, select your MicroSD card (16 GB or 32 GB Class 10/A1).
5. Click **Next** and choose **Edit Settings** (OS Customization):
   * **Hostname:** `s3ntinel`
   * **Username/Password:** e.g. `trader` / `your_secure_password`
   * **Wireless LAN:** Configure your home Wi-Fi (SSID & Password) or plan to plug in an Ethernet cable.
   * **Services tab:** Check **Enable SSH** (Use password authentication or your SSH key).
6. Click **Write** and wait for verification. Eject the card, insert it into your Pi 3B/3B+, and power it on.

---

## 3. Step 2: First Boot & RAM Optimization (ZRAM & Swap)

Open PowerShell or Command Prompt on your Windows PC and connect to the Pi:
```bash
ssh trader@s3ntinel.local
# (Enter your password)
```

### A. Update Packages & Install System Essentials
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y git python3 python3-pip python3-venv htop systemd-timesyncd zram-tools
```

### B. Enable ZRAM (Compressed RAM Swap) — Prevents Out-Of-Memory Crashes
On a 1 GB Pi, if Python temporarily spikes memory, Linux's Out-Of-Memory (OOM) killer will terminate your trading bot. ZRAM compresses memory pages in RAM, doubling your effective memory without wearing out your MicroSD card with disk swap:

```bash
# Configure 512MB compressed ZRAM swap
echo -e "ALGO=lz4\nPERCENT=50" | sudo tee /etc/default/zramswap
sudo systemctl restart zramswap

# Verify ZRAM is active
zramctl
free -h
```

### C. Ensure Sub-Second Clock Synchronization (Critical for Crypto APIs!)
Crypto exchanges (Binance, Bitget, KuCoin) reject all API requests if your system clock drifts by more than 1,000ms (`recvWindow` error):

```bash
sudo timedatectl set-ntp true
timedatectl status
```
*Verify that `NTP service: active` and `System clock synchronized: yes`.*

---

## 4. Step 3: Installing S3ntinel on the Pi

```bash
# 1. Clone your S3ntinel repository
git clone https://github.com/odwumawura/S3ntinel.git
cd S3ntinel/engine

# 2. Create isolated virtual environment
python3 -m venv venv
source venv/bin/activate

# 3. Install lightweight dependencies
pip install --upgrade pip
pip install -r requirements.txt

# 4. Configure your private environment file
cp .env.example .env
nano .env
```

Inside `.env`, configure your settings (DeepSeek key, Telegram token, and chat ID):
```env
SYMBOL=BTCUSDT
TIMEFRAME=1h
MARKET_TYPE=futures
SPOT_ONLY=false
RISK_PER_TRADE_PCT=1.0
MAX_SYSTEM_EXPOSURE_PCT=20.0

LLM_PROVIDER=deepseek
LLM_API_KEY=sk-your-deepseek-key-here

TELEGRAM_BOT_TOKEN=your_telegram_bot_token
TELEGRAM_CHAT_ID=your_telegram_chat_id
```
*(Press `Ctrl+O` then `Enter` to save, and `Ctrl+X` to exit).*

### 5. Verify the Engine Runs on the Pi
```bash
# Test the 18-source radar
PYTHONPATH=. python main.py --mode radar

# Verify DeepSeek connection
python test_brain.py

# Run all 13 unit tests
PYTHONPATH=. python -m unittest discover -s tests
```

---

## 5. Step 4: Making S3ntinel an Always-On System Service (`systemd`)

You want S3ntinel to start automatically when the Pi turns on, restart itself if it ever crashes, and survive power blips. We use Linux's native `systemd` daemon:

### Create the Systemd Service File:
```bash
sudo nano /etc/systemd/system/s3ntinel.service
```

Paste the following configuration (replace `/home/trader` if your username is different):
```ini
[Unit]
Description=S3ntinel Autonomous Trading & Intelligence Engine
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

# Resource Sandboxing for 1GB RAM Pi 3B
MemoryHigh=250M
MemoryMax=350M

[Install]
WantedBy=multi-user.target
```

### Enable & Launch the Service:
```bash
# Reload systemd and enable service on boot
sudo systemctl daemon-reload
sudo systemctl enable s3ntinel.service
sudo systemctl start s3ntinel.service

# Check live status
sudo systemctl status s3ntinel.service
```

### How to Check Logs from Your Phone or PC:
```bash
# View live output stream
tail -f /home/trader/S3ntinel/engine/outputs/daemon.log

# Or view systemd journal
journalctl -u s3ntinel.service -f
```

---

## 6. How to Access the Web Dashboard (The Smart 1GB Architecture)

Because running Node.js development servers (`npm run dev`) consumes 300+ MB of RAM, **do not run `npm run dev` on the Pi 3B**.

Instead, choose one of these two seamless approaches:
1. **The Vercel Cloud Link (Recommended):** Deploy `dashboard/` on **Vercel**. You view the terminal on your phone/browser via Vercel's fast global CDN. S3ntinel running on your Pi sends updates via webhook or Telegram.
2. **Pre-Built Static Web Server on the Pi:**
   * Run `npm run build` on your 12 GB Windows PC.
   * Copy the resulting `dist/` folder to your Pi.
   * Serve it using a featherweight Python static server (`python -m http.server 3000 --directory dist`) which uses less than **15 MB of RAM**!
