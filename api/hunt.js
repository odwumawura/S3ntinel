import express from 'express';
import { pathToFileURL } from 'node:url';

// Canonical hunt implementation (audit B8): this is the ONLY copy.
// api/api/hunt.js, api/index.js and dashboard/api/hunt.js were duplicates
// (three byte-identical Express copies + one divergent http twin) and
// have been deleted.
//
// FALLBACK-ONLY ROLE (owner decision 2026-12-29, UI_REDESIGN_SPEC D2):
// the Render engine's /api/sniper/hunt is primary. This function probes
// the engine /health first and refuses to hunt while the engine answers
// (503 ENGINE_ONLINE, zero upstream calls) — it only hunts when the
// engine is unreachable, and marks payloads fallback:true. Execution
// (approve/execute) always requires the engine; this is discovery only.

const CACHE_TTL_MS = 45_000;
let huntCache = { at: 0, data: null };

export function __clearHuntCacheForTests() {
  huntCache = { at: 0, data: null };
}

function httpStatusFor(payload) {
  // Failures are failures: PARTIAL/ERROR must not masquerade as HTTP 200
  // (audit B6 — the previous version returned 502 here, then regressed).
  return payload.status === 'SUCCESS' ? 200 : 502;
}

async function auditBoostedToken(b) {
  try {
    const pairRes = await fetch(`https://api.dexscreener.com/latest/dex/tokens/${b.tokenAddress}`, {
      signal: AbortSignal.timeout(3500),
      headers: { 'User-Agent': 's3ntinel/1.0' }
    });
    if (!pairRes.ok) return null;
    const pairData = await pairRes.json();
    const pairs = Array.isArray(pairData.pairs) ? pairData.pairs : [];
    if (!pairs.length) return null;

    // Highest-liquidity pair *for this token as baseToken*, not pairs[0]
    // (audit B7): pairs where the token is quote-side (e.g. SOL/TOKEN)
    // have a different baseToken and must not be reported as this token.
    const target = String(b.tokenAddress).toLowerCase();
    const ownPairs = pairs.filter(pair =>
      String(pair?.baseToken?.address || '').toLowerCase() === target);
    const pool = ownPairs.length ? ownPairs : pairs;
    const p = pool.reduce((best, cur) =>
      Number(cur?.liquidity?.usd || 0) > Number(best?.liquidity?.usd || 0) ? cur : best, pool[0]);

    const liq = Number(p.liquidity?.usd || 0);
    const vol24h = Number(p.volume?.h24 || 0);
    const price = Number(p.priceUsd || 0);
    if (liq < 10000) return null;

    // Fail-closed anti-rug (audit B1): if RugCheck cannot be reached or
    // errors, the token is EXCLUDED — never defaulted to "not a honeypot,
    // mint renounced, 85% safe".
    let rug;
    try {
      const rugRes = await fetch(`https://api.rugcheck.xyz/v1/tokens/${b.tokenAddress}/report`, {
        signal: AbortSignal.timeout(3000),
        headers: { 'User-Agent': 's3ntinel/1.0' }
      });
      if (!rugRes.ok) return { unverified: true };
      rug = await rugRes.json();
    } catch (e) {
      return { unverified: true };
    }

    let isHoneypot = false;
    let mintRenounced = true;
    let rugScore = 15;
    if (rug.token?.freezeAuthority) {
      isHoneypot = true;
      rugScore += 50;
    }
    if (rug.token?.mintAuthority) {
      mintRenounced = false;
      rugScore += 25;
    }

    // LP-lock check, aligned with the Python scanner: unlocked or unknown
    // LP lock status costs +20 (unknown is not "locked").
    const markets = Array.isArray(rug.markets) ? rug.markets : [];
    const lpLockedPct = Number(markets[0]?.lp?.lpLockedPct);
    if (!markets.length || !Number.isFinite(lpLockedPct) || lpLockedPct < 20) {
      rugScore += 20;
    }

    const safetyPct = Math.max(0, Math.min(100, 100 - rugScore));

    return {
      address: b.tokenAddress,
      name: p.baseToken?.name || 'Meme Coin',
      symbol: p.baseToken?.symbol || 'MEME',
      price_usd: price,
      liquidity_usd: liq,
      volume_24h_usd: vol24h,
      volume_24h_usd: vol24h,
      safety_percentage: safetyPct,
      is_honeypot: isHoneypot,
      mint_renounced: mintRenounced,
      dex_id: p.dexId || 'pumpswap',
      timestamp_utc: new Date().toISOString()
    };
  } catch (err) {
    return null;
  }
}

export async function huntTokens() {
  const now = Date.now();
  if (huntCache.data && now - huntCache.at < CACHE_TTL_MS) {
    return { ...huntCache.data, cached: true };
  }

  let payload;
  try {
    const boostRes = await fetch('https://api.dexscreener.com/token-boosts/top/v1', {
      signal: AbortSignal.timeout(4000),
      headers: { 'User-Agent': 's3ntinel/1.0' }
    });
    if (!boostRes.ok) {
      // Not cached: transient upstream failures retry on the next request.
      return { status: 'PARTIAL', error: 'Failed to fetch DexScreener boosts', gems: [], tokens_unverified: 0 };
    }
    const boosts = await boostRes.json();
    const solBoosts = (boosts || []).filter(b => b.chainId === 'solana').slice(0, 4);

    // Bounded parallel audit instead of a fully sequential loop (audit B7).
    const results = await Promise.all(solBoosts.map(auditBoostedToken));
    const audited = results.filter(r => r && !r.unverified);
    const unverified = results.filter(r => r && r.unverified).length;

    payload = {
      status: 'SUCCESS',
      timestamp_utc: new Date().toISOString(),
      tokens_audited: audited.length,
      tokens_unverified: unverified,
      gems: audited
    };
  } catch (e) {
    payload = { status: 'ERROR', message: e.message, gems: [], tokens_unverified: 0 };
  }

  // Only cache successful payloads; transient failures retry next request.
  if (payload.status === 'SUCCESS') {
    huntCache = { at: now, data: payload };
  }
  return payload;
}

const app = express();
const port = parseInt(process.env.PORT || '3000', 10);

app.use((req, res, next) => {
  res.header('Access-Control-Allow-Origin', '*');
  res.header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.header('Access-Control-Allow-Headers', 'Content-Type, Authorization');
  if (req.method === 'OPTIONS') {
    return res.status(200).end();
  }
  next();
});

// Cheap liveness probe — must never trigger an upstream hunt.
app.get('/health', (req, res) => {
  res.json({ status: 'ok', service: 's3ntinel-api' });
});

// Engine reachability gate: any HTTP answer from our own /health
// (200 HEALTHY or 503 DEGRADED) means the engine is present and its
// /api/sniper/hunt is canonical — stand down. Timeout/unreachable
// (incl. Render free-tier sleep) is the only path to a fallback hunt.
const ENGINE_HEALTH_URL = () =>
  process.env.RENDER_HEALTH_URL || 'https://s3ntinel.onrender.com/health';

async function engineReachable() {
  try {
    const res = await fetch(ENGINE_HEALTH_URL(), { signal: AbortSignal.timeout(4000) });
    return res.status === 200 || res.status === 503;
  } catch {
    return false;
  }
}

app.get('/api/hunt', async (req, res) => {
  if (await engineReachable()) {
    return res.status(503).json({
      status: 'ENGINE_ONLINE',
      fallback: false,
      message: 'Render engine is reachable; use GET /api/sniper/hunt on the engine.',
    });
  }
  const data = await huntTokens();
  data.fallback = true;
  data.engine = 'vercel-serverless';
  res.status(httpStatusFor(data)).json(data);
});

// Wrong method on the one real route → 405, not a silent hunt (audit B6).
app.all('/api/hunt', (req, res) => {
  res.setHeader('Allow', 'GET, OPTIONS');
  res.status(405).json({ status: 'ERROR', message: 'Method not allowed on /api/hunt (use GET)' });
});

// Everything else is a plain 404 and triggers zero upstream calls.
app.use((req, res) => {
  res.status(404).json({ status: 'ERROR', message: 'Not found' });
});

// Only bind a port when run as the entrypoint — importing this module
// (tests, serverless adapters) must have no side effects (audit B8).
const isMainModule = process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href;
if (isMainModule) {
  app.listen(port, () => {
    console.log(`S3ntinel Express API listening on port ${port}`);
  });
}

export default app;
