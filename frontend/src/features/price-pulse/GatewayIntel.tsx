import { Card, Chip, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { useGateways, type GatewayRow } from '@/services/api/gateways';

const usd = (v: string | null | undefined) => (v == null ? 'unknown' : `US$ ${Number(v).toLocaleString('en-US', { maximumFractionDigits: 0 })}`);
const sg = (v: string | number) => `${Number(v) > 0 ? '+' : ''}${Number(v).toLocaleString('en-US', { maximumFractionDigits: 1 })}`;
const dm = (iso: string) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;
const hm = (iso: string) => iso.slice(11, 16);
const H = ({ children }: { children: string }) => <p className="text-xs font-semibold uppercase tracking-wide text-ink-2">{children}</p>;
const WHY: Record<string, string> = {
  UNPROTECTED_SELF_TRANSFER: 'separate tickets', TOO_MANY_CONNECTIONS: 'more than 1 connection', MAX_DURATION_EXCEEDED: 'over 24 h', EXCESSIVE_CONNECTION_TIME: 'wait over 8 h',
  OVERNIGHT_AIRPORT_LAYOVER: 'overnight at the airport', AIRPORT_CHANGE_REQUIRED: 'station change', CONNECTION_TIME_RISK: 'connection under 75 min', INSUFFICIENT_BAGGAGE: 'bag under 20 kg', SINGLE_SELLER_OUTLIER: 'one seller only, far below all others',
};
const why = (r: GatewayRow) => r.reasons.filter((x) => WHY[x]).map((x) => WHY[x]).join(', ');
const tone = (s: string) => (s === 'QUALIFIED' ? 'good' : s === 'CONDITIONAL' ? 'risk' : 'bad') as 'good' | 'risk' | 'bad';

function Row({ r }: { r: GatewayRow }) {
  return (
    <tr className="border-t border-line align-top">
      <td className="num py-1.5 pr-2">{r.rank}</td>
      <td className="pr-2"><span className="font-semibold">{r.label}</span><br /><span className="text-xs text-ink-2">{r.gateway} · leaves {dm(r.dep)} {hm(r.dep)} · lands {dm(r.arrives)} {hm(r.arrives)}</span>
        {r.modifies_itinerary.length > 0 && <Chip tone="risk" className="mt-1">changes the itinerary</Chip>}</td>
      <td className="num pr-2">{usd(r.fare_usd)}<span className="block text-xs text-ink-2">{r.fare_native}</span></td>
      <td className="num pr-2">{r.lower_bound ? '≥ ' : ''}{usd(r.effective_usd)}<span className="block text-xs text-ink-2">{sg(r.vs_reference.effective_usd)} vs CA720</span></td>
      <td className="num pr-2">{r.elapsed_h.toFixed(1)} h<span className="block text-xs text-ink-2">{r.connections} stop · {sg(r.vs_reference.elapsed_h)} h</span></td>
      <td className="num pr-2">{usd(r.quality_adjusted_usd)}<span className="block text-xs text-ink-2">{sg(r.vs_reference.quality_adjusted_usd)}</span></td>
      <td><Chip tone={tone(r.status)}>{r.status.toLowerCase()}</Chip><span className="block text-xs text-ink-2">{r.checked_kg ? `${r.checked_kg} kg verified` : 'bag not verified'}</span></td>
    </tr>
  );
}

export function GatewayIntel() {
  const q = useGateways();
  if (q.isLoading) return <Skeleton className="h-48" />;
  if (q.error) return <ErrorNote error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  if (d.status !== 'OK' || !d.ranking || !d.reference) return <Card><p className="text-sm text-ink-2">{d.note ?? 'No gateway data yet.'}</p></Card>;
  const ref = d.reference;
  return (
    <section className="flex min-w-0 flex-col gap-3" aria-label="Asian gateway intelligence">
      <div><p className="eyebrow">Asian gateway intelligence · 14 and 15 Feb 2027</p>
        <p className="text-sm text-ink-2">27 gateways read on Google Flights for both dates; the ten best qualified alternatives to CA720, ranked by quality-adjusted cost (effective cost + burden points × US$ {d.value_usd_per_burden_point}). Fares are list prices; hotel, bag and transfer parts are config estimates. {d.fx_basis}. Nothing is a purchase.</p></div>
      <Card className="flex flex-col gap-2"><H>Reference</H>
        <p className="text-sm"><b>{ref.label}</b>: {usd(ref.fare_usd)} ({ref.fare_native}, 23 kg verified) · {ref.elapsed_h.toFixed(1)} h · effective {usd(ref.effective_usd)} · quality-adjusted {usd(ref.quality_adjusted_usd)}</p></Card>
      <Card className="flex flex-col gap-2"><H>Ten best qualified alternatives</H>
        <div className="overflow-x-auto"><table className="w-full min-w-[46rem] text-sm">
          <thead><tr className="text-left text-xs text-ink-2"><th className="font-normal">#</th><th className="font-normal">Option</th><th className="font-normal">Fare</th><th className="font-normal">Effective cost</th><th className="font-normal">Travel</th><th className="font-normal">Quality-adjusted</th><th className="font-normal">Status</th></tr></thead>
          <tbody>{d.ranking.map((r) => <Row key={r.id} r={r} />)}</tbody></table></div>
        <p className="text-xs text-ink-2">≥ marks a lower bound: the checked-bag allowance is not verified, so that cost is unknown, not zero. "Changes the itinerary" means leaving 15 Feb or entering China after 15 Feb; the confirmed dates are never changed automatically.{d.more_qualified ? ` ${d.more_qualified} more qualified option below the top ten.` : ''}</p></Card>
      <Card className="flex flex-col gap-2"><H>Not qualified (and why)</H>
        <ul className="flex flex-col gap-1.5 text-sm">{d.rejected!.map((r) => (
          <li key={r.id}><b>{r.label}</b> <span className="num text-ink-2">· {usd(r.effective_usd)} · {r.elapsed_h.toFixed(1)} h</span><br /><span className="text-xs text-risk">{why(r) || r.status}</span></li>))}</ul></Card>
      <Card className="flex flex-col gap-2"><H>Entry rules for a Brazilian passport</H>
        <ul className="flex flex-col gap-1.5 text-sm">{d.entry!.map((e) => (
          <li key={e.country}><b>{e.country}</b> <Chip tone={e.confidence === 'MEDIUM_HIGH' ? 'good' : e.confidence === 'NONE' ? 'bad' : 'risk'}>{e.status.replace(/_/g, ' ').toLowerCase()}</Chip>
            <span className="block text-xs text-ink-2">confidence {e.confidence.replace(/_/g, ' ').toLowerCase()}{e.valid_until ? ` · valid to ${e.valid_until}` : ''} · {e.basis}</span></li>))}</ul></Card>
      <details className="min-w-0 max-w-full rounded-xl border border-line bg-surface p-3"><summary className="cursor-pointer text-sm font-semibold">All 27 gateways: cheapest cards read</summary>
        <div className="mt-2 overflow-x-auto"><table className="w-full min-w-[44rem] text-xs"><thead><tr className="text-left text-ink-2"><th className="font-normal">Gateway</th><th className="font-normal">14 Feb</th><th className="font-normal">15 Feb</th><th className="font-normal">Note</th></tr></thead>
          <tbody>{d.scan!.map((s) => (<tr key={s.gw} className="border-t border-line align-top"><td className="py-1 pr-2 font-semibold">{s.gw}<br />tier {s.tier}</td><td className="pr-2">{s.d14}</td><td className="pr-2">{s.d15}</td><td>{s.note}</td></tr>))}</tbody></table></div></details>
      <ul className="list-disc pl-5 text-xs text-ink-2">{d.notes!.map((n) => <li key={n}>{n}</li>)}</ul>
    </section>
  );
}
