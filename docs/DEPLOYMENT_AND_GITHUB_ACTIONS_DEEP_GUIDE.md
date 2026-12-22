# S3ntinel: Deep Deployment & GitHub Actions Guide
**Grounded in Official Documentation, Production Schedulers & Cloud Security**

---

## 1. How GitHub Actions 24/7 Cloud Execution Works

You don't need an expensive VPS or a PC left running to execute S3ntinel's hourly market checks. S3ntinel includes **`.github/workflows/s3ntinel_cloud_runner.yml`**, which executes in Microsoft Azure data centers on GitHub's free runner tier.

### The Lifecycle of an Automated Cloud Tick:
```text
At :00 of every hour (0 * * * *)
              │
              ▼
1. GitHub spins up an Ubuntu 22.04 / 24.04 virtual machine.
2. Clones your S3ntinel repository.
3. Injects encrypted secrets (Telegram tokens, DeepSeek keys) into memory.
4. Executes: python -c "from s3ntinel.daemon import run_daemon_tick; run_daemon_tick()"
   • Pulls latest 1h candle.
   • Ingests 18 live telemetry sources.
   • Checks for breakouts on BTC, ETH, and SOL.
   • Updates active trailing stops.
   • Dispatches Telegram alert if an opportunity triggers.
5. Persists state back to git:
   • Commits engine/s3ntinel/state and engine/outputs/journal.jsonl
   • Pushes back to main with [skip ci] so the commit does not trigger an infinite loop.
6. The virtual machine terminates.
```

---

## 2. Step-by-Step: Enabling GitHub Actions (Takes 3 Minutes)

### Step 1: Add Your Secrets in GitHub
1. Go to your repository on GitHub: `https://github.com/odwumawura/S3ntinel`.
2. Click **Settings** (top right gear icon).
3. In the left sidebar, click **Secrets and variables** ➔ **Actions**.
4. Click the green button: **New repository secret**.
5. Add your secrets one by one:
   * `TELEGRAM_BOT_TOKEN` : Your Telegram bot token from `@BotFather`.
   * `TELEGRAM_CHAT_ID` : Your numeric Chat ID from `@userinfobot`.
   * `LLM_API_KEY` : Your DeepSeek API key (e.g., `sk-...`).
   * `LLM_PROVIDER` : `deepseek` (or leave empty for `mock`).

### Step 2: Grant Workflow Write Permissions
GitHub Actions needs permission to save trade history back to your repository:
1. Under **Settings** ➔ **Actions** ➔ **General**.
2. Scroll down to **Workflow permissions**.
3. Select **Read and write permissions**.
4. Click **Save**.

### Step 3: Trigger Your First Cloud Run
1. Click the **Actions** tab at the top of your GitHub repository.
2. In the left menu, select **S3ntinel 24/7 Cloud Market Runner**.
3. Click the **Run workflow** dropdown on the right, then click the green **Run workflow** button.
4. Click into the running job to watch S3ntinel pull live market feeds and log decisions in real time!
5. From now on, GitHub will automatically wake up and run S3ntinel at the top of every hour (`0 * * * *`).

---

## 3. Step-by-Step: Deploying the Web Terminal to Vercel (Takes 2 Minutes)

Vercel provides a free global CDN with automatic SSL, giving you a fast web terminal that you can open from your phone anywhere in the world.

### Step 1: Import Your Repository
1. Log into your account at [vercel.com](https://vercel.com/).
2. Click **Add New...** ➔ **Project**.
3. Find **`S3ntinel`** in your list of GitHub repositories and click **Import**.

### Step 2: Configure the Root Directory (Crucial Step!)
Because S3ntinel is organized as a clean monorepo (`engine/`, `dashboard/`, `docs/`), you must tell Vercel where the web application lives:
1. Under **Root Directory**, click **Edit**.
2. Select **`dashboard`** and click **Continue**.
3. Vercel automatically detects the **Vite** framework preset:
   * *Build Command:* `npm run build`
   * *Output Directory:* `dist`
   * *Install Command:* `npm install`

### Step 3: Click Deploy
1. Click the blue **Deploy** button.
2. Vercel will build the React 19 + Tailwind v4 terminal in ~30 seconds.
3. You will receive a permanent public HTTPS URL (e.g., `https://s3ntinel-odwumawura.vercel.app`).
4. Bookmark this link on your phone’s home screen to access Lite Mode, Copilot Mode, Expert Cockpit, and the Degen Sniper workstation anywhere.

---

## 4. How the Cloud Runner and Vercel Work Together

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                       S3NTINEL ZERO-COST CLOUD TOPOLOGY                     │
├─────────────────────────────────────────────────────────────────────────────┤
│ 1. THE WEB TERMINAL (Hosted on Vercel):                                     │
│    • Public HTTPS URL on your phone or desktop.                             │
│    • Switch between Lite, Copilot, Expert, and Degen Sniper modes.          │
│    • Interactive Strategy Sandbox & Anti-Rug scans.                         │
│                                                                             │
│ 2. THE SCHEDULED BRAIN (Hosted on GitHub Actions):                          │
│    • Wakes up at the top of every hour (0 * * * *).                         │
│    • Evaluates breakouts, DeepSeek VETO gate, and trailing stops.           │
│    • Commits state changes back to GitHub.                                  │
│                                                                             │
│ 3. THE NOTIFICATION DISPATCH (Telegram API):                                │
│    • Buzzes your phone instantly when a high-conviction breakout or        │
│      macro contradiction occurs.                                            │
└─────────────────────────────────────────────────────────────────────────────┘
```
This entire production topology costs **$0.00/month**, runs with 99.99% cloud uptime, and does not require your personal PC to stay awake.
