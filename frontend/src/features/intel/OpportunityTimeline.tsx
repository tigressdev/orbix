import { useEffect, useRef, useState } from 'react';
import { day, daysBetween } from '@/lib/format';
import type { IntelEvent, IntelPoint, MemoryKind } from '@/services/api/intel';

/**
 * One discrete mark per capture day: readings are never joined by a line (prices between two captures are not known).
 * Shapes carry the evidence class, colours never imply a verified price (no green: every point is an unconfirmed SEARCH_CARD).
 *   ● ink      observed USD card (counts toward the metrics)
 *   ◆ blue     converted from another currency with a dated FX rate (derived)
 *   ○ dashed   excluded reading (blocking quality flag), shown, never counted
 *   ? band     price UNKNOWN (no FX rate)
 *   gold ring  reliable minimum
 */
const H = 232, L = 66, R = 24, TOP = 34, BOT = 54, UNK = 20;
const EVENT: Record<MemoryKind, { label: string; color: string }> = {
  DISCOVERED: { label: 'Discovered', color: 'var(--ink-2)' }, NEW_LOW: { label: 'New low', color: 'var(--gold)' },
  LOST: { label: 'Lost', color: 'var(--bad)' }, REAPPEARED: { label: 'Reappeared', color: 'var(--lilac)' },
};
const usd = (v: string) => `$${Number(v).toLocaleString('en-US', { maximumFractionDigits: 0 })}`;

export function OpportunityTimeline({ points, events, asOf, selected, onSelect }: {
  points: IntelPoint[]; events: IntelEvent[]; asOf: string; selected: string | null; onSelect: (id: string) => void;
}) {
  // the drawing width follows the container so labels keep their real size on a phone
  const box = useRef<HTMLDivElement>(null);
  const [W, setW] = useState(640);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(300, Math.min(760, Math.round(e!.contentRect.width)))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  // one evenly spaced slot per capture day (+ the as-of day); the calendar gap between slots is written on the axis
  const days = [...new Set(points.map((p) => p.capture_day))].sort();
  const slots = days.includes(asOf) ? days : [...days, asOf];
  const step = (W - L - R) / Math.max(1, slots.length - 1);
  const x = (d: string) => (slots.length === 1 ? (L + W - R) / 2 : L + step * Math.max(0, slots.indexOf(d)));
  const priced = points.filter((p) => p.price_usd != null).map((p) => Number(p.price_usd));
  const lo = priced.length ? Math.min(...priced) : 0, hi = priced.length ? Math.max(...priced) : 1;
  const pad = Math.max((hi - lo) * 0.2, hi * 0.06, 5);
  const y0 = lo - pad, y1 = hi + pad;
  const plotB = H - BOT - UNK;
  const y = (v: number) => TOP + ((plotB - TOP) * (y1 - v)) / (y1 - y0);
  const min = points.find((p) => p.is_reliable_min);
  const ticks = priced.length ? [y0 + pad / 2, (y0 + y1) / 2, y1 - pad / 2].map(Math.round).filter((v, i, a) => a.indexOf(v) === i) : [];
  const hasUnknown = points.some((p) => p.price_usd == null);
  const label = (p: IntelPoint) => `${day(p.capture_day)}: ${p.price} ${p.currency}${p.price_usd == null ? ', USD UNKNOWN' : p.currency !== 'USD' ? ` (≈ ${usd(p.price_usd)} converted)` : ''}${p.in_metrics ? '' : ', excluded from metrics'}${p.is_reliable_min ? ', reliable minimum' : ''}`;

  return (
    <div ref={box} className="w-full">
    <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="group" aria-label="Captured prices, one mark per capture day">
      {/* grid + y ticks (reference only) */}
      {ticks.map((v) => (
        <g key={v}><line x1={L} x2={W - R} y1={y(v)} y2={y(v)} stroke="var(--line)" /><text x={L - 8} y={y(v) + 4} textAnchor="end" className="num" fontSize="11" fill="var(--ink-2)">{usd(String(v))}</text></g>
      ))}
      {/* reliable minimum rule (a reference level, not a price path) */}
      {min?.price_usd != null && <line x1={L - 6} x2={W - R + 6} y1={y(Number(min.price_usd))} y2={y(Number(min.price_usd))} stroke="var(--gold)" strokeDasharray="4 4" />}
      {/* UNKNOWN band */}
      <line x1={L} x2={W - R} y1={plotB + 6} y2={plotB + 6} stroke="var(--line)" strokeDasharray="2 3" />
      <text x={L - 8} y={plotB + 15} textAnchor="end" fontSize="10" fontWeight="600" fill="var(--ink-2)">UNKNOWN</text>
      {/* x axis: capture days + as-of */}
      {slots.map((d, i) => {
        const isAsOf = !days.includes(d);
        return (
          <g key={d}><line x1={x(d)} x2={x(d)} y1={TOP - 4} y2={H - BOT + 4} stroke={isAsOf ? 'var(--ink-2)' : 'var(--line)'} strokeDasharray={isAsOf ? '3 3' : '1 4'} />
            <text x={x(d)} y={H - BOT + 20} textAnchor={isAsOf && slots.length > 1 ? 'end' : 'middle'} fontSize="11" fill="var(--ink-2)" className="num">{isAsOf ? `as of ${day(d)}` : day(d)}</text>
            {i > 0 && <text x={(x(d) + x(slots[i - 1]!)) / 2} y={H - BOT + 36} textAnchor="middle" fontSize="10" fill="var(--ink-2)" className="num">+{daysBetween(slots[i - 1]!, d)} d</text>}</g>
        );
      })}
      {/* memory events */}
      {events.map((e, i) => {
        const ev = EVENT[e.kind];
        return <g key={`${e.kind}-${e.at}-${i}`}><path d={`M${x(e.at) - 5},${TOP - 18} L${x(e.at) + 5},${TOP - 18} L${x(e.at)},${TOP - 10} Z`} fill={ev.color} />
          <text x={x(e.at)} y={TOP - 22} textAnchor={x(e.at) > W - 80 ? 'end' : 'middle'} fontSize="10" fontWeight="700" fill={ev.color}>{ev.label.toUpperCase()}</text></g>;
      })}
      {/* points: one mark per reading, never connected */}
      {points.map((p) => {
        const cx = x(p.capture_day) + (p.in_metrics ? 0 : 14);
        const cy = p.price_usd == null ? plotB + 6 : y(Number(p.price_usd));
        const sel = selected === p.obs_id;
        const unknown = p.price_usd == null;
        return (
          <g key={p.obs_id} role="button" tabIndex={0} aria-label={label(p)} aria-pressed={sel} className="cursor-pointer outline-none [&:focus-visible>circle:first-child]:stroke-teal"
            onClick={() => onSelect(p.obs_id)} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelect(p.obs_id); } }}>
            <circle cx={cx} cy={cy} r={14} fill="transparent" stroke={sel ? 'var(--teal)' : 'transparent'} strokeWidth={2} />
            {p.is_reliable_min && <circle cx={cx} cy={cy} r={10} fill="none" stroke="var(--gold)" strokeWidth={2.5} />}
            {unknown ? <text x={cx} y={cy + 4} textAnchor="middle" fontSize="13" fontWeight="700" fill="var(--ink-2)">?</text>
              : !p.in_metrics ? <circle cx={cx} cy={cy} r={5.5} fill="var(--surface)" stroke="var(--ink-2)" strokeWidth={1.6} strokeDasharray="2 2" />
              : p.value_basis === 'CONVERTED' ? <path d={`M${cx},${cy - 6.5} L${cx + 6.5},${cy} L${cx},${cy + 6.5} L${cx - 6.5},${cy} Z`} fill="var(--blue)" />
              : <circle cx={cx} cy={cy} r={5.5} fill="var(--ink)" />}
            {p.in_metrics && !unknown && <text x={cx} y={cy - 13} textAnchor="middle" fontSize="11" fontWeight="600" fill="var(--ink)" className="num">{usd(p.price_usd!)}</text>}
          </g>
        );
      })}
      {!hasUnknown && <text x={W - R} y={plotB + 15} textAnchor="end" fontSize="10" fill="var(--ink-2)">none</text>}
    </svg>
    </div>
  );
}

export function TimelineLegend() {
  const item = 'inline-flex items-center gap-1.5';
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2" aria-label="Legend">
      <li className={item}><svg width="12" height="12" aria-hidden><circle cx="6" cy="6" r="5" fill="var(--ink)" /></svg>Observed (USD card)</li>
      <li className={item}><svg width="12" height="12" aria-hidden><path d="M6,0 L12,6 L6,12 L0,6 Z" fill="var(--blue)" /></svg>Converted (FX, derived)</li>
      <li className={item}><svg width="12" height="12" aria-hidden><circle cx="6" cy="6" r="4.5" fill="none" stroke="var(--ink-2)" strokeWidth="1.5" strokeDasharray="2 2" /></svg>Excluded (blocking flag)</li>
      <li className={item}><svg width="14" height="14" aria-hidden><circle cx="7" cy="7" r="5.5" fill="none" stroke="var(--gold)" strokeWidth="2" /></svg>Reliable minimum (gold dashed level)</li>
      <li className={item}><span className="font-bold">?</span>Price UNKNOWN</li>
      <li className={item}>Days are evenly spaced (gap in days below the axis); no line joins readings: prices between captures are not known</li>
    </ul>
  );
}
