import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ArrowRight, Search } from 'lucide-react';
import { Card, Chip, Empty, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { useMetaOrThrow } from '@/hooks/useStudioData';
import { day } from '@/lib/format';
import { useIntelOpportunities, type IntelSeries, type Signal } from '@/services/api/intel';
import { OpportunityTimeline, TimelineLegend } from './OpportunityTimeline';
import { BASIS, EvidenceInspector } from './EvidenceInspector';

type Filter = 'tracked' | 'events' | 'single' | 'all';
// No green anywhere: these are SEARCH_CARD prices, none verified at checkout.
const SIGNAL: Record<Signal, { label: string; tone: 'neutral' | 'gold' | 'risk' | 'bad' | 'lilac' }> = {
  BUY_CANDIDATE: { label: 'Buy candidate', tone: 'gold' }, REVIEW_NOW: { label: 'Review now', tone: 'gold' }, WATCH: { label: 'Watch', tone: 'neutral' },
  WAIT_WITH_DEADLINE: { label: 'Wait (decayed)', tone: 'risk' }, PRICE_TOO_HIGH: { label: 'Price too high', tone: 'bad' },
  INVALID_QUOTE: { label: 'Invalid quote', tone: 'bad' }, NOT_COMPARABLE: { label: 'Not comparable', tone: 'neutral' },
  INSUFFICIENT_EVIDENCE: { label: 'Insufficient evidence', tone: 'neutral' },
};
const ORDER: Signal[] = ['BUY_CANDIDATE', 'REVIEW_NOW', 'WAIT_WITH_DEADLINE', 'PRICE_TOO_HIGH', 'WATCH', 'INSUFFICIENT_EVIDENCE', 'INVALID_QUOTE', 'NOT_COMPARABLE'];
const usd = (v: string | null | undefined) => (v == null ? 'UNKNOWN' : `$${Number(v).toLocaleString('en-US', { maximumFractionDigits: 2 })}`);
const readings = (s: IntelSeries) => new Set(s.points.map((p) => p.capture_day)).size;
const hasEvents = (s: IntelSeries) => !!s.memory?.events.some((e) => e.kind !== 'DISCOVERED');

function Stat({ k, v, note }: { k: string; v: string; note?: string }) {
  return <div className="min-w-0"><p className="text-xs text-ink-2">{k}</p><p className={`num display text-xl font-semibold leading-tight ${v === 'UNKNOWN' ? 'text-ink-2' : ''}`}>{v}</p>{note && <p className="text-xs text-ink-2">{note}</p>}</div>;
}

/** Opportunity Timeline + Evidence Inspector over /api/intel/opportunities. Descriptive only: no forecast, no purchase action. */
export default function IntelPage() {
  const q = useIntelOpportunities();
  const meta = useMetaOrThrow();
  const [params, setParams] = useSearchParams();
  const [filter, setFilter] = useState<Filter>('tracked');
  const [text, setText] = useState('');
  const [pointId, setPointId] = useState<string | null>(null);
  const place = (s: IntelSeries) => `${meta.airport_names[s.origin ?? ''] ?? s.origin ?? '?'} → ${meta.cities[s.dest_city ?? '']?.name ?? s.dest_city ?? '?'}`;

  const all = q.data?.series ?? [];
  const rows = useMemo(() => {
    const t = text.trim().toLowerCase();
    return all
      .filter((s) => filter === 'all' || (filter === 'tracked' ? readings(s) >= 2 : filter === 'events' ? hasEvents(s) : readings(s) < 2))
      .filter((s) => !t || `${s.series_key} ${place(s)}`.toLowerCase().includes(t))
      .sort((a, b) => ORDER.indexOf(a.signal) - ORDER.indexOf(b.signal) || readings(b) - readings(a) || a.series_key.localeCompare(b.series_key));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [all, filter, text]);

  if (q.isLoading) return <div className="mx-auto flex max-w-3xl flex-col gap-3"><Skeleton className="h-16 w-2/3" /><Skeleton className="h-64" /><Skeleton className="h-48" /></div>;
  if (q.error) return <ErrorNote error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  const key = params.get('s');
  const s = all.find((x) => x.series_key === key) ?? rows[0] ?? all[0];
  const point = s?.points.find((p) => p.obs_id === pointId) ?? s?.points.filter((p) => p.in_metrics).at(-1) ?? s?.points.at(-1) ?? null;
  const pick = (k: string) => { setParams((p) => { p.set('s', k); return p; }, { replace: true }); setPointId(null); window.scrollTo({ top: 0, behavior: 'smooth' }); };
  const m = s?.metrics;
  const counts = { tracked: all.filter((x) => readings(x) >= 2).length, events: all.filter(hasEvents).length, single: all.filter((x) => readings(x) < 2).length, all: all.length };

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-4">
      <div><p className="eyebrow">Travel Intelligence</p><h1 className="display text-4xl font-semibold leading-tight">Opportunity timeline</h1>
        <p className="text-sm text-ink-2">{d.note}</p></div>

      {s && (
        <Card className="flex flex-col gap-3">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0"><p className="eyebrow">{s.series_key}</p>
              <h2 className="display text-2xl font-semibold leading-tight">{place(s)}</h2>
              <p className="text-sm text-ink-2">Flight date {s.flight_date ? day(s.flight_date) : 'UNKNOWN'} 2027 · cheapest card per capture day</p></div>
            <div className="flex flex-wrap gap-1.5">
              <Chip tone={SIGNAL[s.signal].tone}>{SIGNAL[s.signal].label}</Chip>
              <Chip>{s.regime.replaceAll('_', ' ').toLowerCase()}</Chip>
              <Chip tone={s.confidence.label === 'UNKNOWN' ? 'risk' : 'neutral'}>confidence {s.confidence.label}{s.confidence.score != null ? ` ${s.confidence.score}` : ''}</Chip>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat k="Latest reliable" v={usd(m?.latest_price)} note={m?.latest_day ? `${day(m.latest_day)} · ${m.freshness?.toLowerCase()}` : undefined} />
            <Stat k="Reliable minimum" v={usd(m?.historical_min)} note={m?.historical_min_day ? day(m.historical_min_day) : undefined} />
            <Stat k="Above minimum" v={m?.opportunity_decay == null ? 'UNKNOWN' : `${usd(m.opportunity_decay)}`} note={m?.opportunity_decay_pct != null ? `${Number(m.opportunity_decay_pct).toFixed(1)}%` : undefined} />
            <Stat k="Reliable readings" v={String(m?.observation_count ?? 0)} note={`${s.points.length - (m?.observation_count ?? 0)} excluded`} />
          </div>
          <p className="text-sm"><span className="font-semibold">Why: </span>{s.signal_reason}</p>
          {s.comparability && !s.comparability.same_flight && (
            <div role="note" className={`rounded-xl border px-3 py-2 text-sm ${s.comparability.comparable ? 'border-line text-ink-2' : 'border-risk/40 bg-risk-soft text-risk'}`}>
              <p className="font-semibold">{s.comparability.comparable ? 'Minimum and latest are different flights of the same kind' : 'The minimum is a different product: the decay compares non-equivalent fares'}</p>
              <p>{s.comparability.reasons.join(' · ')}</p>
              <p className="num">Same flight as the latest reading: {s.comparability.latest_flight_track.map((t) => `${day(t.capture_day)} ${usd(t.price_usd)}`).join(' → ') || 'UNKNOWN'}</p>
            </div>
          )}
          <OpportunityTimeline points={s.points} events={s.memory?.events ?? []} asOf={d.as_of} selected={point?.obs_id ?? null} onSelect={setPointId} />
          <TimelineLegend />
          {s.memory ? (
            <div className="flex flex-col gap-1 border-t border-line pt-3 text-sm">
              <p><span className="font-semibold">Opportunity memory: </span>{s.memory.currently_open ? 'open (latest reading within 5% of the best)' : 'closed (latest reading more than 5% above the best)'} · {s.memory.losses} lost · {s.memory.reappearances} reappeared · window observed {s.memory.window_days_observed} d</p>
              <ol className="flex flex-col gap-0.5 text-ink-2">
                {s.memory.events.map((e, i) => <li key={i} className="num"><span className={`font-semibold ${e.kind === 'LOST' ? 'text-bad' : e.kind === 'REAPPEARED' ? 'text-lilac' : 'text-ink'}`}>{e.kind}</span> · {e.at} · {usd(e.price_usd)}{e.reference_usd ? ` (reference ${usd(e.reference_usd)})` : ''}</li>)}
              </ol>
            </div>
          ) : <p className="border-t border-line pt-3 text-sm text-ink-2">Opportunity memory UNKNOWN: no reliable reading in this series.</p>}
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Readings of this series</caption>
            <thead><tr className="text-xs text-ink-2"><th className="py-1 font-semibold">Captured</th><th className="font-semibold">Card price</th><th className="font-semibold">USD</th><th className="font-semibold">Status</th></tr></thead>
            <tbody>{s.points.map((p) => (
              <tr key={p.obs_id} className={`border-t border-line ${point?.obs_id === p.obs_id ? 'bg-surface-2' : ''}`}>
                <td className="py-1.5"><button className="min-h-9 font-semibold underline decoration-line underline-offset-4 hover:decoration-ink" onClick={() => setPointId(p.obs_id)} aria-label={`Inspect reading of ${day(p.capture_day)}`}>{day(p.capture_day)}</button></td>
                <td className="num whitespace-nowrap">{p.price} {p.currency}</td>
                <td className="num whitespace-nowrap">{usd(p.price_usd)} <Chip tone={BASIS[p.value_basis].tone} className="ml-1">{BASIS[p.value_basis].label}</Chip></td>
                <td>{p.is_reliable_min ? <Chip tone="gold">reliable min</Chip> : p.in_metrics ? <span className="text-ink-2">counted</span> : <Chip tone="bad">excluded</Chip>}</td>
              </tr>))}</tbody>
          </table>
        </Card>
      )}
      <EvidenceInspector point={point} basisNote={d.captured_at_basis} />

      <div className="flex flex-col gap-2 pt-2">
        <h2 className="display text-2xl font-semibold">Series</h2>
        <div className="hscroll -mx-4 px-4" role="group" aria-label="Filter series">
          {([['tracked', 'Tracked (2+ days)'], ['events', 'With events'], ['single', 'Single reading'], ['all', 'All']] as [Filter, string][]).map(([k, l]) => (
            <button key={k} aria-pressed={filter === k} onClick={() => setFilter(k)} className={`min-h-11 shrink-0 rounded-full border px-3.5 text-sm font-semibold ${filter === k ? 'border-ink bg-ink text-canvas' : 'border-line bg-surface text-ink-2'}`}>{l} ({counts[k]})</button>
          ))}
        </div>
        <label className="flex min-h-11 items-center gap-2 rounded-xl border border-line bg-surface px-3"><Search size={16} className="text-ink-2" aria-hidden />
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Filter by airport, city or date" aria-label="Filter series" className="min-w-0 flex-1 bg-transparent outline-none" /></label>
        {rows.slice(0, 120).map((r) => (
          <button key={r.series_key} onClick={() => pick(r.series_key)} aria-current={r.series_key === s?.series_key}
            className={`flex min-h-14 items-center justify-between gap-3 rounded-2xl border bg-surface px-4 py-2 text-left ${r.series_key === s?.series_key ? 'border-ink' : 'border-line hover:border-ink-2'}`}>
            <span className="min-w-0"><span className="block font-semibold">{place(r)} <ArrowRight size={12} className="inline text-ink-2" aria-hidden /> {r.flight_date ? day(r.flight_date) : 'UNKNOWN'}</span>
              <span className="block text-xs text-ink-2">{readings(r)} capture day{readings(r) === 1 ? '' : 's'} · {r.metrics.observation_count} reliable{r.memory?.losses ? ` · ${r.memory.losses} lost` : ''}</span></span>
            <span className="flex shrink-0 flex-col items-end gap-1"><span className={`num font-semibold ${r.metrics.latest_price == null ? 'text-ink-2' : ''}`}>{usd(r.metrics.latest_price)}</span><Chip tone={SIGNAL[r.signal].tone}>{SIGNAL[r.signal].label}</Chip></span>
          </button>
        ))}
        {rows.length > 120 && <p className="text-xs text-ink-2">Showing 120 of {rows.length}. Narrow the filter to see the rest.</p>}
        {!rows.length && <Empty title="No series match" />}
      </div>
    </div>
  );
}
