import { Card, Chip, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { useCa720, type Fare } from '@/services/api/ca720';

const n = (v: string | null | undefined, d = 0) => (v == null ? 'unknown' : Number(v).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }));
const huf = (v: string | null | undefined) => (v == null ? 'unknown' : `HUF ${n(v)}`);
const usd = (v: string | null | undefined) => (v == null ? 'unknown' : `US$ ${n(v, v.includes('.') ? 2 : 0)}`);
const eur = (v: string | null | undefined) => (v == null ? 'unknown' : `€ ${n(v, 2)}`);
const brl = (v: string | null | undefined) => (v == null ? 'unknown' : `R$ ${n(v, 2)}`);
const sg = (v: string | null | undefined, s = '') => (v == null ? '—' : `${Number(v) > 0 ? '+' : ''}${n(v, 2)}${s}`);
const dm = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
const hm = (iso: string) => iso.slice(11, 16);
const H = ({ children }: { children: string }) => <p className="text-xs font-semibold uppercase tracking-wide text-ink-2">{children}</p>;

function FareTable({ fares }: { fares: Fare[] }) {
  const order = [...fares].sort((a, b) => (a.cabin === b.cabin ? Number(a.latest.huf) - Number(b.latest.huf) : a.cabin === 'ECONOMY' ? -1 : 1));
  return (
    <div className="overflow-x-auto"><table className="w-full min-w-[34rem] text-sm">
      <thead><tr className="text-left text-xs text-ink-2"><th className="font-normal">Fare</th><th className="font-normal">Native price</th><th className="font-normal">USD · EUR (ECB)</th><th className="font-normal">Bags</th><th className="font-normal">Change / refund</th><th className="font-normal">Miles</th></tr></thead>
      <tbody>{order.map((f) => (
        <tr key={f.product + f.family} className="border-t border-line align-top">
          <td className="py-1.5 pr-2"><span className="font-semibold">{f.family}</span>{f.cabin === 'PREMIUM_ECONOMY' && <Chip tone="neutral" className="ml-1">separate product</Chip>}<br /><span className="text-xs text-ink-2">class {f.class ?? '?'} · {dm(f.latest.at)} {hm(f.latest.at)}</span></td>
          <td className="num pr-2">{huf(f.latest.huf)}{f.latest.change_huf != null && <span className="block text-xs text-ink-2">{Number(f.latest.change_huf) === 0 ? 'unchanged' : `${sg(f.latest.change_huf)} (${sg(f.latest.change_pct, '%')})`} · {f.series.length} reads</span>}
            {f.advertised_reference_huf && <span className="block text-xs text-ink-2" title={f.reference_note}>advertised reference <s>{huf(f.advertised_reference_huf)}</s></span>}</td>
          <td className="num pr-2">{usd(f.latest.usd)}<span className="block text-xs text-ink-2">{eur(f.latest.eur)}</span></td>
          <td className="pr-2 text-xs">{f.baggage ?? '—'}</td>
          <td className="pr-2 text-xs">{f.change_fee ?? '—'} / {f.refund_fee === 'NOT_PERMITTED' ? 'not permitted' : f.refund_fee ?? '—'}</td>
          <td className="text-xs">{f.miles ?? '—'}</td>
        </tr>))}</tbody>
    </table></div>
  );
}

export function Ca720Official() {
  const q = useCa720();
  if (q.isLoading) return <Skeleton className="h-64" />;
  if (q.error) return <ErrorNote error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  if (d.status !== 'OK') return <Card><p className="text-sm text-ink-2">{d.note ?? 'No official observations yet.'}</p></Card>;
  const std = d.fares.find((f) => f.target);
  const t = std?.target;
  const cq = d.cabin_quality;
  return (
    <section className="flex flex-col gap-3" aria-label="CA720 official storefront">
      <div><p className="eyebrow">CA720 · Air China Hungary (official)</p>
        <p className="text-sm text-ink-2">Native HUF as read. USD and EUR are ECB reference conversions with the rate of each reading day: HUF/USD {n(d.fx_today?.huf_per_usd, 2)}, USD/EUR {n(d.fx_today?.usd_per_eur, 4)}, BRL/USD {n(d.fx_today?.brl_per_usd, 4)} ({d.day && dm(d.day)}).
          Revolut USD→HUF and EUR→HUF execution rates: <b>{d.execution_rates?.status === 'RECORDED' ? 'recorded' : 'unknown'}</b>. The crossed-out price is shown as an advertised reference and never enters a series. Nothing here is a purchase.</p></div>
      <Card className="flex flex-col gap-3"><H>Fares, 14 Feb · BUD 19:35 → PEK 11:40 · Boeing 787-9</H><FareTable fares={d.fares} /></Card>

      {t && <Card className="flex flex-col gap-2"><H>USD 550 target, after normalization</H>
        <p className="text-sm"><span className="num display text-2xl font-bold">{usd(t.price_usd)}</span> <Chip tone={t.met ? 'good' : 'bad'}>{t.met ? 'target met' : `${sg(t.gap_usd)} (${sg(t.gap_pct, '%')}) above`}</Chip></p>
        <ul className="list-disc pl-5 text-sm text-ink-2">
          <li>Today the target equals <b className="text-ink">{huf(t.target_in_huf_today)}</b> (€ {n(t.target_in_eur_today, 2)}): the fare would have to fall {huf(t.fare_drop_needed_huf)} ({n(t.fare_drop_needed_pct, 1)}%).</li>
          <li>At the same fare, HUF/USD would have to reach {n(t.huf_per_usd_needed_for_same_fare, 2)}, {sg(t.fx_move_needed_pct, '%')} from {n(t.huf_per_usd, 2)}.</li>
        </ul></Card>}

      {d.brl_economy_standard && <Card className="flex flex-col gap-2"><H>Economy Standard in BRL: historical vs replacement</H>
        <div className="grid gap-2 sm:grid-cols-2">{(['USD', 'EUR'] as const).map((k) => { const b = d.brl_economy_standard![k]; return b ? (
          <div key={k} className="rounded-lg border border-line p-2 text-sm"><p className="font-semibold">Through the {k} balance ({k === 'USD' ? usd(b.amount) : eur(b.amount)})</p>
            <p className="num">Historical {brl(b.historical_gross_brl)} <span className="text-xs text-ink-2">(net of cashback {brl(b.historical_net_brl)}) at {n(b.lot_gross_rate, 4)}</span></p>
            <p className="num">Replacement {brl(b.replacement_brl)} <span className="text-xs text-ink-2">at {n(b.replacement_rate, 4)}</span></p></div>) : null; })}</div>
        <p className="text-xs text-ink-2">Lot basis from the ledger (estimates, not reconciled with Revolut). {d.execution_rates?.note}</p></Card>}

      {d.spread && <Card className="flex flex-col gap-2"><H>Direct vs OTA, Economy Standard 14 Feb</H>
        <div className="overflow-x-auto"><table className="w-full min-w-[30rem] text-sm"><thead><tr className="text-left text-xs text-ink-2"><th className="font-normal">Official read</th><th className="font-normal">Official in USD</th><th className="font-normal">Trip.com</th><th className="font-normal">Google Flights</th></tr></thead>
          <tbody>{[...d.spread.economy_standard].reverse().map((r) => (
            <tr key={r.official_at} className="border-t border-line align-top"><td className="py-1">{dm(r.official_at)} {hm(r.official_at)}<br /><span className="text-xs text-ink-2">{huf(r.official_huf)}</span></td><td className="num">{usd(r.official_usd)}</td>
              {r.ota.map((o) => <td key={o.provider} className="num">{o.usd == null ? 'unknown' : <>{usd(o.usd)}<span className="block text-xs text-ink-2">{sg(o.spread_usd)} ({sg(o.spread_pct, '%')}) · read {o.at ? hm(o.at) : ''}</span></>}</td>)}</tr>))}</tbody></table></div>
        <p className="text-xs text-ink-2">OTA minus official at the ECB rate. Whether the official list price includes every tax is unverified (checkout not opened). {d.spread.note}.</p></Card>}

      {d.upgrade && cq && <Card className="flex flex-col gap-3"><H>Premium Economy: upgrade cost and cabin</H>
        <div className="overflow-x-auto"><table className="w-full min-w-[30rem] text-sm"><thead><tr className="text-left text-xs text-ink-2"><th className="font-normal">Versus</th><th className="font-normal">Upgrade (HUF)</th><th className="font-normal">USD · EUR</th><th className="font-normal">Per flight hour ({n(cq.flight_hours, 2)} h)</th></tr></thead>
          <tbody>{d.upgrade.map((u) => (<tr key={u.versus} className="border-t border-line"><td className="py-1">{u.versus}</td><td className="num">{sg(u.upgrade_huf)} ({sg(u.upgrade_pct, '%')})</td><td className="num">{usd(u.upgrade_usd)} · {eur(u.upgrade_eur)}</td><td className="num">{u.premium_costs_more ? usd(u.usd_per_flight_hour) : 'premium is cheaper'}</td></tr>))}</tbody></table></div>
        <div className="grid gap-2 text-sm sm:grid-cols-2">
          <div><p className="font-semibold">Gained</p><ul className="list-disc pl-5 text-ink-2">{cq.benefits_gained.map((b) => <li key={b}>{b}</li>)}</ul></div>
          <div><p className="font-semibold">Costs more</p><ul className="list-disc pl-5 text-ink-2">{cq.benefits_lost.map((b) => <li key={b}>{b}</li>)}</ul></div>
        </div>
        <div className="rounded-lg border border-line p-2 text-sm"><p className="font-semibold">Comfort score <Chip tone="risk" className="ml-1">{cq.comfort.status.replace('_', ' ').toLowerCase()}</Chip></p>
          <p className="text-xs text-ink-2">{cq.note}. Quality premium: {cq.quality_premium_status.replace(/_/g, ' ').toLowerCase()}.</p>
          <p className="mt-1 text-xs"><b>Verified (airline):</b> {Object.entries(cq.verified).map(([k, v]) => `${k.replace(/_/g, ' ')}: ${v.value}`).join(' · ')}.</p>
          <p className="text-xs"><b>Not verified:</b> {cq.unverified.join('; ')}.</p>
          <p className="text-xs text-ink-2">Third parties disagree, so none is used: {cq.third_party_conflicting.map((c) => `${c.source}: ${c.claim}`).join(' | ')}.</p></div></Card>}

      {d.departure_test && <Card className="flex flex-col gap-2"><H>Leaving 14 vs 15 Feb (official site, price test only)</H>
        <div className="grid gap-2 sm:grid-cols-2">{d.departure_test.map((x) => (
          <div key={x.date} className="rounded-lg border border-line p-2 text-sm"><p className="font-semibold">{dm(x.date)}</p>
            <p>{x.ca720_not_in_results ? <Chip tone="risk">no CA720 in the results (Monday)</Chip> : x.ca720_nonstop.offered ? <>CA720 nonstop from <b className="num">{huf(x.ca720_nonstop.huf)}</b> ({x.ca720_nonstop.family})</> : 'CA720 unknown'}</p>
            {x.cheapest_connection && <p className="text-xs text-ink-2">Cheapest connection {huf(x.cheapest_connection.huf)} ≈ {usd(x.cheapest_connection.usd)}: {x.cheapest_connection.itinerary?.flights} {x.cheapest_connection.itinerary?.dep} → {x.cheapest_connection.itinerary?.arr} (+1), {x.cheapest_connection.itinerary?.duration}, {x.cheapest_connection.itinerary?.layover}. Bag allowance of this fare not opened.</p>}
            <p className="text-xs">Arrives in Beijing {x.arrives ? dm(x.arrives) : '—'} {x.meets_entry_target == null ? '' : x.meets_entry_target ? <Chip tone="good">meets the 15 Feb entry target</Chip> : <Chip tone="bad">misses the 15 Feb entry target</Chip>}</p></div>))}</div>
        <p className="text-xs text-ink-2">Anchors stay as defined; a change of date needs your explicit approval.</p></Card>}
    </section>
  );
}
