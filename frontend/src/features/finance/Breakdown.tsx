import { clsx } from 'clsx';
import { CalendarClock, Gift } from 'lucide-react';
import { Card, Chip } from '@/components/ui/primitives';
import { useItinerary, type Lang } from '@/services/api/itinerary';
import type { Finance } from '@/services/api/finance';
import { Money } from '@/features/itinerary/HotelsMoney';
import { arr, fmtDate } from '@/features/itinerary/i18n';
import { legRoute } from '@/features/acquisitions/model';
import { CAT, F, KIND, fmt, fmtA } from './i18n';
import { UnknownPanel, applyFilters, type Filters } from './shared';

const th = 'px-3 py-2 font-medium';
const kindChip = (kind: string, tier: string, lang: Lang) => <Chip tone={tier === 'confirmed' ? 'good' : tier === 'unknown' ? 'risk' : 'neutral'}>{KIND[kind]?.[lang] ?? kind}</Chip>;
const payerText = (p: string | null, prop: boolean, lang: Lang) => (p ? `${p}${prop ? ` (${F.proposal[lang]})` : ''}` : F.undecided[lang]);

/** Accommodation: per-hotel room-night and person-night, weighted averages (engine method), coverage and city ranking. */
export function Accommodation({ d, f, lang }: { d: Finance; f: Filters; lang: Lang }) {
  const a = d.accommodation;
  const keep = new Set(applyFilters(d.expense_rows, { ...f, cat: 'lodging' }).map((r) => r.expense_id));
  const hotels = a.hotels.filter((h) => keep.has(h.expense_id));
  const c = f.ccy;
  return (
    <div className="flex flex-col gap-4" data-testid="finance-lodging">
      <div className="grid gap-3 md:grid-cols-3">
        {Object.entries(a.weighted_person_night).filter(([p]) => !f.who || p === f.who).map(([p, w]) => (
          <Card key={p} data-testid={`weighted-${p}`}>
            <p className="eyebrow">{p}</p>
            <p className="mt-1 text-xs text-ink-2">{F.weighted[lang]}</p>
            <p className="num text-xl font-bold">{fmtA(w.value, c, lang)}</p>
            <p className="num text-xs text-ink-2">{fmtA(w.cost, c, lang)} / {w.nights} {F.nights[lang]}</p>
          </Card>
        ))}
        <Card>
          <p className="eyebrow">{F.party_rn[lang]}</p>
          <p className="num mt-1 text-xl font-bold">{fmtA(a.party_room_night.value, c, lang)}</p>
          <p className="num text-xs text-ink-2" data-testid="coverage">{a.coverage.nights_with_price}/{a.coverage.nights_total} {F.coverage[lang]}</p>
        </Card>
      </div>
      <p className="text-xs text-ink-2">{a.method}</p>
      <Card className="overflow-x-auto p-0">
        <table className="w-full min-w-[820px] text-sm">
          <thead className="text-left text-xs text-ink-2"><tr><th className={th}>{F.t_lodging[lang]}</th><th>{F.nights[lang]}</th><th>Status</th><th>{F.who[lang]}</th><th className="text-right">{F.party[lang]}</th><th className="text-right">{F.room_night[lang]}</th><th className="text-right">{F.person_night[lang]}</th><th className="px-3 text-right">{F.per_person[lang]}</th></tr></thead>
          <tbody>
            {hotels.map((h) => (
              <tr key={h.expense_id} data-hotel={h.expense_id} className={clsx('border-t border-line align-top', (h.optional || h.gift) && 'text-ink-2')}>
                <td className="px-3 py-2"><span className="font-semibold">{h.city}</span> · {h.name ?? F.unknown[lang]}<span className="block text-xs text-ink-2">{h.stay_id} · {fmtDate(h.checkin, lang)} → {fmtDate(h.checkout, lang)}</span>
                  {h.gift && <Chip tone="lilac" className="mt-1"><Gift size={11} aria-hidden /> {h.gift.from} → {h.gift.to}</Chip>}
                  {a.lowest === h.expense_id && <Chip tone="good" className="ml-1 mt-1">min</Chip>}{a.highest === h.expense_id && <Chip tone="gold" className="ml-1 mt-1">max</Chip>}</td>
                <td className="num">{h.nights ?? '—'} · {h.guests ?? '?'}👤</td>
                <td>{kindChip(h.kind, h.tier, lang)}</td>
                <td className="text-xs">{payerText(h.payer, h.payer_is_proposal, lang)}</td>
                <td className="num text-right">{fmtA(h.total, c, lang)}<span className="block text-xs text-ink-2">{h.native.amount != null ? `${h.native.currency} ${h.native.amount}` : ''}</span></td>
                <td className="num text-right">{fmtA(h.room_night, c, lang)}</td>
                <td className="num text-right">{fmtA(h.person_night, c, lang)}</td>
                <td className="num px-3 text-right text-xs">{Object.entries(h.per_person).filter(([, v]) => v[c] !== '0.00').map(([p, v]) => <span key={p} className="block">{p}: {fmtA(v, c, lang)}</span>)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      {a.city_ranking.length > 0 && (
        <Card>
          <p className="font-semibold">{F.room_night[lang]} ↑</p>
          <ol className="mt-2 flex flex-col gap-1.5">
            {a.city_ranking.map((x) => {
              const max = Number(a.city_ranking[a.city_ranking.length - 1].room_night.EUR ?? 1);
              return (
                <li key={x.expense_id} className="grid grid-cols-[8rem_1fr_auto] items-center gap-2 text-sm">
                  <span className="truncate">{x.city}</span>
                  <span className="h-2 rounded-full bg-teal" style={{ width: `${(Number(x.room_night.EUR) / max) * 100}%` }} aria-hidden />
                  <span className="num text-xs">{fmtA(x.room_night, c, lang)}</span>
                </li>
              );
            })}
          </ol>
        </Card>
      )}
    </div>
  );
}

/** Transport: one row per obligation — a round-trip bundle stays one row; an unselected alternative is listed as comparison only. */
export function Transport({ d, f, lang }: { d: Finance; f: Filters; lang: Lang }) {
  const keep = new Set(applyFilters(d.expense_rows, f).map((r) => r.expense_id));
  const legs = d.transport.legs.filter((l) => keep.has(l.expense_id));
  const c = f.ccy;
  const it = useItinerary().data;
  const routeOf = (ids: string[]) => (it ? ids.map((id) => it.legs.find((x) => x.id === id)).filter(Boolean).map((x) => legRoute(x!, it.stays, lang)).join(' · ') || '—' : '—');
  return (
    <div className="flex flex-col gap-4" data-testid="finance-transport">
      <Card className="overflow-x-auto p-0">
        <table className="w-full min-w-[820px] text-sm">
          <thead className="text-left text-xs text-ink-2"><tr><th className={th}>ID</th><th>{F.t_transport[lang]}</th><th>Status</th><th>{F.who[lang]}</th><th className="text-right">{F.party[lang]}</th><th className="px-3 text-right">{F.per_person[lang]}</th></tr></thead>
          <tbody>
            {legs.map((l) => (
              <tr key={l.expense_id} data-leg={l.leg_ids.join('+')} className={clsx('border-t border-line align-top', !l.in_baseline && 'text-ink-2')}>
                <td className="num px-3 py-2 text-xs">{l.leg_ids.join(' + ') || l.expense_id}</td>
                <td>{CAT[l.mode]?.[lang] ?? l.mode} · {l.route ? l.route.map(arr).join(' → ') : routeOf(l.leg_ids)}<span className="block text-xs text-ink-2">{fmtDate(l.date_from, lang)}{l.date_to && l.date_to !== l.date_from ? ` → ${fmtDate(l.date_to, lang)}` : ''}</span>
                  {l.segment_prices && <Chip tone="gold" className="mt-1" >{F.bundle[lang]}</Chip>}
                  {l.alternative_group && !l.selected && <Chip className="mt-1">{F.alt[lang]}</Chip>}
                  {l.evidence.target_per_person != null && <span className="block text-xs text-ink-2">{F.target[lang]}: {String(l.evidence.target_currency ?? '')} {String(l.evidence.target_per_person)} {F.per_person[lang]}</span>}</td>
                <td>{kindChip(l.kind, l.tier, lang)}{typeof l.evidence.observed_at === 'string' && <span className="block text-xs text-ink-2">{F.observed[lang]} {l.evidence.observed_at.slice(0, 10)}</span>}</td>
                <td className="text-xs">{l.travelers.join(', ')}<span className="block">{F.payer[lang]}: {payerText(l.payer, l.payer_is_proposal, lang)}</span></td>
                <td className="num text-right">{fmtA(l.party, c, lang)}<span className="block text-xs text-ink-2">{l.native.amount != null ? `${l.native.currency} ${l.native.amount}` : ''}</span></td>
                <td className="num px-3 text-right text-xs">{Object.entries(l.per_person).filter(([, v]) => v).map(([p, v]) => <span key={p} className="block">{p}: {fmtA(v, c, lang)}</span>)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
      <div className="grid gap-3 md:grid-cols-2">
        {Object.entries(d.transport.subtotal).filter(([p]) => !f.who || p === f.who).map(([p, s]) => (
          <Card key={p} data-testid={`transport-subtotal-${p}`}>
            <p className="eyebrow">{p} · {F.subtotal[lang]}</p>
            <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 text-sm">
              {(['flight', 'rail', 'transfer'] as const).map((k) => [<dt key={`${k}t`} className="text-ink-2">{CAT[k][lang]}</dt>, <dd key={`${k}d`} className="num text-right">{fmtA(s[k], c, lang)}</dd>])}
            </dl>
          </Card>
        ))}
      </div>
    </div>
  );
}

/** Payments & settlement: what was actually paid and when, what is due, gifts, and the four ledger views (same component as /itinerary). */
export function Payments({ d, f, lang }: { d: Finance; f: Filters; lang: Lang }) {
  const it = useItinerary();
  const c = f.ccy;
  const flows = d.cashflows.filter((x) => !f.who || x.payer === f.who);
  const s = d.settlement;
  const gifts = d.expense_rows.filter((r) => r.gift);
  return (
    <div className="flex flex-col gap-4" data-testid="finance-payments">
      <div className="grid gap-3 md:grid-cols-2">
        <Card>
          <p className="eyebrow">{F.settle[lang]}</p>
          {(['confirmed_commitments', 'projected_shared_costs'] as const).map((k) => {
            const v = s[k];
            return <p key={k} className="mt-2 text-sm"><span className="text-ink-2">{k === 'confirmed_commitments' ? F.confirmed[lang] : F.projected[lang]}: </span>
              <span className="num font-semibold">{v ? `${v.from} ${F.owes[lang]} ${v.to} ${fmt(v.amount, 'EUR', lang)}` : '—'}</span></p>;
          })}
          <p className="mt-2 text-xs text-ink-2">{F.settle_scope[lang]}</p>
        </Card>
        <Card>
          <p className="eyebrow flex items-center gap-1"><Gift size={12} aria-hidden />{CAT.other[lang]}</p>
          {gifts.length ? gifts.map((g) => <p key={g.expense_id} className="mt-2 text-sm">{g.name ?? g.expense_id} · {g.gift!.from} → {g.gift!.to} · <span className="num">{fmtA(g.amount, c, lang)}</span>{!g.in_baseline && <Chip className="ml-1">{F.excluded[lang]}</Chip>}</p>) : <p className="mt-2 text-sm text-ink-2">—</p>}
        </Card>
      </div>
      <Card>
        <p className="flex items-center gap-1.5 font-semibold"><CalendarClock size={16} aria-hidden />{F.calendar[lang]}</p>
        <ol className="mt-3 flex flex-col" data-testid="cashflows">
          {flows.map((x, i) => (
            <li key={`${x.expense_id}-${i}`} className="grid grid-cols-[5.5rem_1fr_auto] items-start gap-3 border-t border-line py-2 text-sm">
              <span className="num text-xs text-ink-2">{x.date ?? F.unknown[lang]}</span>
              <span>{x.expense_id} · {x.payer} <Chip tone={x.status === 'paid' ? 'good' : 'gold'}>{x.status}</Chip></span>
              <span className="num text-right">{fmtA(x.amount, c, lang)}<span className="block text-xs text-ink-2">{x.native.currency} {x.native.amount ?? '?'}</span></span>
            </li>
          ))}
        </ol>
      </Card>
      <UnknownPanel d={d} lang={lang} />
      <Card data-testid="finance-ledger4">
        <p className="font-semibold">{F.ledger4[lang]}</p>
        {it.data ? <div className="mt-2"><Money it={it.data} lang={lang} share={false} /></div> : <p className="text-sm text-ink-2">…</p>}
      </Card>
    </div>
  );
}
