import { Link } from 'react-router-dom';
import { Check, Gift, Plane, TrainFront } from 'lucide-react';
import { Card, Chip, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { usePlan, type BookingStatus, type PlanStop } from '@/services/api/plan';

const TONE: Record<BookingStatus, 'good' | 'gold' | 'neutral' | 'teal'> = {
  PURCHASED: 'good', VERIFIED: 'good', COMPLETED: 'good', OPEN: 'gold', TO_DEFINE: 'neutral', UNKNOWN: 'neutral',
};
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const d = (iso?: string | null) => (iso ? `${Number(iso.slice(8, 10))} ${MONTHS[Number(iso.slice(5, 7)) - 1]}` : '');
const t = (iso?: string) => (iso && iso.length > 10 ? iso.slice(11, 16) : '');
const done = (s: BookingStatus) => s === 'PURCHASED' || s === 'VERIFIED' || s === 'COMPLETED';

function Stop({ s, last }: { s: PlanStop; last: boolean }) {
  const leg = s.inbound;
  const rail = /rail|to define/i.test(leg.label) && !/→ (PEK|SVO|MAD|GRU|BUD)/.test(leg.label);
  return (
    <li className="relative pb-4">
      {!last && <span className="absolute bottom-0 left-[19px] top-10 w-px bg-line" aria-hidden />}
      <div className="flex gap-3">
        <span className={`relative z-10 mt-1 grid size-10 shrink-0 place-items-center rounded-full border-2 ${done(leg.status) ? 'border-ink bg-ink text-canvas' : 'border-teal bg-surface text-teal'}`} aria-hidden>
          {done(leg.status) ? <Check size={16} /> : rail ? <TrainFront size={16} /> : <Plane size={16} />}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="num text-ink-2">{d(leg.dep ?? s.from)}{t(leg.dep) && ` ${t(leg.dep)}`}{leg.arr && ` → ${t(leg.arr)}`}</span>
            <span className="font-medium">{leg.label}</span>
            <Chip tone={TONE[leg.status]}>{leg.status_label}</Chip>
            {leg.payer && leg.payer !== 'You' && <Chip tone="teal">Paid by {leg.payer}</Chip>}
          </div>
          <Card className="mt-2">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <p className="display text-2xl font-semibold uppercase leading-tight tracking-wide">{s.city}</p>
              <p className="num text-sm text-ink-2">{d(s.from)}{s.to && s.to !== s.from ? ` – ${d(s.to)}` : ''}{s.nights ? ` · ${s.nights} night${s.nights > 1 ? 's' : ''}` : ''}</p>
            </div>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {s.mandatory && <Chip tone="teal">Mandatory</Chip>}
              {s.hosted && <Chip tone="good">Hosted</Chip>}
              {s.pax && s.pax > 1 && <Chip>{s.pax} adults</Chip>}
              {s.birthday && <Chip tone="gold"><Gift size={12} aria-hidden />Birthday {d(s.birthday)}</Chip>}
              {s.stay && !s.hosted && <Chip tone={TONE[s.stay.status]}>Hotel: {s.stay.status_label.toLowerCase()}{s.stay.payer === 'To agree' ? ' · payer to agree' : ''}</Chip>}
            </div>
            {s.note && <p className="mt-2 text-sm text-ink-2">{s.note}</p>}
            {leg.action && !done(leg.status) && <p className="mt-1 text-xs text-risk">Next: {leg.action}</p>}
          </Card>
        </div>
      </div>
    </li>
  );
}

/** The trip as defined in config/trip.json (master_plan) with booking status from config/procurement.json. */
export function PlanTimeline() {
  const q = usePlan();
  if (q.isLoading) return <Skeleton className="h-64 w-full" />;
  if (q.error) return <ErrorNote error={q.error} onRetry={() => q.refetch()} />;
  const p = q.data;
  if (!p?.stops?.length) return null;
  const bought = p.stops.filter((s) => done(s.inbound.status)).length;
  return (
    <section aria-label="Defined itinerary" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="display text-2xl font-semibold">Itinerary</h2>
        <span className="text-sm text-ink-2">{bought} of {p.stops.length} legs purchased · {p.open.length} open acquisitions</span>
      </div>
      <ol className="relative flex flex-col">{p.stops.map((s, i) => <Stop key={`${s.city}-${s.from}`} s={s} last={i === p.stops.length - 1} />)}</ol>
      <p className="text-xs text-ink-2">{p.anchor_rule} Flight options for open legs: <Link to="/more/concierge" className="font-semibold text-teal">Flight concierge</Link>.</p>
    </section>
  );
}
