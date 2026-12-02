import type { ReactNode } from 'react';
import { FileText } from 'lucide-react';
import { Card, Chip } from '@/components/ui/primitives';
import { day } from '@/lib/format';
import type { IntelPoint, ValueBasis } from '@/services/api/intel';

const UNKNOWN = <span className="font-semibold text-ink-2">UNKNOWN</span>;
export const BASIS: Record<ValueBasis, { label: string; tone: 'neutral' | 'lilac' | 'risk' }> = {
  OBSERVED: { label: 'Observed', tone: 'neutral' }, CONVERTED: { label: 'Converted (FX)', tone: 'lilac' },
  ESTIMATED: { label: 'Estimated', tone: 'lilac' }, UNKNOWN: { label: 'UNKNOWN', tone: 'risk' },
};

function Row({ k, children }: { k: string; children: ReactNode }) {
  return <div className="grid grid-cols-[7.5rem_1fr] gap-3 border-t border-line py-2 first:border-t-0"><dt className="text-xs font-semibold uppercase tracking-wide text-ink-2">{k}</dt><dd className="min-w-0 text-sm break-words">{children}</dd></div>;
}

const bag = (b: Record<string, string>, k: 'carry_on' | 'checked') => b[k] ? b[k].replace('_', ' ') : UNKNOWN;

/** Where one reading came from and why it counts (or not). Every field is shown; a missing value reads UNKNOWN. */
export function EvidenceInspector({ point, basisNote }: { point: IntelPoint | null; basisNote: string }) {
  if (!point) return <Card className="text-sm text-ink-2">Select a reading on the timeline to inspect its evidence.</Card>;
  const { evidence: e, flight: f } = point;
  return (
    <Card aria-labelledby="ev-title" className="flex flex-col gap-2">
      <div className="flex items-start justify-between gap-3">
        <div><p className="eyebrow">Evidence inspector</p><h3 id="ev-title" className="display text-xl font-semibold leading-tight">Reading of {day(point.capture_day)}</h3></div>
        <Chip tone="risk">{e.stage} · unconfirmed</Chip>
      </div>
      <dl>
        <Row k="Source file"><span className="inline-flex items-start gap-1.5 font-mono text-[13px]"><FileText size={14} className="mt-0.5 shrink-0 text-ink-2" aria-hidden />{e.path}:{e.line}</span>
          <span className="block font-mono text-[11px] text-ink-2" title={e.sha256}>sha256 {e.sha256.slice(0, 16)}…</span></Row>
        <Row k="Source">{e.source} · point of sale {e.point_of_sale} · {e.info_class}</Row>
        <Row k="Stage">{e.stage} <span className="text-ink-2">— a search-result card; fare, baggage, total and payment were not seen at checkout</span></Row>
        <Row k="Captured"><span className="num">{point.captured_at}</span><span className="block text-xs text-ink-2">{basisNote}</span></Row>
        <Row k="Flight"><span className="num">{f.origin} → {f.destination} · {day(f.flight_date)} {f.dep_local}–{f.arr_local}{f.plus_days ? ` +${f.plus_days}` : ''}</span>
          <span className="block text-ink-2">{f.stops === 0 ? 'nonstop' : `${f.stops} stop${f.stops > 1 ? 's' : ''}`} · {Math.floor(f.duration_min / 60)}h{String(f.duration_min % 60).padStart(2, '0')} · {f.carriers ?? 'carrier UNKNOWN'}</span></Row>
        <Row k="Baggage">carry-on: {bag(f.baggage, 'carry_on')} · checked: {bag(f.baggage, 'checked')}</Row>
        <Row k="Price read"><span className="num font-semibold">{point.price} {point.currency}</span> <Chip tone={BASIS.OBSERVED.tone}>Observed</Chip>
          <span className="block text-xs text-ink-2">currency from {point.currency_source === 'header' ? 'the file header (#!currency)' : point.currency_source === 'comment' ? 'the header comment (inferred)' : 'the project default (assumed)'}</span></Row>
        <Row k="In USD">{point.price_usd == null ? UNKNOWN : <span className="num font-semibold">{point.price_usd} USD</span>} <Chip tone={BASIS[point.value_basis].tone}>{BASIS[point.value_basis].label}</Chip></Row>
        <Row k="Calculation"><code className="font-mono text-[12.5px]">{e.calculation}</code></Row>
        <Row k="Quality flags">{e.quality_flags.length ? <span className="flex flex-wrap gap-1">{e.quality_flags.map((q) => <Chip key={q} tone={e.blocking_flags.includes(q) ? 'bad' : 'neutral'}>{q}</Chip>)}</span> : 'none'}
          {e.blocking_flags.length > 0 && <span className="mt-1 block text-xs text-ink-2">Red flags block the reading from the series metrics.</span>}</Row>
        <Row k="Reason">{e.reason}</Row>
      </dl>
    </Card>
  );
}
