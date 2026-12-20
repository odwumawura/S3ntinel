# S3ntinel: Hosting Architecture & 24/7 Cloud Options
**Why GitHub Actions Was Selected, Its Trade-Offs, and All Viable Alternatives**

---

## 1. Why GitHub Actions? (The Original Rationale)

In Project 2 of your previous work, the repository configured `.github/workflows/alerts.yml` to run the market intelligence engine. Here is the unvarnished engineering breakdown of why that was chosen:

### A. The Big Advantages
1. **$0.00 Monthly Cost:** GitHub provides **2,000 free runner minutes per month** for private repositories (and unlimited free minutes for public repositories). For an hourly or 15-minute scheduled market scan, your hosting bill is literally zero.
2. **Independent Cloud Resilience:** If you live in an area with rolling power cuts, unstable residential Wi-Fi, or your Windows laptop goes to sleep, GitHub Actions does not care. It executes in Microsoft Azure's tier-4 data centers with 99.99% uptime.
3. **Zero Server Maintenance:** You do not have to manage a Linux operating system, patch OpenSSL security vulnerabilities, configure firewalls, or manage SSH keys.
4. **Hardware-Encrypted Secrets:** Your DeepSeek API keys and Telegram tokens are stored in **GitHub Repository Secrets**, encrypted via hardware security modules (HSMs). They are injected directly into environment memory during execution and never touch a public disk.

### B. The Real Limitations of GitHub Actions
1. **Not for High-Frequency / Sub-Second Trading:** GitHub Actions spins up on a **scheduled cron timer** (e.g., every 15 minutes or at the top of every hour). It cannot maintain a permanent, continuous WebSocket connection listening to price ticks every millisecond.
2. **Cron Scheduling Jitter:** GitHub Actions cron schedules are not guaranteed to fire at the exact millisecond `:00.000`. During peak cloud load, a job scheduled for 14:00 might start at 14:02. For a 1-hour candle breakout strategy, 60 seconds of jitter is harmless; for high-frequency scalping, it is unacceptable.
3. **Spin-Up Cold Start:** Each run takes approximately 15–20 seconds to boot the Ubuntu runner, clone the repository, and install dependencies before executing the 4-second market scan.

---

## 2. The 5 Viable Alternatives (Your Options Compared)

Here is how GitHub Actions stacks up against every other way to host S3ntinel:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                          S3NTINEL HOSTING SPECTRUM                          │
├─────────────────┬──────────────┬──────────────┬──────────────┬──────────────┤
│ OPTION          │ MONTHLY COST │ UPTIME / 24/7│ LATENCY      │ COMPLEXITY   │
├─────────────────┼──────────────┼──────────────┼──────────────┼──────────────┤
│ 1. GitHub Action│ $0.00        │ 99.99% (Cron)│ 15m - 1h     │ Very Low     │
│ 2. Linux VPS    │ $4 - $12/mo  │ 99.95% (Live)│ Sub-second   │ Medium-High  │
│ 3. ContainerPaaS│ $0 - $5/mo   │ 99.95% (Live)│ Real-Time    │ Low-Medium   │
│ 4. Raspberry Pi │ $0 ($70 once)│ Home Grid    │ Real-Time    │ Medium       │
│ 5. Home PC/Win  │ $0.00        │ When awake   │ Real-Time    │ Easiest      │
└─────────────────┴──────────────┴──────────────┴──────────────┴──────────────┘
```

---

### Option 1: Dedicated Linux VPS (Hetzner, DigitalOcean, Vultr)
* **How it works:** You rent a tiny virtual Linux server in Germany, Finland, or the US (e.g., Hetzner CX23 or DigitalOcean Droplet). You run `s3ntinel/daemon.py` as a `systemd` background service that stays connected 24/7.
* **Cost:** ~$4 to $12 per month.
* **Pros:** True persistent process, maintains persistent WebSockets to exchanges, zero cold starts, can run both the REST API and the continuous daemon concurrently.
* **Cons:** It eats a recurring monthly subscription from your bankroll, and you are responsible for securing the server (disabling root login, setting up UFW firewalls, fail2ban against brute-force SSH attacks).
* **When to choose this:** When your trading account grows beyond $1,000+ or when you have paying Copilot subscribers.

---

### Option 2: Modern Container PaaS (Fly.io / Railway / Render)
* **How it works:** You link your GitHub repo. They automatically build a lightweight Docker container from our repository and run it as a managed background worker.
* **Cost:** Free tier available; typically $3 to $5/month for low-RAM background workers.
* **Pros:** Deploys automatically on every `git push`. Automatically restarts your bot if it crashes. Zero server maintenance.
* **Cons:** File storage is ephemeral by default (requires attaching a small persistent volume for SQLite and `journal.jsonl` logs).
* **When to choose this:** The best modern compromise between ease of use and persistent 24/7 cloud uptime.

---

### Option 3: Dedicated Home Hardware (Raspberry Pi 4/5 or Mini PC)
* **How it works:** A tiny $60 credit-card-sized Linux computer plugged into your home router. It draws only 5W of electricity (less than $1 of power per year) and runs S3ntinel locally 24/7.
* **Cost:** ~$60 to $80 one-time purchase; $0 monthly recurring.
* **Pros:** 100% self-custody. Your exchange API keys never leave your house.
* **Cons:** Vulnerable to residential power outages or internet disconnects unless backed by a small mini-UPS battery backup.
* **When to choose this:** If you demand absolute non-custodial privacy and want zero monthly cloud subscriptions.

---

### Option 4: Serverless Cloud Functions (AWS Lambda / Google Cloud Run)
* **How it works:** An event bridge or CloudWatch rule triggers S3ntinel's tick function on every 1h candle close.
* **Cost:** Free tier covers millions of requests; practically $0.00.
* **Pros:** Fully managed, high availability.
* **Cons:** Requires external state storage (like Upstash Redis or DynamoDB) since serverless functions are stateless and terminate after execution.

---

### Option 5: Your Local Windows PC (Using `run_s3ntinel.bat`)
* **How it works:** Double-click `run_s3ntinel.bat` and let it run while you are using your computer.
* **Cost:** $0.00.
* **Pros:** Zero setup friction, instant visual dashboard on port 3000, easy to test.
* **Cons:** Only trades while your PC is awake and connected to the internet.

---

## 3. The Recommended Progression

You don't have to lock into one option forever. S3ntinel's architecture was designed so the engine runs identically across all of them:

1. **Today (Development & Verification):** Use your **Windows PC** (`run_s3ntinel.bat`) for fast visual testing, and **GitHub Actions** for automated 15-minute background monitoring without keeping your PC on.
2. **Next Stage (Beta & Closed Alpha):** Deploy the background daemon to **Fly.io or Railway** ($0–$4/mo) so it maintains live WebSockets without needing your PC.
3. **Enterprise Stage:** Deploy dedicated high-availability clusters on Hetzner / AWS VPC with isolated HSM key vaults.
