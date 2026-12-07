import { clsx } from 'clsx';
import type { JourneyDay, Lang } from '@/services/api/itinerary';
import { T, fmtDate } from './i18n';

const WEEKDAY: Record<Lang, string[]> = {
  en: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'],
  pt: ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'],
  ru: ['вс', 'пн', 'вт', 'ср', 'чт', 'пт', 'сб'],
};
const weekday = (iso: string, lang: Lang) => WEEKDAY[lang][new Date(`${iso}T12:00:00Z`).getUTCDay()];

/** The recommended local agenda of one stay (kit 2026-12-07, PT/RU only). English shows the Portuguese text with an explicit
 *  fallback label; the other language is shown underneath so Helen and Dmitriy read the same day. Never a booking. */
export function DayList({ days, lang, dark }: { days: JourneyDay[]; lang: Lang; dark?: boolean }) {
  if (!days.length) return null;
  const main: 'pt' | 'ru' = lang === 'ru' ? 'ru' : 'pt';
  const other: 'pt' | 'ru' = main === 'pt' ? 'ru' : 'pt';
  return (
    <div className="mt-3" data-testid="day-list">
      <p className={clsx('eyebrow', dark && 'text-[#d6b77c]')}>{T.day_by_day[lang]}</p>
      {lang === 'en' && <p className={clsx('mt-0.5 text-xs italic', dark ? 'text-[#d6c6a9]' : 'text-ink-2')} data-testid="en-fallback">{T.en_fallback.en}</p>}
      <ol className={clsx('mt-1 divide-y text-sm', dark ? 'divide-white/10' : 'divide-line')}>
        {days.map((d) => (
          <li key={d.date} className="grid grid-cols-[4.6rem_1fr] gap-2 py-1.5" data-day={d.date}>
            <span className={clsx('num pt-0.5 text-xs font-semibold', dark ? 'text-[#d6b77c]' : 'text-bad')}>{weekday(d.date, lang)} {fmtDate(d.date, lang)}</span>
            <span className="min-w-0">
              <span lang={main === 'pt' ? 'pt-BR' : 'ru'}>{d.text[main]}</span>
              {d.conditional && <span className={clsx('ml-1.5 rounded-full border px-1.5 text-[10px] font-semibold uppercase tracking-wide', dark ? 'border-[#d6b77c]/60 text-[#d6b77c]' : 'border-gold/60 text-gold')}>{T.conditional[lang]}</span>}
              <span lang={other === 'ru' ? 'ru' : 'pt-BR'} className={clsx('mt-0.5 block text-xs', dark ? 'text-[#d6c6a9]' : 'text-ink-2')}>{d.text[other]}</span>
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
