import { BedDouble, CalendarHeart, Mountain, User } from 'lucide-react';
import { clsx } from 'clsx';
import { Chip } from '@/components/ui/primitives';
import type { EventItem, Hotel, ItineraryBase, Lang, Stay } from '@/services/api/itinerary';
import { Figure } from './Figure';
import { DayList } from './Journey';
import { T, TONE, cityName, fmtDate, loc, type Key } from './i18n';

const OTHER: Record<Lang, Lang> = { pt: 'ru', ru: 'pt', en: 'pt' };
const EVENT_KEY: Record<string, Key> = { 'Lantern Festival': 'lantern', 'Helen birthday': 'birthday', 'Conghua Tianshi cherry blossoms': 'blossoms', 'National Hotel optional gift': 'national_event' };

export function eventsFor(events: EventItem[], s: Stay) {
  return events.filter((e) => e.city === s.destination);
}
export function eventLabel(e: EventItem, lang: Lang) {
  const k = EVENT_KEY[e.name ?? e.event ?? ''];
  return k ? T[k][lang] : (e.name ?? e.event ?? '');
}

/** Editorial chapters from manifest.editorial.chapters. The `primary` chapter (mountains) gets a large mosaic; others a lighter rhythm. */
export function Chapters({ it, events, lang }: { it: ItineraryBase; events: EventItem[]; lang: Lang }) {
  const by = Object.fromEntries(it.stays.map((s) => [s.id, s]));
  const hotels = Object.fromEntries(it.hotels.map((h) => [h.id, h]));
  const order = Object.fromEntries(it.stays.map((s, i) => [s.id, i + 1]));
  return (
    <div className="flex flex-col gap-14">
      <p className="-mb-8 max-w-3xl text-sm text-ink-2" role="note">{T.agenda_note[lang]}</p>
      {(it.editorial.chapters ?? []).map((c, ci) => {
        const stays = c.stays.map((id) => by[id]).filter(Boolean);
        const primary = c.emphasis === 'primary';
        const title = loc(c.title, lang) ?? T[`ch_${c.id}` as Key]?.[lang] ?? c.id;
        const lede = loc(c.lede, lang) ?? T[`ch_${c.id}_lede` as Key]?.[lang];
        return (
          <section key={c.id} id={`act-${c.id}`} data-chapter={c.id} aria-labelledby={`ch-${c.id}`} className={clsx(primary && 'relative -mx-4 rounded-none bg-[#172e36] px-4 py-10 text-[#fff7e8] sm:mx-0 sm:rounded-3xl sm:px-8')}>
            <p className={clsx('eyebrow', primary && 'text-[#d6b77c]')}>
              {primary && <Mountain size={13} className="mr-1 inline" aria-hidden />}{String(c.n ?? ci + 1).padStart(2, '0')} · {stays.map((s) => cityName(s, lang)).join(' · ')}
            </p>
            <h3 id={`ch-${c.id}`} className={clsx('display mt-1 font-semibold leading-tight', primary ? 'text-4xl sm:text-5xl' : 'text-3xl')}>{title}</h3>
            {lede && <p className={clsx('mt-2 max-w-3xl', primary ? 'text-[#d7e0dd]' : 'text-ink-2')}>{lede}</p>}
            {primary
              ? <div className="mt-6 grid gap-4 md:grid-cols-2">{stays.map((s, i) => <MountainCard key={s.id} s={s} n={order[s.id]} it={it} hotels={hotels} events={events} lang={lang} wide={i === 0} />)}</div>
              : <div className="mt-5 flex flex-col gap-6">{stays.map((s, i) => <StayRow key={s.id} s={s} n={order[s.id]} it={it} hotels={hotels} events={events} lang={lang} flip={i % 2 === 1} />)}</div>}
          </section>
        );
      })}
    </div>
  );
}

function Meta({ s, n, events, lang, dark }: { s: Stay; n: number; events: EventItem[]; lang: Lang; dark?: boolean }) {
  const ev = eventsFor(events, s);
  return (
    <>
      <p className={clsx('num text-xs font-bold tracking-[0.09em]', dark ? 'text-[#d6b77c]' : 'text-bad')}>
        {String(n).padStart(2, '0')} / {s.arrival ? fmtDate(s.arrival, lang) : '…'}–{fmtDate(s.departure, lang)}
        {s.nights != null && <> · {s.nights} {s.nights === 1 ? T.night[lang] : T.nights[lang]}</>}
      </p>
      <h4 className="display mt-0.5 text-3xl font-semibold leading-tight">
        {cityName(s, lang)} <span className={clsx('text-lg font-normal', dark ? 'text-[#d6c6a9]' : 'text-ink-2')}>{cityName(s, OTHER[lang])}</span>
      </h4>
      <div className="mt-1.5 flex flex-wrap gap-1.5">
        {s.travelers && s.travelers.length === 1 && <Chip tone="neutral"><User size={11} aria-hidden />{T.only[lang]} {s.travelers[0]}</Chip>}
        {s.status === 'probable_return' && <Chip tone="neutral">{T.probable[lang]}</Chip>}
        {ev.map((e) => <Chip key={e.id} tone="lilac"><CalendarHeart size={11} aria-hidden />{eventLabel(e, lang)}{e.date ? ` · ${fmtDate(e.date, lang)}` : ''}</Chip>)}
      </div>
    </>
  );
}

function HotelLines({ s, hotels, lang, dark, labels }: { s: Stay; hotels: Record<string, Hotel>; lang: Lang; dark?: boolean; labels: ItineraryBase['labels'] }) {
  return (
    <ul className={clsx('mt-3 border-t pt-2 text-sm', dark ? 'border-white/15' : 'border-line')}>
      {s.hotels.map((hid) => {
        const h = hotels[hid];
        return (
          <li key={hid} className="flex flex-wrap items-center gap-x-2 gap-y-1 py-0.5">
            <BedDouble size={14} className={dark ? 'text-[#d6b77c]' : 'text-ink-2'} aria-hidden />
            {h.name && <span className="font-medium">{h.name}</span>}
            <span className={clsx('num', dark ? 'text-[#d6c6a9]' : 'text-ink-2')}>{fmtDate(h.checkin, lang)}–{fmtDate(h.checkout, lang)}</span>
            <Chip tone={TONE[h.booking_status] ?? 'neutral'}>{labels[h.booking_status]?.[lang] ?? h.booking_status}</Chip>
          </li>
        );
      })}
    </ul>
  );
}

function MountainCard({ s, n, it, hotels, events, lang, wide }: { s: Stay; n: number; it: ItineraryBase; hotels: Record<string, Hotel>; events: EventItem[]; lang: Lang; wide: boolean }) {
  const a = it.assets.stays[s.id];
  return (
    <article id={`chapter-${s.id}`} className={clsx('scroll-mt-24 overflow-hidden rounded-2xl border border-white/10 bg-[#1d3a42]', wide && 'md:col-span-2')}>
      <Figure img={a?.hero} lang={lang} className={wide ? 'aspect-[16/7]' : 'aspect-[4/3]'} sizes={wide ? '(min-width: 1024px) 1100px, 100vw' : '(min-width: 768px) 50vw, 100vw'} />
      <div className="p-5">
        <Meta s={s} n={n} events={events} lang={lang} dark />
        {a?.concept && (
          <details className="mt-3 text-sm text-[#d6c6a9]">
            <summary className="cursor-pointer">{T.concept[lang]}</summary>
            <Figure img={a.concept} lang={lang} concept className="mt-2 aspect-[4/3] rounded-lg" sizes="(min-width: 768px) 40vw, 100vw" />
          </details>
        )}
        <HotelLines s={s} hotels={hotels} lang={lang} dark labels={it.labels} />
        <DayList days={(it.journey ?? []).filter((d) => d.stay_id === s.id)} lang={lang} dark />
      </div>
    </article>
  );
}

function StayRow({ s, n, it, hotels, events, lang, flip }: { s: Stay; n: number; it: ItineraryBase; hotels: Record<string, Hotel>; events: EventItem[]; lang: Lang; flip: boolean }) {
  const a = it.assets.stays[s.id];
  return (
    <article id={`chapter-${s.id}`} className="grid scroll-mt-24 gap-4 border-t border-line pt-6 md:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] md:items-start">
      <div className={clsx('flex flex-col gap-2', flip && 'md:order-2')}>
        <Figure img={a?.hero} lang={lang} className="aspect-[4/3] rounded-xl" sizes="(min-width: 768px) 45vw, 100vw" />
        {!!a?.gallery.length && (
          <div className="grid grid-cols-2 gap-2">
            {a.gallery.map((g) => <Figure key={g.rel} img={g} lang={lang} className="aspect-[4/3] rounded-lg" sizes="(min-width: 768px) 22vw, 50vw" />)}
          </div>
        )}
      </div>
      <div>
        <Meta s={s} n={n} events={events} lang={lang} />
        <HotelLines s={s} hotels={hotels} lang={lang} labels={it.labels} />
        <DayList days={(it.journey ?? []).filter((d) => d.stay_id === s.id)} lang={lang} />
      </div>
    </article>
  );
}
