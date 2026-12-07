import { lazy, Suspense, useCallback, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Lock } from 'lucide-react';
import { clsx } from 'clsx';
import { Card, Chip, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { Sheet } from '@/components/ui/Sheet';
import { useMetaOrThrow } from '@/hooks/useStudioData';
import { useItinerary, type Itinerary, type Lang, type Stay } from '@/services/api/itinerary';
import { T, TONE, cityName, fmtDate, loc } from '@/features/itinerary/i18n';
import { eventLabel } from '@/features/itinerary/Chapters';
import { NEXT_ACTION, flightAction, legDate, legRoute, observedText, priceText, railAction, upcoming } from '@/features/acquisitions/model';
import { buildRouteGeometry, chronology, focusBounds, type LineStatus, type LonLat } from './routeGeometry';
import type { MapEvent } from './WorldRouteMap';
import { H, useLang } from './i18n';
import { LangToggle } from './LangToggle';
import { FinanceSummary } from '@/features/finance/FinanceSummary';

const WorldRouteMap = lazy(() => import('./WorldRouteMap'));

/** Home: the locked itinerary on a world map plus what still has to happen. One payload (GET /api/intel/itinerary), shared with /itinerary. */
export default function HomePage() {
  const q = useItinerary();
  const [lang] = useLang();
  if (q.isLoading) return <div className="mx-auto flex max-w-6xl flex-col gap-4"><Skeleton className="h-28" /><Skeleton className="h-[420px]" /><Skeleton className="h-48" /></div>;
  if (q.error || !q.data) return <div className="mx-auto max-w-3xl"><p className="mb-2 font-semibold">{H.error[lang]}</p><ErrorNote error={q.error ?? 'no data'} onRetry={() => q.refetch()} /></div>;
  return <Home it={q.data} />;
}

function Home({ it }: { it: Itinerary }) {
  const meta = useMetaOrThrow();
  const [lang] = useLang();
  const [who, setWho] = useState<string | null>(null);
  const [cmp, setCmp] = useState(false);
  const [sel, setSel] = useState<string | null>(null);
  const [focus, setFocus] = useState<'all' | 'china' | 'mountains'>('all');
  const airport = useCallback((code: string): LonLat | null => {
    const c = meta.cities[meta.airports[code] ?? ''];
    return c ? [c.lon, c.lat] : null;
  }, [meta]);
  const geo = useMemo(() => buildRouteGeometry({
    stays: it.stays, legs: it.legs, waypoints: it.waypoints, orderedStayIds: it.map.ordered_stay_ids, transferWaypoints: it.map.include_transfer_waypoints,
    airport, name: (s) => cityName(s, lang), who, showComparison: cmp,
  }), [it, airport, lang, who, cmp]);
  const events = useMemo<MapEvent[]>(() => it.experiences.filter((e) => e.date).flatMap((e) => {
    const s = it.stays.find((x) => x.destination === e.city);
    return s ? [{ id: e.id, at: [s.lon, s.lat] as LonLat, label: `${fmtDate(e.date, lang)} · ${eventLabel(e, lang)}`, kind: (/birthday/i.test(e.event ?? '') ? 'birthday' : /gift/i.test(e.event ?? '') ? 'gift' : 'event') as MapEvent['kind'] }] : [];
  }), [it, lang]);
  const steps = useMemo(() => chronology(geo), [geo]);
  const chapters = it.editorial.chapters ?? [];
  const focusIds = useMemo(() => ({
    all: null,
    china: it.stays.filter((s) => s.country === 'CN').map((s) => s.id),
    mountains: chapters.find((c) => c.emphasis === 'primary')?.stays ?? [],
  }), [it.stays, chapters]);
  const focusBox = useMemo(() => (focusIds[focus] ? focusBounds(geo, focusIds[focus]!) : null), [geo, focus, focusIds]);
  const firstArrival = it.stays.find((s) => s.arrival)?.arrival ?? null;
  const notes = useMemo(() => Object.fromEntries(geo.stops.features.flatMap((f) => {
    const early = f.properties.kind === 'stay' ? f.properties.anchors.map((id) => it.legs.find((l) => l.id === id)).filter((l) => l?.date && firstArrival && l.date <= firstArrival && l.connects?.[1] !== f.properties.id) : [];
    return early.length ? [[f.properties.id, `${H.also_start[lang]} (${early.map((l) => `${l!.id} ${fmtDate(l!.date, lang)}`).join(', ')})`]] : [];
  })), [geo, it.legs, firstArrival, lang]);
  const title = loc(it.editorial.title, lang) ?? 'ORBIX';
  const next = upcoming(it).slice(0, 4);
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
        <div className="flex flex-wrap items-center gap-2">
          <div role="group" aria-label={H.show_for[lang]} className="flex rounded-full border border-line p-0.5">
            {[null, ...it.traveler_names].map((p) => (
              <button key={p ?? 'all'} aria-pressed={who === p} onClick={() => setWho(p)}
                className={clsx('min-h-9 rounded-full px-3 text-sm font-semibold', who === p ? 'bg-ink text-canvas' : 'text-ink-2')}>{p ?? H.both[lang]}</button>
            ))}
          </div>
          <div role="group" aria-label={H.focus[lang]} className="flex rounded-full border border-line p-0.5" data-testid="map-focus">
            {(['all', 'china', 'mountains'] as const).map((k) => (
              <button key={k} aria-pressed={focus === k} onClick={() => setFocus(k)}
                className={clsx('min-h-9 rounded-full px-3 text-sm font-semibold', focus === k ? 'bg-ink text-canvas' : 'text-ink-2')}>{H[`focus_${k}`][lang]}</button>
            ))}
          </div>
          {it.legs.some((l) => l.comparison_only) && (
            <label className="flex min-h-9 items-center gap-2 text-sm text-ink-2">
              <input type="checkbox" className="size-5 accent-[var(--teal)]" checked={cmp} onChange={(e) => setCmp(e.target.checked)} />{H.compare_toggle[lang]}
            </label>
          )}
        </div>
        <div className="h-[320px] overflow-hidden rounded-2xl border border-line sm:h-[440px] lg:h-[500px]">
          <Suspense fallback={<Skeleton className="size-full" />}>
            <WorldRouteMap geo={geo} lang={lang} selected={sel} onSelect={onSelect} events={events} focus={focusBox} notes={notes} />
          </Suspense>
        </div>
        <Legend lang={lang} />
        <details className="rounded-2xl border border-line bg-surface px-4 py-2" open data-testid="home-chronology">
          <summary className="cursor-pointer py-1 font-semibold">{H.chrono[lang]} <span className="num font-normal text-ink-2">· {steps.length}</span></summary>
          <p className="text-xs text-ink-2">{H.chrono_note[lang]}</p>
          <ol className="mt-2 grid gap-x-6 gap-y-0.5 text-sm sm:grid-cols-2">
            {steps.map((s) => (
              <li key={s.id} className={clsx('grid grid-cols-[1.8rem_4.2rem_1fr] items-baseline gap-1 border-b border-line py-1', s.dimmed && 'opacity-40')} data-step={s.id}>
                <span className="num text-ink-2">{String(s.n).padStart(2, '0')}</span>
                <span className="num text-ink-2">{s.date ? fmtDate(s.date, lang) : '—'}</span>
                <span className="min-w-0"><span className="font-medium">{s.fromLabel} → {s.toLabel}</span>
                  <span className="text-xs text-ink-2"> · {H[s.mode === 'flight' ? 'l_flight' : s.mode === 'rail' ? 'l_rail' : 'l_road'][lang]} · {H[`s_${s.status}`][lang]} · <span className="num">{s.id}</span></span></span>
              </li>
            ))}
          </ol>
        </details>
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
              {next.map((l) => {
                const rw = it.rail.find((r) => r.id === l.id);
                const act = l.kind === 'rail' ? railAction(rw, l) : flightAction(l);
                const obs = observedText(l.prices?.latest, lang);
                return (
                  <li key={l.id}><Card className="flex flex-col gap-1 !py-3">
                    <p className="flex flex-wrap items-baseline justify-between gap-2"><span className="font-semibold"><span className="num mr-2 text-ink-2">{l.id}</span>{legRoute(l, it.stays, lang)}</span><span className="num text-sm text-ink-2">{fmtDate(legDate(l), lang)}</span></p>
                    <p className="num text-sm">{l.kind === 'rail'
                      ? `${H.opens[lang]} ${fmtDate(rw?.opens_on, lang)}`
                      : <>{priceText(l.prices?.latest, lang, H.no_price[lang])}{obs && <span className="text-ink-2"> · {H.observed[lang]} {obs}</span>}{l.prices?.target && <span className="text-ink-2"> · {T.target[lang]} {priceText(l.prices.target, lang, '—')}</span>}</>}</p>
                    <p className="text-xs text-ink-2">{NEXT_ACTION[act.key][lang]}</p>
                  </Card></li>
                );
              })}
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

const STROKE: Record<LineStatus, string> = { booked: '', reported: '', pending: '6 4', probable: '2 5', comparison: '1 6' };
function Legend({ lang }: { lang: Lang }) {
  const sw = (dash: string, color = 'var(--ink)') => <svg width="30" height="8" aria-hidden><line x1="1" y1="4" x2="29" y2="4" stroke={color} strokeWidth="2.6" strokeDasharray={dash} strokeLinecap="round" /></svg>;
  return (
    <div className="flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-ink-2" aria-label={H.legend[lang]} role="group">
      <span className="flex items-center gap-1.5">{sw('', 'var(--gold)')}{H.l_flight[lang]}</span>
      <span className="flex items-center gap-1.5">{sw('', 'var(--teal)')}{H.l_rail[lang]}</span>
      <span className="flex items-center gap-1.5">{sw('', 'var(--ink-2)')}{H.l_road[lang]}</span>
      {(['booked', 'pending', 'probable', 'comparison'] as LineStatus[]).map((s) => <span key={s} className="flex items-center gap-1.5">{sw(STROKE[s])}{H[`s_${s}`][lang]}</span>)}
      <span className="basis-full">{H.schematic[lang]}</span>
    </div>
  );
}
