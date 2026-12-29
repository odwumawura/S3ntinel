// Audit B6/B7/B8 tests for the canonical hunt API (node --test).
// Upstream fetches are mocked; importing hunt.js must bind no port.
import { describe, test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import app, { __clearHuntCacheForTests } from './hunt.js';

// These tests share one mutable upstream mock + hunt cache, so they must
// run serially — concurrent top-level tests would reset each other's state.
const it = (name, fn) => test(name, { concurrency: false }, fn);

const state = {
  calls: 0,
  boostsCalls: 0,
  engineUp: false, // Render /health probe: default unreachable => fallback hunts (pre-existing tests)
  boostsOk: true,
  rugOk: true,
  rugMarkets: [{ lp: { lpLockedPct: 90 } }],
};

function resetUpstream() {
  state.calls = 0;
  state.boostsCalls = 0;
  state.engineUp = false;
  state.boostsOk = true;
  state.rugOk = true;
  state.rugMarkets = [{ lp: { lpLockedPct: 90 } }];
  __clearHuntCacheForTests();
}

// Keep the real fetch for calling the local test server; the mock below
// only intercepts the upstream DexScreener/RugCheck calls made by hunt.js.
const realFetch = globalThis.fetch.bind(globalThis);

globalThis.fetch = async (url) => {
  state.calls += 1;
  const u = String(url);
  if (u.includes('onrender.com/health')) {
    if (state.engineUp) return { ok: true, status: 200, json: async () => ({ status: 'HEALTHY' }) };
    throw new Error('connect ECONNREFUSED (engine down)');
  }
  if (u.includes('token-boosts/top')) {
    state.boostsCalls += 1;
    if (!state.boostsOk) return { ok: false, status: 503, json: async () => ({}) };
    return {
      ok: true, status: 200,
      json: async () => [{ chainId: 'solana', tokenAddress: 'Addr1' }],
    };
  }
  if (u.includes('latest/dex/tokens/')) {
    return {
      ok: true, status: 200,
      json: async () => ({
        pairs: [
          // pairs[0] is a thin/irrelevant pool — the healthy one is second.
          { baseToken: { name: 'Thin Pool', symbol: 'THIN', address: 'ThinAddr' }, liquidity: { usd: 500 }, volume: { h24: 10 }, priceUsd: '0.001', dexId: 'pumpswap' },
          // Quote-side pool: baseToken is SOL with huge liquidity — must
          // never be reported as the audited token.
          { baseToken: { name: 'Wrapped SOL', symbol: 'SOL', address: 'So11111111111111111111111111111111111111112' }, liquidity: { usd: 999999 }, volume: { h24: 10 }, priceUsd: '150', dexId: 'raydium' },
          { baseToken: { name: 'Good Pair', symbol: 'GOOD', address: 'Addr1' }, liquidity: { usd: 20000 }, volume: { h24: 9000 }, priceUsd: '0.01', dexId: 'raydium' },
        ],
      }),
    };
  }
  if (u.includes('rugcheck')) {
    if (!state.rugOk) return { ok: false, status: 503, json: async () => ({}) };
    return { ok: true, status: 200, json: async () => ({ token: {}, markets: state.rugMarkets }) };
  }
  throw new Error(`unexpected fetch: ${u}`);
};

let server;
let base;

describe('hunt api', { concurrency: false }, () => {
before(async () => {
  server = app.listen(0);
  await new Promise((resolve) => server.once('listening', resolve));
  base = `http://127.0.0.1:${server.address().port}`;
});

after(async () => {
  await new Promise((resolve) => server.close(resolve));
});

it('unknown route is 404 and triggers zero upstream calls', async () => {
  resetUpstream();
  const res = await realFetch(`${base}/does-not-exist`);
  assert.equal(res.status, 404);
  assert.equal(state.calls, 0);
});

it('POST /api/hunt is 405 and triggers zero upstream calls', async () => {
  resetUpstream();
  const res = await realFetch(`${base}/api/hunt`, { method: 'POST' });
  assert.equal(res.status, 405);
  assert.equal(state.calls, 0);
});

it('GET /health is cheap and triggers zero upstream calls', async () => {
  resetUpstream();
  const res = await realFetch(`${base}/health`);
  assert.equal(res.status, 200);
  assert.equal(state.calls, 0);
});

it('upstream boosts failure maps to non-200, not 200', async () => {
  resetUpstream();
  state.boostsOk = false;
  const res = await realFetch(`${base}/api/hunt`);
  const body = await res.json();
  assert.equal(res.status, 502);
  assert.equal(body.status, 'PARTIAL');
});

it('RugCheck failure excludes the token (never 85%-safe by default)', async () => {
  resetUpstream();
  state.rugOk = false;
  const res = await realFetch(`${base}/api/hunt`);
  const body = await res.json();
  assert.equal(res.status, 200);
  assert.equal(body.gems.length, 0);
  assert.equal(body.tokens_unverified, 1);
});

it('happy path picks the highest-liquidity pair', async () => {
  resetUpstream();
  const res = await realFetch(`${base}/api/hunt`);
  const body = await res.json();
  assert.equal(res.status, 200);
  assert.equal(body.status, 'SUCCESS');
  assert.equal(body.gems.length, 1);
  assert.equal(body.gems[0].liquidity_usd, 20000);
  assert.equal(body.gems[0].symbol, 'GOOD');
  // RugCheck OK, authorities renounced, LP 90% locked: base score 15 → 85%.
  assert.equal(body.gems[0].safety_percentage, 85);
  // Engine unreachable in this mock => served as marked fallback (D2).
  assert.equal(body.fallback, true);
  assert.equal(body.gems[0].volume_24h_usd, 9000);
});

it('engine online => 503 ENGINE_ONLINE and zero hunt upstream calls', async () => {
  resetUpstream();
  state.engineUp = true;
  const res = await realFetch(`${base}/api/hunt`);
  const body = await res.json();
  assert.equal(res.status, 503);
  assert.equal(body.status, 'ENGINE_ONLINE');
  assert.equal(body.fallback, false);
  assert.equal(state.boostsCalls, 0);
});

it('unknown LP lock status is penalised like the Python scanner', async () => {
  resetUpstream();
  state.rugMarkets = [];
  const res = await realFetch(`${base}/api/hunt`);
  const body = await res.json();
  assert.equal(res.status, 200);
  assert.equal(body.gems.length, 1);
  // Base 15 + 20 for unverified LP lock → 65% (never silently "healthy").
  assert.equal(body.gems[0].safety_percentage, 65);
});
});
