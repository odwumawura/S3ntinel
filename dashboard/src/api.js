/* Engine-only data access (docs/UI_REDESIGN_SPEC.md §2/§3).
 *
 * Every figure in the UI comes from these endpoints. No seeded data,
 * no browser-direct exchange calls, no invented numbers: failures throw
 * with the engine's own message so panels can show an honest error.
 * Production sets VITE_API_URL to the Render engine origin; dev uses
 * the vite proxy (/api → localhost:8000).
 */
const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');
// F1: shared-secret API token (engine env S3NTINEL_API_TOKEN). Two
// sources, device token wins:
//  1. Device token — pasted by the owner in Settings, stored only in
//     this browser's localStorage. Rotations need no redeploy, and
//     the secret never ships inside the public JS bundle.
//  2. Build token — legacy VITE_S3NTINEL_API_TOKEN baked at build
//     time (kept as fallback so existing deployments keep working).
// Local dev (Vite proxy / loopback, engine token unset) needs none.
const API_TOKEN_KEY = 's3ntinel.apiToken';
const BUILD_TOKEN = (import.meta.env.VITE_S3NTINEL_API_TOKEN || '').trim();

export function storedApiToken() {
  try { return (localStorage.getItem(API_TOKEN_KEY) || '').trim(); } catch { return ''; }
}

export function apiTokenSource() {
  if (storedApiToken()) return 'device';
  if (BUILD_TOKEN) return 'build';
  return 'none';
}

export function setStoredApiToken(value) {
  const clean = String(value || '').trim();
  try {
    if (clean) localStorage.setItem(API_TOKEN_KEY, clean);
    else localStorage.removeItem(API_TOKEN_KEY);
  } catch { /* private mode: token simply won't persist */ }
  return clean;
}

export function clearStoredApiToken() {
  try { localStorage.removeItem(API_TOKEN_KEY); } catch { /* ignore */ }
}

function currentApiToken() {
  return storedApiToken() || BUILD_TOKEN;
}

async function request(path, opts = {}) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 30000);
  const token = currentApiToken();
  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'X-API-Token': token } : {}),
      },
      signal: ctl.signal,
      ...opts,
    });
  } catch (e) {
    clearTimeout(timer);
    const err = new Error(e?.name === 'AbortError'
      ? 'Engine took too long to answer (it may be waking up).'
      : 'Could not reach the engine.');
    err.code = 'network';
    throw err;
  }
  clearTimeout(timer);
  let body = null;
  try { body = await res.json(); } catch { body = null; }
  if (!res.ok) {
    const err = new Error(
      body?.message || body?.reason || body?.error || `Engine returned ${res.status}`,
    );
    err.status = res.status;
    err.body = body;
    err.path = path;
    throw err;
  }
  return body;
}

const get = (path) => request(path);
const post = (path, data) => request(path, {
  method: 'POST',
  body: JSON.stringify(data || {}),
});

export const api = {
  status: () => get('/api/status'),
  telemetry: () => get('/api/telemetry'),
  watchlistScan: () => get('/api/watchlist'),
  chart: (symbol, timeframe, limit = 80) =>
    get(`/api/chart?symbol=${encodeURIComponent(symbol)}&timeframe=${encodeURIComponent(timeframe)}&limit=${limit}`),

  copilotApprove: (payload) => post('/api/copilot/approve', payload || {}),
  copilotDismiss: () => post('/api/copilot/dismiss', {}),
  operatingMode: (payload) => post('/api/operating-mode', payload),
  riskConfig: () => get('/api/risk/config'),
  riskUpdate: (profile) => post('/api/risk/config', profile),

  systemHealth: () => get('/api/system/health'),
  feedCheck: () => get('/api/system/feed-check'),
  trackedTokens: () => get('/api/tokens/tracked'),
  listingReport: () => get('/api/listing-watch/report'),
  journal: () => get('/api/journal'),
  tradeHistory: () => get('/api/trade-history'),
  memeGate: () => get('/api/meme/gate'),
  learner: () => get('/api/brain/learning'),
  reflection: () => get('/api/reflection/report'),
  seasonStatus: () => get('/api/season/status'),
  seasonStart: () => post('/api/season/start', {}),
  seasonEnd: () => post('/api/season/end', {}),
  researchStatus: () => get('/api/research/status'),
  evidenceReview: () => get('/api/evidence-review'),
  agenticInventory: () => get('/api/agentic/inventory'),
  agenticCalibration: () => get('/api/agentic/calibration'),
  agenticStrategistProposals: () => get('/api/agentic/strategist/proposals'),
  agenticStrategistTransition: (id, action) => post('/api/agentic/strategist/transition', { id, action }),
  agenticDigest: () => get('/api/agentic/digest'),
  agenticTasks: () => get('/api/agentic/tasks'),
  agenticEval: () => get('/api/agentic/eval'),
  agenticTaskEnqueue: (payload) => post('/api/agentic/tasks', payload),
  researchCreateHypothesis: (statement, detector) => post('/api/research/hypothesis', { statement, detector }),
  researchTransition: (id, action) => post('/api/research/hypothesis/transition', { id, action }),
  smartMoneyStatus: () => get('/api/smartmoney/status'),
  smartMoneyWallets: (action, address, label) => post('/api/smartmoney/wallets', { action, address, label }),

  futuresStatus: () => get('/api/futures/status'),
  futuresOpen: (payload) => post('/api/futures/paper/open', payload),
  futuresClose: (position_id) => post('/api/futures/paper/close', { position_id }),
  futuresMark: () => post('/api/futures/paper/mark', {}),

  sniperScan: (address) => post('/api/sniper/scan', { address }),
  sniperApprove: (address, amount_usd) => post('/api/sniper/approve', { address, amount_usd }),
  sniperExecute: (payload) => post('/api/sniper/execute', payload),
  hunt: () => get('/api/sniper/hunt'),
  trending: () => get('/api/sniper/trending'),

  killSwitch: (enabled) => post('/api/kill-switch', { enabled }),
  panicExit: () => post('/api/panic-exit', {}),
  learnerToggle: (enabled) => post('/api/brain/learning/toggle', { enabled }),
  learnerAnalyze: () => post('/api/brain/learning/analyze', {}),
  learnerAdopt: (insight_id) => post('/api/brain/learning/adopt', { insight_id }),
  learnerReject: (insight_id) => post('/api/brain/learning/reject', { insight_id }),
  learnerReset: () => post('/api/brain/learning/reset', {}),
  alerts: () => get('/api/alerts'),
  createAlert: (payload) => post('/api/alerts', payload),
  deleteAlert: (id) => request(`/api/alerts?id=${encodeURIComponent(id)}`, { method: 'DELETE' }),
  watchPrefs: () => get('/api/watch-prefs'),
  setStar: (id, starred) => post('/api/watch-prefs/star', { id, starred }),
  notifications: () => get('/api/notifications?limit=30'),
  notificationsRead: (payload) => post('/api/notifications/read', payload),
  chat: (message, detail) => post('/api/chat', { message, detail }),

  instruct: (payload) => post('/api/copilot/instruct', payload),
  manualEntry: (payload) => post('/api/expert/manual-entry', payload),
  fundingCarry: (payload) => post('/api/funding-carry/simulate', payload),
  whales: () => get('/api/whales'),
  backtest: (payload) => post('/api/backtest/custom', payload),
};

/* Gated hunt fallback (PR #26): only reached when the engine hunt fails.
 * The Vercel function refuses while the engine answers, so this can
 * never shadow the primary path. Same-origin deployments only. */
export async function huntFallback() {
  const res = await fetch('/api/hunt');
  const body = await res.json().catch(() => null);
  if (!res.ok || !body) throw new Error('Fallback hunt unavailable');
  return body;
}

export function errText(e, fallback = 'Something went wrong.') {
  if (!e) return fallback;
  if (e.body?.message) return e.body.message;
  if (e.body?.error && typeof e.body.error === 'string') return e.body.error;
  return e.message || fallback;
}
