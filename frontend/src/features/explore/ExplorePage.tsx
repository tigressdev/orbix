import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ArrowLeft, Gift } from 'lucide-react';
import { Card, Chip, Empty, ErrorNote, Skeleton } from '@/components/ui/primitives';
import { useStudio } from '@/stores/studio';
import { useExplore, type Category, type Collection, type ExploreData, type Portfolio } from '@/services/api/explore';
import { DestinationCard, ExperienceCard, HotelCard, RELATION, STATUS_LABEL } from './v2/parts';

const SECTIONS = [
  { id: 'journey', label: 'For your journey' }, { id: 'destinations', label: 'Destinations' }, { id: 'stays', label: 'Exceptional stays' },
  { id: 'wellness', label: 'Wellness & recovery' }, { id: 'heritage', label: 'Heritage & culture' }, { id: 'seasonal', label: 'Seasonal discoveries' },
  { id: 'innovation', label: 'Innovation & technology' }, { id: 'taste', label: 'Taste & lifestyle' }, { id: 'saved', label: 'Saved' },
] as const;
type Section = (typeof SECTIONS)[number]['id'];
const MONTHS = ['Jan', 'Feb', 'Mar'];
const d = (iso: string | null) => (iso ? `${Number(iso.slice(8, 10))} ${MONTHS[Number(iso.slice(5, 7)) - 1] ?? iso.slice(5, 7)}` : '');

function Itinerary({ data }: { data: ExploreData }) {
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4" aria-label="Itinerary context">
      {data.itinerary.filter((s) => s.nights !== null).map((s) => (
        <div key={`${s.city}-${s.from}`} className="rounded-xl border border-line bg-surface px-3 py-2">
          <p className="text-sm font-semibold">{s.city}</p>
          <p className="num text-xs text-ink-2">{d(s.from)}{s.to ? ` – ${d(s.to)}` : ''}{s.nights ? ` · ${s.nights}n` : ''}</p>
          <p className="text-[11px] text-ink-2">{s.status === 'PURCHASED' ? 'arrival purchased' : s.status === 'OPEN' ? 'arrival open' : 'to define'}{s.birthday ? ' · birthday' : ''}</p>
        </div>
      ))}
    </div>
  );
}

function CollectionView({ c, data, back }: { c: Collection; data: ExploreData; back: () => void }) {
  const hotels = data.hotels.filter((h) => c.items.includes(h.id));
  const exps = data.experiences.filter((e) => c.items.includes(e.id));
  const name = (id: string) => data.destinations.find((x) => x.id === id)?.name ?? id;
  const birthday = c.id === 'shanghai-birthday';
  return (
    <div className="flex flex-col gap-4">
      <button className="flex items-center gap-1 self-start text-sm font-semibold text-teal" onClick={back}><ArrowLeft size={14} aria-hidden />All collections</button>
      <div><p className="eyebrow">Collection</p><h2 className="display text-3xl font-semibold">{c.title}</h2><p className="text-ink-2">{c.subtitle}</p></div>
      {birthday && data.birthday && (
        <Card className="flex flex-col gap-2">
          <p className="text-sm font-semibold">What the room must offer</p>
          <div className="flex flex-wrap gap-1">{data.birthday.requirements.map((r) => <Chip key={r}>{r}</Chip>)}</div>
          <p className="text-xs text-ink-2">Windows: {data.birthday.windows.join(' · ')}. A hotel only qualifies with evidence for the exact room category; property-level tags (pool, “views of the Bund”) do not count.</p>
        </Card>
      )}
      {birthday && <HermesCompare data={data} />}
      {hotels.map((h) => <HotelCard key={h.id} h={h} showFit={birthday} />)}
      {birthday && <Bundles data={data} />}
      {exps.length > 0 && <div className="grid gap-3 sm:grid-cols-2">{exps.map((e) => <ExperienceCard key={e.id} e={e} place={name(e.destination)} />)}</div>}
      {birthday && data.watchlist_only.length > 0 && (
        <Card><p className="text-sm font-semibold">Premium watchlist (not priced yet)</p><p className="text-sm text-ink-2">{data.watchlist_only.join(' · ')}</p></Card>
      )}
    </div>
  );
}

function HermesCompare({ data }: { data: ExploreData }) {
  const a = data.hotels.find((h) => h.id === 'msg-top-of-bund-hermes-02');
  const b = data.hotels.find((h) => h.id === 'msg-top-of-bund-hermes-05');
  if (!a || !b) return null;
  const rows = ['size_m2', 'panoramic_view', 'bathtub', 'tub_by_window', 'high_floor'];
  const v = (x: string | undefined) => (x ?? 'UNKNOWN').replace(/_/g, ' ').toLowerCase();
  return (
    <Card className="overflow-x-auto">
      <p className="mb-2 text-sm font-semibold">Hermes 02 vs Hermes 05 · room level</p>
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-ink-2"><th className="py-1 pr-3">Attribute</th><th className="pr-3">Hermes 02</th><th>Hermes 05</th></tr></thead>
        <tbody>
          {rows.map((k) => <tr key={k} className="border-t border-line"><td className="py-1 pr-3 text-ink-2">{k.replace(/_/g, ' ')}</td><td className="pr-3">{v(a.room_amenities[k])}</td><td>{v(b.room_amenities[k])}</td></tr>)}
          <tr className="border-t border-line"><td className="py-1 pr-3 text-ink-2">3 nights, 2 adults</td><td className="num pr-3">EUR {a.observations[0]?.total ?? '—'}</td><td className="num">EUR {b.observations[0]?.total ?? '—'}</td></tr>
          <tr className="border-t border-line"><td className="py-1 pr-3 text-ink-2">cancellation</td><td className="pr-3">unknown</td><td>unknown</td></tr>
        </tbody>
      </table>
      <p className="mt-2 text-xs text-ink-2">Same listed price; views, bathtub position and cancellation are not assumed to be identical. All attributes are user reported until the room pages are checked.</p>
    </Card>
  );
}

function Bundles({ data }: { data: ExploreData }) {
  if (!data.bundles.length) return null;
  return (
    <section className="flex flex-col gap-2" aria-label="Experience bundles">
      <h3 className="display text-2xl font-semibold">Experience bundles</h3>
      <p className="text-sm text-ink-2">Analytical combinations, not booking packages. Known costs and missing costs are shown apart; nothing is estimated where no price exists.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {data.bundles.map((b) => (
          <Card key={b.id} className="flex flex-col gap-2">
            <p className="font-semibold">{b.title}</p>
            <ul className="text-sm">{b.components.map((c) => <li key={c.label} className="flex justify-between gap-2 border-t border-line py-1 first:border-t-0"><span>{c.label}{c.optional ? ' (optional)' : ''}</span><span className="num shrink-0">{c.amount == null ? <span className="text-ink-2">unknown</span> : `${c.currency} ${c.amount}`}</span></li>)}</ul>
            <p className="num text-sm font-semibold">Known: {Object.entries(b.known_total_by_currency).map(([k, v]) => `${k} ${v}`).join(' + ') || '—'} · per traveller {Object.entries(b.per_traveller_known).map(([k, v]) => `${k} ${v}`).join(' + ')}</p>
            {!b.complete && <p className="text-xs text-risk">Incomplete: {b.unknown_components.length} component(s) without a price.</p>}
            <p className="text-xs text-ink-2">Depends on: {b.dependencies.join('; ')}</p>
          </Card>
        ))}
      </div>
    </section>
  );
}

function Southern({ data }: { data: ExploreData }) {
  const s = data.southern;
  if (!s) return null;
  return (
    <section className="flex flex-col gap-2" aria-label="Southern China scenarios">
      <h2 className="display text-2xl font-semibold">Southern China · {d(s.window.from)} – {d(s.window.to)}</h2>
      <p className="text-sm text-ink-2">{s.window.nights} flexible nights between {s.window.enter_from} and {s.window.exit_to}. Fewer bases are preferred; the scenario with the most places is not favoured. {s.note}</p>
      <div className="grid gap-3 sm:grid-cols-3">
        {s.scenarios.map((sc) => (
          <Card key={sc.id} className="flex flex-col gap-2">
            <p className="eyebrow">Scenario {sc.id}</p><p className="text-lg font-semibold leading-tight">{sc.title}</p>
            <ol className="text-sm">{sc.bases.map((b) => <li key={b.city} className="flex justify-between"><span>{b.city}</span><span className="num text-ink-2">{b.nights} nights</span></li>)}</ol>
            <dl className="grid grid-cols-2 gap-1 text-xs">
              <div><dt className="text-ink-2">Hotel changes</dt><dd className="num font-semibold">{sc.metrics.hotel_changes}</dd></div>
              <div><dt className="text-ink-2">Intercity transfers</dt><dd className="num font-semibold">{sc.metrics.intercity_transfers}</dd></div>
              <div><dt className="text-ink-2">Bases with ≥ 4 nights</dt><dd className="num font-semibold">{sc.metrics.recovery_bases}</dd></div>
              <div><dt className="text-ink-2">Transfer time</dt><dd>unverified</dd></div>
              <div><dt className="text-ink-2">Cost range</dt><dd>unknown</dd></div>
              <div><dt className="text-ink-2">Shenzhen 2 full days</dt><dd>{sc.metrics.shenzhen_two_full_days ? 'yes' : 'no'}</dd></div>
            </dl>
            <p className="text-xs text-ink-2">Seasonal confidence: {sc.seasonal_confidence}</p>
          </Card>
        ))}
      </div>
    </section>
  );
}

export default function ExplorePage() {
  const q = useExplore();
  const marks = useStudio((s) => s.explore);
  const [params, setParams] = useSearchParams();
  const section = (params.get('s') as Section) ?? 'journey';
  const coll = params.get('c');
  const [portfolio, setPortfolio] = useState<Portfolio | 'all'>('all');
  const [dest, setDest] = useState('all');
  const [filters, setFilters] = useState<Record<string, boolean>>({});
  const [compare, setCompare] = useState<string[]>([]);
  const go = (s: Section, extra?: Record<string, string>) => setParams(() => { const p = new URLSearchParams({ s, ...extra }); return p; });

  const data = q.data;
  const stays = useMemo(() => (data?.hotels ?? []).filter((h) => (portfolio === 'all' || h.portfolios.includes(portfolio)) && (dest === 'all' || h.destination === dest)
    && (!filters.breakfast || h.observations.some((o) => o.breakfast))
    && (!filters.cancel || h.observations.some((o) => o.free_cancel))
    && (!filters.wellness || ['indoor_pool', 'sauna', 'spa'].some((k) => h.property_amenities[k]?.startsWith('VERIFIED')))
    && (!filters.bathtub || 'bathtub' in h.room_amenities)
    && (!filters.view || 'panoramic_view' in h.room_amenities)), [data, portfolio, dest, filters]);

  if (q.isLoading) return <div className="mx-auto flex max-w-4xl flex-col gap-3"><Skeleton className="h-16 w-2/3" /><Skeleton className="h-64" /></div>;
  if (q.error || !data) return <ErrorNote error={q.error} onRetry={() => q.refetch()} />;
  const destName = (id: string) => data.destinations.find((x) => x.id === id)?.name ?? id;
  const byCat = (c: Category) => data.experiences.filter((e) => e.category === c);
  const destsByCat = (c: Category) => data.destinations.filter((x) => x.categories.includes(c) && x.relation !== 'INCOMPATIBLE');
  const featured = data.collections.find((c) => c.featured);
  const current = data.collections.find((c) => c.id === coll);
  const savedIds = Object.keys(marks);

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-5">
      <div>
        <p className="eyebrow">ORBIX Quali-T · Explore</p>
        <h1 className="display text-4xl font-semibold leading-tight sm:text-5xl">Places worth your time.</h1>
        <p className="mt-1 text-ink-2">Destinations, stays and experiences that fit the journey you defined. Nothing here changes the itinerary.</p>
      </div>
      <nav aria-label="Explore sections" className="flex flex-wrap gap-1.5">
        {SECTIONS.map((s) => (
          <button key={s.id} onClick={() => go(s.id)} aria-current={section === s.id ? 'page' : undefined}
            className={`shrink-0 rounded-full border px-3 py-1.5 text-sm ${section === s.id ? 'border-ink bg-ink text-canvas' : 'border-line bg-surface text-ink-2'}`}>
            {s.label}{s.id === 'saved' && savedIds.length ? ` (${savedIds.length})` : ''}</button>
        ))}
      </nav>

      {section === 'journey' && (current ? <CollectionView c={current} data={data} back={() => go('journey')} /> : (
        <>
          <Itinerary data={data} />
          {featured && (
            <button onClick={() => go('journey', { c: featured.id })} className="text-left">
              <Card className="flex items-center gap-4 border-gold/40 hover:border-gold">
                <Gift size={28} className="shrink-0 text-gold" aria-hidden />
                <div className="min-w-0"><p className="eyebrow">Special occasion</p><p className="display text-2xl font-semibold leading-tight">{featured.title}</p>
                  <p className="text-sm text-ink-2">{featured.subtitle} · {data.hotels.filter((h) => featured.items.includes(h.id)).length} stays under review · experience bundles</p></div>
              </Card>
            </button>
          )}
          <section aria-label="Collections" className="flex flex-col gap-2">
            <h2 className="display text-2xl font-semibold">Collections</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {data.collections.filter((c) => !c.featured).map((c) => (
                <button key={c.id} onClick={() => go('journey', { c: c.id })} className="text-left">
                  <Card className="h-full hover:border-teal/50"><p className="font-semibold">{c.title}</p><p className="text-sm text-ink-2">{c.subtitle}</p>
                    <p className="mt-1 text-xs text-ink-2">{c.items.length} item{c.items.length > 1 ? 's' : ''}{c.items.some((i) => marks[i] || marks[`exp:${i}`]) ? ' · has saved items' : ''}</p></Card>
                </button>
              ))}
            </div>
          </section>
          <Southern data={data} />
        </>
      ))}

      {section === 'destinations' && (
        <>
          {compare.length === 2 && (() => {
            const [a, b] = compare.map((id) => data.destinations.find((x) => x.id === id)!);
            const rows: [string, (x: typeof a) => string][] = [['Itinerary fit', (x) => RELATION[x!.relation].label], ['Window', (x) => x!.window], ['Stay', (x) => x!.stay], ['Access', (x) => x!.access], ['Accommodation', (x) => x!.accommodation_budget ?? 'unknown'], ['Evidence', (x) => x!.verification]];
            return (
              <Card className="overflow-x-auto"><p className="mb-2 text-sm font-semibold">Compare {a!.name} and {b!.name}</p>
                <table className="w-full text-sm"><tbody>{rows.map(([k, f]) => <tr key={k} className="border-t border-line align-top"><td className="py-1 pr-3 text-ink-2">{k}</td><td className="pr-3">{f(a)}</td><td>{f(b)}</td></tr>)}</tbody></table>
              </Card>
            );
          })()}
          <div className="grid gap-3 sm:grid-cols-2">
            {data.destinations.map((x) => <DestinationCard key={x.id} d={x} compare={compare.includes(x.id)}
              onCompare={() => setCompare((c) => (c.includes(x.id) ? c.filter((i) => i !== x.id) : [...c, x.id].slice(-2)))}
              onStays={() => { setDest(x.id); go('stays'); }} />)}
          </div>
        </>
      )}

      {section === 'stays' && (
        <>
          <Card className="flex flex-col gap-2">
            <div className="flex flex-wrap gap-1.5">{(['all', 'strategic', 'recovery', 'exceptional'] as const).map((p) => (
              <button key={p} onClick={() => setPortfolio(p)} aria-pressed={portfolio === p} className={`rounded-full border px-3 py-1 text-sm ${portfolio === p ? 'border-teal bg-teal-soft text-teal' : 'border-line text-ink-2'}`}>{p === 'all' ? 'All stays' : `${p[0]!.toUpperCase()}${p.slice(1)} stays`}</button>))}</div>
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <label className="flex items-center gap-1">Destination
                <select className="rounded-md border border-line bg-surface px-1.5 py-1" value={dest} onChange={(e) => setDest(e.target.value)}>
                  <option value="all">All</option>{[...new Set(data.hotels.map((h) => h.destination))].map((x) => <option key={x} value={x}>{destName(x)}</option>)}
                </select></label>
              {([['breakfast', 'Breakfast offered'], ['cancel', 'Free cancellation offered'], ['wellness', 'Pool/sauna/spa (verified)'], ['bathtub', 'Room bathtub (any evidence)'], ['view', 'Room view (any evidence)']] as const).map(([k, l]) => (
                <label key={k} className="flex items-center gap-1"><input type="checkbox" checked={!!filters[k]} onChange={(e) => setFilters((f) => ({ ...f, [k]: e.target.checked }))} />{l}</label>))}
            </div>
            <p className="text-xs text-ink-2">Public, member and package prices are listed separately; nightly headlines are never compared with stay totals. Strategic = good value and location · Recovery = rest after long transfers · Exceptional = distinctive room or occasion value.</p>
          </Card>
          {stays.length === 0 ? <Empty title="No stay matches these filters" /> : stays.map((h) => <HotelCard key={h.id} h={h} showFit={h.destination === 'shanghai'} />)}
        </>
      )}

      {(['wellness', 'heritage', 'seasonal', 'innovation', 'taste'] as const).includes(section as Category & Section) && (() => {
        const cat = section as Category;
        const exps = byCat(cat);
        const ds = destsByCat(cat);
        return (
          <>
            {cat === 'seasonal' && <Card className="text-sm text-ink-2">Blossom timing is weather-dependent and is never guaranteed for a date. Windows marked “general knowledge” have not been checked against a source for 2027.</Card>}
            {cat === 'innovation' && <Card className="text-sm text-ink-2">Public attractions are separated from corporate facilities: factories and showrooms usually need an appointment or authorisation.</Card>}
            <div className="grid gap-3 sm:grid-cols-2">{exps.map((e) => <ExperienceCard key={e.id} e={e} place={destName(e.destination)} />)}</div>
            {ds.length > 0 && <p className="text-sm text-ink-2">Destinations for this theme: {ds.map((x) => `${x.name} (${RELATION[x.relation].label.toLowerCase()})`).join(' · ')}</p>}
            {cat === 'wellness' && data.hotels.some((h) => h.portfolios.includes('recovery')) && (
              <><h2 className="display text-2xl font-semibold">Recovery stays</h2>{data.hotels.filter((h) => h.portfolios.includes('recovery')).map((h) => <HotelCard key={h.id} h={h} />)}</>
            )}
          </>
        );
      })()}

      {section === 'saved' && (savedIds.length === 0 ? <Empty title="Nothing saved yet">Use Save on a destination, stay or experience.</Empty> : (
        <div className="flex flex-col gap-2">
          {savedIds.sort((a, b) => marks[b]!.t - marks[a]!.t).map((id) => {
            const raw = id.replace(/^(dest|exp):/, '');
            const label = data.hotels.find((h) => h.id === raw)?.name ?? data.destinations.find((x) => x.id === raw)?.name ?? data.experiences.find((e) => e.id === raw)?.name ?? raw;
            return <Card key={id} className="flex flex-wrap items-center justify-between gap-2"><div><p className="font-semibold">{label}</p>{marks[id]!.note && <p className="text-xs text-ink-2">{marks[id]!.note}</p>}</div><Chip tone="teal">{STATUS_LABEL[marks[id]!.status]}</Chip></Card>;
          })}
        </div>
      ))}

      <p className="text-xs text-ink-2">{data.fx_reference ? `EUR is normalised with ${data.fx_reference.basis}. ` : ''}Catalog {data.version}. Onward flight search lives in Journey › Exploration workspace and Flight Concierge.</p>
    </div>
  );
}
