import { clsx } from 'clsx';
import type { JourneyDay, Lang, Txt } from '@/services/api/itinerary';
import { T, fmtDate } from './i18n';

const WEEKDAY: Record<Lang, string[]> = {
  en: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'],
  pt: ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'],
  ru: ['вс', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'],
};
const weekday = (iso: string, lang: Lang) => WEEKDAY[lang][new Date(`${iso}T12:00:00Z`).getUTCDay()];
const PARTS = ['morning', 'afternoon', 'evening'] as const;

/** Text in the reader's language. English falls back to Portuguese, and says so (`fallback`), never silently. */
function pick(x: Txt | null | undefined, lang: Lang): { text: string; lang: string; fallback: boolean } | null {
  if (!x) return null;
  if (lang === 'ru') return { text: x.ru, lang: 'ru', fallback: false };
  if (lang === 'en' && x.en) return { text: x.en, lang: 'en', fallback: false };
  return { text: x.pt, lang: 'pt-BR', fallback: lang === 'en' };
}

/**
 * The 42-day editorial guide for one stay: morning / afternoon / evening, effort, then context, logistics, a weather alternative,
 * recommended advance bookings and optional extras. Everything here is a recommendation: bookings carry recommendation_only and are
 * never shown as reservations; rules that were not verified say so.
 */
export function DayList({ days, lang, dark }: { days: JourneyDay[]; lang: Lang; dark?: boolean }) {
  if (!days.length) return null;
  const sub = dark ? 'text-[#d6c6a9]' : 'text-ink-2';
  const accent = dark ? 'text-[#d6b77c]' : 'text-bad';
  const other: 'pt' | 'ru' = lang === 'ru' ? 'pt' : 'ru';
  const T_ = (x: Txt | null | undefined, cls?: string) => {
    const p = pick(x, lang);
    if (!p) return null;
    return <span lang={p.lang} className={cls}>{p.text}{p.fallback && <span className={clsx('ml-1 text-[10px] uppercase tracking-wide', sub)} title={T.en_partial.en}>· PT</span>}</span>;
  };
  return (
    <div className="mt-3" data-testid="day-list">
      <p className={clsx('eyebrow', dark && 'text-[#d6b77c]')}>{T.day_by_day[lang]}</p>
      {lang === 'en' && <p className={clsx('mt-0.5 text-xs italic', sub)} data-testid="en-fallback">{T.en_fallback.en}</p>}
      <ol className={clsx('mt-1 divide-y text-sm', dark ? 'divide-white/10' : 'divide-line')}>
        {days.map((d) => (
          <li key={d.date} className="grid gap-1 py-2.5 sm:grid-cols-[4.6rem_1fr] sm:gap-2" data-day={d.date}>
            <span className={clsx('num pt-0.5 text-xs font-semibold', accent)}>{weekday(d.date, lang)} {fmtDate(d.date, lang)}</span>
            <div className="min-w-0">
              <p className="flex flex-wrap items-baseline gap-x-2">
                {T_(d.text, 'font-medium')}
                {d.conditional && <span className={clsx('rounded-full border px-1.5 text-[10px] font-semibold uppercase tracking-wide', dark ? 'border-[#d6b77c]/60 text-[#d6b77c]' : 'border-gold/60 text-gold')}>{T.conditional[lang]}</span>}
                {d.effort && <span className={clsx('text-[11px]', sub)} data-effort={d.effort}>{T.effort[lang]}: {T[`effort_${d.effort}` as 'effort_low']?.[lang] ?? d.effort}</span>}
              </p>
              {lang !== 'en' && <p lang={other === 'ru' ? 'ru' : 'pt-BR'} className={clsx('mt-0.5 text-xs', sub)}>{d.text[other]}</p>}
              {d.plan && (
                <dl className="mt-1.5 grid gap-x-2 gap-y-0.5 sm:grid-cols-[5.2rem_1fr]" data-testid="day-plan">
                  {PARTS.filter((k) => d.plan?.[k]).map((k) => (
                    <div key={k} className="contents">
                      <dt className={clsx('text-[11px] font-semibold uppercase tracking-wide', sub)}>{T[k][lang]}</dt>
                      <dd className="min-w-0">{T_(d.plan![k])}</dd>
                    </div>
                  ))}
                </dl>
              )}
              {(d.context || d.logistics || d.weather_alternative || d.bookings?.length || d.optional?.length) && (
                <details className="mt-1.5">
                  <summary className={clsx('cursor-pointer text-xs font-semibold', sub)}>{T.day_more[lang]}</summary>
                  <div className="mt-1 flex flex-col gap-1.5 text-[13px]">
                    {d.context && <p><span className="font-semibold">{T.context[lang]}: </span>{T_(d.context)}</p>}
                    {d.logistics && <p><span className="font-semibold">{T.logistics[lang]}: </span>{T_(d.logistics)}</p>}
                    {d.weather_alternative && <p><span className="font-semibold">{T.weather_alt[lang]}: </span>{T_(d.weather_alternative)}</p>}
                    {!!d.bookings?.length && (
                      <div data-testid="day-bookings">
                        <p className="font-semibold">{T.rec_bookings[lang]}</p>
                        <ul className="list-disc pl-5">
                          {d.bookings.map((b) => (
                            <li key={b.id} data-booking={b.id} data-recommendation-only={String(b.recommendation_only)}>
                              {T_(b.label)}{b.optional ? ` · ${T.optional_items[lang].toLowerCase()}` : ''}{b.advance_booking ? ` · ${T.advance[lang]}` : ''}
                              {b.rule && <span className={clsx('block text-xs', sub)}>{T.rule_unverified[lang]}: {b.rule}</span>}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {!!d.optional?.length && <p><span className="font-semibold">{T.optional_items[lang]}: </span>{d.optional.map((o, i) => <span key={i}>{i ? ' · ' : ''}{T_(o)}</span>)}</p>}
                  </div>
                </details>
              )}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
