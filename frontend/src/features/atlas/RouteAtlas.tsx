import { useCallback, useMemo, useState } from 'react';
import { clsx } from 'clsx';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { useMeta } from '@/services/api/queries';
import type { ItineraryBase, Lang } from '@/services/api/itinerary';
import { cityName, loc } from '@/features/itinerary/i18n';
import { buildRouteGeometry, chronology, focusBounds, type LineStatus, type LonLat, type RouteGeometry, type Step } from '@/features/home/routeGeometry';
import { H } from '@/features/home/i18n';
import { DASH, MODE_COLOR } from './FlatAtlas';

export type Focus = 'all' | 'china' | 'mountains' | `ch:${string}`;

/**
 * One route model for every map (Home, Itinerary, share): same geometry, traveler filter, comparison toggle, focus and chapters.
 * Airports come from the metadata when it is loaded; without it anchor ends outside the stays are listed as unresolved, never guessed.
 */
export function useAtlasModel(it: ItineraryBase, lang: Lang) {
  const meta = useMeta(true).data;
  const [who, setWho] = useState<string | null>(null);
  const [cmp, setCmp] = useState(false);
  const [focus, setFocus] = useState<Focus>('all');
  const airport = useCallback((code: string): LonLat | null => {
    const c = meta?.cities[meta.airports[code] ?? ''];
    return c ? [c.lon, c.lat] : null;
  }, [meta]);
  const geo: RouteGeometry = useMemo(() => buildRouteGeometry({
    stays: it.stays, legs: it.legs, waypoints: it.waypoints, orderedStayIds: it.map.ordered_stay_ids, transferWaypoints: it.map.include_transfer_waypoints,
    airport, name: (s) => cityName(s, lang), who, showComparison: cmp,
  }), [it, airport, lang, who, cmp]);
  const chapters = useMemo(() => (it.editorial.chapters ?? []).filter((c) => c.stays?.length), [it.editorial.chapters]);
  const ids = useCallback((f: Focus): string[] | null => {
    if (f === 'all') return null;
    if (f === 'china') return it.stays.filter((s) => s.country === 'CN').map((s) => s.id);
    if (f === 'mountains') return chapters.find((c) => c.emphasis === 'primary')?.stays ?? [];
    return chapters.find((c) => c.id === f.slice(3))?.stays ?? [];
  }, [it.stays, chapters]);
  const focusBox = useMemo(() => { const x = ids(focus); return x ? focusBounds(geo, x) : null; }, [geo, focus, ids]);
  const steps = useMemo(() => chronology(geo), [geo]);
  return { geo, steps, who, setWho, cmp, setCmp, focus, setFocus, focusBox, chapters, travelers: it.traveler_names,
    hasComparison: it.legs.some((l) => l.comparison_only), filter: it.map.traveler_filter !== false };
}
export type AtlasModel = ReturnType<typeof useAtlasModel>;

const pill = (on: boolean) => clsx('min-h-9 rounded-full px-3 text-sm font-semibold', on ? 'bg-ink text-canvas' : 'text-ink-2 hover:text-ink');

/** Traveler filter, World / China / mountain-corridor focus, comparison toggle and chapter navigation. */
export function AtlasControls({ m, lang, chapterNav = true }: { m: AtlasModel; lang: Lang; chapterNav?: boolean }) {
  const chIdx = m.focus.startsWith('ch:') ? m.chapters.findIndex((c) => `ch:${c.id}` === m.focus) : -1;
  const go = (d: number) => { const n = m.chapters[(chIdx + d + m.chapters.length) % m.chapters.length]; if (n) m.setFocus(`ch:${n.id}`); };
  return (
    <div className="flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
        {m.filter && (
          <div role="group" aria-label={H.show_for[lang]} className="flex rounded-full border border-line p-0.5">
            {[null, ...m.travelers].map((p) => <button key={p ?? 'all'} type="button" aria-pressed={m.who === p} onClick={() => m.setWho(p)} className={pill(m.who === p)}>{p ?? H.both[lang]}</button>)}
          </div>
        )}
        <div role="group" aria-label={H.focus[lang]} className="flex rounded-full border border-line p-0.5" data-testid="map-focus">
          {(['all', 'china', 'mountains'] as const).map((k) => <button key={k} type="button" aria-pressed={m.focus === k} onClick={() => m.setFocus(k)} className={pill(m.focus === k)}>{H[`focus_${k}`][lang]}</button>)}
        </div>
        {m.hasComparison && (
          <label className="flex min-h-9 items-center gap-2 text-sm text-ink-2">
            <input type="checkbox" className="size-5 accent-[var(--teal)]" checked={m.cmp} onChange={(e) => m.setCmp(e.target.checked)} />{H.compare_toggle[lang]}
          </label>
        )}
      </div>
      {chapterNav && m.chapters.length > 0 && (
        <div role="group" aria-label={H.chapters[lang]} className="flex items-center gap-1" data-testid="map-chapters">
          <button type="button" onClick={() => go(-1)} aria-label={H.prev_ch[lang]} className="grid size-9 shrink-0 place-items-center rounded-full border border-line"><ChevronLeft size={16} aria-hidden /></button>
          <div className="hscroll flex min-w-0 gap-1">
            {m.chapters.map((c) => {
              const on = m.focus === `ch:${c.id}`;
              return <button key={c.id} type="button" aria-pressed={on} onClick={() => m.setFocus(on ? 'all' : `ch:${c.id}`)} data-chapter={c.id}
                className={clsx('min-h-9 shrink-0 rounded-full border px-3 text-xs font-semibold', on ? 'border-ink bg-ink text-canvas' : 'border-line text-ink-2')}>
                <span className="num mr-1 opacity-70">{c.n ?? ''}</span>{loc(c.title, lang) ?? c.id}</button>;
            })}
          </div>
          <button type="button" onClick={() => go(1)} aria-label={H.next_ch[lang]} className="grid size-9 shrink-0 place-items-center rounded-full border border-line"><ChevronRight size={16} aria-hidden /></button>
        </div>
      )}
    </div>
  );
}

export function AtlasLegend({ lang }: { lang: Lang }) {
  const sw = (dash: string, color = 'var(--ink)') => <svg width="30" height="8" aria-hidden><line x1="1" y1="4" x2="29" y2="4" stroke={color} strokeWidth="2.6" strokeDasharray={dash} strokeLinecap="round" /></svg>;
  return (
    <div className="flex flex-wrap gap-x-5 gap-y-1.5 text-xs text-ink-2" aria-label={H.legend[lang]} role="group">
      <span className="flex items-center gap-1.5">{sw('', MODE_COLOR.flight)}{H.l_flight[lang]}</span>
      <span className="flex items-center gap-1.5">{sw('', MODE_COLOR.rail)}{H.l_rail[lang]}</span>
      <span className="flex items-center gap-1.5">{sw('', MODE_COLOR.road)}{H.l_road[lang]}</span>
      {(['booked', 'authorized', 'pending', 'probable', 'comparison'] as LineStatus[]).map((s) => <span key={s} className="flex items-center gap-1.5">{sw(DASH[s])}{H[`s_${s}`][lang]}</span>)}
      <span className="flex items-center gap-1.5"><svg width="14" height="14" aria-hidden><rect x="3" y="3" width="8" height="8" transform="rotate(45 7 7)" fill="var(--surface)" stroke="var(--gold)" strokeWidth="2" /></svg>{H.l_transit[lang]}</span>
      <span className="basis-full">{H.flat_note[lang]}</span>
    </div>
  );
}

export function Chronology({ steps, lang, fmt, testId }: { steps: Step[]; lang: Lang; fmt: (d: string | null) => string; testId?: string }) {
  return (
    <details className="rounded-2xl border border-line bg-surface px-4 py-2" open data-testid={testId}>
      <summary className="cursor-pointer py-1 font-semibold">{H.chrono[lang]} <span className="num font-normal text-ink-2">· {steps.length}</span></summary>
      <p className="text-xs text-ink-2">{H.chrono_note[lang]}</p>
      <ol className="mt-2 grid gap-x-6 gap-y-0.5 text-sm sm:grid-cols-2">
        {steps.map((s) => (
          <li key={s.id} className={clsx('grid grid-cols-[1.8rem_4.2rem_1fr] items-baseline gap-1 border-b border-line py-1', s.dimmed && 'opacity-40')} data-step={s.id}>
            <span className="num text-ink-2">{String(s.n).padStart(2, '0')}</span>
            <span className="num text-ink-2">{s.date ? fmt(s.date) : '—'}</span>
            <span className="min-w-0"><span className="font-medium">{s.fromLabel}{s.via.length ? ` → ${s.via.join(' → ')}` : ''} → {s.toLabel}</span>
              <span className="text-xs text-ink-2"> · {H[s.mode === 'flight' ? 'l_flight' : s.mode === 'rail' ? 'l_rail' : 'l_road'][lang]} · {H[`s_${s.status}`][lang]} · <span className="num">{s.id}</span></span></span>
          </li>
        ))}
      </ol>
    </details>
  );
}
