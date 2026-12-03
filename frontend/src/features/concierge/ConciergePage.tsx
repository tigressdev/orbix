import { useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { Card, Chip, Empty, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { useConcierge, type ConciergeOption, type ConciergeRoute, type Eligibility, type QualityPremium } from '@/services/api/concierge';

const STATUS: Record<Eligibility, { label: string; tone: 'good' | 'gold' | 'neutral' | 'bad' | 'teal' }> = {
  QUALIFIED: { label: 'Qualified', tone: 'good' }, CONDITIONAL: { label: 'Conditional', tone: 'gold' },
  ACCEPTED_EXCEPTION: { label: 'Accepted exception', tone: 'teal' }, UNKNOWN: { label: 'Unknown', tone: 'neutral' },
  REJECTED: { label: 'Rejected', tone: 'bad' },
};
const REASON: Record<string, string> = {
  MAX_DURATION_EXCEEDED: 'over 24 h', TOO_MANY_CONNECTIONS: 'more than 1 connection', EXCESSIVE_CONNECTION_TIME: 'connection over 8 h',
  EXCLUDED_TRANSIT_COUNTRY: 'excluded transit country', EXCLUDED_TRANSIT_AIRPORT: 'excluded transit airport',
  OVERNIGHT_AIRPORT_LAYOVER: 'overnight airport layover', UNPROTECTED_SELF_TRANSFER: 'self-transfer (separate tickets)',
  AIRPORT_CHANGE_REQUIRED: 'airport change', INSUFFICIENT_BAGGAGE: 'checked bag below 20 kg', CONNECTION_TIME_RISK: 'tight connection',
  BAGGAGE_UNKNOWN: 'bag weight not shown', TICKETING_UNKNOWN: 'single ticket not confirmed', UNVERIFIED_FARE: 'fare not verified',
  OVERNIGHT_LAYOVER_UNKNOWN: 'night layover not ruled out', LONG_CONNECTION: 'long connection', CONNECTION_TIME_UNKNOWN: 'connection time unknown',
  DURATION_UNKNOWN: 'duration unknown', TRANSIT_COUNTRY_UNKNOWN: 'transit country unknown',
};
const reason = (r: string) => { const [code, ap] = r.split(':'); return `${REASON[code] ?? code.replace(/_/g, ' ').toLowerCase()}${ap ? ` (${ap})` : ''}`; };
const usd = (v: number | null | undefined) => (v == null ? 'UNKNOWN' : `$${v.toLocaleString('en-US', { maximumFractionDigits: 2 })}`);
const hhmm = (iso: string | null) => (iso ? iso.slice(11, 16) : '—');
const hrs = (h: number | null) => (h == null ? 'UNKNOWN' : `${Math.floor(h)}h${String(Math.round((h % 1) * 60)).padStart(2, '0')}`);
const via = (o: ConciergeOption) => (o.nonstop ? 'Nonstop' : o.layovers.map((l) => `${l.airport} ${l.minutes == null ? '?' : hrs(l.minutes / 60)}`).join(' · '));

function Premium({ p, route }: { p: QualityPremium; route: ConciergeRoute }) {
  const name = (id: string) => { const o = route.options.find((x) => x.id === id); return o ? `${o.nonstop ? 'nonstop' : via(o)} ${hhmm(o.dep)} (${o.source})` : id; };
  return (
    <Card className="flex flex-col gap-2">
      <p className="eyebrow">Quality premium</p>
      <p className="text-sm">Direct <b>{name(p.better)}</b> versus <b>{name(p.versus)}</b>{p.versus_status !== 'QUALIFIED' && <span className="text-ink-2"> ({STATUS[p.versus_status].label.toLowerCase()})</span>}</p>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div><p className="text-xs text-ink-2">Premium</p><p className="num display text-xl font-semibold">{usd(p.premium)}</p><p className="text-xs text-ink-2">+{p.premium_pct}%</p></div>
        <div><p className="text-xs text-ink-2">Hours gained</p><p className="num display text-xl font-semibold">{hrs(p.hours_saved)}</p>
          <p className="text-xs text-ink-2">{hrs(p.transit_hours_saved)} transit{p.destination_hours_preserved > 0 ? ` + ${hrs(p.destination_hours_preserved)} at destination` : ''}</p></div>
        <div><p className="text-xs text-ink-2">Cost per hour</p><p className="num display text-xl font-semibold">{usd(p.usd_per_hour_saved)}</p><p className="text-xs text-ink-2">{p.connections_removed} connection(s) removed</p></div>
        <div><p className="text-xs text-ink-2">Default threshold</p>
          <p className="mt-1">{p.within_default_wtp == null ? <Chip>Unknown</Chip> : p.within_default_wtp ? <Chip tone="good">Worth it</Chip> : <Chip tone="risk">Above threshold</Chip>}</p></div>
      </div>
    </Card>
  );
}

function OptionRow({ o, picked }: { o: ConciergeOption; picked: string[] }) {
  const s = STATUS[o.status];
  return (
    <li className="flex flex-col gap-1 border-t border-line py-3 first:border-t-0">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="num display w-20 text-lg font-semibold">{usd(o.price)}</span>
        <span className="num text-sm">{hhmm(o.dep)} → {hhmm(o.arr)}</span>
        <span className="text-sm text-ink-2">{hrs(o.elapsed_h)} · {via(o)}</span>
        <span className="ml-auto flex flex-wrap gap-1"><Chip tone={s.tone}>{s.label}</Chip>{picked.map((p) => <Chip key={p} tone="teal">{p}</Chip>)}</span>
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-2">
        <span>Burden {o.burden}</span><span>Confidence {Math.round(o.confidence * 100)}%</span>
        <span>Bag {o.checked_kg == null ? 'unknown' : `${o.checked_kg} kg`}</span>
        <span>{o.ticketing == null ? (o.nonstop ? 'single flight' : 'ticketing unknown') : o.ticketing === 'single' ? 'single ticket' : 'separate tickets'}</span>
        <span>{o.source}</span>
      </div>
      {o.reasons.filter((r) => r !== 'UNVERIFIED_FARE').length > 0 && (
        <p className={`text-xs ${o.status === 'REJECTED' ? 'text-bad' : 'text-ink-2'}`}>{o.reasons.filter((r) => r !== 'UNVERIFIED_FARE').map(reason).join(' · ')}</p>
      )}
    </li>
  );
}

function RoutePanel({ r }: { r: ConciergeRoute }) {
  const [showRejected, setShowRejected] = useState(false);
  const conditional = r.picks.some((p) => p.basis === 'CONDITIONAL_ONLY');
  const label = (l: string) => (conditional ? l.replace(' qualified', ' candidate') : l);
  const pickedBy = (id: string) => r.picks.filter((p) => p.id === id).map((p) => label(p.label.split(' (')[0]));
  // one card per option: several labels can point at the same flight (e.g. the only qualified nonstop)
  const groups = [...new Set(r.picks.map((p) => p.id))].map((id) => ({ id, picks: r.picks.filter((p) => p.id === id) }));
  const visible = r.options.filter((o) => showRejected || o.status !== 'REJECTED');
  return (
    <section className="flex flex-col gap-3" aria-label={r.route}>
      <div className="flex flex-wrap items-baseline gap-2">
        <h2 className="display text-2xl font-semibold">{r.route}</h2>
        <span className="text-sm text-ink-2">{r.counts.QUALIFIED} qualified · {r.counts.CONDITIONAL} conditional · {r.counts.REJECTED} rejected</span>
      </div>
      {r.picks.length === 0 ? <Empty title="No option passes the policy">Nothing is recommended; the policy is never relaxed silently.</Empty> : (
        <div className="flex flex-col gap-2">
          {conditional && <Chip tone="gold" className="self-start">No fully qualified option yet: picks below are conditional</Chip>}
          <div className="grid gap-2 sm:grid-cols-2">
            {groups.map(({ id, picks }) => {
              const o = r.options.find((x) => x.id === id);
              return (
                <Card key={id} className={`flex flex-col gap-1 ${groups.length === 1 ? 'sm:col-span-2' : ''}`}>
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="text-sm font-semibold">{picks.map((p) => label(p.label)).join(' · ')}</p>
                    <span className="num shrink-0 font-semibold">{usd(picks[0].price)}</span>
                  </div>
                  {o && <p className="num text-xs">{hhmm(o.dep)} → {hhmm(o.arr)} · {hrs(o.elapsed_h)} · {via(o)} · {o.source}</p>}
                  <ul className="text-xs text-ink-2">{picks.map((p) => <li key={p.kind}>{p.why.split(' Conditional:')[0]}</li>)}</ul>
                  {picks[0].why.includes(' Conditional:') && <p className="text-xs text-risk">Conditional: {picks[0].why.split(' Conditional: ')[1]}</p>}
                </Card>
              );
            })}
          </div>
        </div>
      )}
      {r.premium && <Premium p={r.premium} route={r} />}
      <Card>
        <ul>{visible.map((o) => <OptionRow key={o.id} o={o} picked={pickedBy(o.id)} />)}</ul>
        {r.counts.REJECTED > 0 && (
          <button className="mt-2 text-sm font-semibold text-teal" onClick={() => setShowRejected((v) => !v)} aria-expanded={showRejected}>
            {showRejected ? 'Hide' : 'Show'} {r.counts.REJECTED} rejected option{r.counts.REJECTED > 1 ? 's' : ''}
          </button>
        )}
      </Card>
    </section>
  );
}

/** Quali-T Flight Concierge: eligibility first, then ranking. Read-only; no purchase action. */
export default function ConciergePage() {
  const q = useConcierge();
  if (q.isLoading) return <div className="mx-auto flex max-w-3xl flex-col gap-3"><Skeleton className="h-16 w-2/3" /><Skeleton className="h-64" /><Skeleton className="h-48" /></div>;
  if (q.error) return <ErrorNote error={q.error} onRetry={() => q.refetch()} />;
  const d = q.data!;
  const p = d.policy;
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div>
        <p className="eyebrow">ORBIX Quali-T</p>
        <h1 className="display text-4xl font-semibold leading-tight">Flight concierge</h1>
        <p className="mt-1 text-ink-2">Travel better, not just cheaper. Options are checked against your policy first, then ranked.</p>
      </div>
      <Card className="flex flex-col gap-2">
        <p className="flex items-center gap-2 text-sm font-semibold"><ShieldCheck size={16} className="text-teal" aria-hidden />Policy {d.profile} v{d.version}</p>
        <div className="flex flex-wrap gap-1.5">
          <Chip>≤ {p.max_total_h} h total</Chip><Chip>≤ {p.max_connections} connection</Chip><Chip>connection ≤ {p.max_connection_h} h</Chip>
          <Chip>bag ≥ {p.min_checked_kg} kg</Chip>{p.no_overnight_layover && <Chip>no overnight airport layover</Chip>}
          {p.no_self_transfer && <Chip>no self-transfer</Chip>}<Chip>no transit: {[...p.excluded_countries, ...p.excluded_airports].join(', ')}</Chip>
          <Chip>worth it ≤ ${p.wtp_usd_per_hour}/h gained</Chip>
        </div>
        <p className="text-xs text-ink-2">{d.note} Data: {d.data_file}.</p>
      </Card>
      {d.routes.map((r) => <RoutePanel key={r.route} r={r} />)}
      {d.coverage.length > 0 && (
        <section className="flex flex-col gap-2" aria-label="Source coverage">
          <h2 className="display text-2xl font-semibold">Source coverage</h2>
          <Card className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-ink-2"><th className="py-1 pr-3">Route</th><th className="pr-3">Source</th><th className="pr-3">Status</th><th className="pr-3">Min qualified</th><th>Note</th></tr></thead>
              <tbody>{d.coverage.map((c, i) => (
                <tr key={i} className="border-t border-line align-top">
                  <td className="py-1.5 pr-3">{c.route}</td><td className="pr-3">{c.source}</td>
                  <td className="pr-3"><Chip tone={c.status === 'OK' ? 'good' : c.status.startsWith('ZERO') ? 'bad' : 'neutral'}>{c.status}</Chip></td>
                  <td className="num pr-3">{c.min_qualified_usd || '—'}</td><td className="text-xs text-ink-2">{c.note}</td>
                </tr>))}
              </tbody>
            </table>
          </Card>
        </section>
      )}
    </div>
  );
}
