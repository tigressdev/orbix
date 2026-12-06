import { useEffect, useState } from 'react';
import { Download, FlaskConical, RotateCcw } from 'lucide-react';
import { clsx } from 'clsx';
import { Button, Card, Chip, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { useStudio } from '@/stores/studio';
import type { Lang } from '@/services/api/itinerary';
import { CCYS, useFinance, useScenario, type Ccy, type Finance, type Overrides, type PersonFinance } from '@/services/api/finance';
import { useLang } from '@/features/home/i18n';
import { LangToggle } from '@/features/home/LangToggle';
import { CAT, F, KIND, PRIMARY, fmt, fmtA } from './i18n';
import { Accommodation, Payments, Transport } from './Breakdown';
import { AssumptionsEditor, Calculator } from './Scenario';
import { UnknownPanel, applyFilters, rowLabel, type Filters } from './shared';

const TABS = ['overview', 'lodging', 'transport', 'payments', 'assumptions'] as const;
type Tab = (typeof TABS)[number];
const TAB_LABEL: Record<Tab, keyof typeof F> = { overview: 't_overview', lodging: 't_lodging', transport: 't_transport', payments: 't_payments', assumptions: 't_assumptions' };

function useDebounced<T>(v: T, ms = 350) {
  const [d, setD] = useState(v);
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t); }, [v, ms]);
  return d;
}

/** /finances — Travel Cost Intelligence. One engine (GET /api/intel/itinerary/finance); the calculator re-runs the same engine with unsaved overrides. */
export default function FinancePage() {
  const [lang] = useLang();
  const viewOnly = useStudio((s) => s.viewOnly);
  const viewing = useStudio((s) => s.viewing);
  const user = viewOnly ? viewing : null;
  const base = useFinance(user);
  const [ov, setOv] = useState<Overrides>({});
  const [whatIf, setWhatIf] = useState(true);
  const dov = useDebounced(ov);
  const active = Object.keys(dov).length > 0;
  const sc = useScenario(active ? dov : null, user);
  const [tab, setTab] = useState<Tab>('overview');
  const [f, setF] = useState<Filters>({ who: null, tier: 'all', cat: 'all', ccy: 'EUR', optional: true });

  if (base.isLoading) return <div className="mx-auto flex max-w-6xl flex-col gap-4"><Skeleton className="h-28" /><div className="grid gap-4 md:grid-cols-2"><Skeleton className="h-72" /><Skeleton className="h-72" /></div></div>;
  if (base.error || !base.data) return <div className="mx-auto max-w-3xl"><p className="mb-2 font-semibold">{F.error[lang]}</p><ErrorNote error={base.error ?? 'no data'} onRetry={() => base.refetch()} /></div>;

  const showScenario = active && whatIf && !!sc.data;
  const d: Finance = showScenario ? sc.data! : base.data;
  const reset = () => setOv({});
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5" data-testid="finance-page" data-mode={showScenario ? 'what-if' : 'baseline'}>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="max-w-2xl">
          <p className="eyebrow">{d.today} · EUR base</p>
          <h1 className="display mt-1 text-3xl font-semibold md:text-4xl">{F.title[lang]}</h1>
          <p className="mt-2 text-sm text-ink-2">{F.lede[lang]}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <ExportMenu d={d} lang={lang} />
          <LangToggle />
        </div>
      </header>

      <FxStrip d={d} lang={lang} />

      {active && (
        <div role="status" data-testid="scenario-banner" className={clsx('flex flex-wrap items-center gap-3 rounded-2xl border px-4 py-3', showScenario ? 'border-lilac/50 bg-[color-mix(in_srgb,var(--lilac)_10%,transparent)]' : 'border-line bg-surface')}>
          <FlaskConical size={16} className="text-lilac" aria-hidden />
          <span className="text-sm font-semibold">{F.scenario_on[lang]}</span>
          {d.scenario.delta_combined_projected_eur != null && <span className="num text-sm" data-testid="scenario-delta">{F.combined[lang]}: {signed(d.scenario.delta_combined_projected_eur, lang)} {F.delta[lang]}</span>}
          <label className="ml-auto flex items-center gap-2 text-sm"><input type="checkbox" checked={whatIf} onChange={(e) => setWhatIf(e.target.checked)} />{F.scenario_on[lang]}</label>
          <Button size="sm" onClick={reset} data-testid="scenario-reset"><RotateCcw size={14} aria-hidden />{F.reset[lang]}</Button>
        </div>
      )}

      <section aria-label={F.combined[lang]} className="grid gap-4 md:grid-cols-2">
        {d.people.map((p) => <PersonCard key={p} name={p} pf={d.per_person[p]} lang={lang} scenario={showScenario ? d.scenario.delta_per_person_projected_eur?.[p] ?? null : null} />)}
      </section>
      <CombinedStrip d={d} lang={lang} />

      <FilterBar d={d} f={f} setF={setF} lang={lang} />

      <div role="tablist" aria-label={F.title[lang]} className="-mx-1 flex gap-1 overflow-x-auto border-b border-line px-1">
        {TABS.map((t) => (
          <button key={t} role="tab" id={`tab-${t}`} aria-selected={tab === t} aria-controls={`panel-${t}`} onClick={() => setTab(t)} data-testid={`finance-tab-${t}`}
            className={clsx('min-h-11 whitespace-nowrap border-b-2 px-3 text-sm font-semibold', tab === t ? 'border-ink text-ink' : 'border-transparent text-ink-2 hover:text-ink')}>
            {F[TAB_LABEL[t]][lang]}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === 'overview' && <Overview d={d} f={f} lang={lang} />}
        {tab === 'lodging' && <Accommodation d={d} f={f} lang={lang} />}
        {tab === 'transport' && <Transport d={d} f={f} lang={lang} />}
        {tab === 'payments' && <Payments d={d} f={f} lang={lang} />}
        {tab === 'assumptions' && (
          <div className="grid gap-4 lg:grid-cols-[1.1fr_1fr]">
            <Calculator d={base.data} ov={ov} setOv={setOv} lang={lang} pending={sc.isFetching} error={sc.error} />
            <AssumptionsEditor user={user} lang={lang} />
          </div>
        )}
      </div>
    </div>
  );
}

const signed = (v: string, lang: Lang) => `${Number(v) > 0 ? '+' : ''}${fmt(v, 'EUR', lang)}`;

function FxStrip({ d, lang }: { d: Finance; lang: Lang }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-2" data-testid="fx-strip" aria-label={F.fx[lang]}>
      <span className="font-semibold uppercase tracking-wide">{F.fx[lang]}</span>
      {(['EUR', 'BRL', 'RUB', 'CNY'] as const).map((c) => {
        const r = d.fx.currencies[c];
        return <span key={c} className="num">{c} {r?.per_usd ?? F.unavailable[lang]}{r?.as_of ? ` · ${r.as_of}` : ''}{r?.stale ? <Chip tone="risk" className="ml-1">{F.stale[lang]}</Chip> : null}</span>;
      })}
      {d.fx.what_if && <Chip tone="lilac">{KIND.what_if[lang]}</Chip>}
    </div>
  );
}

function Amounts({ a, primary, lang, big = false }: { a: Record<Ccy, string | null> | null | undefined; primary: Ccy; lang: Lang; big?: boolean }) {
  return (
    <div>
      <p className={clsx('num font-bold leading-tight', big ? 'text-2xl' : 'text-base')} data-ccy={primary}>{fmtA(a, primary, lang)}</p>
      <p className="num mt-0.5 flex flex-wrap gap-x-3 text-xs text-ink-2">{CCYS.filter((c) => c !== primary).map((c) => <span key={c} data-ccy={c}>{fmtA(a, c, lang)}</span>)}</p>
    </div>
  );
}

function PersonCard({ name, pf, lang, scenario }: { name: string; pf: PersonFinance; lang: Lang; scenario: string | null }) {
  const p = PRIMARY[name] ?? 'EUR';
  const line = (k: keyof typeof F, a: Record<Ccy, string | null> | null | undefined, note?: string) => (
    <div className="flex items-start justify-between gap-3 border-t border-line py-2">
      <dt className="text-sm text-ink-2">{F[k][lang]}{note && <span className="block text-xs">{note}</span>}</dt>
      <dd className="text-right"><Amounts a={a} primary={p} lang={lang} /></dd>
    </div>
  );
  return (
    <Card data-testid={`finance-card-${name}`} className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="eyebrow">{name} · {p}</p>
          <p className="mt-1 text-sm text-ink-2">{F.projected[lang]}</p>
        </div>
        <Chip tone={pf.complete ? 'good' : 'risk'}>{pf.complete ? F.complete[lang] : `${pf.unknown_items.length} ${F.incomplete[lang]}`}</Chip>
      </div>
      <Amounts a={pf.consumption.projected} primary={p} lang={lang} big />
      {scenario != null && <p className="num text-sm text-lilac">{signed(scenario, lang)} {F.delta[lang]}</p>}
      <dl>
        {line('confirmed', pf.consumption.confirmed)}
        {line('responsibility', pf.payment_responsibility.projected)}
        {line('paid', pf.actual_paid)}
        {line('unpaid', pf.confirmed_unpaid)}
        {line('remaining', pf.estimated_remaining)}
        {line('oop', pf.projected_out_of_pocket_before_settlement)}
        {pf.proposed_settlement && line('settle', pf.proposed_settlement, F.settle_scope[lang])}
        {pf.projected_net_after_settlement && line('net', pf.projected_net_after_settlement)}
      </dl>
      <CategoryBar by={pf.by_category} lang={lang} />
    </Card>
  );
}

const CAT_COLOR: Record<string, string> = { lodging: 'var(--teal)', flight: 'var(--gold)', rail: 'var(--lilac)', transfer: 'var(--ink-2)' };
function CategoryBar({ by, lang }: { by: Record<string, Record<Ccy, string | null>>; lang: Lang }) {
  const parts = Object.entries(by).map(([k, a]) => [k, Number(a.EUR ?? 0)] as const).filter(([, v]) => v > 0);
  const tot = parts.reduce((s, [, v]) => s + v, 0);
  if (!tot) return null;
  return (
    <figure aria-label={F.by_category[lang]}>
      <div className="flex h-2.5 overflow-hidden rounded-full bg-line/60">
        {parts.map(([k, v]) => <span key={k} style={{ width: `${(v / tot) * 100}%`, background: CAT_COLOR[k] ?? 'var(--ink)' }} title={`${CAT[k]?.[lang] ?? k} ${fmt(String(v), 'EUR', lang)}`} />)}
      </div>
      <figcaption className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-ink-2">
        {parts.map(([k, v]) => <span key={k} className="flex items-center gap-1"><i className="inline-block size-2 rounded-full" style={{ background: CAT_COLOR[k] ?? 'var(--ink)' }} />{CAT[k]?.[lang] ?? k} <span className="num">{Math.round((v / tot) * 100)}%</span></span>)}
        <span className="basis-full">{F.by_category[lang]} · EUR · {F.unknown[lang]} ≠ 0</span>
      </figcaption>
    </figure>
  );
}

function CombinedStrip({ d, lang }: { d: Finance; lang: Lang }) {
  const c = d.combined;
  const ok = Object.values(c.reconciliation_difference_eur).every((v) => Number(v) === 0);
  return (
    <Card className="grid gap-3 md:grid-cols-[auto_1fr_1fr] md:items-center" data-testid="finance-combined">
      <p className="eyebrow">{F.combined[lang]}</p>
      <div><p className="text-xs text-ink-2">{F.projected[lang]}</p><Amounts a={c.consumption.projected} primary="EUR" lang={lang} /></div>
      <div className="text-xs text-ink-2">
        <p>{F.confirmed[lang]}: <span className="num">{fmtA(c.consumption.confirmed, 'EUR', lang)}</span></p>
        <p>{F.unallocated[lang]}: <span className="num">{fmtA(c.unallocated.projected, 'EUR', lang)}</span></p>
        <p data-testid="reconciliation" data-ok={ok}>{ok ? '✓' : '✗'} {F.reconciled[lang]} ({Object.values(c.reconciliation_difference_eur).join(' / ')})</p>
      </div>
    </Card>
  );
}

function FilterBar({ d, f, setF, lang }: { d: Finance; f: Filters; setF: (f: Filters) => void; lang: Lang }) {
  const cats = [...new Set(d.expense_rows.map((r) => r.category))];
  const sel = 'min-h-9 rounded-lg border border-line bg-surface px-2 text-sm';
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Filters" data-testid="finance-filters">
      <select className={sel} aria-label={F.who[lang]} value={f.who ?? ''} onChange={(e) => setF({ ...f, who: e.target.value || null })}>
        <option value="">{F.both[lang]}</option>{d.people.map((p) => <option key={p}>{p}</option>)}
      </select>
      <select className={sel} aria-label="Status" value={f.tier} onChange={(e) => setF({ ...f, tier: e.target.value as Filters['tier'] })}>
        <option value="all">{F.all[lang]}</option><option value="confirmed">{KIND.confirmed_booking[lang]}</option><option value="projected">{KIND.planned[lang]}</option><option value="unknown">{KIND.unknown[lang]}</option>
      </select>
      <select className={sel} aria-label={F.category[lang]} value={f.cat} onChange={(e) => setF({ ...f, cat: e.target.value })}>
        <option value="all">{F.all[lang]}</option>{cats.map((c) => <option key={c} value={c}>{CAT[c]?.[lang] ?? c}</option>)}
      </select>
      <select className={sel} aria-label="Currency" value={f.ccy} onChange={(e) => setF({ ...f, ccy: e.target.value as Ccy })} data-testid="finance-ccy">
        {CCYS.map((c) => <option key={c}>{c}</option>)}
      </select>
      <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={f.optional} onChange={(e) => setF({ ...f, optional: e.target.checked })} />{F.show_optional[lang]}</label>
    </div>
  );
}

function Overview({ d, f, lang }: { d: Finance; f: Filters; lang: Lang }) {
  const rows = applyFilters(d.expense_rows, f);
  return (
    <div className="flex flex-col gap-4">
      <UnknownPanel d={d} lang={lang} />
      <Card className="overflow-x-auto p-0">
        <table className="w-full min-w-[720px] text-sm" data-testid="expense-rows">
          <caption className="px-4 pt-3 text-left font-semibold">{F.rows[lang]} <span className="text-ink-2">({rows.length})</span></caption>
          <thead className="text-left text-xs text-ink-2"><tr><th className="px-4 py-2">ID</th><th>{F.category[lang]}</th><th>{F.label[lang]}</th><th>Status</th><th>{F.who[lang]}</th><th className="text-right">{f.ccy}</th><th className="px-4 text-right">{F.basis[lang]}</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.expense_id} className={clsx('border-t border-line', !r.in_baseline && 'text-ink-2')} data-expense={r.expense_id}>
                <td className="num px-4 py-2 text-xs">{r.expense_id}</td>
                <td>{CAT[r.category]?.[lang] ?? r.category}</td>
                <td>{rowLabel(r)}{r.gift && <Chip tone="lilac" className="ml-1">♦ {r.gift.from} → {r.gift.to}</Chip>}{r.alternative_group && !r.selected && <Chip className="ml-1">{F.alt[lang]}</Chip>}{!r.in_baseline && <Chip className="ml-1">{F.excluded[lang]}</Chip>}</td>
                <td><Chip tone={r.tier === 'confirmed' ? 'good' : r.tier === 'unknown' ? 'risk' : 'neutral'}>{KIND[r.kind]?.[lang] ?? r.kind}</Chip></td>
                <td className="text-xs">{r.beneficiaries.join(', ')}{r.payer ? ` · ${F.payer[lang]}: ${r.payer}${r.payer_is_proposal ? ` (${F.proposal[lang]})` : ''}` : ` · ${F.no_payer[lang]}`}</td>
                <td className="num text-right">{fmt(r.amount[f.ccy], f.ccy, lang)}<span className="block text-xs text-ink-2">{r.native.amount != null ? `${r.native.currency} ${r.native.amount}` : ''}</span></td>
                <td className="px-4 text-right text-xs text-ink-2">{r.basis}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}

/** Sanitized export: engine output only (public rows: no reservation codes, ticket numbers or card data — costs.public_row strips them). */
function ExportMenu({ d, lang }: { d: Finance; lang: Lang }) {
  const save = (name: string, body: string, type: string) => {
    const url = URL.createObjectURL(new Blob([body], { type }));
    const a = Object.assign(document.createElement('a'), { href: url, download: name });
    a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  const json = () => save(`orbix-finance-${d.today}.json`, JSON.stringify({ today: d.today, fx: d.fx, per_person: d.per_person, combined: d.combined, settlement: d.settlement, expense_rows: d.expense_rows }, null, 2), 'application/json');
  const csv = () => {
    const cols = ['expense_id', 'category', 'label', 'date_from', 'date_to', 'beneficiaries', 'payer', 'kind', 'tier', 'in_baseline', 'native_amount', 'native_currency', ...CCYS];
    const esc = (v: unknown) => { const s = v == null ? '' : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
    const lines = d.expense_rows.map((r) => [r.expense_id, r.category, rowLabel(r), r.date_from, r.date_to, r.beneficiaries.join(' '), r.payer, r.kind, r.tier, r.in_baseline, r.native.amount, r.native.currency, ...CCYS.map((c) => r.amount[c])].map(esc).join(','));
    save(`orbix-finance-${d.today}.csv`, [cols.join(','), ...lines].join('\n'), 'text/csv');
  };
  return (
    <div className="flex gap-1" role="group" aria-label={F.export[lang]}>
      <Button size="sm" onClick={csv} data-testid="export-csv"><Download size={14} aria-hidden />CSV</Button>
      <Button size="sm" onClick={json} data-testid="export-json"><Download size={14} aria-hidden />JSON</Button>
    </div>
  );
}
