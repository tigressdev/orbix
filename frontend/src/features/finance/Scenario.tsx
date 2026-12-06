import { useEffect, useMemo, useState } from 'react';
import { Plus, RotateCcw, Save, Trash2 } from 'lucide-react';
import { Button, Card, Chip, ErrorNote } from '@/components/ui/primitives';
import type { Lang } from '@/services/api/itinerary';
import { useAssumptions, useSaveAssumptions, type Assumption, type Finance, type Overrides } from '@/services/api/finance';
import { CAT, F } from './i18n';
import { rowLabel } from './shared';

const inp = 'min-h-9 rounded-lg border border-line bg-surface px-2 text-sm';
const ASM_CATS = ['food', 'local_transport', 'experiences', 'insurance', 'visa', 'fees', 'contingency', 'other'];
const BASES: Assumption['basis'][] = ['total', 'per_person', 'per_day', 'per_person_day'];
const PRICE_CCY = ['EUR', 'BRL', 'USD', 'RUB', 'CNY', 'HUF'];

/** What-if calculator. Every control edits an unsaved override object that the server applies with the same engine; confirmed rows are not editable. */
export function Calculator({ d, ov, setOv, lang, pending, error }: { d: Finance; ov: Overrides; setOv: (o: Overrides) => void; lang: Lang; pending: boolean; error: unknown }) {
  const editable = d.expense_rows.filter((r) => r.tier !== 'confirmed' && (['lodging', 'flight', 'rail', 'transfer'].includes(r.category)));
  const groups = useMemo(() => {
    const g: Record<string, { leg: string; label: string; selected: boolean }[]> = {};
    for (const r of d.expense_rows) if (r.alternative_group) (g[r.alternative_group] ??= []).push({ leg: r.leg_ids[0], label: rowLabel(r), selected: r.selected });
    return g;
  }, [d]);
  const optionalIds = d.expense_rows.filter((r) => r.optional && !r.gift).map((r) => r.expense_id);
  const set = (patch: Partial<Overrides>) => {
    const n: Overrides = { ...ov, ...patch };
    (Object.keys(n) as (keyof Overrides)[]).forEach((k) => { const v = n[k]; if (v == null || v === false || (typeof v === 'object' && !Array.isArray(v) && !Object.keys(v).length)) delete n[k]; });
    setOv(n);
  };
  const [pick, setPick] = useState(editable[0]?.expense_id ?? '');
  const row = d.expense_rows.find((r) => r.expense_id === pick);
  const price = ov.prices?.[pick];
  const setPrice = (amount: string, currency?: string) => {
    const p = { ...(ov.prices ?? {}) };
    if (amount === '') delete p[pick]; else p[pick] = { amount: Number(amount), currency: currency ?? price?.currency ?? row?.native.currency ?? 'EUR' };
    set({ prices: p });
  };
  const setFx = (c: 'BRL' | 'RUB' | 'EUR' | 'CNY', v: string) => {
    const fx = { ...(ov.fx ?? {}) };
    if (v === '' || !(Number(v) > 0)) delete fx[c]; else fx[c] = Number(v);
    set({ fx });
  };
  return (
    <Card className="flex flex-col gap-4" data-testid="calculator">
      <div className="flex items-start justify-between gap-2">
        <div><p className="font-semibold">{F.calc[lang]}</p><p className="text-xs text-ink-2">{F.calc_note[lang]}</p></div>
        <Button size="sm" onClick={() => setOv({})} disabled={!Object.keys(ov).length} data-testid="calc-reset"><RotateCcw size={14} aria-hidden />{F.reset[lang]}</Button>
      </div>
      {pending && <p className="text-xs text-ink-2" role="status">…</p>}
      {error != null && <ErrorNote error={error} />}

      {Object.entries(groups).map(([g, ms]) => (
        <fieldset key={g} className="flex flex-col gap-1.5">
          <legend className="text-sm font-semibold">{g === 'G_SZ_SH' ? F.choose_alt[lang] : g}</legend>
          {ms.map((m) => {
            const checked = (ov.alternatives?.[g] ?? ms.find((x) => x.selected)?.leg) === m.leg;
            return <label key={m.leg} className="flex items-center gap-2 text-sm"><input type="radio" name={g} checked={checked} data-testid={`alt-${m.leg}`}
              onChange={() => set({ alternatives: m.selected && !ov.alternatives?.[g] ? ov.alternatives : { ...(ov.alternatives ?? {}), [g]: m.leg } })} />{m.label}{m.selected && <Chip>base</Chip>}</label>;
          })}
        </fieldset>
      ))}

      <fieldset className="flex flex-col gap-1.5">
        <legend className="text-sm font-semibold">{F.price_override[lang]}</legend>
        <select className={inp} value={pick} onChange={(e) => setPick(e.target.value)} aria-label={F.price_override[lang]} data-testid="calc-row">
          {editable.map((r) => <option key={r.expense_id} value={r.expense_id}>{r.expense_id} · {rowLabel(r)}</option>)}
        </select>
        {row && <p className="text-xs text-ink-2">base: {row.native.amount != null ? `${row.native.currency} ${row.native.amount}` : F.unknown[lang]} ({row.basis})</p>}
        <div className="flex gap-2">
          <input className={`${inp} w-32`} type="number" min={0} step="any" inputMode="decimal" aria-label={F.amount[lang]} data-testid="calc-amount"
            value={price?.amount ?? ''} onChange={(e) => setPrice(e.target.value)} />
          <select className={inp} aria-label="Currency" value={price?.currency ?? row?.native.currency ?? 'EUR'} onChange={(e) => price && setPrice(String(price.amount), e.target.value)}>
            {PRICE_CCY.map((c) => <option key={c}>{c}</option>)}
          </select>
        </div>
        {Object.keys(ov.prices ?? {}).length > 0 && <p className="text-xs">{Object.entries(ov.prices!).map(([k, v]) => `${k}: ${v.currency} ${v.amount}`).join(' · ')}</p>}
      </fieldset>

      <fieldset className="grid grid-cols-2 gap-2">
        <legend className="col-span-2 text-sm font-semibold">{F.fx_whatif[lang]}</legend>
        {(['EUR', 'BRL', 'RUB', 'CNY'] as const).map((c) => (
          <label key={c} className="flex items-center gap-2 text-sm"><span className="w-10 text-ink-2">{c}</span>
            <input className={`${inp} w-full`} type="number" min={0} step="any" inputMode="decimal" placeholder={d.fx.currencies[c]?.per_usd ?? ''} value={ov.fx?.[c] ?? ''} onChange={(e) => setFx(c, e.target.value)} data-testid={`fx-${c}`} /></label>
        ))}
      </fieldset>

      <div className="flex flex-col gap-1.5 text-sm">
        <label className="flex items-center gap-2"><input type="checkbox" disabled={!optionalIds.length} checked={Array.isArray(ov.include_optional)} onChange={(e) => set({ include_optional: e.target.checked ? optionalIds : undefined })} data-testid="calc-optional" />{F.include_optional[lang]} ({optionalIds.length})</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={!!ov.include_gift} onChange={(e) => set({ include_gift: e.target.checked })} />{F.include_gift[lang]}</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={!!ov.use_targets} onChange={(e) => set({ use_targets: e.target.checked })} />{F.use_targets[lang]}</label>
      </div>
    </Card>
  );
}

let seq = 0;
const newId = () => `ASM_${Date.now().toString(36).toUpperCase()}${(seq++).toString(36).toUpperCase()}`;

/** The user's own persisted assumptions (server-side, per account). Another traveler's are shown read-only. */
export function AssumptionsEditor({ user, lang }: { user: string | null; lang: Lang }) {
  const q = useAssumptions(user);
  const save = useSaveAssumptions();
  const [items, setItems] = useState<Assumption[]>([]);
  const [dirty, setDirty] = useState(false);
  useEffect(() => { if (q.data) { setItems(q.data.assumptions); setDirty(false); } }, [q.data]);
  const ro = !q.data || q.data.read_only || !q.data.writable;
  const upd = (i: number, patch: Partial<Assumption>) => { setItems(items.map((a, j) => (j === i ? { ...a, ...patch } : a))); setDirty(true); };
  return (
    <Card className="flex flex-col gap-3" data-testid="assumptions">
      <div>
        <p className="font-semibold">{F.assumptions[lang]}{q.data && <span className="ml-2 text-xs font-normal text-ink-2">{q.data.user}{q.data.updated_at ? ` · ${q.data.updated_at.slice(0, 16).replace('T', ' ')}` : ''}</span>}</p>
        <p className="text-xs text-ink-2">{F.assumptions_note[lang]}</p>
      </div>
      {q.error != null && <ErrorNote error={q.error} onRetry={() => q.refetch()} />}
      {q.data?.read_only && <p className="text-sm text-ink-2" role="note">{F.read_only[lang]}</p>}
      {q.data && !q.data.read_only && !q.data.writable && <p className="text-sm text-risk" role="note">{F.no_store[lang]}</p>}
      <ul className="flex flex-col gap-3">
        {items.map((a, i) => (
          <li key={a.id} className="grid grid-cols-2 gap-2 border-t border-line pt-3 sm:grid-cols-[1fr_1fr_auto]" data-assumption={a.id}>
            <input className={`${inp} col-span-2 sm:col-span-3`} aria-label={F.label[lang]} disabled={ro} value={a.label} maxLength={80} onChange={(e) => upd(i, { label: e.target.value })} />
            <select className={inp} aria-label={F.category[lang]} disabled={ro} value={a.category} onChange={(e) => upd(i, { category: e.target.value })}>{ASM_CATS.map((c) => <option key={c} value={c}>{CAT[c][lang]}</option>)}</select>
            <select className={inp} aria-label={F.basis[lang]} disabled={ro} value={a.basis} onChange={(e) => upd(i, { basis: e.target.value as Assumption['basis'] })}>{BASES.map((b) => <option key={b}>{b}</option>)}</select>
            <div className="col-span-2 flex flex-wrap gap-2 sm:col-span-1">
              <input className={`${inp} w-24`} type="number" min={0} step="any" aria-label={F.amount[lang]} disabled={ro} placeholder={F.unknown[lang]} value={a.amount ?? ''}
                onChange={(e) => upd(i, { amount: e.target.value === '' ? null : Number(e.target.value) })} />
              <select className={inp} aria-label="Currency" disabled={ro} value={a.currency ?? 'EUR'} onChange={(e) => upd(i, { currency: e.target.value })}>{PRICE_CCY.map((c) => <option key={c}>{c}</option>)}</select>
              {a.basis.includes('day') && <input className={`${inp} w-16`} type="number" min={1} aria-label={F.days[lang]} disabled={ro} value={a.days ?? ''} onChange={(e) => upd(i, { days: e.target.value === '' ? null : Number(e.target.value) })} />}
              {!ro && <Button size="sm" variant="ghost" aria-label={`${F.remove[lang]} ${a.label}`} onClick={() => { setItems(items.filter((_, j) => j !== i)); setDirty(true); }}><Trash2 size={14} aria-hidden /></Button>}
            </div>
          </li>
        ))}
      </ul>
      {!ro && (
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" onClick={() => { setItems([...items, { id: newId(), category: 'food', label: CAT.food[lang], amount: null, currency: 'EUR', basis: 'per_person_day', days: null }]); setDirty(true); }} data-testid="assumption-add"><Plus size={14} aria-hidden />{F.add[lang]}</Button>
          <Button size="sm" variant="primary" disabled={!dirty || save.isPending} onClick={() => save.mutate(items, { onSuccess: () => setDirty(false) })} data-testid="assumption-save"><Save size={14} aria-hidden />{F.save[lang]}</Button>
          {save.isSuccess && !dirty && <span className="text-xs text-good" role="status">{F.saved[lang]}</span>}
        </div>
      )}
      {save.error != null && <ErrorNote error={save.error} />}
    </Card>
  );
}
