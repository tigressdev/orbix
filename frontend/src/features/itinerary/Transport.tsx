import { useMemo } from 'react';
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Car, Plane, TrainFront } from 'lucide-react';
import { Card, Chip } from '@/components/ui/primitives';
import type { Itinerary, ItineraryBase, Lang, Leg } from '@/services/api/itinerary';
import { T, TONE, arr, fmtDate, fmtMoney } from './i18n';

const ICON = { flight: Plane, rail: TrainFront, transfer: Car } as const;
const when = (l: Leg, lang: Lang) => (l.date_range ? `${fmtDate(l.date_range.start, lang)}–${fmtDate(l.date_range.end, lang)}`
  : `${fmtDate(l.date, lang)}${l.alternative_dates?.length ? ` / ${l.alternative_dates.map((x) => fmtDate(x, lang)).join(', ')}` : ''}`);
const sortKey = (l: Leg) => l.date ?? l.date_range?.start ?? '';

/** Chronological list of every leg (used by both views; prices only in the working view). */
export function LegList({ it, lang, share }: { it: ItineraryBase; lang: Lang; share: boolean }) {
  const label = (k: string) => it.labels[k]?.[lang] ?? k;
  const legs = [...it.legs].sort((a, b) => sortKey(a).localeCompare(sortKey(b)));
  return (
    <ol className="divide-y divide-line rounded-2xl border border-line bg-surface">
      {legs.map((l) => {
        const Icon = ICON[l.kind];
        const latest = l.prices?.latest;
        return (
          <li key={l.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-sm" data-leg-row={l.id}>
            <Icon size={15} className={l.kind === 'rail' ? 'text-teal' : l.kind === 'flight' ? 'text-gold' : 'text-ink-2'} aria-hidden />
            <span className="num w-8 font-semibold">{l.id}</span>
            <span className="min-w-0 flex-1">{arr(l.origin)} → {arr(l.destination)}</span>
            <span className="num text-ink-2">{when(l, lang)}</span>
            {(l.flight ?? l.preferred_flight ?? l.preferred_train) && <span className="num text-ink-2">{l.flight ?? l.preferred_flight ?? l.preferred_train}</span>}
            {l.travelers && l.travelers.length === 1 && <Chip tone="neutral">{T.only[lang]} {l.travelers[0]}</Chip>}
            {l.comparison_only && <Chip tone="lilac">{T.compare_only[lang]}</Chip>}
            <Chip tone={TONE[l.booking_status] ?? 'neutral'}>{label(l.booking_status)}</Chip>
            {!share && latest && (
              <span className="num text-xs" title={`${latest.provider ?? ''} ${latest.observed_at ?? ''}`}>
                {label(latest.kind)} {fmtMoney(latest.native.amount, latest.native.currency ?? '', lang)} {T.per_person[lang]} · {latest.observed_at?.slice(0, 10) ?? '—'}
              </span>
            )}
            {!share && l.prices?.target && <span className="num text-xs text-ink-2">{T.target[lang]} {fmtMoney(l.prices.target.native.amount, l.prices.target.native.currency ?? '', lang)}</span>}
            {!share && !latest && l.prices?.reference && <span className="num text-xs text-ink-2">{label(l.prices.reference.kind)} {fmtMoney(l.prices.reference.native.amount, l.prices.reference.native.currency ?? '', lang)} · undated</span>}
          </li>
        );
      })}
    </ol>
  );
}

/** Rail segments: window state, mode (reference-only before opening, availability tracking after), manifest reference and sample date. */
export function Rail({ it, lang, share }: { it: ItineraryBase; lang: Lang; share: boolean }) {
  const label = (k: string) => it.labels[k]?.[lang] ?? k;
  return (
    <>
      <p className="mb-3 max-w-3xl text-sm text-ink-2">{T.rail_lede[lang]}</p>
      <ul className="grid gap-2 md:grid-cols-2">
        {it.rail.map((r) => {
          const ref = (r.reference ?? {}) as { train?: string; departure?: string; arrival?: string; duration_minutes?: number; duration_minutes_range?: number[];
            price_range?: number[]; amount?: number; currency?: string; services?: { train: string; departure: string; arrival: string; price: number }[] };
          const dur = ref.duration_minutes ?? null;
          const range = ref.duration_minutes_range;
          return (
            <li key={r.id} className="rounded-xl border border-line bg-surface px-4 py-3 text-sm" data-rail={r.id}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span><span className="num font-semibold">{r.id}</span> {r.origin} → {r.destination}</span>
                <span className="num text-ink-2">{fmtDate(r.date, lang)}</span>
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                <Chip tone={TONE[r.state] ?? 'neutral'}>{label(r.state)}</Chip>
                {r.mode && <Chip tone="neutral">{label(r.mode)}</Chip>}
                {r.comparison_only && <Chip tone="lilac">{T.compare_only[lang]}</Chip>}
                <span className="num text-xs text-ink-2">{T.opens[lang]} {fmtDate(r.opens_on, lang)}</span>
              </div>
              {!share && (ref.train || dur || range || ref.price_range || ref.amount || ref.services) && (
                <p className="num mt-1.5 text-xs text-ink-2">
                  {T.reference[lang]}: {ref.train ? `${ref.train} ${ref.departure}–${ref.arrival}` : ''}{r.preferred_train_verified === false ? ` (${T.unverified[lang]})` : ''}
                  {dur ? ` · ${Math.floor(dur / 60)}h${String(dur % 60).padStart(2, '0')}` : ''}{range ? ` · ${range[0]}–${range[1]} min` : ''}
                  {ref.price_range ? ` · ${ref.currency} ${ref.price_range[0]}–${ref.price_range[1]}` : ''}{ref.amount ? ` · ${ref.currency} ${ref.amount}` : ''}
                  {ref.services ? ` · ${ref.services.map((s) => `${s.train} ${s.departure}`).join(', ')}` : ''}
                </p>
              )}
              {!share && r.suggested_sample_date && <p className="num text-xs text-ink-2">{T.sample[lang]}: {fmtDate(r.suggested_sample_date, lang)} · {r.samples?.length ?? 0}</p>}
            </li>
          );
        })}
      </ul>
    </>
  );
}

const SERIES_COLORS = ['var(--teal)', 'var(--gold)', 'var(--lilac)', 'var(--blue)'];

export function PriceHistory({ it, lang }: { it: Itinerary; lang: Lang }) {
  const legs = it.legs.filter((l) => (it.history[l.id]?.count ?? 0) > 0);
  if (!legs.length) return null;
  return (
    <div className="grid gap-4 md:grid-cols-2">{legs.map((l) => <HistoryChart key={l.id} it={it} leg={l} lang={lang} />)}</div>
  );
}

function HistoryChart({ it, leg, lang }: { it: Itinerary; leg: Leg; lang: Lang }) {
  const h = it.history[leg.id];
  const series = useMemo(() => {
    const by: Record<string, { t: number; usd: number }[]> = {};
    for (const p of h.points) {
      if (p.usd == null) continue;
      const key = `${p.product.split(' ').slice(0, 3).join(' ')} · ${p.provider}`;
      const t = Date.parse(p.observed_at) || Date.parse(p.observed_at.slice(0, 10));
      if (Number.isFinite(t)) (by[key] ??= []).push({ t, usd: p.usd });
    }
    for (const v of Object.values(by)) v.sort((a, b) => a.t - b.t);
    return Object.entries(by).sort((a, b) => b[1].length - a[1].length).slice(0, 4);
  }, [h]);
  const ticks = useMemo(() => {
    const ts = series.flatMap(([, pts]) => pts.map((p) => p.t));
    if (!ts.length) return [];
    const [lo, hi] = [Math.min(...ts), Math.max(...ts)];
    return hi === lo ? [lo] : [0, 1, 2, 3].map((k) => Math.round(lo + ((hi - lo) * k) / 3));
  }, [series]);
  const target = leg.prices?.target?.native.amount;
  const last = h.points[h.points.length - 1];
  return (
    <Card>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="font-semibold"><span className="num mr-2">{leg.id}</span>{arr(leg.origin)} → {arr(leg.destination)}</p>
        <span className="num text-xs text-ink-2">{h.count} · {last?.observed_at.slice(0, 10)}</span>
      </div>
      <div className="mt-2 h-44" role="img" aria-label={`${T.prices[lang]} ${leg.id}: ${h.count}${target ? `, ${T.target[lang]} USD ${target}` : ''}`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart margin={{ top: 6, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke="var(--line)" vertical={false} />
            <XAxis dataKey="t" type="number" domain={['dataMin', 'dataMax']} scale="time" ticks={ticks} allowDuplicatedCategory={false} tick={{ fontSize: 11, fill: 'var(--ink-2)' }}
              tickFormatter={(x: number) => fmtDate(new Date(x).toISOString(), lang)} />
            <YAxis width={44} tick={{ fontSize: 11, fill: 'var(--ink-2)' }} domain={['auto', 'auto']} tickCount={4} allowDecimals={false} allowDuplicatedCategory={false} />
            <Tooltip labelFormatter={(x) => new Date(Number(x)).toISOString().slice(0, 16).replace('T', ' ')} formatter={(v) => [`USD ${Number(v).toFixed(0)}`, '']}
              contentStyle={{ background: 'var(--surface)', border: '1px solid var(--line)', fontSize: 12 }} />
            {target && <ReferenceLine y={Number(target)} stroke="var(--bad)" strokeDasharray="4 3" label={{ value: `${T.target[lang]} ${target}`, fontSize: 11, fill: 'var(--bad)', position: 'insideTopRight' }} />}
            {series.map(([k, pts], i) => <Line key={k} data={pts} dataKey="usd" name={k} stroke={SERIES_COLORS[i]} dot={{ r: 2 }} strokeWidth={1.5} isAnimationActive={false} />)}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink-2">
        {series.map(([k, pts], i) => <li key={k}><span className="mr-1 inline-block size-2 rounded-full" style={{ background: SERIES_COLORS[i] }} aria-hidden />{k} ({pts.length})</li>)}
      </ul>
    </Card>
  );
}

const hm = (m: number | null) => (m == null ? '—' : `${Math.floor(m / 60)}h${String(m % 60).padStart(2, '0')}`);

export function Comparison({ it, lang }: { it: Itinerary; lang: Lang }) {
  return (
    <>
      {it.comparisons.map((c) => (
        <div key={c.group}>
          <h4 className="mb-2 font-semibold">{T.compare[lang]}</h4>
          <div className="grid gap-3 sm:grid-cols-2">
            {c.options.map((o) => (
              <Card key={o.id}>
                <p className="flex flex-wrap items-center gap-2 font-semibold">{o.mode === 'rail' ? <TrainFront size={16} aria-hidden /> : <Plane size={16} aria-hidden />}{o.id}
                  {c.verdict.fastest === o.id && <Chip tone="teal">fastest</Chip>}{c.verdict.lowest_risk === o.id && <Chip tone="good">lowest risk</Chip>}</p>
                <p className="display num mt-1 text-3xl font-semibold">{hm(o.door_to_door_min)} <span className="text-sm font-normal text-ink-2">{T.door[lang]}</span></p>
                <p className="text-sm text-ink-2">{hm(o.in_vehicle_min)} · {o.luggage} · risk {o.connection_risk ?? '—'}</p>
                <p className="text-sm">{o.price_pp_eur == null ? <span className="text-ink-2">{T.unknown[lang]}</span> : fmtMoney(o.price_pp_eur, 'EUR', lang)}</p>
                {o.estimate_basis && <p className="text-xs text-ink-2">{o.estimate_basis}</p>}
              </Card>
            ))}
          </div>
          <p className="mt-2 text-sm">{c.verdict.recommendation ?? `— ${c.missing.join(', ')}`}</p>
        </div>
      ))}
    </>
  );
}
