import { useState } from 'react';
import { Link } from 'react-router-dom';
import { BedDouble, Bookmark, BookmarkCheck, MapPin, Search } from 'lucide-react';
import { Button, Card, Chip } from '@/components/ui/primitives';
import { useMetaOrThrow, useMoney } from '@/hooks/useStudioData';
import { useStudio } from '@/stores/studio';
import { useInvestigate, type Destination, type Experience, type Hotel, type Observation, type Relation } from '@/services/api/explore';
import type { ExploreStatus } from '@/types';

export const RELATION: Record<Relation, { label: string; tone: 'good' | 'teal' | 'gold' | 'neutral' | 'lilac' | 'bad'; why: string }> = {
  CONFIRMED: { label: 'Confirmed', tone: 'good', why: 'Arrival already purchased.' },
  PLANNED: { label: 'Planned', tone: 'teal', why: 'In the defined itinerary; arrival not purchased yet.' },
  FLEXIBLE_WINDOW: { label: 'Flexible window', tone: 'gold', why: 'Candidate for the flexible 21 Feb – 8 Mar window.' },
  NEARBY_EXCURSION: { label: 'Nearby excursion', tone: 'neutral', why: 'Reachable from a planned base without changing the itinerary (transport not researched).' },
  SPECIAL_OCCASION: { label: 'Special occasion', tone: 'lilac', why: 'Contains the 14 March birthday.' },
  OPPORTUNISTIC: { label: 'Opportunistic', tone: 'neutral', why: 'Not in the default plan; only for an exceptional opportunity.' },
  INCOMPATIBLE: { label: 'Not in itinerary', tone: 'bad', why: 'No compatible window in the defined plan.' },
};
export const STATUS_LABEL: Record<ExploreStatus, string> = {
  DISCOVERED: 'Discovered', SAVED: 'Saved', RESEARCH_REQUESTED: 'Research requested', UNDER_INVESTIGATION: 'Under investigation',
  QUALIFIED: 'Qualified', REJECTED: 'Rejected', SHORTLISTED: 'Shortlisted', MONITORING: 'Monitoring', RESERVED: 'Reserved', COMPLETED: 'Completed',
};
const LEVEL_TONE = (v: string) => (v.startsWith('VERIFIED') ? 'good' : v.includes('USER_REPORTED') ? 'gold' : 'neutral') as 'good' | 'gold' | 'neutral';
const pretty = (k: string) => k.replace(/_/g, ' ');

/** Original price + normalised value in the global currency. Nightly headlines and stay totals are labelled, never mixed. */
export function Price({ o }: { o: Observation }) {
  const m = useMoney();
  const meta = useMetaOrThrow();
  const toUsd = (v: number | null) => (v == null ? null : o.usd ? null : o.currency === 'BRL' ? v / (meta.fx.latest.BRL || 1) : o.currency === 'USD' ? v : null);
  const total = o.usd?.total ?? toUsd(o.total);
  const night = o.usd?.per_night ?? toUsd(o.per_night);
  return (
    <div className="num shrink-0 sm:text-right">
      {o.total != null ? (
        <><p className="font-semibold">{o.currency} {o.total.toLocaleString('en-US')}<span className="text-xs font-normal text-ink-2"> · {o.nights} night{o.nights === 1 ? '' : 's'} total</span></p>
          <p className="text-xs text-ink-2">{o.per_night != null && `${o.currency} ${o.per_night.toLocaleString('en-US', { maximumFractionDigits: 2 })}/night`}{total != null && ` · ≈ ${m(total)} total`}{night != null && ` (${m(night)}/night)`}</p></>
      ) : o.per_night != null ? (
        <><p className="font-semibold">{o.currency} {o.per_night}/night<span className="text-xs font-normal text-ink-2"> · headline only</span></p>
          <p className="text-xs text-ink-2">Total not observed{night != null && ` · ≈ ${m(night)}/night`}</p></>
      ) : <p className="text-ink-2">Price unknown</p>}
    </div>
  );
}

export function MarkControl({ id, label }: { id: string; label: string }) {
  const mark = useStudio((s) => s.explore[id]);
  const setMark = useStudio((s) => s.setExploreMark);
  const viewOnly = useStudio((s) => s.viewOnly);
  const [note, setNote] = useState(mark?.note ?? '');
  const saved = !!mark;
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant={saved ? 'primary' : 'secondary'} disabled={viewOnly} aria-pressed={saved}
          onClick={() => setMark(id, saved ? null : { status: 'SAVED' })}>{saved ? <BookmarkCheck size={14} aria-hidden /> : <Bookmark size={14} aria-hidden />}{saved ? 'Saved' : 'Save'}</Button>
        {saved && (
          <label className="flex items-center gap-1 text-xs text-ink-2">Status
            <select className="rounded-md border border-line bg-surface px-1.5 py-1 text-xs text-ink" value={mark!.status} disabled={viewOnly}
              onChange={(e) => setMark(id, { ...mark!, status: e.target.value as ExploreStatus })} aria-label={`Status of ${label}`}>
              {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
        )}
      </div>
      {saved && <input className="rounded-md border border-line bg-surface px-2 py-1 text-xs" placeholder="Note" value={note} disabled={viewOnly}
        onChange={(e) => setNote(e.target.value)} onBlur={() => setMark(id, { ...mark!, note })} aria-label={`Note for ${label}`} />}
    </div>
  );
}

export function ResearchButton({ product, detail, steps }: { product: string; detail: string; steps?: string[] }) {
  const inv = useInvestigate();
  const setMark = useStudio((s) => s.setExploreMark);
  const viewOnly = useStudio((s) => s.viewOnly);
  const id = product.split(' :: ')[0]!;
  const done = inv.isSuccess;
  return (
    <span className="flex flex-col gap-1">
      <Button size="sm" disabled={viewOnly || inv.isPending || done} onClick={() => inv.mutate({ product, detail, steps }, { onSuccess: () => setMark(id, { status: 'RESEARCH_REQUESTED' }) })}>
        <Search size={14} aria-hidden />{done ? (inv.data?.duplicate ? 'Already requested' : 'Research requested') : 'Request research'}</Button>
      {inv.isError && <span className="text-xs text-risk">{(inv.error as Error).message}</span>}
    </span>
  );
}

export function Amenities({ title, a }: { title: string; a: Record<string, string> }) {
  const keys = Object.keys(a);
  return (
    <div>
      <p className="text-xs font-semibold text-ink-2">{title}</p>
      {keys.length === 0 ? <p className="text-xs text-ink-2">Nothing verified yet</p> : (
        <div className="mt-1 flex flex-wrap gap-1">{keys.map((k) => <Chip key={k} tone={LEVEL_TONE(a[k]!)}>{pretty(k)} · {a[k]!.split(' (')[0]!.toLowerCase().replace(/_/g, ' ')}</Chip>)}</div>
      )}
    </div>
  );
}

export function HotelCard({ h, showFit }: { h: Hotel; showFit?: boolean }) {
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="eyebrow">{h.type}{h.stars ? ` · ${h.stars}★` : ''}{h.rating ? ` · ${h.rating}/10` : ''}</p>
          <p className="display text-xl font-semibold leading-tight">{h.name}</p>
          <p className="text-sm text-ink-2"><MapPin size={12} className="inline" aria-hidden /> {h.district}</p>
        </div>
        <div className="flex flex-wrap gap-1">{h.portfolios.map((p) => <Chip key={p} tone="teal">{p}</Chip>)}</div>
      </div>
      <p className="text-sm"><BedDouble size={14} className="mr-1 inline text-ink-2" aria-hidden />{h.room} · {h.dates} · {h.pax} adult{h.pax > 1 ? 's' : ''}</p>
      <ul className="flex flex-col divide-y divide-line rounded-lg border border-line">
        {h.observations.map((o, i) => (
          <li key={i} className="flex flex-col gap-2 px-3 py-2 sm:flex-row sm:items-start sm:justify-between">
            <div className="min-w-0 flex-1 text-sm">
              <div className="flex flex-wrap gap-1"><Chip tone={o.kind === 'member' ? 'lilac' : o.kind === 'package' ? 'gold' : 'neutral'}>{o.kind === 'member' ? 'Member rate' : o.kind === 'package' ? 'Flight + hotel package' : 'Public rate'}</Chip>
                <Chip tone={LEVEL_TONE(o.verified)}>{o.verified.startsWith('VERIFIED') ? 'Verified read' : 'User reported'}</Chip>
                {o.breakfast === true && <Chip>breakfast</Chip>}{o.free_cancel === true && <Chip tone="good">free cancellation</Chip>}{o.free_cancel === false && <Chip>non-refundable</Chip>}</div>
              <p className="mt-1 text-xs text-ink-2">{o.plan} · {o.source} · {o.observed_at.slice(0, 10)}{o.taxes ? ` · ${o.taxes}` : ''}{o.standalone_total ? ` · booked separately ${o.currency} ${o.standalone_total}` : ''}</p>
            </div>
            <Price o={o} />
          </li>
        ))}
      </ul>
      <div className="grid gap-2 sm:grid-cols-2"><Amenities title="Property level" a={h.property_amenities} /><Amenities title="Room level (this category)" a={h.room_amenities} /></div>
      {showFit && h.fit.criteria.length > 0 && <p className="text-xs text-ink-2">{h.fit.summary}.</p>}
      {h.next_action && <p className="text-xs text-risk">Next: {h.next_action}</p>}
      <div className="flex flex-wrap items-start justify-between gap-2 border-t border-line pt-3">
        <MarkControl id={h.id} label={h.name} />
        <ResearchButton product={`${h.id} :: ${h.name} (${h.room})`} detail={`Room-level check for ${h.dates}`}
          steps={['open the exact room category', 'confirm bathtub/view/bed/floor with photos', 'cancellation and payable total (no payment)']} />
      </div>
    </Card>
  );
}

export function DestinationCard({ d, onStays, compare, onCompare }: { d: Destination; onStays: () => void; compare: boolean; onCompare: () => void }) {
  const r = RELATION[d.relation];
  return (
    <Card className="flex flex-col gap-2">
      <div className="flex items-start justify-between gap-2">
        <div><p className="eyebrow">{d.country} · {d.region}</p><p className="display text-2xl font-semibold leading-tight">{d.name} <span className="text-lg font-normal text-ink-2">{d.native !== d.name ? d.native : ''}</span></p></div>
        <Chip tone={r.tone}>{r.label}</Chip>
      </div>
      <p className="text-sm">{d.highlights.join(' · ')}</p>
      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
        <div><dt className="text-ink-2">Window</dt><dd>{d.window}</dd></div><div><dt className="text-ink-2">Stay</dt><dd>{d.stay}</dd></div>
        <div><dt className="text-ink-2">Access</dt><dd>{d.access}</dd></div><div><dt className="text-ink-2">Weather</dt><dd>{d.weather || '—'}</dd></div>
        <div className="col-span-2"><dt className="text-ink-2">Accommodation budget</dt><dd>{d.accommodation_budget ?? 'Unknown (no observations yet)'}</dd></div>
      </dl>
      <p className="text-xs text-ink-2">Itinerary fit: {r.why} · Evidence: {d.verification}</p>
      <div className="flex flex-wrap items-start gap-2 border-t border-line pt-2">
        <MarkControl id={`dest:${d.id}`} label={d.name} />
        <Button size="sm" onClick={onStays}>Accommodation</Button>
        <Button size="sm" variant={compare ? 'primary' : 'secondary'} aria-pressed={compare} onClick={onCompare}>Compare</Button>
        <Link to="/atlas" className="inline-flex min-h-8 items-center rounded-full border border-line px-3 text-sm">View in Atlas</Link>
        <ResearchButton product={`dest:${d.id} :: ${d.name}`} detail="Research transport, stay length and accommodation" />
      </div>
    </Card>
  );
}

export function ExperienceCard({ e, place }: { e: Experience; place: string }) {
  return (
    <Card className="flex flex-col gap-1.5">
      <p className="eyebrow">{place} · {e.date_or_window}</p>
      <p className="text-lg font-semibold leading-tight">{e.name}</p>
      <p className="text-sm text-ink-2">{e.access}</p>
      <div className="flex flex-wrap gap-1">
        {e.weather_dependent && <Chip tone="gold">weather-dependent</Chip>}
        {e.window_basis !== '-' && <Chip tone={LEVEL_TONE(e.window_basis)}>window: {e.window_basis.split(' (')[0]!.toLowerCase().replace(/_/g, ' ')}</Chip>}
      </div>
      {e.year_confirmation !== '-' && <p className="text-xs">2027: {e.year_confirmation}</p>}
      <p className="text-xs text-ink-2">Evidence: {e.verification}</p>
      <div className="border-t border-line pt-2"><MarkControl id={`exp:${e.id}`} label={e.name} /></div>
    </Card>
  );
}
