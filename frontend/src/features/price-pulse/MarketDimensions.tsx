import { Line, LineChart, ResponsiveContainer, YAxis } from 'recharts';
import { Card, Chip, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { usePulse, type Intraday, type PulseSegment, type SpreadDay } from '@/services/api/pulse';

const usd = (v: string | null | undefined) => (v == null ? 'unknown' : `US$ ${Number(v).toLocaleString('en-US')}`);
const signed = (v: string | null | undefined, suffix = '') => (v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${Number(v).toLocaleString('en-US')}${suffix}`);
const dm = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
const tone = (v: string | null | undefined) => (v == null || Number(v) === 0 ? 'neutral' : Number(v) < 0 ? 'good' : 'bad') as 'neutral' | 'good' | 'bad';

function IntradayRow({ r }: { r: Intraday }) {
  const pts = r.readings.map((p) => ({ ...p, v: Number(p.usd) }));
  return (
    <div className="flex items-center gap-3 border-t border-line pt-2 first:border-0 first:pt-0">
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold">{r.provider}</p>
        {r.open != null ? (
          <p className="num text-xs text-ink-2">{usd(r.open)} → {usd(r.last)} · low {usd(r.low)} · high {usd(r.high)} · {pts.length} readings</p>
        ) : (
          <p className="text-xs text-ink-2">{pts.length ? `${usd(pts[0].usd)} at ${pts[0].at} · needs 2 readings in a day` : 'no priced reading'}</p>
        )}
        {r.unavailable.length > 0 && <p className="text-xs text-risk">Price unavailable at {r.unavailable.join(', ')}</p>}
      </div>
      {pts.length >= 2 && (
        <div className="h-9 w-24 shrink-0" aria-hidden>
          <ResponsiveContainer width="100%" height="100%"><LineChart data={pts} margin={{ top: 3, bottom: 3, left: 2, right: 2 }}>
            <YAxis hide domain={['dataMin - 5', 'dataMax + 5']} />
            <Line type="monotone" dataKey="v" stroke="var(--ink-2)" strokeWidth={1.5} dot={{ r: 2 }} isAnimationActive={false} />
          </LineChart></ResponsiveContainer>
        </div>
      )}
      {r.change != null && <Chip tone={tone(r.change)}>{signed(r.change)} ({signed(r.change_pct, '%')})</Chip>}
    </div>
  );
}

function Spread({ s, days }: { s: PulseSegment; days: SpreadDay[] }) {
  const today = days[days.length - 1];
  const prev = days.length > 1 ? days[days.length - 2] : null;
  if (!today) return null;
  const prevOf = (date: string) => prev?.dates.find((d) => d.date === date) ?? null;
  return (
    <div className="flex flex-col gap-1.5">
      <p className="text-xs text-ink-2">Reference {dm(s.reference_date)}: <span className="num font-semibold text-ink">{usd(today.reference_usd)}</span>
        {prev && <> (on {dm(prev.day)}: {usd(prev.reference_usd)})</>} · read {dm(today.day)}</p>
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-ink-2"><th className="font-normal">Departure</th><th className="font-normal">Price</th><th className="font-normal">{dm(s.reference_date)} costs</th>{prev && <th className="font-normal">on {dm(prev.day)}</th>}</tr></thead>
        <tbody>
          {today.dates.map((d) => {
            const p = prevOf(d.date);
            return (
              <tr key={d.date} className="border-t border-line">
                <td className="py-1">{dm(d.date)}{d.latest_unavailable && <Chip tone="risk" className="ml-1">PRICE_UNAVAILABLE</Chip>}</td>
                <td className="num">{usd(d.usd)}</td>
                <td className="num">{signed(d.reference_premium)} <span className="text-ink-2">({signed(d.reference_premium_pct, '%')})</span></td>
                {prev && <td className="num text-ink-2">{p ? `${signed(p.reference_premium)} (${signed(p.reference_premium_pct, '%')})` : '—'}</td>}
              </tr>
            );
          })}
        </tbody>
      </table>
      {today.unavailable.length > 0 && <p className="text-xs text-risk">No price returned for {today.unavailable.map(dm).join(', ')} (recorded as PRICE_UNAVAILABLE, not zero)</p>}
      {today.dates.some((d) => d.latest_unavailable) && <p className="text-xs text-ink-2">PRICE_UNAVAILABLE: the latest reading of that date returned no price; the price shown is the last one read that day.</p>}
    </div>
  );
}

function Quality({ q }: { q: NonNullable<PulseSegment['quality']> }) {
  const last = q.sweeps[q.sweeps.length - 1];
  if (!last) return <p className="text-xs text-ink-2">The preferred flight has no priced reading yet.</p>;
  return (
    <div className="flex flex-col gap-1.5">
      <p className="text-sm"><span className="num font-semibold">{usd(last.preferred_usd)}</span> <span className="text-ink-2">{q.preferred}</span></p>
      {last.cheapest_alternative ? (
        <p className="text-sm"><span className="num font-semibold">{usd(last.alternative_usd)}</span> <span className="text-ink-2">{last.cheapest_alternative} (cheapest of {last.alternatives} in the same sweep)</span></p>
      ) : <p className="text-xs text-ink-2">No alternative read in the same sweep: premium unknown.</p>}
      {last.premium != null && <p className="text-sm">Quality premium <span className="num display text-lg font-bold">{usd(last.premium)}</span> <span className="text-ink-2">({signed(last.premium_pct, '%')})</span></p>}
      <ul className="list-disc pl-5 text-xs text-ink-2">{q.why.map((w) => <li key={w}>{w}</li>)}</ul>
      {q.sweeps.length > 1 && (
        <p className="num text-xs text-ink-2">History: {q.sweeps.map((x) => `${dm(x.at.slice(0, 10))} ${x.at.slice(11, 16)} ${x.premium == null ? 'unknown' : signed(x.premium)}`).join(' · ')}</p>
      )}
    </div>
  );
}

export function MarketDimensions() {
  const q = usePulse();
  if (q.isLoading) return <Skeleton className="h-48" />;
  if (q.error) return <ErrorNote error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  return (
    <section className="flex flex-col gap-3" aria-label="Market dimensions">
      <div><p className="eyebrow">Market dimensions</p><p className="text-sm text-ink-2">Intraday movement, departure-date spread and quality premium for the flights in the plan. {d.basis}.</p></div>
      {d.segments.map((s) => (
        <Card key={s.id} className="flex flex-col gap-3">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div><p className="eyebrow">{s.id} · {dm(s.reference_date)}</p><p className="display text-xl font-semibold leading-tight">{s.label}</p></div>
            {s.payer && <Chip>Paid by {s.payer}</Chip>}
          </div>
          <div className="flex flex-col gap-2"><p className="text-xs font-semibold uppercase tracking-wide text-ink-2">Intraday · {s.focus}</p>
            {s.intraday.length ? s.intraday.map((r) => <IntradayRow key={r.provider} r={r} />) : <p className="text-xs text-ink-2">No reading yet.</p>}
          </div>
          {s.spread && s.spread.days.length > 0 && (
            <div className="flex flex-col gap-2"><p className="text-xs font-semibold uppercase tracking-wide text-ink-2">Departure-date spread · {s.spread.family} · {s.spread.provider}</p><Spread s={s} days={s.spread.days} /></div>
          )}
          {s.quality && (
            <div className="flex flex-col gap-2"><p className="text-xs font-semibold uppercase tracking-wide text-ink-2">Quality premium · {s.quality.provider}</p><Quality q={s.quality} /></div>
          )}
        </Card>
      ))}
    </section>
  );
}
