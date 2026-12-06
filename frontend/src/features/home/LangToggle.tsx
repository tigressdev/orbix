import { clsx } from 'clsx';
import type { Lang } from '@/services/api/itinerary';
import { LANGS } from '@/features/itinerary/i18n';
import { useLang } from './i18n';

/** PT / RU / EN switch shared by Home, Finances and Acquisitions (one stored preference, see ./i18n). */
export function LangToggle() {
  const [lang, setLang] = useLang();
  return (
    <div role="group" aria-label="Language / Idioma / Язык" className="flex rounded-full border border-line p-0.5">
      {LANGS.map((l: Lang) => <button key={l} aria-pressed={lang === l} onClick={() => setLang(l)} className={clsx('min-h-9 min-w-11 rounded-full px-2.5 text-xs font-semibold uppercase', lang === l ? 'bg-ink text-canvas' : 'text-ink-2')}>{l}</button>)}
    </div>
  );
}
