import React, { useState } from 'react';
import { Bell, Search, Star } from 'lucide-react';
import { money, pct } from '../utils/format';
import { EmptyNote, StarBtn, btnGhost, card } from '../components/ui';

const KIND_LABELS = { pair: 'Pair', token: 'Meme token', listing: 'Listing candidate' };

export default function WatchlistPage({ items, toggleStar, toggleAlert, go }) {
  const [q, setQ] = useState('');
  const needle = q.trim().toLowerCase();
  const starred = items.filter(i => i.star && (!needle ||
    i.id.toLowerCase().includes(needle) || (i.name || '').toLowerCase().includes(needle)));

  return (
    <div className="space-y-5 max-w-4xl mx-auto">
      <div>
        <h1 className="text-xl font-extrabold text-white">Watchlist</h1>
        <p className="text-sm text-slate-400 mt-0.5 leading-relaxed">
          Everything you star — pairs, meme tokens, listing candidates — in one place.
          Pair prices refresh with the engine scan; meme multiples come from the shared Telegram registry.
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
            <table className="w-full text-left text-sm min-w-[520px]">
              <thead>
                <tr className="text-[11px] uppercase tracking-wider text-slate-500">
                  <th className="py-2 pr-2 font-bold">★</th>
                  <th className="py-2 pr-2 font-bold">Name</th>
                  <th className="py-2 pr-2 font-bold">Type</th>
                  <th className="py-2 pr-2 font-bold text-right">Price</th>
                  <th className="py-2 pr-2 font-bold text-right">Move</th>
                  <th className="py-2 font-bold text-right">Alert</th>
                </tr>
              </thead>
              <tbody>
                {starred.map(i => (
                  <tr key={i.id} className="border-t border-slate-800">
                    <td className="py-2 pr-2"><StarBtn active={i.star} onToggle={() => toggleStar(i.id)} label={`Unstar ${i.id}`} /></td>
                    <td className="py-2 pr-2">
                      <span className="font-bold text-white num">{i.id}</span>{' '}
                      <span className="text-slate-500 text-xs">{i.name}</span>
                    </td>
                    <td className="py-2 pr-2 text-slate-400">{KIND_LABELS[i.kind] || i.kind}</td>
                    <td className="py-2 pr-2 text-right font-bold text-white num">{i.display || money(i.price)}</td>
                    <td className={`py-2 pr-2 text-right font-bold num ${i.chg == null ? 'text-slate-500' : i.chg >= 0 ? 'text-emerald-300' : 'text-rose-300'}`}>
                      {i.chg == null ? '—' : pct(i.chg)}
                    </td>
                    <td className="py-2 text-right">
                      <button onClick={() => toggleAlert(i.id)} aria-pressed={!!i.alert} aria-label={`Price alert for ${i.id}`}
                        className={`min-h-[40px] min-w-[40px] rounded-full inline-flex items-center justify-center border ${i.alert ? 'border-cyan-600 bg-cyan-500/15 text-cyan-300' : 'border-slate-700 text-slate-500'}`}>
                        <Bell className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <button onClick={() => go('memes')} className={`${btnGhost} !min-h-[44px]`}>Browse meme tokens</button>
            <button onClick={() => go('listing')} className={`${btnGhost} !min-h-[44px]`}>See listing candidates</button>
          </div>
          <p className="mt-3 text-[11px] text-slate-600 leading-relaxed">
            Bell alerts are saved on this device for now — engine-side price alerts arrive with the notifications phase. Telegram alerts for fills and safety events are configured below in Settings.
          </p>
        </section>
      )}
    </div>
  );
}
