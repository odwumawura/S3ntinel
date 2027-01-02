/* Formatting helpers — display only, never used for decisions. */

export const money = (v, digits) => {
  if (v == null || Number.isNaN(Number(v))) return '—';
  const n = Number(v);
  const d = digits ?? (Math.abs(n) >= 1000 ? 0 : Math.abs(n) >= 1 ? 2 : 4);
  return `$${n.toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: Math.min(d, 2) === 0 ? 0 : Math.min(d, 2) })}`;
};

export const signedMoney = (v) => {
  if (v == null || Number.isNaN(Number(v))) return '—';
  const n = Number(v);
  return `${n > 0 ? '+' : n < 0 ? '−' : ''}$${Math.abs(n).toFixed(2)}`;
};

export const num = (v, d = 2) => {
  if (v == null || Number.isNaN(Number(v))) return '—';
  return Number(v).toLocaleString(undefined, { maximumFractionDigits: d });
};

export const pct = (v, d = 1) => {
  if (v == null || Number.isNaN(Number(v))) return '—';
  const n = Number(v);
  return `${n >= 0 ? '+' : ''}${n.toFixed(d)}%`;
};

/* epoch seconds | epoch ms | ISO string → ms, or NaN */
export const parseTime = (v) => {
  if (v == null) return NaN;
  if (typeof v === 'number') return v < 1e12 ? v * 1000 : v;
  const t = Date.parse(v);
  return t;
};

export const fmtAge = (s) => {
  if (s == null || Number.isNaN(s)) return '—';
  if (s < 5) return 'just now';
  if (s < 60) return `${Math.floor(s)}s ago`;
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
};

export const ago = (v, now = Date.now()) => {
  const t = parseTime(v);
  if (Number.isNaN(t)) return '—';
  return fmtAge(Math.max(0, (now - t) / 1000));
};

export const timeOfDay = (v) => {
  const t = parseTime(v);
  if (Number.isNaN(t)) return '—';
  return new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false });
};

export const dateOf = (v) => {
  const t = parseTime(v);
  if (Number.isNaN(t)) return '—';
  return new Date(t).toLocaleDateString([], { month: 'short', day: 'numeric' });
};

export const dateTimeOf = (v) => {
  const t = parseTime(v);
  if (Number.isNaN(t)) return '—';
  return `${dateOf(v)} ${timeOfDay(v)}`;
};

export const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

/* Side of a pending signal: the daemon stores no side field — a stop
 * below entry means long, above means short. Mechanical, not guessed. */
export const signalSide = (sig) => {
  if (!sig) return null;
  if (sig.side) return String(sig.side).toUpperCase();
  const entry = Number(sig.price);
  const stop = Number(sig.stop_loss);
  if (Number.isFinite(entry) && Number.isFinite(stop)) return stop < entry ? 'LONG' : 'SHORT';
  const d = String(sig.deepseek_decision || '').toUpperCase();
  if (d.includes('SHORT') || d.includes('SELL')) return 'SHORT';
  if (d.includes('LONG') || d.includes('BUY')) return 'LONG';
  return null;
};

/* Journal event → plain words (the raw event stays visible in Expert). */
const EVENT_LABELS = {
  POSITION_OPENED: 'Paper trade opened',
  POSITION_CLOSED: 'Paper trade closed',
  EMERGENCY_KILL_SWITCH: 'Panic exit — positions closed, trading stopped',
  SIGNAL_DISMISSED: 'Suggestion dismissed',
  SIGNAL_EXPIRED: 'Suggestion expired — no decision made',
  AUTO_EXEC_REFUSED_MODE: 'Auto entry refused by mode rules',
  OPERATING_MODE_CHANGED: 'Operating mode changed',
  TYPE_SETTINGS_CHANGED: 'Trading types changed',
  RISK_PROFILE_UPDATED: 'Risk settings updated',
  MEME_APPROVAL_GRANTED: 'Meme approval granted (you)',
  MOONBAG_SNIPE_OPENED: 'Meme paper trade opened (approved)',
  MOONBAG_CAPITAL_RECOVERED: 'Moonbag: stake recovered at 2×',
  MOONBAG_TIME_STOP_SHADOW: 'Moonbag time-stop shadow (would have exited — evidence only)',
  MOONBAG_EXITED: 'Meme paper trade closed',
  LISTING_CANDIDATE_DETECTED: 'New listing announcement detected',
  LISTING_DETECTED: 'Listing confirmed on exchange',
  MANUAL_ENTRY_OPENED: 'Expert manual paper entry',
  LEARNING_TOGGLED: 'Learning lab toggled',
};

export const eventLabel = (e, data) => {
  // Kind-aware for listing detections: historical journal rows include
  // "other" announcements (help articles) journaled before the watcher
  // gated journaling to list/delist — label them honestly, never as
  // "new listing".
  if (e === 'LISTING_CANDIDATE_DETECTED') {
    if (data?.kind === 'delist') return 'Delisting announcement detected';
    if (data?.kind === 'other') return 'Announcement (not a listing)';
  }
  return EVENT_LABELS[e] || cap(String(e || '').replace(/_/g, ' ').toLowerCase());
};

export const EVENT_GROUPS = {
  Decisions: ['SIGNAL_DISMISSED', 'SIGNAL_EXPIRED', 'AUTO_EXEC_REFUSED_MODE',
    'MEME_AUTO_REFUSED_ELIGIBILITY', 'MOONBAG_TIME_STOP_SHADOW',
    'OPERATING_MODE_CHANGED', 'TYPE_SETTINGS_CHANGED', 'RISK_PROFILE_UPDATED',
    'MEME_APPROVAL_GRANTED'],
  Trades: ['POSITION_OPENED', 'POSITION_CLOSED', 'MOONBAG_SNIPE_OPENED',
    'MOONBAG_CAPITAL_RECOVERED', 'MOONBAG_TRANCHE_SOLD', 'MOONBAG_EXITED', 'MANUAL_ENTRY_OPENED',
    'LISTING_EXITED', 'SHADOW_EXITED', 'FUTURES_CLOSED',
    'FUTURES_OPENED', 'FUNDING_CARRY_OPENED'],
};

export const eventGroup = (e) => {
  if (EVENT_GROUPS.Decisions.includes(e)) return 'Decision';
  if (EVENT_GROUPS.Trades.includes(e)) return 'Trade';
  return 'Update';
};

export const shortAddr = (a) => {
  if (!a) return '—';
  const s = String(a);
  return s.length > 14 ? `${s.slice(0, 6)}…${s.slice(-4)}` : s;
};

export const pairLabel = (sym) =>
  sym ? String(sym).replace(/USDT$/, '/USDT').replace('USDT', 'USDT') : '—';

// Owner UX ask: funds visible everywhere + history of all trades.
// Shared by Journal / Memes / listing surfaces so the lanes read
// identically everywhere (labelled by kind, never conflated).
export const HISTORY_KINDS = {
  majors: 'Majors',
  meme: 'Meme',
  listing: 'Listing',
  futures: 'Futures paper',
  shadow: 'Shadow research',
};

export const kindOfTrade = (t) => {
  if (t && typeof t === 'object' && t.kind) return t.kind;
  return 'majors';
};

export const kindLabel = (kind) =>
  HISTORY_KINDS[kind] || HISTORY_KINDS.majors;

// Short human reason text for a closed-trade row.
export const reasonLabel = (reason) => {
  if (!reason) return null;
  if (reason === 'horizon_expired') return 'held full term';
  if (reason === 'trailing_stop') return 'trailing stop';
  if (reason === 'manual_exit') return 'manual';
  if (reason === 'liquidation') return 'liquidated';
  return String(reason).replace(/_/g, ' ');
};
