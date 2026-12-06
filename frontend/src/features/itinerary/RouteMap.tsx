import { useState } from 'react';
import { clsx } from 'clsx';
import type { Lang, Leg, Stay } from '@/services/api/itinerary';
import { T, cityName } from './i18n';

/**
 * Schematic map of the whole journey in two equirectangular frames: Europe (Madrid, Budapest, Moscow) and China (to scale).
 * Lines connect stays in chronological order and are styled by the leg that connects them: flight (gold), train (teal), road (grey),
 * probable/unchosen (dashed), comparison-only train (dotted). The Zhangjiajie → Furong → Fenghuang → Yangshuo corridor sits on a
 * highlighted band. A traveler filter fades the stays and legs that person is not on.
 */
const W = 640;
const H = 470;
const FRAMES = {
  eu: { x: 12, y: 40, w: 250, h: 170, lon0: -10, lon1: 42, lat0: 36, lat1: 60 },
  cn: { x: 318, y: 12, w: 310, h: 446, lon0: 107.5, lon1: 123.5, lat0: 21, lat1: 41.5 },
} as const;
type Frame = (typeof FRAMES)[keyof typeof FRAMES];
const inside = (f: Frame, lat: number, lon: number) => lon >= f.lon0 && lon <= f.lon1 && lat >= f.lat0 && lat <= f.lat1;
const proj = (f: Frame, lat: number, lon: number): [number, number] => [f.x + ((lon - f.lon0) / (f.lon1 - f.lon0)) * f.w, f.y + ((f.lat1 - lat) / (f.lat1 - f.lat0)) * f.h];
function place(lat: number, lon: number): [number, number] | null {
  for (const f of Object.values(FRAMES)) if (inside(f, lat, lon)) return proj(f, lat, lon);
  return null;
}
const MOUNTAINS = ['S04', 'S05', 'S06', 'S07'];

export function RouteMap({ stays, legs, lang, waypoints, travelers, filter = true }: {
  stays: Stay[]; legs: Leg[]; lang: Lang; waypoints?: Record<string, { lat: number; lon: number }>; travelers: string[]; filter?: boolean;
}) {
  const [who, setWho] = useState<string | null>(null);
  const pos: Record<string, [number, number]> = {};
  for (const s of stays) {
    const p = place(s.lat, s.lon);
    if (p) pos[s.id] = p;
  }
  const wp = Object.entries(waypoints ?? {}).map(([name, c]) => ({ name, p: place(c.lat, c.lon) })).filter((x) => x.p) as { name: string; p: [number, number] }[];
  const on = (list?: string[] | null) => !who || !list || list.includes(who);
  const order = Object.fromEntries(stays.map((s, i) => [s.id, i + 1]));
  // one segment per consecutive pair of stays, styled by its connecting legs
  const segs = stays.slice(1).map((b, i) => {
    const a = stays[i];
    const conn = legs.filter((l) => l.connects?.[0] === a.id && l.connects?.[1] === b.id && l.kind !== 'transfer');
    const main = conn.find((l) => !l.comparison_only) ?? conn[0];
    const alt = conn.filter((l) => l !== main && l.comparison_only);
    const probable = !!main && (main.booking_status?.startsWith('probable') || b.arrival == null);
    const via = main?.kind === 'rail' && wp.find((w) => String(main.destination).includes(w.name));
    return { a, b, main, alt, probable, via, visible: on(main?.travelers ?? b.travelers) };
  });
  const label: Record<string, { x: number; y: number; anchor: 'start' | 'end' | 'middle' }> = {};
  const boxes: [number, number, number, number][] = Object.values(pos).map(([x, y]) => [x - 7, y - 7, x + 7, y + 7]);
  for (const s of stays) {
    const p = pos[s.id];
    if (!p) continue;
    const [x, y] = p;
    const w = 7 + 6.3 * cityName(s, lang).length;
    const cands: { x: number; y: number; anchor: 'start' | 'end' | 'middle' }[] = [
      { x: x + 11, y: y + 4, anchor: 'start' }, { x: x - 11, y: y + 4, anchor: 'end' }, { x, y: y - 13, anchor: 'middle' }, { x, y: y + 22, anchor: 'middle' },
      { x: x + 11, y: y + 17, anchor: 'start' }, { x: x - 11, y: y - 9, anchor: 'end' }, { x: x + 11, y: y - 9, anchor: 'start' }, { x: x - 11, y: y + 17, anchor: 'end' }];
    const box = (c: (typeof cands)[number]): [number, number, number, number] => (c.anchor === 'start' ? [c.x, c.y - 10, c.x + w, c.y + 3]
      : c.anchor === 'end' ? [c.x - w, c.y - 10, c.x, c.y + 3] : [c.x - w / 2, c.y - 10, c.x + w / 2, c.y + 3]);
    const own = boxes.findIndex((o) => o[0] === x - 7 && o[1] === y - 7);
    const mine = own >= 0 ? boxes.splice(own, 1) : [];
    const hit = (b: [number, number, number, number]) => b[0] < 2 || b[2] > W - 2 || boxes.some((o) => !(b[2] < o[0] || b[0] > o[2] || b[3] < o[1] || b[1] > o[3]));
    const c = cands.find((k) => !hit(box(k))) ?? cands[0];
    boxes.push(...mine, box(c));
    label[s.id] = c;
  }
  const band = MOUNTAINS.map((id) => pos[id]).filter(Boolean);
  const guilin = wp.find((w) => w.name === 'Guilin North');
  if (guilin && band.length === 4) band.splice(3, 0, guilin.p);
  const curve = (a: [number, number], b: [number, number]) => {
    const far = Math.abs(a[0] - b[0]) > 150;
    if (!far) return `M${a[0]},${a[1]} L${b[0]},${b[1]}`;
    const mx = (a[0] + b[0]) / 2;
    const my = Math.min(a[1], b[1]) - 30;
    return `M${a[0]},${a[1]} Q${mx},${my} ${b[0]},${b[1]}`;
  };
  return (
    <figure className="m-0">
      {filter && (
        <div role="group" aria-label={T.who[lang]} className="mb-2 flex flex-wrap items-center gap-2 text-sm">
          <span className="text-ink-2">{T.who[lang]}</span>
          {[null, ...travelers].map((p) => (
            <button key={p ?? 'all'} aria-pressed={who === p} onClick={() => setWho(p)}
              className={clsx('min-h-9 rounded-full border px-3 text-xs font-semibold', who === p ? 'border-ink bg-ink text-canvas' : 'border-line text-ink-2')}>
              {p ?? T.everyone[lang]}
            </button>
          ))}
        </div>
      )}
      <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" data-testid="route-map"
        aria-label={`${T.route_title[lang]}: ${stays.map((s) => cityName(s, lang)).join(' → ')}`}>
        {Object.entries(FRAMES).map(([k, f]) => (
          <g key={k}>
            <rect x={f.x} y={f.y} width={f.w} height={f.h} rx={10} fill="var(--surface-2)" stroke="var(--line)" />
            <text x={f.x + 8} y={f.y + 16} fontSize={10} letterSpacing="0.14em" fill="var(--ink-2)">{k === 'eu' ? 'EUROPA · ЕВРОПА' : '中国 · CHINA'}</text>
          </g>
        ))}
        {band.length >= 3 && (
          <g aria-hidden>
            <polyline points={band.map((p) => p.join(',')).join(' ')} fill="none" stroke="var(--gold)" strokeOpacity={0.22} strokeWidth={26} strokeLinecap="round" strokeLinejoin="round" />
            <text x={band[0][0] - 62} y={band[0][1] - 18} fontSize={10} fill="var(--risk)" fontStyle="italic">{T.mountain_band[lang]}</text>
          </g>
        )}
        {segs.map(({ a, b, main, alt, probable, via, visible }) => {
          const pa = pos[a.id];
          const pb = pos[b.id];
          if (!pa || !pb || !main) return null;
          const color = main.kind === 'rail' ? 'var(--teal)' : 'var(--gold)';
          const dash = probable ? '6 5' : undefined;
          return (
            <g key={`${a.id}-${b.id}`} opacity={visible ? 1 : 0.15} data-leg={main.id}>
              {via ? (
                <>
                  <path d={curve(pa, via.p)} fill="none" stroke={color} strokeWidth={2} />
                  <path d={curve(via.p, pb)} fill="none" stroke="var(--ink-2)" strokeWidth={1.5} strokeDasharray="2 3" />
                </>
              ) : <path d={curve(pa, pb)} fill="none" stroke={color} strokeWidth={2} strokeDasharray={dash} />}
              {alt.map((l) => <path key={l.id} d={curve([pa[0] + 5, pa[1]], [pb[0] + 5, pb[1]])} fill="none" stroke="var(--teal)" strokeWidth={1.5} strokeDasharray="1 4" strokeLinecap="round" />)}
            </g>
          );
        })}
        {wp.map((w) => (
          <g key={w.name} aria-hidden>
            <rect x={w.p[0] - 3} y={w.p[1] - 3} width={6} height={6} transform={`rotate(45 ${w.p[0]} ${w.p[1]})`} fill="var(--surface)" stroke="var(--ink-2)" />
            <text x={w.p[0] - 8} y={w.p[1] + 14} textAnchor="end" fontSize={9.5} fill="var(--ink-2)">{w.name}</text>
          </g>
        ))}
        {stays.map((s) => {
          const p = pos[s.id];
          if (!p) return null;
          const visible = on(s.travelers);
          const probable = s.arrival == null;
          return (
            <a key={s.id} href={`#chapter-${s.id}`} aria-label={cityName(s, lang)} style={{ opacity: visible ? 1 : 0.2 }}>
              <circle cx={p[0]} cy={p[1]} r={8.5} fill={probable ? 'var(--surface)' : MOUNTAINS.includes(s.id) ? 'var(--risk)' : 'var(--teal)'} stroke="var(--teal)" strokeWidth={1.5}
                strokeDasharray={probable ? '3 2' : undefined} />
              <text x={p[0]} y={p[1] + 3.5} textAnchor="middle" fontSize={9} fontWeight={700} fill={probable ? 'var(--teal)' : '#fff'}>{order[s.id]}</text>
              <text x={label[s.id].x} y={label[s.id].y} textAnchor={label[s.id].anchor} fontSize={11.5} fontWeight={600} fill="var(--ink)">{cityName(s, lang)}</text>
            </a>
          );
        })}
      </svg>
      <figcaption className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
        <Key color="var(--gold)" text={T.flight[lang]} />
        <Key color="var(--teal)" text={T.train[lang]} />
        <Key color="var(--ink-2)" dash="2 3" text={T.road[lang]} />
        <Key color="var(--gold)" dash="6 5" text={T.probable[lang]} />
        <Key color="var(--teal)" dash="1 4" text={T.compare_only[lang]} />
        <span className="basis-full">{T.route_note[lang]}</span>
      </figcaption>
    </figure>
  );
}

function Key({ color, dash, text }: { color: string; dash?: string; text: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <svg width="22" height="8" aria-hidden><line x1="0" y1="4" x2="22" y2="4" stroke={color} strokeWidth="2" strokeDasharray={dash} strokeLinecap="round" /></svg>{text}
    </span>
  );
}
