import React from 'react';
import { ArrowUpRight, Eye, LockKeyhole } from 'lucide-react';
import { ago, dateOf, num, shortAddr } from '../utils/format';
import { Bar, EmptyNote, FreshChip, StarBtn, card, chip, title } from '../components/ui';
import { usePullRefresh } from '../components/charts';

const PHASE_TEXT = {
  NOT_STARTED: 'Not started yet',
  COLLECTING: 'Collecting paper trades',
  PASS: 'Passed its test',
  KILLED: 'Killed — expectancy ≤ 0',
};

export default function ListingPage({ U, toggleStar, isStarred, lastSync, now, onRefresh, refreshAll }) {
  const pull = usePullRefresh(refreshAll);
  const listing = U.listing || {};
  const report = U.listingReport || {};
  const judge = report.judge || {};
  const closed = judge.closed_trades ?? report.candidates?.closed_trades;
  const required = judge.required_closed_trades ?? 30;
  const openPositions = report.candidates?.open_positions ?? (listing.paper_positions?.length || 0);
  const candidates = listing.recent_candidates || [];

  return (
    <div className="space-y-5 max-w-6xl mx-auto" {...pull.handlers}>
      {pull.indicator}
      <div className="flex flex-wrap items-start gap-3">
        <div>
          <h1 className="text-xl font-extrabold text-white">New-listing paper test</h1>
          <p className="text-sm text-slate-400 mt-0.5 leading-relaxed">
            S3ntinel watches official exchange announcements and rehearses buying the Solana version
            right after the news — paper only, judged after {required} trades.{' '}
            <span className="text-slate-500">Pull down to refresh.</span>
          </p>
        </div>
        <span className="ml-auto"><FreshChip lastSync={lastSync} now={now} onRefresh={onRefresh} source="engine listing watcher" /></span>
      </div>

      <div className="grid gap-5 lg:grid-cols-3">
        <section className={`${card} lg:col-span-2`}>
          <h2 className={title}>Exchanges being watched</h2>
          <div className="mt-3 space-y-2">
            {(listing.venues || []).map(v => (
              <div key={v} className="flex flex-wrap items-center gap-2 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5">
                <span className={`w-2 h-2 rounded-full ${listing.enabled ? 'bg-emerald-400' : 'bg-amber-400'}`} />
                <span className="font-bold text-white text-sm capitalize">{v}</span>
                <span className="text-xs text-slate-400">Official announcements feed</span>
                <span className={`ml-auto text-xs font-bold ${listing.enabled ? 'text-emerald-300' : 'text-amber-300'}`}>
                  {listing.enabled ? 'Watching' : 'Ready — off (server switch)'}
                </span>
              </div>
            ))}
            {!listing.venues?.length && (
              <p className="text-xs text-slate-400 leading-relaxed">
                No known venues matched the server's <span className="num text-slate-200">LISTING_VENUES</span> setting
                (known: binance, bitget, okx). Leave it unset or blank — or set it to <span className="num text-slate-200">all</span> —
                to watch all three automatically.
              </p>
            )}
            {!listing.enabled && !!listing.venues?.length && (
              <p className="text-xs text-slate-400 leading-relaxed">
                The watcher itself is <b className="text-amber-300">off (server switch)</b>. These venues are configured and
                will auto-watch the moment <span className="num text-slate-200">LISTING_WATCH_ENABLED=true</span> is set on the server.
              </p>
            )}
          </div>

          <h2 className={`${title} mt-5`}>
            Latest announcements{' '}
            <span className="text-slate-500 font-bold normal-case">({candidates.length ? `${candidates.length} most recent detections` : 'none recorded yet'})</span>
          </h2>
          <div className="mt-3 space-y-2">
            {candidates.map(c => (
              <div key={c.candidate_id} className="flex flex-wrap items-center gap-2 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 text-sm">
                <span className={`${chip} bg-cyan-500/10 text-cyan-300 border-cyan-800 capitalize`}>{c.venue}</span>
                <span className="font-bold text-white num">{c.symbol || '—'}</span>
                <span className="text-xs text-slate-400 truncate max-w-[320px]" title={c.title}>{c.title}</span>
                {c.contract && <span className="text-[11px] text-slate-500 num">{shortAddr(c.contract)}</span>}
                <span className="ml-auto flex items-center gap-1.5">
                  <span className="text-[11px] text-slate-500 num">{ago(c.ts, now)}</span>
                  {c.url && (
                    <a href={c.url} target="_blank" rel="noreferrer" aria-label="Open announcement source"
                      className="min-h-[36px] min-w-[36px] rounded-full bg-slate-800 border border-slate-700 text-slate-300 inline-flex items-center justify-center hover:border-cyan-500">
                      <ArrowUpRight className="w-4 h-4" />
                    </a>
                  )}
                  <StarBtn active={isStarred(c.candidate_id)} onToggle={() => toggleStar(c.candidate_id)} label={`Star ${c.symbol || 'candidate'}`} />
                </span>
              </div>
            ))}
            {candidates.length === 0 && (
              <p className="text-xs text-slate-500 leading-relaxed rounded-xl border border-dashed border-slate-700 bg-slate-950/60 px-3 py-3">
                No announcements detected yet. The watcher records real detections only — an empty list means quiet feeds, not a broken watcher.
              </p>
            )}
          </div>
          <p className="mt-3 text-[11px] text-slate-500 leading-relaxed">
            Only official announcement pages count. If the Solana match is ambiguous, the trade is skipped — never guessed.
            Bigger exchanges (Bybit, KuCoin, Gate) join only after their feeds are verified.
          </p>
        </section>

        <section className={card}>
          <h2 className={title}>Paper-test verdict</h2>
          <p className="mt-3 text-2xl font-extrabold text-slate-200">{PHASE_TEXT[report.phase] || (U.loaded ? 'Unknown' : 'Loading…')}</p>
          <div className="mt-3"><Bar pct={closed != null && required ? (closed / required) * 100 : 0} color="bg-cyan-400" /></div>
          <p className="mt-2 text-xs text-slate-400 num">
            {closed == null ? '—' : `${closed} of ${required} paper trades`} · {openPositions} open
          </p>
          <dl className="mt-3 space-y-1.5 text-xs">
            <div className="flex justify-between"><dt className="text-slate-500">Expectancy / trade</dt>
              <dd className="font-bold text-slate-200 num">{report.expectancy_usd_per_trade != null ? `${report.expectancy_usd_per_trade >= 0 ? '+' : '−'}$${Math.abs(report.expectancy_usd_per_trade).toFixed(2)}` : '—'}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Win rate</dt>
              <dd className="font-bold text-slate-200 num">{report.win_rate != null ? `${num(report.win_rate <= 1 ? report.win_rate * 100 : report.win_rate, 1)}%` : '—'}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Candidates seen</dt>
              <dd className="font-bold text-slate-200 num">{report.candidates?.total ?? '—'}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Listed within 30d</dt>
              <dd className="font-bold text-slate-200 num">{report.listed_hits_within_30d ?? '—'}</dd></div>
          </dl>
          <div className="mt-4 rounded-2xl border border-rose-800 bg-rose-950/30 p-3">
            <p className="inline-flex items-center gap-1.5 text-xs font-extrabold text-rose-300"><LockKeyhole className="w-3.5 h-3.5" /> Live pilot: locked</p>
            <p className="mt-1 text-[11px] text-rose-200/70 leading-relaxed">
              Locked in this build, always. Even a passing verdict only earns the right to ask — live trading still needs your separate written approval.
            </p>
          </div>
          <p className="mt-3 text-[11px] text-slate-500 leading-relaxed">
            Rules (m6.2-v1): $10 rehearsal stake · take profit +50% · stop −30% · 2.5% slippage + 1% fees assumed · safety audit must pass first.
          </p>
        </section>
      </div>

      <EmptyNote icon={Eye} titleText={openPositions ? `${openPositions} rehearsal trade${openPositions === 1 ? '' : 's'} open` : 'No rehearsal trades yet'}
        body={openPositions
          ? 'Open rehearsal positions are counted in the verdict card. Closed trades and their P&L land in the Journal as they settle.'
          : `Everything is verified and ready. The ${required}-trade rehearsal begins the moment the watcher is switched on at the server — first trades will appear here in the open. Last check ${ago(U.health?.majors_tick?.last_success_at, now) === '—' ? dateOf(now) : ago(U.health?.majors_tick?.last_success_at, now)}.`} />
    </div>
  );
}
