import { useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, Check, Lock, Presentation, Undo2 } from 'lucide-react';
import { clsx } from 'clsx';
import { Chip, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { useItinerary, useItineraryShare, type EventItem, type Itinerary, type ItineraryBase, type Lang } from '@/services/api/itinerary';
import { Chapters, eventLabel } from './Chapters';
import { Figure } from './Figure';
import { Hotels, Money } from './HotelsMoney';
import { LANGS, T, cityName, fmtDate, loc } from './i18n';
import { useLang } from '@/features/home/i18n';
import { FlatAtlas } from '@/features/atlas/FlatAtlas';
import { AtlasControls, AtlasLegend, useAtlasModel } from '@/features/atlas/RouteAtlas';
import { Comparison, LegList, PriceHistory, Rail } from './Transport';

/** /itinerary — the working view (prices, decisions, validation). */
export default function ItineraryPage() {
  const q = useItinerary();
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorNote error={q.error ?? 'no data'} onRetry={() => q.refetch()} />;
  return <Atlas it={q.data} events={q.data.experiences} full={q.data} />;
}

/** /itinerary/share — presentation view Helen can show Dmitriy: no booking references, payment details or tracking internals. */
export function ItinerarySharePage() {
  const q = useItineraryShare();
  if (q.isLoading) return <Loading />;
  if (q.error || !q.data) return <ErrorNote error={q.error ?? 'no data'} onRetry={() => q.refetch()} />;
  return <Atlas it={q.data} events={q.data.events} />;
}

const Loading = () => <div className="mx-auto flex max-w-5xl flex-col gap-3"><Skeleton className="h-72" /><Skeleton className="h-64" /><Skeleton className="h-64" /></div>;

function Atlas({ it, events, full }: { it: ItineraryBase; events: EventItem[]; full?: Itinerary }) {
  const [lang, setLang] = useLang();
  const share = !full;
  const sections: [string, Record<Lang, string>][] = [['route', T.nav_route], ['chapters', T.nav_chapters], ['hotels', T.nav_hotels], ['transport', T.nav_transport],
    ...(full ? [['money', T.nav_money] as [string, Record<Lang, string>], ['open', T.nav_open] as [string, Record<Lang, string>]] : [])];
  const title = loc(it.editorial.title, lang) ?? 'Itinerary';
  const heroImg = it.assets.stays.S04?.hero ?? null;
  const moments = events.filter((e) => e.date);
  return (
    <div lang={lang === 'pt' ? 'pt-BR' : lang} className={clsx('mx-auto flex max-w-6xl flex-col gap-12', share && 'pb-16')}>
      <header className="relative -mx-4 -mt-4 overflow-hidden border-b-[6px] border-gold bg-[#172e36] text-[#fff7e8] sm:mx-0 sm:mt-0 sm:rounded-3xl">
        <div className="absolute inset-0 opacity-50"><Figure img={heroImg} lang={lang} eager className="h-full w-full" imgClass="object-center" sizes="100vw" /></div>
        <div className="relative bg-[linear-gradient(90deg,#172e36f2,#172e3699_60%,#172e3633)] px-5 pb-8 pt-14 sm:px-10 sm:pb-12 sm:pt-20">
          <p className="text-[0.72rem] uppercase tracking-[0.23em] text-[#d6b77c]">{T.kicker[lang]} · {it.traveler_names.join(' & ')}</p>
          <h1 className="display mt-2 max-w-3xl text-5xl font-semibold leading-[1.02] tracking-tight sm:text-7xl">{title}</h1>
          {lang !== 'ru' && <p className="display mt-1 text-xl text-[#d6c6a9] sm:text-2xl" lang="ru">{loc(it.editorial.title, 'ru')}</p>}
          <p className="mt-4 max-w-2xl text-[#d7e0dd]">{T.lede[lang]}</p>
          <p className="num mt-4 text-sm text-[#d6c6a9]">
            {fmtDate(it.travel_period.start, lang)} – {fmtDate(it.travel_period.end, lang)} · {it.stays.map((s) => cityName(s, lang)).join(' → ')}
          </p>
          <div className="mt-5 flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#d6b77c]/50 px-3 py-1 text-xs"><Lock size={12} aria-hidden />{T.locked[lang]}</span>
            <div role="group" aria-label="Language / Idioma / Язык" className="flex rounded-full border border-white/25 p-0.5">
              {LANGS.map((l) => (
                <button key={l} aria-pressed={lang === l} onClick={() => setLang(l)}
                  className={clsx('min-h-9 min-w-11 rounded-full px-2.5 text-xs font-semibold uppercase', lang === l ? 'bg-[#fff7e8] text-[#172e36]' : 'text-[#fff7e8]')}>{l}</button>
              ))}
            </div>
            {full ? <Link to="/itinerary/share" className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-white/25 px-3 text-xs font-semibold"><Presentation size={13} aria-hidden />{T.share[lang]}</Link>
              : <Link to="/itinerary" className="inline-flex min-h-9 items-center gap-1.5 rounded-full border border-white/25 px-3 text-xs font-semibold"><Undo2 size={13} aria-hidden />{T.back_full[lang]}</Link>}
          </div>
        </div>
      </header>

      {share && <p className="-mt-6 rounded-xl border border-line bg-surface px-4 py-2 text-sm text-ink-2" role="note">{T.share_note[lang]}</p>}

      <nav aria-label={T.nav_chapters[lang]} className="hscroll sticky top-0 z-10 -mx-4 -my-6 border-b border-line bg-canvas/95 px-4 py-2 backdrop-blur sm:top-14">
        {sections.map(([id, l]) => <a key={id} href={`#${id}`} className="shrink-0 rounded-full border border-line px-3 py-1.5 text-sm text-ink-2 hover:text-ink">{l[lang]}</a>)}
      </nav>

      <Section id="route" title={T.route_title[lang]}>
        <div className="grid gap-8 xl:grid-cols-[minmax(0,7fr)_minmax(0,4fr)]">
          <RouteSection it={it} lang={lang} />
          <div>
            <h3 className="display text-xl font-semibold">{T.timeline[lang]}</h3>
            <ol className="mt-2 flex flex-col">
              {it.stays.map((s, i) => (
                <li key={s.id} className="grid grid-cols-[2rem_1fr_auto] items-baseline gap-2 border-b border-line py-1.5 text-sm">
                  <span className="num text-ink-2">{String(i + 1).padStart(2, '0')}</span>
                  <a href={`#chapter-${s.id}`} className="font-semibold hover:underline">{cityName(s, lang)}</a>
                  <span className="num text-ink-2">{s.arrival ? fmtDate(s.arrival, lang) : '…'}–{fmtDate(s.departure, lang)}{s.nights != null ? ` · ${s.nights}` : ''}</span>
                </li>
              ))}
            </ol>
            {moments.length > 0 && (
              <ul className="mt-4 flex flex-col gap-1.5">
                {moments.map((e) => <li key={e.id} className="text-sm"><span className="num mr-2 font-bold text-bad">{fmtDate(e.date, lang)}</span>{eventLabel(e, lang)}</li>)}
              </ul>
            )}
          </div>
        </div>
      </Section>

      <Section id="chapters" title={T.chapters[lang]}>
        <Chapters it={it} events={events} lang={lang} />
      </Section>

      <Section id="hotels" title={T.hotels[lang]}>
        <Hotels it={it} lang={lang} share={share} />
      </Section>

      <Section id="transport" title={T.transport[lang]}>
        <div className="flex flex-col gap-8">
          <LegList it={it} lang={lang} share={share} />
          <div><h3 className="display mb-2 text-xl font-semibold">{T.rail[lang]}</h3><Rail it={it} lang={lang} share={share} /></div>
          {full && <div><h3 className="display mb-2 text-xl font-semibold">{T.prices[lang]}</h3><PriceHistory it={full} lang={lang} /></div>}
          {full && <Comparison it={full} lang={lang} />}
        </div>
      </Section>

      {full && (
        <Section id="money" title={T.money[lang]}>
          <Money it={full} lang={lang} />
        </Section>
      )}

      {full && <OpenItems it={full} lang={lang} />}
      {full && <p className="text-xs text-ink-2">{full.note} · manifest {full.version} (schema {full.schema_version}) · {full.tracking.active_jobs} active flight searches · {full.excluded_destinations.length} excluded destinations kept out of every search</p>}
    </div>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-28">
      <h2 id={`${id}-title`} className="display mb-4 text-3xl font-semibold tracking-tight sm:text-4xl">{title}</h2>
      {children}
    </section>
  );
}

const PRIORITY_TONE = { P0: 'bad', P1: 'gold', P2: 'neutral', P3: 'neutral' } as const;

function OpenItems({ it, lang }: { it: Itinerary; lang: Lang }) {
  const [all, setAll] = useState(false);
  const top = it.decisions.filter((x) => x.priority === 'P0' || x.priority === 'P1');
  const rest = it.decisions.filter((x) => x.priority !== 'P0' && x.priority !== 'P1');
  const v = it.validation;
  return (
    <Section id="open" title={T.decide[lang]}>
      <p className={clsx('mb-4 rounded-xl border px-3 py-2 text-sm', v.ok ? 'border-line text-ink-2' : 'border-bad/40 bg-bad-soft text-bad')} role="status">
        {v.ok ? <Check size={14} className="mr-1 inline" aria-hidden /> : <AlertTriangle size={14} className="mr-1 inline" aria-hidden />}
        {T.validation[lang]}: {v.counts.error ?? 0} errors · {v.counts.warning ?? 0} warnings · {v.counts.unverified ?? 0} unverified
      </p>
      <ol className="divide-y divide-line rounded-2xl border border-line bg-surface">
        {(all ? it.decisions : top).map((x, i) => (
          <li key={i} className="flex gap-3 px-4 py-2.5 text-sm">
            <Chip tone={PRIORITY_TONE[x.priority]}>{x.priority}</Chip>
            <span className="num shrink-0 text-ink-2">{x.ids.join(' ')}</span>
            <span className="min-w-0">{x.text}</span>
          </li>
        ))}
      </ol>
      {rest.length > 0 && <button className="mt-2 min-h-9 text-sm font-semibold text-teal" onClick={() => setAll(!all)} aria-expanded={all}>{all ? '−' : `+ ${rest.length}`}</button>}
      <h3 className="display mb-2 mt-6 text-xl font-semibold">{T.contingencies[lang]}</h3>
      <ul className="grid gap-3 md:grid-cols-2">
        {it.contingencies.map((c) => (
          <li key={c.id} className="rounded-xl border border-line bg-surface p-3 text-sm" data-contingency={c.id}>
            <p className="font-semibold"><span className="num mr-2">{c.id}</span>{c.condition} <Chip tone={c.state.startsWith('triggered') || c.state === 'open' || c.state.startsWith('pending') ? 'gold' : 'neutral'}>{c.state}</Chip></p>
            <p className="text-ink-2">{c.action}</p>
            <ul className="num mt-1 text-xs text-ink-2">
              {c.derived.map((d, k) => <li key={k}>{Object.entries(d).map(([kk, vv]) => `${kk}: ${Array.isArray(vv) ? (vv.length ? vv.join(', ') : '—') : String(vv)}`).join(' · ')}</li>)}
            </ul>
          </li>
        ))}
      </ul>
    </Section>
  );
}

/** The same Flat Atlas as Home (same geometry and route data), framed for the itinerary and the share view. */
function RouteSection({ it, lang }: { it: ItineraryBase; lang: Lang }) {
  const m = useAtlasModel(it, lang);
  const [sel, setSel] = useState<string | null>(null);
  return (
    <figure className="flex min-w-0 flex-col gap-3">
      <AtlasControls m={m} lang={lang} />
      <div className="h-[340px] overflow-hidden rounded-2xl border border-line sm:h-[460px]">
        <FlatAtlas geo={m.geo} lang={lang} focus={m.focusBox} selected={sel} onSelect={(id) => { setSel(id); document.getElementById(`chapter-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' }); }} testId="route-map" />
      </div>
      <figcaption><AtlasLegend lang={lang} /></figcaption>
    </figure>
  );
}
