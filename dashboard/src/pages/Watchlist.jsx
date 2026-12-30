import React, { useState } from 'react';
import { Bell, Search, Star, X } from 'lucide-react';
import { api, errText } from '../api';
import { dateTimeOf, money, pct } from '../utils/format';
import { EmptyNote, StarBtn, btnGhost, card, chip } from '../components/ui';

const KIND_LABELS = { pair: 'Pair', token: 'Meme token', listing: 'Listing candidate' };

export default function WatchlistPage({ items, toggleStar, go, notify, refreshAll, alerts = [] }) {
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);
  const needle = q.trim().toLowerCase();
  const starred = items.filter(i => i.star && (!needle ||
    i.id.toLowerCase().includes(needle) || (i.name || '').toLowerCase().includes(needle)));

  const activeAlertFor = (symbol) => alerts.find(a => a.symbol === symbol && a.status === 'active');

  /* UI-2: bell toggles a real engine alert (+5% above the current price,
   * fires once at a market tick). Stored engine-side, not device-local. */
  async function bellClick(item) {
    if (busy) return;
    setBusy(true);
    try {
      const existing = activeAlertFor(item.id);
      if (existing) {
        await api.deleteAlert(existing.id);
        notify(`Alert removed for ${item.id}.`);
      } else {
        if (item.price == null) {
          notify(`No live price for ${item.id} yet — an alert needs a reference price.`);
          return;
        }
        const threshold = Math.round(item.price * 1.05 * 100) / 100;
        await api.createAlert({ symbol: item.id, condition: 'above', threshold });
        notify(`Alert set: ${item.id} above ${money(threshold, 2)} (+5%). Fires once, checked each market tick.`);
      }
      refreshAll();
    } catch (e) {
      notify(`Alert failed: ${errText(e)}`);
    } finally {
      setBusy(false);
    }
  }

  async function deleteAlert(id, symbol) {
    if (busy) return;
    setBusy(true);
    try {
      await api.deleteAlert(id);
      notify(`Alert removed for ${symbol}.`);
      refreshAll();
    } catch (e) {
      notify(`Couldn’t remove alert: ${errText(e)}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5 max-w-5xl mx-auto">
      <div>
        <h1 className="text-xl font-extrabold text-white">Watchlist</h1>
        <p className="text-sm text-slate-400 mt-0.5 leading-relaxed">
          Everything you star — pairs, meme tokens, listing candidates — in one place.
          Pair prices refresh with the engine scan; meme multiples come from the shared Telegram registry.
          The bell sets a real price alert on the engine (+5% above current, fires once).
        </p>
      </div>
      <label className="flex items-center gap-2 rounded-xl bg-slate-950 border border-slate-700 px-3 min-h-[50px] max-w-md">
        <Search className="w-4 h-4 text-slate-500" />
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Filter your watchlist…" aria-label="Filter watchlist"
          className="bg-transparent flex-1 min-w-0 outline-none text-sm placeholder:text-slate-600" />
      </label>
      {starred.length === 0 ? (
        <EmptyNote icon={Star} titleText="Nothing starred yet"
          body="Tap the ☆ next to any pair, token or announcement and it will live here — on phone, desktop and in Telegram." />
      ) : (
        <section className={card}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm sm:min-w-[520px]">
              <thead>
                <tr className="text-[11px] uppercase tracking-wider text-slate-500">
                  <th className="py-2 pr-2 font-bold">★</th>
                  <th className="py-2 pr-2 font-bold">Name</th>
                  <th className="py-2 pr-2 font-bold hidden sm:table-cell">Type</th>
                  <th className="py-2 pr-2 font-bold text-right">Price</th>
                  <th className="py-2 pr-2 font-bold text-right">Move</th>
                  <th className="py-2 font-bold text-right">Alert</th>
                </tr>
              </thead>
              <tbody>
                {starred.map(i => {
                  const alert = activeAlertFor(i.id);
                  return (
                    <tr key={i.id} className="border-t border-slate-800">
                      <td className="py-2 pr-2"><StarBtn active={i.star} onToggle={() => toggleStar(i.id)} label={`Unstar ${i.id}`} /></td>
                      <td className="py-2 pr-2 max-w-[150px] sm:max-w-none">
                        <span className="block truncate"><span className="font-bold text-white num">{i.id}</span>{' '}
                        <span className="text-slate-500 text-xs">{i.name}</span></span>
                      </td>
                      <td className="py-2 pr-2 text-slate-400 hidden sm:table-cell">{KIND_LABELS[i.kind] || i.kind}</td>
                      <td className="py-2 pr-2 text-right font-bold text-white num">{i.display || money(i.price)}</td>
                      <td className={`py-2 pr-2 text-right font-bold num ${i.chg == null ? 'text-slate-500' : i.chg >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                        {i.chg == null ? '—' : pct(i.chg)}
                      </td>
                      <td className="py-2 text-right">
                        <button onClick={() => bellClick(i)} disabled={busy}
                          aria-pressed={!!alert}
                          aria-label={alert ? `Remove ${i.id} price alert (above ${money(alert.threshold, 2)})` : `Set ${i.id} price alert`}
                          title={alert ? `Alert: ${i.id} above ${money(alert.threshold, 2)}` : 'Set +5% price alert'}
                          className={`min-h-[40px] min-w-[40px] rounded-full inline-flex items-center justify-center border ${alert ? 'border-cyan-600 bg-cyan-500/15 text-cyan-300' : 'border-slate-700 text-slate-500 hover:border-cyan-700'}`}>
                          <Bell className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button onClick={() => go('memes')} className={`${btnGhost} !min-h-[44px]`}>Browse meme tokens</button>
            <button onClick={() => go('listing')} className={`${btnGhost} !min-h-[44px]`}>See listing candidates</button>
          </div>
        </section>
      )}

      <section className={card}>
        <h2 className="text-sm font-extrabold text-white tracking-wide flex flex-wrap items-center gap-2">
          <Bell className="w-4 h-4 text-cyan-300" /> Your price alerts
          <span className="text-slate-500 font-bold text-xs">(engine-side · checked every market tick · fire once)</span>
        </h2>
        {alerts.length === 0 ? (
          <p className="mt-3 text-xs text-slate-500 leading-relaxed">
            No alerts yet. Tap the bell next to a starred pair to watch for a +5% move from its current price.
            Fired alerts appear here and in your notifications.
          </p>
        ) : (
          <div className="mt-3 space-y-2">
            {alerts.map(a => (
              <div key={a.id} className="flex flex-wrap items-center gap-2 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 text-sm">
                <span className={`${chip} ${a.status === 'fired' ? 'bg-rose-500/15 text-rose-300 border-rose-800' : 'bg-cyan-500/10 text-cyan-300 border-cyan-800'}`}>
                  {a.status === 'fired' ? 'Fired' : 'Watching'}
                </span>
                <span className="font-bold text-white num">{a.symbol}</span>
                <span className="text-slate-300 num">{a.condition} {money(a.threshold, 2)}</span>
                {a.status === 'fired' && (
                  <span className="text-xs text-slate-400 num">fired @ {money(a.fired_price, 2)} · {dateTimeOf(a.fired_at)}</span>
                )}
                {a.status === 'active' && (
                  <span className="text-xs text-slate-500 num">since {dateTimeOf(a.created_at)}</span>
                )}
                <button onClick={() => deleteAlert(a.id, a.symbol)} disabled={busy} aria-label={`Remove ${a.symbol} alert`}
                  className="ml-auto min-h-[36px] min-w-[36px] rounded-full bg-slate-800 border border-slate-700 text-slate-300 inline-flex items-center justify-center hover:border-rose-500 hover:text-rose-300">
                  <X className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
