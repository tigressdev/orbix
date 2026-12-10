import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { useQuery } from '@tanstack/react-query';
import { RotateCcw } from 'lucide-react';
import type { Lang } from '@/services/api/itinerary';
import type { LineStatus, LonLat, RouteGeometry, StopProps } from '@/features/home/routeGeometry';
import { H } from '@/features/home/i18n';
import { loadCountries, type Detail } from './geo';
import { boxOf, fitViewBox, intersects, lineString, project, shapes, type Box } from './projection';

export interface MapEvent { id: string; at: LonLat; label: string; kind: 'birthday' | 'gift' | 'event' }

/** Stroke per booking state (dash pattern in screen pixels thanks to non-scaling strokes). */
export const DASH: Record<LineStatus, string> = { booked: '', authorized: '10 3 2 3', reported: '', pending: '6 4', probable: '2 5', comparison: '1 6' };
export const WIDTH: Record<LineStatus, number> = { booked: 3.4, authorized: 3.2, reported: 2.8, pending: 2.4, probable: 2, comparison: 1.6 };
export const MODE_COLOR = { flight: 'var(--gold)', rail: 'var(--teal)', road: 'var(--ink-2)' } as const;

const WORLD: Box = boxOf([[-180, -58], [180, 78]]);
const DETAIL_SPAN = 140;         // world units: below this the 50m outlines are worth loading
const reduceMotion = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

const useCountries = (detail: Detail, enabled = true) => useQuery({
  queryKey: ['geo', 'countries', detail], queryFn: async () => shapes(await loadCountries(detail)), enabled, staleTime: Infinity, gcTime: Infinity, retry: 1,
});

/**
 * ORBIX Flat Atlas: the shared geographic map of Home, Itinerary and the share view. Plain SVG over bundled Natural Earth outlines (same origin,
 * no tiles, no globe, no WebGL). The viewport is static: no wheel or drag handlers, so the page scroll is never captured; focus buttons and
 * chapters change only the viewBox. Routes and stops come from the manifest geometry and are drawn even if the outlines fail to load.
 */
export function FlatAtlas({ geo, lang, selected, onSelect, events = [], focus = null, notes = {}, testId = 'flat-atlas', className = '' }: {
  geo: RouteGeometry; lang: Lang; selected?: string | null; onSelect?: (id: string) => void; events?: MapEvent[];
  focus?: [LonLat, LonLat] | null; notes?: Record<string, string>; testId?: string; className?: string;
}) {
  const wrap = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 800, h: 450 });
  useEffect(() => {
    const el = wrap.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(([e]) => { const r = e!.contentRect; if (r.width > 0 && r.height > 0) setSize({ w: r.width, h: r.height }); });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const aspect = size.w / size.h;

  const target = useMemo<Box>(() => {
    const b = focus ?? geo.bounds;
    return fitViewBox(b ? boxOf(b) : WORLD, aspect, focus ? 0.14 : 0.06, focus ? 7 : 40);
  }, [focus, geo.bounds, aspect]);

  // animate between viewBoxes (skipped with reduced motion)
  const [vb, setVb] = useState<Box>(target);
  const vbRef = useRef(vb);
  vbRef.current = vb;
  useEffect(() => {
    const from = vbRef.current;
    if (reduceMotion() || from.every((v, i) => Math.abs(v - target[i]!) < 1e-6)) { setVb(target); return; }
    let raf = 0;
    const t0 = performance.now();
    const step = (t: number) => {
      const f = Math.min(1, (t - t0) / 420);
      const e = 1 - (1 - f) ** 3;
      setVb(from.map((v, i) => v + (target[i]! - v) * e) as Box);
      if (f < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target]);

  const span = vb[2] - vb[0];
  const k = span / size.w;                              // world units per screen pixel
  const detailed = target[2] - target[0] < DETAIL_SPAN;
  const base = useCountries('110m');
  const fine = useCountries('50m', detailed);
  const countries = detailed && fine.data ? fine.data : base.data;
  const pad: Box = [vb[0] - span * 0.2, vb[1] - span * 0.2, vb[2] + span * 0.2, vb[3] + span * 0.2];
  const visible = useMemo(() => (countries ?? []).filter((c) => intersects(c.box, pad)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [countries, detailed ? Math.round(pad[0]) : 0, detailed ? Math.round(pad[1]) : 0, detailed ? Math.round(span) : 0]);
  const status = base.isError ? 'geo-failed' : base.data ? 'ready' : 'loading';

  const lines = useMemo(() => geo.lines.features.map((f) => ({ p: f.properties, d: lineString(f.geometry.coordinates as LonLat[]) })), [geo]);
  const pins = useMemo(() => {
    const rank = (s: StopProps) => (s.kind === 'stay' ? 0 : s.kind === 'transit' ? 1 : 2);
    return geo.stops.features.map((f) => ({ s: f.properties, xy: project(f.geometry.coordinates as LonLat) }))
      .sort((a, b) => rank(a.s) - rank(b.s) || (a.s.order ?? 99) - (b.s.order ?? 99));
  }, [geo]);
  const showLabels = span < 260;

  const onKey = (e: KeyboardEvent<SVGGElement>, id: string) => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect?.(id); return; }
    const all = Array.from(wrap.current?.querySelectorAll<SVGGElement>('.pin[data-stop]') ?? []);
    const i = all.findIndex((n) => n.dataset.stop === id);
    const j = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? i + 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? all.length - 1 : null;
    if (j == null) return;
    e.preventDefault();
    all[(j + all.length) % all.length]?.focus();
  };

  const stopLabel = (s: StopProps) => {
    if (s.kind === 'transit') return `${s.label}${s.code ? ` (${s.code})` : ''} · ${H.l_transit[lang]} · ${s.anchors.join(', ')}`;
    const dates = s.kind === 'stay' ? ` · ${s.arrival ?? H.unknown_arrival[lang]} – ${s.departure ?? '?'}` : ` · ${s.anchors.join(', ')}`;
    return `${s.order != null ? `${s.order}. ` : ''}${s.label}${dates}${notes[s.id] ? ` · ${notes[s.id]}` : ''}`;
  };

  return (
    <div ref={wrap} className={`relative size-full overflow-hidden bg-surface-2 ${className}`} data-testid={testId} data-status={status}
      data-lines={lines.length} data-span={span.toFixed(1)} data-detail={detailed && fine.data ? '50m' : '110m'}>
      <svg viewBox={`${vb[0]} ${vb[1]} ${vb[2] - vb[0]} ${vb[3] - vb[1]}`} preserveAspectRatio="xMidYMid meet" className="block size-full select-none" role="group" aria-label={`${H.map_label[lang]}. ${H.atlas_keys[lang]}`}>
        <g aria-hidden fill="var(--sage)" fillOpacity={0.3} stroke="var(--surface)" strokeWidth={0.7} strokeLinejoin="round">
          {visible.map((c, i) => <path key={`${c.id}-${i}`} d={c.d} vectorEffect="non-scaling-stroke" />)}
        </g>
        <g aria-hidden fill="none" strokeLinecap="round" strokeLinejoin="round">
          {lines.map(({ p, d }) => (
            <path key={p.id} d={d} data-leg={p.id} data-status={p.status} stroke={MODE_COLOR[p.mode]} strokeWidth={WIDTH[p.status]} strokeDasharray={DASH[p.status] || undefined}
              strokeOpacity={p.dimmed ? 0.14 : 0.95} vectorEffect="non-scaling-stroke" />
          ))}
        </g>
        {events.map((ev, i) => {
          const [x, y] = project(ev.at);
          return (
            <g key={ev.id} transform={`translate(${x} ${y}) scale(${k})`} aria-hidden>
              <title>{ev.label}</title>
              <text x={11} y={-9 - i % 2 * 9} fontSize={12} fill="var(--gold)" stroke="var(--surface)" strokeWidth={3} paintOrder="stroke">{ev.kind === 'birthday' ? '★' : ev.kind === 'gift' ? '♦' : '•'}</text>
            </g>
          );
        })}
        {pins.map(({ s, xy: [x, y] }) => {
          const sel = selected === s.id;
          return (
            <g key={s.id} className="pin cursor-pointer outline-none" data-stop={s.id} data-kind={s.kind} role="button" tabIndex={0}
              aria-label={stopLabel(s)} aria-pressed={onSelect ? sel : undefined} style={{ opacity: s.dimmed ? 0.35 : 1 }}
              transform={`translate(${x} ${y}) scale(${k})`} onClick={() => onSelect?.(s.id)} onKeyDown={(e) => onKey(e, s.id)}>
              <circle className="ring" r={s.kind === 'stay' ? 15 : 12} fill="none" stroke="var(--ink)" strokeWidth={2} opacity={sel ? 1 : 0} />
              {s.kind === 'stay' && <>
                <circle r={10} fill={s.status === 'probable' ? 'var(--surface)' : 'var(--ink)'} stroke="var(--surface)" strokeWidth={2} />
                <text textAnchor="middle" dy="0.35em" fontSize={10} fontWeight={700} fill={s.status === 'probable' ? 'var(--ink)' : 'var(--canvas)'} className="num">{s.order}</text>
              </>}
              {s.kind === 'transit' && <rect x={-5.5} y={-5.5} width={11} height={11} transform="rotate(45)" fill="var(--surface)" stroke="var(--gold)" strokeWidth={2.4} />}
              {s.kind === 'anchor' && <rect x={-6} y={-6} width={12} height={12} rx={2} fill="var(--surface)" stroke="var(--ink)" strokeWidth={2} />}
              {(showLabels || sel || s.kind !== 'stay') && (
                <text x={s.kind === 'stay' ? 14 : 10} dy="0.35em" fontSize={s.kind === 'stay' ? 12.5 : 11} fontWeight={s.kind === 'stay' ? 600 : 500}
                  fill="var(--ink)" stroke="var(--surface-2)" strokeWidth={3.5} paintOrder="stroke" strokeLinejoin="round">
                  {s.kind === 'transit' ? `${s.code ?? s.label} · ${H.l_transit[lang]}` : s.kind === 'anchor' ? s.label : s.label}
                </text>
              )}
            </g>
          );
        })}
      </svg>
      {status === 'loading' && <p className="pointer-events-none absolute left-3 top-3 rounded-full bg-surface/90 px-3 py-1 text-xs text-ink-2" role="status">{H.loading_map[lang]}</p>}
      {status === 'geo-failed' && (
        <div className="absolute left-3 top-3 flex max-w-[calc(100%-1.5rem)] flex-wrap items-center gap-2 rounded-xl bg-surface/95 px-3 py-1.5 text-xs" role="alert" data-testid="atlas-error">
          <span>{H.map_error[lang]} {H.geo_failed[lang]}</span>
          <button type="button" onClick={() => base.refetch()} className="inline-flex min-h-8 items-center gap-1 rounded-full border border-line px-2.5 font-semibold"><RotateCcw size={12} aria-hidden />{H.retry[lang]}</button>
        </div>
      )}
      <p className="pointer-events-none absolute bottom-1 left-2 text-[10px] text-ink-2/80">Natural Earth</p>
    </div>
  );
}
