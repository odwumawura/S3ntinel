# S3ntinel: Cloud & Serverless Deployment Guide
**AWS Lambda, Vercel Crons, and Container PaaS: Mechanics, Feasibility & Costs**

---

## 1. Can Vercel or AWS Lambda Run S3ntinel?

**Yes, but with critical architectural differences between stateless serverless and persistent workers.**

Here is the direct answer to your question:
> *"Also serverless functions AWS lambda... something like vercel too can do?"*

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                       SERVERLESS vs. PERSISTENT WORKER                      │
├───────────────────────────────┬─────────────────────────────────────────────┤
│ SERVERLESS (AWS Lambda/Vercel)│ PERSISTENT WORKER (Pi / Fly.io / VPS)       │
├───────────────────────────────┼─────────────────────────────────────────────┤
│ • Wakes up on a cron timer    │ • Stays online 24/7 in memory               │
│ • Runs for 4 seconds          │ • Maintains live WebSocket price streams    │
│ • Shuts down immediately      │ • Retains local state & SQLite files        │
│ • STATE IS WIPED on exit      │ • Zero cold-start latency                   │
│ • Requires Cloud DB (Redis)   │ • Works with local JSON/SQLite on disk      │
└───────────────────────────────┴─────────────────────────────────────────────┘
```

---

## 2. Vercel Serverless Functions & Cron Jobs: What Works and What Doesn't

### A. How Vercel Cron Works
Vercel allows you to trigger a Serverless Function on a recurring schedule by adding a `crons` array to your `vercel.json` configuration file:

```json
{
  "crons": [
    {
      "path": "/api/cron/tick",
      "schedule": "0 * * * *"
    }
  ]
}
```
When triggered, Vercel makes an automated HTTP GET request to your endpoint, running your market scan and DeepSeek evaluation.

### B. The Vercel Plan Trap (Crucial Gotcha!)
* **Vercel Hobby (Free Plan):**
  * Cron jobs are **strictly limited to ONCE PER DAY** (e.g., `0 8 * * *`).
  * If you attempt to deploy an hourly (`0 * * * *`) or 15-minute (`*/15 * * * *`) cron on a free Hobby plan, Vercel **rejects your deployment** with the error:  
    `"Hobby accounts are limited to daily cron jobs. This cron expression would run more than once per day."`
  * Furthermore, Hobby cron execution timing has up to $\pm 59$ minutes of scheduling variance.
* **Vercel Pro ($20/month):**
  * Allows per-minute and hourly cron schedules with precise timing.

### C. The Stateless Problem: Where Does State Go?
A Vercel Serverless Function terminates as soon as it returns a response. If your bot writes to `engine_state.json` or `journal.jsonl` on disk, **that file is permanently deleted when the container shuts down.**
* **The Solution for Vercel Serverless:**
  You must store S3ntinel's state in a free cloud serverless database:
  1. **Upstash Redis (Free Tier):** Key-value store for active positions, trailing stop prices, and circuit-breaker flags.
  2. **Supabase PostgreSQL (Free Tier):** Structured storage for audit logs, user preferences, and signals.

---

## 3. AWS Lambda + Amazon EventBridge: The True Free Serverless Stack

Unlike Vercel Hobby, **AWS Lambda allows per-minute or hourly cron triggers completely free forever** under the AWS Free Tier (1,000,000 free invocations and 3.2 million seconds of compute time per month).

### The AWS Lambda Architecture:
```text
┌──────────────────────┐        ┌──────────────────────┐        ┌──────────────────────┐
│  AMAZON EVENTBRIDGE  │ ──────>│   AWS LAMBDA (ARM64) │ ──────>│  AWS DYNAMODB / S3   │
│ (Hourly Cron Trigger)│        │ (Runs S3ntinel Tick) │        │ (Stores State & Logs)│
└──────────────────────┘        └──────────┬───────────┘        └──────────────────────┘
                                           │
                                           ▼ (If Breakout Found)
                                ┌──────────────────────┐
                                │   TELEGRAM / COPILOT │
                                │ (Pushes Phone Alert) │
                                └──────────────────────┘
```

### Step-by-Step Setup:
1. **Package S3ntinel as a Container:** Package `engine/` into an AWS Lambda container image using Python 3.11/3.12 ARM64 (Graviton2 is cheaper and faster).
2. **EventBridge Rule:** Configure a schedule expression: `cron(0 * * * ? *)` (fires at minute 0 of every hour UTC).
3. **State Storage:** Connect `boto3` to store `engine_state.json` in a free DynamoDB table or an S3 bucket.
4. **Monthly Cost:** **$0.00**. An hourly scan runs 720 times a month, using less than 0.1% of your free tier.

---

## 4. Modern Container PaaS (Fly.io / Railway): The Best Cloud Middle Ground

If you want a **true, persistent 24/7 cloud server** without managing Linux firewalls or paying $20/month for Vercel Pro:

### Fly.io / Railway
* **How it works:** You deploy S3ntinel using our existing Docker configuration.
* **Why it beats pure serverless:**
  * It stays running continuously in memory (no cold starts, supports persistent WebSockets).
  * You can attach a small 1 GB persistent disk volume (`fly volumes create s3ntinel_data`), so SQLite and `journal.jsonl` persist across reboots.
* **Cost:** Free tier or ~$2 to $4/month for a 256MB micro-worker.

---

## 5. Master Architecture Recommendation

Here is how the components assemble into a complete, scalable product:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                        RECOMMENDED PRODUCTION TOPOLOGY                      │
├─────────────────────────────────────────────────────────────────────────────┤
│ 1. USER INTERFACE: Vercel (Free Hobby Plan)                                 │
│    • Hosts Next.js / React S3ntinel Dashboard (Lite, Copilot & Expert)      │
│    • Global Edge CDN, custom domain, instant mobile accessibility           │
│                                                                             │
│ 2. CONTINUOUS INTELLIGENCE ENGINE: Raspberry Pi 3B+ OR AWS Lambda/Fly.io    │
│    • Ingests 18 feeds every hour                                            │
│    • Evaluates breakouts & DeepSeek VETO gate                               │
│    • Ratchets trailing stops and checks stop-loss breaches                  │
│                                                                             │
│ 3. ALERT & ACTION LAYER: Telegram Bot API + Webhook Gateway                 │
│    • Dispatches real-time Opportunity Cards & Panic Triggers to your phone  │
└─────────────────────────────────────────────────────────────────────────────┘
```
