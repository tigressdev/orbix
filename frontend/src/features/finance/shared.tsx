import { TriangleAlert } from 'lucide-react';
import { Card, Chip } from '@/components/ui/primitives';
import type { Lang } from '@/services/api/itinerary';
import type { Ccy, ExpenseRow, Finance } from '@/services/api/finance';
import { F } from './i18n';

export type Filters = { who: string | null; tier: 'all' | 'confirmed' | 'projected' | 'unknown'; cat: string; ccy: Ccy; optional: boolean };
/** Rows that pass the page filters. Filters only narrow what is listed; every total shown comes from the engine, never re-summed here. */
export const applyFilters = (rows: ExpenseRow[], f: Filters) => rows.filter((r) =>
  (!f.who || r.beneficiaries.includes(f.who)) && (f.tier === 'all' || r.tier === f.tier) && (f.cat === 'all' || r.category === f.cat) && (f.optional || !r.optional));
export const rowLabel = (r: Pick<ExpenseRow, 'name' | 'label' | 'leg_ids' | 'stay_id' | 'expense_id'>) =>
  r.name ?? r.label ?? (r.leg_ids.length ? r.leg_ids.join(' + ') : r.stay_id ?? r.expense_id);

export function UnknownPanel({ d, lang }: { d: Finance; lang: Lang }) {
  const c = d.combined;
  if (!c.unknown_items.length && !c.unassigned_payer.length && !d.excluded.length) return null;
  const li = (ids: string[]) => <ul className="mt-1 flex flex-wrap gap-1.5">{ids.map((i) => <li key={i}><Chip>{i}</Chip></li>)}</ul>;
  return (
    <Card className="grid gap-3 border-risk/40 md:grid-cols-3" data-testid="finance-unknown">
      <p className="flex items-center gap-1.5 font-semibold md:col-span-3"><TriangleAlert size={16} className="text-risk" aria-hidden />{F.unknown_panel[lang]}</p>
      <div><p className="text-xs text-ink-2">{F.no_price[lang]}</p>{li(c.unknown_items)}</div>
      <div><p className="text-xs text-ink-2">{F.no_payer[lang]}</p>{li(c.unassigned_payer)}</div>
      <div><p className="text-xs text-ink-2">{F.excluded[lang]}</p><ul className="mt-1 flex flex-col gap-0.5 text-xs">{d.excluded.map((x) => <li key={x.expense_id}><span className="num">{x.expense_id}</span> · {x.why}</li>)}</ul></div>
    </Card>
  );
}

