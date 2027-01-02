import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Check, FlaskConical, Pause, Play, Plus, RefreshCw, Skull, Wallet, X } from 'lucide-react';
import { api, errText } from '../api';
import { money, shortAddr } from '../utils/format';
import { btnGhost, btnPrimary, chip } from '../components/ui';

/* Research Plane (C3, vision §13.3/§9): the hypothesis ledger +
   Explorer shadow sleeves. Shadow results are evidence for YOUR
   decisions only — they never count toward the meme gate or any
   governed-lane statistic, and adopting a hypothesis here never
   changes trading behaviour by itself (Engine A re-tests first). */

const STATUS_META = {
  proposed: { label: 'Proposed', cls: 'border-slate-600 text-slate-300' },
  shadow_active: { label: 'Shadow running', cls: 'border-cyan-700 text-cyan-300' },
  paused: { label: 'Paused', cls: 'border-amber-700 text-amber-300' },
  graduate_candidate: { label: 'Graduate candidate', cls: 'border-violet-700 text-violet-300' },
  adopted: { label: 'Adopted by owner', cls: 'border-emerald-700 text-emerald-300' },
  rejected: { label: 'Rejected', cls: 'border-slate-700 text-slate-500' },
  killed: { label: 'Killed', cls: 'border-rose-800 text-rose-400' },
};

function signedUsd(v) {
  if (v == null || Number.isNaN(Number(v))) return '—';
  const n = Number(v);
  return `${n > 0 ? '+' : ''}${money(n)}`;
}

const TIER_META = {
  candidate: { label: 'Candidate — buys mirrored in shadow', cls: 'border-emerald-700 text-emerald-300' },
  insufficient_evidence: { label: 'Insufficient evidence (<20 closed trades)', cls: 'border-slate-600 text-slate-300' },
  unproven_dead_bags: { label: 'Unproven — dead bags eat the profit', cls: 'border-amber-700 text-amber-300' },
  negative: { label: 'Negative expectancy', cls: 'border-rose-800 text-rose-400' },
};

function signedSol(v) {
  if (v == null || Number.isNaN(Number(v))) return '—';
  const n = Number(v);
  return `${n > 0 ? '+' : ''}${n.toFixed(4)} SOL`;
}

function actionsFor(hyp) {
  const acts = [];
  const startLabel = hyp.status === 'paused' ? 'Resume shadow' : 'Start shadow';
  if (hyp.status === 'proposed' || hyp.status === 'paused') {
    if (hyp.detector_available) {
      acts.push({ action: 'start_shadow', label: startLabel, icon: Play, cls: btnPrimary });
    }
    acts.push({ action: 'reject', label: 'Reject', icon: X, cls: btnGhost });
  }
  if (hyp.status === 'shadow_active') {
    acts.push({ action: 'pause', label: 'Pause', icon: Pause, cls: btnGhost });
    acts.push({ action: 'adopt', label: 'Adopt', icon: Check, cls: btnPrimary });
  }
  if (hyp.status === 'graduate_candidate') {
    acts.push({ action: 'adopt', label: 'Adopt', icon: Check, cls: btnPrimary });
    acts.push({ action: 'reject', label: 'Reject', icon: X, cls: btnGhost });
  }
  if (hyp.status === 'adopted') {
    acts.push({ action: 'reject', label: 'Reject', icon: X, cls: btnGhost });
  }
  if (!['rejected', 'killed'].includes(hyp.status)) {
    acts.push({ action: 'kill', label: 'Kill', icon: Skull, cls: btnGhost });
  }
  return acts;
}

const VERDICT_META = {
  DECISION_READY: { label: 'Decision ready', cls: 'border-emerald-700 text-emerald-300' },
  KILL_CANDIDATE: { label: 'Kill candidate', cls: 'border-rose-800 text-rose-400' },
  HOLD: { label: 'Hold', cls: 'border-amber-700 text-amber-300' },
  INSUFFICIENT_EVIDENCE: { label: 'Insufficient evidence', cls: 'border-slate-600 text-slate-300' },
};

/* Evidence review: every shadow/paper accumulation vs its
   promotion gate, in one deterministic read. Recommendations
   only — nothing here promotes or enforces anything. */
function EvidenceReviewCard({ notify }) {
  const [state, setState] = useState({ phase: 'loading', review: null, error: null });
  const [refreshing, setRefreshing] = useState(false);
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);

  const load = useCallback(async () => {
    try {
      const res = await api.evidenceReview();
      if (!mountedRef.current) return;
      if (!res || !res.available || !res.review) {
        setState({ phase: 'error', review: null, error: `Evidence review unavailable (${res?.error_type || 'engine error'}).` });
        return;
      }
      setState({ phase: 'ready', review: res.review, error: null });
    } catch (e) {
      if (!mountedRef.current) return;
      setState({ phase: 'error', review: null, error: errText(e, 'Evidence review failed.') });
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const sections = state.review ? Object.values(state.review.sections || {}) : [];
  return (
    <section aria-label="Evidence review" className="rounded-3xl border border-slate-800 bg-slate-900/80 p-4">
      <div className="flex items-center gap-2">
        <h3 className="font-bold text-slate-100">Evidence review — shadow vs gates</h3>
        <button
          onClick={() => { setRefreshing(true); load().finally(() => setRefreshing(false)); notify('Evidence review refreshing…'); }}
          aria-label="Reload evidence review"
          className="ml-auto min-h-[36px] min-w-[36px] rounded-full bg-slate-800 border border-slate-700 text-slate-300 inline-flex items-center justify-center"
        >
          <RefreshCw className={`w-4 h-4 ${state.phase === 'loading' || refreshing ? 'animate-spin' : ''}`} />
        </button>
      </div>
      <p className="mt-1 text-xs text-slate-500 leading-relaxed">
        Deterministic roll-up of journaled shadow/paper evidence per system. Verdicts are
        recommendations for your decision — nothing promotes or enforces automatically.
      </p>
      {state.phase === 'loading' && <p className="mt-3 text-xs text-slate-400">Reading journal evidence…</p>}
      {state.phase === 'error' && (
        <p className="mt-3 text-xs text-rose-300">{state.error} The card stays empty rather than guessing.</p>
      )}
      {state.phase === 'ready' && (
        <div className="mt-3 space-y-2">
          {sections.map((s) => {
            const meta = VERDICT_META[s.verdict] || VERDICT_META.INSUFFICIENT_EVIDENCE;
            const exp = s.metrics?.expectancy_usd;
            return (
              <div key={s.system} className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 text-xs">
                <p className="flex flex-wrap items-center gap-2">
                  <b className="text-white">{s.system}</b>
                  <span className={`${chip} ${meta.cls}`}>{meta.label}</span>
                  <span className="num text-slate-400 ml-auto">
                    {s.samples ?? 0} / {s.required_samples ?? 0} samples
                    {exp != null ? ` · expectancy ${signedUsd(exp)}/trade` : ''}
                  </span>
                </p>
                {s.note && <p className="text-slate-500 mt-1 leading-relaxed">{s.note}</p>}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

/* Agentic layer (S0–S4, vision §12): makes the AI roles visible —
   the S0 inventory contracts plus LIVE wiring facts (LLM key
   configured?, shadow reviews actually produced?, narration
   actually produced?) instead of hiding them behind API-only
   endpoints. Read-only: nothing here trades, and nothing here
   enforces — S2/S3 stay owner/evidence-gated. Each source fails
   soft independently; missing data renders as unknown, never
   as a guess. */
const ROLE_KIND_CLS = {
  llm: 'border-violet-700 text-violet-300',
  code: 'border-emerald-700 text-emerald-300',
  deterministic: 'border-cyan-700 text-cyan-300',
};

const NARRATION_STATE = {
  no_llm_provider: 'no LLM provider (mock brain abstains)',
  role_disabled: 'role kill-switched off (S3NTINEL_DISABLE_ROLES)',
  no_closed_trades: 'waiting for closed trades to narrate',
  provider_error: 'provider unreachable on last attempt',
  validator_failed: 'last draft withheld (unpinned numbers)',
  bad_payload: 'provider returned an unusable response',
  bad_report: 'reflection report unavailable',
  internal_error: 'narration failed internally',
};

function AgenticLayerCard({ notify }) {
  const [state, setState] = useState({
    inventory: null, shadow: null, narration: null, llmKey: null,
    calibration: null, digest: null, tasks: null, evalScore: null,
    pending: { inventory: true, shadow: true, narration: true, health: true, calibration: true, digest: true, tasks: true, eval: true },
  });
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);

  /* Progressive load: each source lands independently and flips
     its own tile out of the reading state. The reflection leg in
     particular can take seconds on a cold narration cache (one
     real LLM call) -- it must not stall the whole panel behind
     Promise.allSettled. */
  const load = useCallback(() => {
    const apply = (patch) => {
      if (!mountedRef.current) return;
      setState((s) => ({
        ...s, ...patch,
        pending: { ...s.pending, ...patch.pending },
      }));
    };
    apply({ pending: { inventory: true, shadow: true, narration: true, health: true, calibration: true, digest: true, tasks: true, eval: true } });
    api.agenticInventory()
      .then((v) => apply({ inventory: v?.available ? v.inventory : null, pending: { inventory: false } }))
      .catch(() => apply({ pending: { inventory: false } }));
    api.evidenceReview()
      .then((v) => apply({ shadow: v?.review?.sections?.reviewer_shadow || null, pending: { shadow: false } }))
      .catch(() => apply({ pending: { shadow: false } }));
    api.reflection()
      .then((v) => apply({ narration: v?.narration || null, pending: { narration: false } }))
      .catch(() => apply({ pending: { narration: false } }));
    api.systemHealth()
      .then((v) => apply({ llmKey: v?.env_presence?.llm_api_key ?? null, pending: { health: false } }))
      .catch(() => apply({ pending: { health: false } }));
    api.agenticCalibration()
      .then((v) => apply({ calibration: v?.available ? v.calibration : null, pending: { calibration: false } }))
      .catch(() => apply({ pending: { calibration: false } }));
    api.agenticDigest()
      .then((v) => apply({ digest: v?.available ? (v.digest ?? null) : null, pending: { digest: false } }))
      .catch(() => apply({ pending: { digest: false } }));
    api.agenticTasks()
      .then((v) => apply({ tasks: v?.available ? (v.tasks || []) : null, pending: { tasks: false } }))
      .catch(() => apply({ pending: { tasks: false } }));
    api.agenticEval()
      .then((v) => apply({ evalScore: v?.available ? (v.eval || null) : null, pending: { eval: false } }))
      .catch(() => apply({ pending: { eval: false } }));
  }, []);

  useEffect(() => { load(); }, [load]);

  const inv = state.inventory;
  const fused = inv?.fused_brain;
  const shadowM = state.shadow?.metrics;
  const verdictMeta = VERDICT_META[state.shadow?.verdict] || VERDICT_META.INSUFFICIENT_EVIDENCE;
  const narration = state.narration;
  const tileCls = 'rounded-xl bg-slate-950/70 border border-slate-800 py-2 px-3';
  const settled = !Object.values(state.pending).some(Boolean);
  const agreement = shadowM?.agreement_rate_pct;
  const calib = state.calibration;
  const digest = state.digest;
  const tasks = state.tasks;
  const taskCounts = Array.isArray(tasks)
    ? tasks.reduce((acc, t) => { acc[t.status] = (acc[t.status] || 0) + 1; return acc; }, {})
    : null;

  return (
    <section aria-label="Agentic layer" className="rounded-3xl border border-slate-800 bg-slate-900/80 p-4">
      <div className="flex items-center gap-2">
        <h3 className="font-bold text-slate-100">Agentic layer — S0–S4, live wiring</h3>
        <button
          onClick={() => { load(); notify('Agentic layer refreshing…'); }}
          aria-label="Reload agentic layer status"
          className="ml-auto min-h-[36px] min-w-[36px] rounded-full bg-slate-800 border border-slate-700 text-slate-300 inline-flex items-center justify-center"
        >
          <RefreshCw className={`w-4 h-4 ${settled ? '' : 'animate-spin'}`} />
        </button>
      </div>
      <p className="mt-1 text-xs text-slate-500 leading-relaxed">
        The AI role contracts (S0), whether a real LLM is wired, and what the
        shadow Reviewer (S1) and Reflector (S4) have actually produced.
        Advisory only — nothing here trades or enforces.
      </p>
      {settled && !inv && !state.shadow && !narration && (
        <p className="mt-3 text-xs text-rose-300">Agentic layer status unavailable. The panel stays empty rather than guessing — hit refresh to retry.</p>
      )}
      <div className="mt-3 space-y-3">
        <div className="grid gap-2 sm:grid-cols-3">
          <div className={tileCls}>
            <p className="text-[10px] uppercase tracking-widest text-slate-500">LLM provider</p>
            {state.pending.health ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">…</p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">Reading system health…</p>
              </>
            ) : (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">
                  {state.llmKey === true ? 'Key configured' : state.llmKey === false ? 'Mock brain' : 'Unknown'}
                </p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">
                  {state.llmKey === true
                    ? 'Real provider answers the fused brain, shadow Reviewer and narrator.'
                    : state.llmKey === false
                      ? 'No LLM_API_KEY on the engine — deterministic mock stands in (shadow review and narration abstain).'
                      : 'System-health endpoint unreachable.'}
                </p>
              </>
            )}
          </div>
          <div className={tileCls}>
            <p className="text-[10px] uppercase tracking-widest text-slate-500">S1 shadow Reviewer</p>
            {state.pending.shadow ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">…</p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">Reading evidence…</p>
              </>
            ) : state.shadow ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">
                  {shadowM?.total_reviews ?? 0} reviews · {shadowM?.reviewer_vetoes ?? 0} vetoes
                </p>
                <p className="flex flex-wrap items-center gap-1.5 mt-1">
                  <span className={`${chip} ${verdictMeta.cls}`}>{verdictMeta.label}</span>
                  <span className="text-[11px] text-slate-500 num">
                    {shadowM?.joined_outcomes ?? 0} joined outcomes
                    {agreement != null ? ` · ${Number(agreement).toFixed(1)}% agreement` : ''}
                  </span>
                </p>
              </>
            ) : (
              <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">Evidence review unreachable.</p>
            )}
          </div>
          <div className={tileCls}>
            <p className="text-[10px] uppercase tracking-widest text-slate-500">S4 Reflector narration</p>
            {state.pending.narration ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">…</p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">Reading reflection… (a cold narration can take a few seconds).</p>
              </>
            ) : narration ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">
                  {narration.available ? 'Live' : 'Not yet'}
                </p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">
                  {narration.available
                    ? `Narrating over pinned journal facts${narration.provider ? ` · ${narration.provider}` : ''}.`
                    : (NARRATION_STATE[narration.reason] || narration.reason || 'unavailable') + '.'}
                </p>
              </>
            ) : (
              <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">Reflection report unreachable.</p>
            )}
          </div>
          <div className={tileCls}>
            <p className="text-[10px] uppercase tracking-widest text-slate-500">Fused-brain calibration</p>
            {state.pending.calibration ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">…</p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">Reading journal…</p>
              </>
            ) : calib ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">
                  {calib.paired ?? 0} paired outcomes
                </p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">
                  {calib.signal === 'scored'
                    ? <>Win rate {calib.win_rate_pct != null ? `${Number(calib.win_rate_pct).toFixed(1)}%` : '—'} vs mean confidence {calib.mean_confidence != null ? `${(Number(calib.mean_confidence) * 100).toFixed(0)}%` : '—'}{calib.calibration_gap_pp != null ? ` · gap ${Number(calib.calibration_gap_pp).toFixed(1)}pp` : ''}.</>
                    : `Insufficient evidence — needs ${calib.min_paired_for_signal ?? 30} paired APPROVE outcomes to score (have ${calib.paired ?? 0}).`}
                </p>
              </>
            ) : (
              <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">Calibration endpoint unreachable.</p>
            )}
          </div>
          <div className={tileCls}>
            <p className="text-[10px] uppercase tracking-widest text-slate-500">Reporter daily digest</p>
            {state.pending.digest ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">…</p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">Reading journal…</p>
              </>
            ) : digest ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">
                  {digest.date || '—'} {digest.available ? '· narrated' : '· numbers only'}
                </p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">
                  {digest.narration || (digest.reason ? `Narration unavailable (${digest.reason}); deterministic numbers journaled.` : 'No narration text recorded.')}
                  {digest.closed_trades != null ? <span className="num"> · {digest.closed_trades} closed</span> : null}
                </p>
              </>
            ) : (
              <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">No digest journaled yet — the Reporter posts once per UTC day from the worker cycle.</p>
            )}
          </div>
          <div className={tileCls}>
            <p className="text-[10px] uppercase tracking-widest text-slate-500">Sidecar task queue</p>
            {state.pending.tasks ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">…</p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">Reading queue…</p>
              </>
            ) : taskCounts ? (
              <>
                <p className="text-sm font-extrabold text-white num mt-0.5">
                  {tasks.length} jobs tracked
                </p>
                <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5 num">
                  {Object.entries(taskCounts).map(([s, n]) => `${s} ${n}`).join(' · ') || 'queue empty'}
                  {tasks[0] ? <><br />Latest: {tasks[0].kind} · {tasks[0].status}</> : null}
                </p>
              </>
            ) : (
              <p className="text-[11px] text-slate-500 leading-relaxed mt-0.5">Task endpoint unreachable.</p>
            )}
          </div>
        </div>

        {fused && (
          <div className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 text-xs">
            <p className="flex flex-wrap items-center gap-2">
              <b className="text-white">Fused brain today</b>
              <span className={`${chip} border-violet-700 text-violet-300`}>researcher + reviewer fused</span>
            </p>
            <p className="text-slate-400 mt-1 leading-relaxed">{fused.failure_mode}</p>
            {fused.call_sites?.length > 0 && (
              <ul className="mt-1.5 space-y-0.5">
                {fused.call_sites.map((cs, i) => (
                  <li key={i} className="text-slate-500 leading-relaxed">
                    <span className="text-slate-300 num">{cs.module}</span> — {cs.context}
                  </li>
                ))}
              </ul>
            )}
            {fused.known_gaps_vs_contracts?.length > 0 && (
              <>
                <p className="mt-2 font-bold text-slate-300">Known gaps (honest inventory)</p>
                <ul className="mt-0.5 space-y-0.5">
                  {fused.known_gaps_vs_contracts.map((g, i) => (
                    <li key={i} className="text-slate-500 leading-relaxed">· {g}</li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}

        {inv?.tools?.length > 0 && (
          <div className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 text-xs">
            <p className="flex flex-wrap items-center gap-2">
              <b className="text-white">Typed host tools</b>
              <span className={`${chip} border-cyan-700 text-cyan-300`}>LLM roles read only — host runs, validates</span>
            </p>
            <ul className="mt-1.5 space-y-0.5">
              {inv.tools.map((t) => (
                <li key={t.name} className="text-slate-500 leading-relaxed">
                  <span className="text-slate-300 num">{t.name}</span> — {t.description}
                </li>
              ))}
            </ul>
          </div>
        )}

        {(state.pending.eval || state.evalScore) && (
          <div className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 text-xs">
            <p className="flex flex-wrap items-center gap-2">
              <b className="text-white">Eval scorecard — S5 promotion gates</b>
              <span className={`${chip} border-violet-700 text-violet-300`}>advisory · never auto-promotes</span>
              {state.evalScore?.replay_set && (
                <span className="num text-slate-500 ml-auto">
                  replay set: {state.evalScore.replay_set.cases ?? 0} cases ({state.evalScore.replay_set.wins ?? 0}W / {state.evalScore.replay_set.losses ?? 0}L)
                </span>
              )}
            </p>
            {state.pending.eval ? (
              <p className="text-slate-500 mt-1 leading-relaxed">Scoring recorded roles against outcomes…</p>
            ) : state.evalScore?.roles ? (
              <ul className="mt-1.5 space-y-1">
                {Object.entries(state.evalScore.roles).map(([role, r]) => (
                  <li key={role} className="flex flex-wrap items-center gap-2">
                    <span className="text-slate-300 num capitalize">{role.replace(/_/g, ' ')}</span>
                    <span className={`${chip} ${r.promotable ? 'border-emerald-700 text-emerald-300' : 'border-slate-700 text-slate-400'}`}>
                      {r.promotable ? 'evidence floor met' : 'not yet'}
                    </span>
                    {!r.promotable && r.blockers?.length > 0 && (
                      <span className="text-slate-500 leading-relaxed">{r.blockers.join(' · ')}</span>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-slate-500 mt-1 leading-relaxed">Eval endpoint unreachable.</p>
            )}
          </div>
        )}

        {inv?.roles?.length > 0 && (
          <div className="space-y-1.5">
            {inv.roles.map((r) => (
              <div key={r.role} className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2 text-xs">
                <p className="flex flex-wrap items-center gap-2">
                  <b className="text-white capitalize">{r.role}</b>
                  <span className={`${chip} ${ROLE_KIND_CLS[r.kind] || ROLE_KIND_CLS.deterministic}`}>{r.kind}</span>
                </p>
                <p className="text-slate-400 mt-0.5 leading-relaxed">{r.purpose}</p>
                <p className="text-slate-600 mt-0.5 leading-relaxed">Fails: {r.failure_mode}</p>
              </div>
            ))}
          </div>
        )}
        {settled && !inv && (
          <p className="text-[11px] text-slate-500 leading-relaxed">
            Role contracts unavailable (inventory endpoint error) — live wiring above still reflects the other sources.
          </p>
        )}
      </div>
    </section>
  );
}

const PROPOSAL_META = {
  proposed: { label: 'Proposed — awaiting your call', cls: 'border-amber-700 text-amber-300' },
  adopted: { label: 'Adopted into ledger', cls: 'border-emerald-700 text-emerald-300' },
  rejected: { label: 'Rejected', cls: 'border-slate-700 text-slate-500' },
};

/* Strategist miner (§12 #4): LLM hypothesis proposals over typed
   host facts. Every number in a proposal is pin-validated against
   journal facts before storage; nothing here self-applies —
   Adopt writes the hypothesis ledger, Reject drops it. */
function StrategistProposalsCard({ notify }) {
  const [state, setState] = useState({ phase: 'loading', proposals: [], error: null });
  const [busyId, setBusyId] = useState(null);
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);

  const load = useCallback(async () => {
    try {
      const res = await api.agenticStrategistProposals();
      if (!mountedRef.current) return;
      if (!res || !res.available) {
        setState({ phase: 'error', proposals: [], error: `Strategist proposals unavailable (${res?.error_type || 'engine error'}).` });
        return;
      }
      setState({ phase: 'ready', proposals: res.proposals || [], error: null });
    } catch (e) {
      if (!mountedRef.current) return;
      setState({ phase: 'error', proposals: [], error: errText(e, 'Strategist proposals failed.') });
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const decide = async (p, action) => {
    if (busyId) return;
    setBusyId(p.id);
    try {
      await api.agenticStrategistTransition(p.id, action);
      if (!mountedRef.current) return;
      notify(action === 'adopt' ? 'Proposal adopted into the hypothesis ledger below.' : 'Proposal rejected.');
      await load();
    } catch (e) {
      if (mountedRef.current) notify(errText(e, 'Decision failed.'));
    } finally {
      if (mountedRef.current) setBusyId(null);
    }
  };

  return (
    <section aria-label="Strategist proposals" className="rounded-3xl border border-slate-800 bg-slate-900/80 p-4">
      <div className="flex items-center gap-2">
        <h3 className="font-bold text-slate-100">Strategist proposals — LLM-mined hypotheses</h3>
        <button
          onClick={() => { load(); notify('Strategist proposals refreshing…'); }}
          aria-label="Reload strategist proposals"
          className="ml-auto min-h-[36px] min-w-[36px] rounded-full bg-slate-800 border border-slate-700 text-slate-300 inline-flex items-center justify-center"
        >
          <RefreshCw className={`w-4 h-4 ${state.phase === 'loading' ? 'animate-spin' : ''}`} />
        </button>
      </div>
      <p className="mt-1 text-xs text-slate-500 leading-relaxed">
        Mined daily by the Strategist role from journal facts (numbers pin-validated, Mock
        abstains). Proposals never apply themselves — Adopt creates the ledger hypothesis,
        Reject drops it. Worker runs mining via the sidecar task queue.
      </p>
      {state.phase === 'loading' && <p className="mt-3 text-xs text-slate-400">Reading proposals…</p>}
      {state.phase === 'error' && <p className="mt-3 text-xs text-rose-300">{state.error}</p>}
      {state.phase === 'ready' && state.proposals.length === 0 && (
        <p className="mt-3 text-xs text-slate-500 leading-relaxed">
          No proposals yet. The miner runs once per UTC day (worker task queue); with few
          closed trades it may legitimately propose nothing.
        </p>
      )}
      {state.phase === 'ready' && state.proposals.length > 0 && (
        <div className="mt-3 space-y-2">
          {state.proposals.slice(0, 10).map((p) => {
            const meta = PROPOSAL_META[p.status] || PROPOSAL_META.proposed;
            return (
              <div key={p.id} className="rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5 text-xs">
                <p className="flex flex-wrap items-center gap-2">
                  <span className={`${chip} ${meta.cls}`}>{meta.label}</span>
                  {p.detector && <span className={`${chip} border-slate-700 text-slate-300`}>{p.detector}</span>}
                  <span className="num text-slate-500 ml-auto">{p.provider || ''} · {String(p.created_at || '').replace('T', ' ').slice(0, 16)}</span>
                </p>
                <p className="text-slate-200 mt-1.5 leading-relaxed">{p.statement}</p>
                {p.rationale && <p className="text-slate-500 mt-1 leading-relaxed">{p.rationale}</p>}
                {p.status === 'proposed' && (
                  <div className="mt-2 flex gap-2">
                    <button onClick={() => decide(p, 'adopt')} disabled={busyId != null} className={`${btnPrimary} ${busyId === p.id ? 'opacity-50 cursor-not-allowed' : ''}`}>
                      <Check className="w-4 h-4" />Adopt
                    </button>
                    <button onClick={() => decide(p, 'reject')} disabled={busyId != null} className={`${btnGhost} ${busyId === p.id ? 'opacity-50 cursor-not-allowed' : ''}`}>
                      <X className="w-4 h-4" />Reject
                    </button>
                  </div>
                )}
                {p.hypothesis_id && <p className="text-slate-600 mt-1 num">Ledger hypothesis: {p.hypothesis_id}</p>}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

export default function ResearchPage({ notify }) {
  const [state, setState] = useState({ phase: 'loading', data: null, error: null });
  const [busyId, setBusyId] = useState(null);
  const [statement, setStatement] = useState('');
  const [detector, setDetector] = useState('');
  const [creating, setCreating] = useState(false);
  /* Smart-money watchlist (Phase 4): candidate-tier wallets' buys
     feed the copy_trade shadow sleeve above. Scores persist
     engine-side and refresh on the worker cadence. */
  const [sm, setSm] = useState({ phase: 'loading', heliusEnabled: false, wallets: [] });
  const [walletAddr, setWalletAddr] = useState('');
  const [walletLabel, setWalletLabel] = useState('');
  const [smBusy, setSmBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.researchStatus();
      if (!res.available) {
        setState({ phase: 'error', data: null, error: `Research status unavailable (${res.error_type || 'engine error'}).` });
        return;
      }
      setState({ phase: 'ready', data: res.research, error: null });
    } catch (e) {
      setState({ phase: 'error', data: null, error: errText(e, 'Research status failed.') });
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const loadSm = useCallback(async () => {
    try {
      const res = await api.smartMoneyStatus();
      setSm({
        phase: 'ready',
        heliusEnabled: !!res.helius_enabled,
        wallets: Array.isArray(res.wallets) ? res.wallets : [],
      });
    } catch {
      setSm(prev => ({ ...prev, phase: 'error' }));
    }
  }, []);

  useEffect(() => { loadSm(); }, [loadSm]);

  const mutateWallet = async (action, address, label) => {
    setSmBusy(true);
    try {
      const res = await api.smartMoneyWallets(action, address, label || undefined);
      if (Array.isArray(res.wallets)) setSm(prev => ({ ...prev, phase: 'ready', wallets: res.wallets }));
      notify(action === 'add' ? 'Wallet tracked — first score lands on the next worker refresh.' : 'Wallet removed from tracking.');
      if (action === 'add') { setWalletAddr(''); setWalletLabel(''); }
      await loadSm();
    } catch (e) {
      notify(errText(e, 'Wallet update failed.'));
    } finally {
      setSmBusy(false);
    }
  };

  const transition = async (hyp, action) => {
    setBusyId(`${hyp.id}:${action}`);
    try {
      await api.researchTransition(hyp.id, action);
      notify(`Hypothesis ${action.replace('_', ' ')} saved.`);
      await load();
    } catch (e) {
      notify(errText(e, `${action} failed.`));
    } finally {
      setBusyId(null);
    }
  };

  const create = async () => {
    if (!statement.trim()) { notify('Write a hypothesis statement first.'); return; }
    setCreating(true);
    try {
      await api.researchCreateHypothesis(statement.trim(), detector);
      setStatement('');
      notify('Hypothesis added to the ledger.');
      await load();
    } catch (e) {
      notify(errText(e, 'Could not add hypothesis.'));
    } finally {
      setCreating(false);
    }
  };

  if (state.phase === 'loading') {
    return (
      <div role="status" className="rounded-3xl border border-slate-800 bg-slate-900/80 p-10 text-center">
        <RefreshCw className="w-5 h-5 mx-auto animate-spin text-slate-400" aria-hidden />
        <p className="mt-2 text-sm text-slate-400">Loading research ledger…</p>
      </div>
    );
  }
  if (state.phase === 'error') {
    return (
      <div className="rounded-3xl border border-rose-900 bg-slate-900/80 p-8 text-center">
        <FlaskConical className="w-6 h-6 mx-auto text-rose-400" aria-hidden />
        <p className="mt-2 text-sm text-slate-300">{state.error}</p>
        <button onClick={load} className={`${btnGhost} mt-4 px-4`}><RefreshCw className="w-4 h-4" /> Retry</button>
      </div>
    );
  }

  const { hypotheses, sleeves, rules } = state.data;

  return (
    <div className="space-y-4">
      <header className="rounded-3xl border border-slate-800 bg-slate-900/80 p-5">
        <div className="flex items-center gap-2">
          <FlaskConical className="w-5 h-5 text-cyan-300" aria-hidden />
          <h2 className="text-lg font-extrabold text-slate-100">Research Plane — hypothesis ledger</h2>
        </div>
        <p className="mt-2 text-sm leading-relaxed text-slate-400">
          Explorer shadow sleeves trade detector ideas on virtual money with realistic costs.
          Their results never count toward the meme gate or wallet stats — they exist so <em>you</em> can
          decide what graduates. Sleeves auto-die on hard rules:
          equity −${rules?.kill_loss_usd ?? 250}, drawdown ≥ {rules?.kill_drawdown_pct ?? 25}%,
          or expectancy ≤ $0 after {rules?.kill_min_trades ?? 20} trades.
          50+ trades with positive expectancy surface here as graduate candidates — adoption is your call,
          and adopting never changes governed trading by itself.
        </p>
      </header>

      <EvidenceReviewCard notify={notify} />
      <AgenticLayerCard notify={notify} />
      <StrategistProposalsCard notify={notify} />

      {sleeves.length > 0 && (
        <section aria-label="Shadow sleeves" className="grid gap-3 sm:grid-cols-2">
          {sleeves.map((s) => (
            <article key={s.detector} className="rounded-3xl border border-slate-800 bg-slate-900/80 p-4">
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-bold text-slate-100">{s.detector}</h3>
                <span className={`${chip} ${s.status === 'killed' ? 'border-rose-800 text-rose-400' : 'border-cyan-700 text-cyan-300'}`}>
                  {s.status}{s.killed_reason ? ` · ${s.killed_reason}` : ''}
                </span>
              </div>
              <dl className="mt-3 grid grid-cols-3 gap-2 text-center text-sm">
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Equity</dt><dd className="font-bold text-slate-100">{money(s.equity_usd)}</dd></div>
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Expectancy</dt><dd className={`font-bold ${s.expectancy_usd > 0 ? 'text-emerald-300' : s.expectancy_usd < 0 ? 'text-rose-300' : 'text-slate-300'}`}>{signedUsd(s.expectancy_usd)}</dd></div>
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Trades</dt><dd className="font-bold text-slate-100">{s.closed_trades}</dd></div>
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Max drawdown</dt><dd className="font-bold text-slate-100">{s.max_drawdown_pct}%</dd></div>
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Open</dt><dd className="font-bold text-slate-100">{s.open_positions}</dd></div>
                <div><dt className="text-[11px] uppercase tracking-wide text-slate-500">Total PnL</dt><dd className={`font-bold ${s.total_pnl_usd > 0 ? 'text-emerald-300' : s.total_pnl_usd < 0 ? 'text-rose-300' : 'text-slate-300'}`}>{signedUsd(s.total_pnl_usd)}</dd></div>
              </dl>
            </article>
          ))}
        </section>
      )}

      <section aria-label="Hypotheses" className="space-y-3">
        {hypotheses.map((hyp) => {
          const meta = STATUS_META[hyp.status] || STATUS_META.proposed;
          const acts = actionsFor(hyp);
          const lastTransitions = [...(hyp.transitions || [])].slice(-3).reverse();
          return (
            <article key={hyp.id} className="rounded-3xl border border-slate-800 bg-slate-900/80 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className={`${chip} ${meta.cls}`}>{meta.label}</span>
                {hyp.detector && <span className={`${chip} border-slate-700 text-slate-300`}>{hyp.detector}</span>}
                {!hyp.detector_available && hyp.detector && (
                  <span className="text-[11px] text-slate-500">no detector ported — assessment only</span>
                )}
                <span className="ml-auto text-[11px] text-slate-500">{hyp.id}</span>
              </div>
              <p className="mt-2 text-sm text-slate-200">{hyp.statement}</p>
              {hyp.note && <p className="mt-1 text-xs leading-relaxed text-slate-500">{hyp.note}</p>}
              {hyp.sleeve && (
                <p className="mt-2 text-xs text-slate-400">
                  Sleeve: equity {money(hyp.sleeve.equity_usd)} · expectancy {signedUsd(hyp.sleeve.expectancy_usd)} ·{' '}
                  {hyp.sleeve.closed_trades} trades · {hyp.sleeve.open_positions} open
                </p>
              )}
              {lastTransitions.length > 0 && (
                <p className="mt-2 text-[11px] text-slate-600">
                  {lastTransitions.map((t) => `${t.to} ← ${t.from || '—'} (${t.actor})`).join(' · ')}
                </p>
              )}
              {acts.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {acts.map(({ action, label, icon: Icon, cls }) => (
                    <button
                      key={action}
                      className={`${cls} px-3 min-h-[40px] text-xs`}
                      disabled={busyId === `${hyp.id}:${action}`}
                      onClick={() => transition(hyp, action)}
                    >
                      <Icon className="w-3.5 h-3.5" aria-hidden /> {label}
                    </button>
                  ))}
                </div>
              )}
            </article>
          );
        })}
      </section>

      <section aria-label="Smart-money watchlist" className="rounded-3xl border border-slate-800 bg-slate-900/80 p-4">
        <div className="flex items-center gap-2">
          <Wallet className="w-4 h-4 text-emerald-300" aria-hidden />
          <h3 className="font-bold text-slate-100">Smart-money watchlist</h3>
          <span className={`${chip} ${sm.heliusEnabled ? 'border-emerald-700 text-emerald-300' : 'border-amber-700 text-amber-300'}`}>
            {sm.heliusEnabled ? 'Helius feed on' : 'Helius key not set — inert'}
          </span>
        </div>
        <p className="mt-1 text-xs leading-relaxed text-slate-500">
          Paste a Solana wallet to score its realized trading (FIFO fills, 3.5% copy-cost haircut,
          dead bags counted as full losses, 20+ closed trades required). Only <b>candidate</b>-tier
          wallets&apos; recent buys feed the copy_trade shadow sleeve — start that sleeve above and
          this stays evidence-only: nothing here trades your governed lanes.
        </p>
        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            value={walletAddr}
            onChange={(e) => setWalletAddr(e.target.value)}
            placeholder="Solana wallet address…"
            aria-label="Wallet address to track"
            className="min-h-[44px] flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100 placeholder:text-slate-600 num"
          />
          <input
            value={walletLabel}
            onChange={(e) => setWalletLabel(e.target.value)}
            placeholder="Label (optional)"
            aria-label="Wallet label"
            className="min-h-[44px] sm:max-w-[180px] rounded-xl border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100 placeholder:text-slate-600"
          />
          <button
            onClick={() => walletAddr.trim() && mutateWallet('add', walletAddr.trim(), walletLabel.trim())}
            disabled={smBusy || !walletAddr.trim()}
            className={`${btnPrimary} px-4 disabled:opacity-50`}
          >
            <Plus className="w-4 h-4" aria-hidden /> Track
          </button>
        </div>
        {sm.phase === 'loading' && <p className="mt-3 text-xs text-slate-500">Loading watchlist…</p>}
        {sm.phase === 'error' && <p className="mt-3 text-xs text-rose-300">Watchlist unavailable — engine unreachable?</p>}
        {sm.phase === 'ready' && sm.wallets.length === 0 && (
          <p className="mt-3 text-xs text-slate-500">No wallets tracked yet. Add one and its first score lands within one worker refresh cycle (when the Helius key is set).</p>
        )}
        <div className="mt-3 space-y-2">
          {sm.wallets.map((w) => {
            const s = w.last_score || {};
            const tm = TIER_META[s.tier] || { label: w.last_error ? `Score failed: ${w.last_error}` : 'Not scored yet', cls: 'border-slate-700 text-slate-300' };
            return (
              <div key={w.address} className="flex flex-wrap items-center gap-2 rounded-xl bg-slate-950/70 border border-slate-800 px-3 py-2.5">
                <div className="min-w-0">
                  <p className="text-sm font-bold text-slate-100 num truncate">
                    {w.label ? `${w.label} · ` : ''}{shortAddr(w.address)}
                  </p>
                  <p className="text-[11px] text-slate-500 num">
                    {s.tier ? `${s.closed_trades ?? 0} closed · expectancy ${signedSol(s.expectancy_sol)} · adjusted ${signedSol(s.adjusted_expectancy_sol)} · dead bags ${s.dead_bag_cost_sol != null ? `${Number(s.dead_bag_cost_sol).toFixed(4)} SOL` : '—'}` : (w.last_error ? `last scoring failed (${w.last_error})` : 'awaiting first score')}
                  </p>
                </div>
                <span className={`${chip} ${tm.cls} ml-auto`}>{tm.label}</span>
                <button
                  onClick={() => mutateWallet('remove', w.address)}
                  disabled={smBusy}
                  aria-label={`Stop tracking ${w.label || shortAddr(w.address)}`}
                  className="min-h-[40px] px-3 rounded-xl bg-slate-800 hover:bg-slate-700 text-rose-300 text-xs font-bold"
                >
                  <X className="w-4 h-4" aria-hidden />
                </button>
              </div>
            );
          })}
        </div>
      </section>

      <section aria-label="Add hypothesis" className="rounded-3xl border border-slate-800 bg-slate-900/80 p-4">
        <h3 className="font-bold text-slate-100">Add a hypothesis</h3>
        <p className="mt-1 text-xs text-slate-500">
          Ledger entries are proposals only — nothing runs until you start a shadow sleeve, and only detector-backed ones can run.
        </p>
        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            value={statement}
            onChange={(e) => setStatement(e.target.value)}
            placeholder="e.g. Tokens graduating with >$20k liquidity drift up for an hour"
            className="min-h-[44px] flex-1 rounded-xl border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100 placeholder:text-slate-600"
          />
          <select
            value={detector}
            onChange={(e) => setDetector(e.target.value)}
            className="min-h-[44px] rounded-xl border border-slate-700 bg-slate-950 px-3 text-sm text-slate-100"
            aria-label="Detector"
          >
            <option value="">No detector (record only)</option>
            <option value="bonding_curve">bonding_curve</option>
            <option value="migration">migration</option>
            <option value="momentum">momentum (assessment)</option>
            <option value="copy_trade">copy_trade (smart-money)</option>
          </select>
          <button onClick={create} disabled={creating} className={`${btnPrimary} px-4`}>
            <Plus className="w-4 h-4" aria-hidden /> Add
          </button>
        </div>
      </section>
    </div>
  );
}
