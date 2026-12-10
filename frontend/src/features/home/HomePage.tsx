import { useCallback, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Lock } from 'lucide-react';
import { clsx } from 'clsx';
import { Chip, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { Sheet } from '@/components/ui/Sheet';
import { useItinerary, type Itinerary, type Lang, type Stay } from '@/services/api/itinerary';
import { T, TONE, cityName, fmtDate, loc } from '@/features/itinerary/i18n';
import { eventLabel } from '@/features/itinerary/Chapters';
import { legDate, legRoute } from '@/features/acquisitions/model';
import { AcqRow } from '@/features/acquisitions/AcquisitionsPage';
import type { LonLat } from './routeGeometry';
import { FlatAtlas, type MapEvent } from '@/features/atlas/FlatAtlas';
import { AtlasControls, AtlasLegend, Chronology, useAtlasModel } from '@/features/atlas/RouteAtlas';
import { H, useLang } from './i18n';
import { LangToggle } from './LangToggle';
import { FinanceSummary } from '@/features/finance/FinanceSummary';

/** Home: the locked itinerary on a world map plus what still has to happen. One payload (GET /api/intel/itinerary), shared with /itinerary. */
export default function HomePage() {
  const q = useItinerary();
  const [lang] = useLang();
  if (q.isLoading) return <div className="mx-auto flex max-w-6xl flex-col gap-4"><Skeleton className="h-28" /><Skeleton className="h-[420px]" /><Skeleton className="h-48" /></div>;
  if (q.error || !q.data) return <div className="mx-auto max-w-3xl"><p className="mb-2 font-semibold">{H.error[lang]}</p><ErrorNote error={q.error ?? 'no data'} onRetry={() => q.refetch()} /></div>;
  return <Home it={q.data} />;
}

function Home({ it }: { it: Itinerary }) {
  const [lang] = useLang();
  const [sel, setSel] = useState<string | null>(null);
  const m = useAtlasModel(it, lang);
  const geo = m.geo;
  const events = useMemo<MapEvent[]>(() => it.experiences.filter((e) => e.date).flatMap((e) => {
    const s = it.stays.find((x) => x.destination === e.city);
    return s ? [{ id: e.id, at: [s.lon, s.lat] as LonLat, label: `${fmtDate(e.date, lang)} · ${eventLabel(e, lang)}`, kind: (/birthday/i.test(e.event ?? '') ? 'birthday' : /gift/i.test(e.event ?? '') ? 'gift' : 'event') as MapEvent['kind'] }] : [];
  }), [it, lang]);
  const firstArrival = it.stays.find((s) => s.arrival)?.arrival ?? null;
  const notes = useMemo(() => Object.fromEntries(geo.stops.features.flatMap((f) => {
    const early = f.properties.kind === 'stay' ? f.properties.anchors.map((id) => it.legs.find((l) => l.id === id)).filter((l) => l?.date && firstArrival && l.date <= firstArrival && l.connects?.[1] !== f.properties.id) : [];
    return early.length ? [[f.properties.id, `${H.also_start[lang]} (${early.map((l) => `${l!.id} ${fmtDate(l!.date, lang)}`).join(', ')})`]] : [];
  })), [geo, it.legs, firstArrival, lang]);
  const title = loc(it.editorial.title, lang) ?? 'ORBIX';
  const next = it.acquisitions.items.filter((a) => a.priority === 'P0' || a.priority === 'P1').slice(0, 5);
  const decisions = it.decisions.filter((d) => d.priority === 'P0' || d.priority === 'P1').slice(0, 5);
  const stay = it.stays.find((s) => s.id === sel) ?? null;
  const anchorStop = !stay && sel ? geo.stops.features.find((f) => f.properties.id === sel)?.properties : null;
  const onSelect = useCallback((id: string) => setSel(id), []);

  return (
    <div lang={lang === 'pt' ? 'pt-BR' : lang} className="mx-auto flex max-w-6xl flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <p className="eyebrow flex items-center gap-1.5"><Lock size={12} aria-hidden />{H.eyebrow[lang]} · {H.manifest[lang]} {it.version}</p>
          <h1 className="display mt-1 text-[40px] font-semibold leading-[1.02] tracking-tight sm:text-6xl">{title}</h1>
          <p className="num mt-2 text-[15px] text-ink-2">{fmtDate(it.travel_period.start, lang)} – {fmtDate(it.travel_period.end, lang)} · {it.traveler_names.join(' & ')} · {it.stays.length} {lang === 'en' ? 'stops' : lang === 'pt' ? 'paradas' : 'остановок'}</p>
        </div>
        <LangToggle />
      </header>

      <section aria-labelledby="map-title" className="flex flex-col gap-3">
        <h2 id="map-title" className="sr-only">{H.map_label[lang]}</h2>
        <AtlasControls m={m} lang={lang} />
        <div className="h-[340px] overflow-hidden rounded-2xl border border-line sm:h-[440px] lg:h-[500px]">
          <FlatAtlas geo={geo} lang={lang} selected={sel} onSelect={onSelect} events={events} focus={m.focusBox} notes={notes} testId="home-map" />
        </div>
        <AtlasLegend lang={lang} />
        <Chronology steps={m.steps} lang={lang} fmt={(d) => fmtDate(d, lang)} testId="home-chronology" />
        {geo.unresolved.length > 0 && (
          <p className="text-xs text-ink-2" data-testid="home-unresolved"><span className="font-semibold">{H.unresolved[lang]}:</span>{' '}
            {geo.unresolved.map((u) => `${u.detail} (${u.reason === 'unknown_arrival' ? H.unknown_arrival[lang] : u.reason === 'no_inbound_leg' ? H.no_inbound[lang] : `${u.id} ${H.not_placed[lang]}`})`).join(' · ')}
          </p>
        )}
      </section>

      <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,4fr)]">
        <section aria-labelledby="tl-title">
          <h2 id="tl-title" className="display mb-2 text-2xl font-semibold">{H.timeline[lang]}</h2>
          <ol className="flex flex-col" data-testid="home-timeline">
            {geo.stops.features.filter((f) => f.properties.kind === 'stay').map((f) => {
              const s = it.stays.find((x) => x.id === f.properties.id)!;
              return (
                <li key={s.id} className={clsx('border-b border-line', f.properties.dimmed && 'opacity-40')}>
                  <button className="grid w-full grid-cols-[2rem_1fr_auto] items-baseline gap-2 py-2 text-left text-sm hover:bg-surface-2" onClick={() => setSel(s.id)} data-stay={s.id}>
                    <span className="num text-ink-2">{String(f.properties.order).padStart(2, '0')}</span>
                    <span className="font-semibold">{cityName(s, lang)}{f.properties.anchors.length > 0 && <span className="ml-2 text-xs font-normal text-ink-2">{f.properties.anchors.join(' · ')}</span>}</span>
                    <span className="num text-ink-2">{s.arrival ? fmtDate(s.arrival, lang) : H.unknown_arrival[lang]}–{fmtDate(s.departure, lang)}{s.nights != null ? ` · ${s.nights}` : ''}</span>
                  </button>
                </li>
              );
            })}
          </ol>
          {events.length > 0 && (
            <ul className="mt-3 flex flex-col gap-1 text-sm" aria-label={H.events[lang]}>
              {events.map((e) => <li key={e.id}><span className="mr-1 text-gold" aria-hidden>{e.kind === 'birthday' ? '★' : e.kind === 'gift' ? '♦' : '•'}</span>{e.label}</li>)}
            </ul>
          )}
          <Link to="/itinerary" className="mt-4 inline-flex min-h-11 items-center gap-2 rounded-xl bg-teal px-4 text-[15px] font-semibold text-[var(--on-teal)]">{H.open_itinerary[lang]}<ArrowRight size={16} aria-hidden /></Link>
        </section>

        <div className="flex flex-col gap-6">
          <FinanceSummary lang={lang} />
          <section aria-labelledby="acq-title">
            <div className="mb-2 flex items-baseline justify-between gap-2">
              <h2 id="acq-title" className="display text-2xl font-semibold">{H.acquisitions[lang]}</h2>
              <Link to="/acquisitions" className="text-sm font-semibold text-teal">{H.all_acq[lang]}</Link>
            </div>
            <ul className="flex flex-col gap-2" data-testid="home-acquisitions">
              {next.map((a) => <li key={a.id}><AcqRow a={a} lang={lang} compact /></li>)}
            </ul>
          </section>
          <section aria-labelledby="dec-title">
            <h2 id="dec-title" className="display mb-2 text-2xl font-semibold">{H.decisions[lang]}</h2>
            <ol className="divide-y divide-line rounded-2xl border border-line bg-surface">
              {decisions.map((d, i) => <li key={i} className="flex gap-2 px-3 py-2 text-sm"><Chip tone={d.priority === 'P0' ? 'bad' : 'gold'}>{d.priority}</Chip><span className="min-w-0">{d.text}</span></li>)}
            </ol>
          </section>
        </div>
      </div>

      <Sheet open={!!sel} onOpenChange={(o) => !o && setSel(null)} title={stay ? cityName(stay, lang) : anchorStop?.label ?? ''} description={stay ? `${stay.arrival ? fmtDate(stay.arrival, lang) : H.unknown_arrival[lang]} – ${fmtDate(stay.departure, lang)}` : H.anchors[lang]}>
        {stay ? <StayDetail it={it} s={stay} lang={lang} /> : anchorStop ? <p className="text-sm">{anchorStop.anchors.map((id) => { const l = it.legs.find((x) => x.id === id); return l ? `${id} ${l.flight ?? ''} · ${fmtDate(legDate(l), lang)} · ${it.labels[l.booking_status]?.[lang] ?? l.booking_status}` : id; }).join(' — ')}</p> : null}
      </Sheet>
    </div>
  );
}

function StayDetail({ it, s, lang }: { it: Itinerary; s: Stay; lang: Lang }) {
  const hotels = it.hotels.filter((h) => h.stay === s.id);
  const next = it.legs.filter((l) => l.connects?.[0] === s.id && l.kind !== 'transfer');
  const label = (k: string) => it.labels[k]?.[lang] ?? k;
  return (
    <div className="flex flex-col gap-4 text-sm" data-testid="stop-sheet">
      <section><h3 className="eyebrow mb-1">{H.hotels[lang]}</h3>
        <ul className="flex flex-col gap-1">{hotels.map((h) => <li key={h.id} className="flex flex-wrap items-center gap-2"><span className="font-medium">{h.name ?? T.to_choose[lang]}</span><span className="num text-ink-2">{fmtDate(h.checkin, lang)}–{fmtDate(h.checkout, lang)}</span><Chip tone={TONE[h.booking_status] ?? 'neutral'}>{label(h.booking_status)}</Chip>{h.possible_gift_from && <Chip tone="gold">{T.national_event[lang]}</Chip>}</li>)}</ul>
      </section>
      {next.length > 0 && <section><h3 className="eyebrow mb-1">{H.next_leg[lang]}</h3>
        <ul className="flex flex-col gap-1">{next.map((l) => <li key={l.id}><span className="num mr-2 text-ink-2">{l.id}</span>{legRoute(l, it.stays, lang)} · <span className="num">{fmtDate(legDate(l), lang)}</span> · {label(l.booking_status)}{l.comparison_only ? ` · ${H.s_comparison[lang]}` : ''}</li>)}</ul>
      </section>}
      {s.travelers && <p className="text-ink-2">{s.travelers.join(' & ')}</p>}
    </div>
  );
}
