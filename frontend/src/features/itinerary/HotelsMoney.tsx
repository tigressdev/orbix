import { AlertTriangle, BedDouble, Gift, MapPin, Scale, Star, User, Users } from 'lucide-react';
import { clsx } from 'clsx';
import { Chip } from '@/components/ui/primitives';
import type { AccommodationLedger, Ccy3, Hotel, Itinerary, ItineraryBase, Lang, LedgerViewName } from '@/services/api/itinerary';
import { Figure } from './Figure';
import { T, TONE, fmtDate, fmtMoney, loc } from './i18n';

const VIEWS: LedgerViewName[] = ['actual_paid', 'confirmed_commitments', 'projected_shared_costs', 'ownership_target'];
const CCY: ('BRL' | 'EUR' | 'RUB')[] = ['BRL', 'EUR', 'RUB'];
const ORDER: Record<string, number> = { confirmed: 0, paid: 0, planned: 1, shortlisted: 2, undecided: 3, wishlist: 4 };

/** All three ledger currencies on one line; a currency that cannot be converted stays "unknown", never 0. */
export const tri = (x: Ccy3 | null | undefined, lang: Lang) => CCY.map((c) => fmtMoney(x?.[c] ?? null, c, lang)).join(' · ');

const nearbyText = (n: Hotel['nearby'], lang: Lang) => {
  if (!n) return null;
  if (typeof n === 'string') return n;
  return Object.entries(n).map(([k, v]) => `${k.replace(/_m$/, '').replace(/_/g, ' ')} ${v.toLocaleString(lang === 'pt' ? 'pt-BR' : lang === 'ru' ? 'ru-RU' : 'en')} m`).join(' · ');
};

/** Hotel cards (confirmed first) with listing imagery. Hotel National is pulled out into a special gift panel.
 *  `share` hides payer, prices, payment state and cancellation terms (presentation for Dmitriy). */
export function Hotels({ it, lang, share }: { it: ItineraryBase; lang: Lang; share: boolean }) {
  const regular = it.hotels.filter((h) => !h.possible_gift_from).sort((a, b) => a.checkin.localeCompare(b.checkin) || (ORDER[a.booking_status] ?? 9) - (ORDER[b.booking_status] ?? 9));
  const gift = it.hotels.find((h) => h.possible_gift_from);
  const acc = share ? null : (it as Itinerary).accommodation_ledger ?? null;
  const rows = Object.fromEntries((acc?.rows ?? []).map((r) => [r.id, r]));
  return (
    <>
      <p className="mb-4 max-w-3xl text-sm text-ink-2">{share ? T.hotels_lede_share[lang] : T.hotels_lede[lang]}</p>
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {regular.map((h) => <HotelCard key={h.id} h={h} it={it} lang={lang} share={share} row={rows[h.id]} />)}
      </ul>
      {gift && <GiftPanel h={gift} it={it} lang={lang} />}
    </>
  );
}

function HotelCard({ h, it, lang, share, row }: { h: Hotel; it: ItineraryBase; lang: Lang; share: boolean; row?: AccommodationLedger['rows'][number] }) {
  const price = h.prices?.[0];
  const label = (k: string) => it.labels[k]?.[lang] ?? k;
  const stay = it.stays.find((s) => s.id === h.stay);
  const confirmed = h.booking_status === 'confirmed' || h.booking_status === 'paid';
  const warn = [h.prepayment_required && T.prepay[lang], h.cancellation_window_minutes != null && `${T.cancel_win[lang]}: ${h.cancellation_window_minutes}`, h.smoking_permitted && T.smoking[lang]].filter(Boolean) as string[];
  const nights = h.nights ?? row?.nights ?? null;
  const near = nearbyText(h.nearby, lang);
  const tianmen = /tianmen/i.test(`${h.area ?? ''} ${h.name ?? ''}`);
  return (
    <li className={clsx('flex flex-col overflow-hidden rounded-2xl border bg-surface', confirmed ? 'border-good/50' : 'border-line')} data-hotel={h.id} data-status={h.booking_status}>
      {h.image ? <Figure img={h.image} lang={lang} className="aspect-[16/9]" sizes="(min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw" />
        : <div className="grid aspect-[16/9] place-items-center bg-surface-2 text-sm text-ink-2"><span className="flex items-center gap-2"><BedDouble size={16} aria-hidden />{T.to_choose[lang]}</span></div>}
      <div className="flex flex-1 flex-col gap-1.5 p-4">
        <p className="eyebrow">{stay ? (stay.names?.[lang] ?? stay.destination) : h.city} · <span className="num">{fmtDate(h.checkin, lang)}–{fmtDate(h.checkout, lang)}</span>
          {nights != null && <span className="num"> · {nights} {nights === 1 ? T.night[lang] : T.nights[lang]}</span>}</p>
        <h4 className="display text-xl font-semibold leading-snug">{h.name ?? T.to_choose[lang]}</h4>
        {h.room && <p className="text-sm text-ink-2">{h.room}{h.room_size_m2 ? ` · ${h.room_size_m2} m²` : ''}</p>}
        <p className="flex flex-wrap gap-x-3 text-xs text-ink-2">
          {h.guests != null && <span><Users size={12} className="mr-1 inline" aria-hidden />{h.guests} {T.nights_x_guests[lang]}</span>}
          {!share && h.rating && <span><Star size={12} className="mr-1 inline" aria-hidden />{h.rating.value} ({h.rating.count.toLocaleString()}) · {h.rating.source}</span>}
        </p>
        {near && <p className="text-xs text-ink-2"><MapPin size={12} className="mr-1 inline" aria-hidden />{T.nearby[lang]}: {near}</p>}
        {tianmen && <p className="rounded-lg bg-surface-2 px-2 py-1 text-xs" data-testid="tianmen-note">{T.tianmen_note[lang]}</p>}
        {h.preferred_area && <p className="text-sm text-ink-2">{h.preferred_area}</p>}
        <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-2">
          <Chip tone={TONE[h.booking_status] ?? 'neutral'}>{label(h.booking_status)}</Chip>
          {!share && (h.shared_cost === false ? <Chip tone="neutral"><User size={11} aria-hidden />{T.solo[lang]}</Chip>
            : h.payer ? <Chip tone="teal">{h.payer} {T.pays[lang]}{row?.payer_is_proposal ? ` · ${T.proposed[lang]}` : ''}</Chip>
              : <Chip tone="risk">{T.payer_open[lang]}</Chip>)}
          {!share && confirmed && h.payment_status && <Chip tone={h.payment_status === 'paid' ? 'good' : h.payment_status === 'unknown' ? 'risk' : 'gold'}>{T.payment[lang]}: {label(h.payment_status)}{h.payment_date ? ` ${fmtDate(h.payment_date, lang)}` : ''}</Chip>}
          {!share && h.requires_requote && <Chip tone="gold">{T.requote[lang]}</Chip>}
        </div>
        {!share && (row?.original.amount != null || price) && (
          <div className="num text-sm" data-testid="hotel-price">
            {row?.original.amount != null
              ? <>{fmtMoney(row.original.amount, row.original.currency ?? '', lang)} <span className="text-ink-2">· {T.original[lang]} · {label(row.original.kind ?? 'unknown')}</span>
                <span className="block text-xs text-ink-2">{tri(row.normalized, lang)}</span>
                {row.per_person_night.BRL != null && <span className="block text-xs text-ink-2">{fmtMoney(row.per_person_night.BRL, 'BRL', lang)} {T.guest_night[lang]}</span>}</>
              : price && <>{fmtMoney(price.native.amount, price.native.currency ?? '', lang)} <span className="text-ink-2">· {label(price.kind)}</span></>}
          </div>
        )}
        {!share && h.free_cancellation_local && <p className="text-xs text-ink-2">{T.free_cancel[lang]} <span className="num">{fmtDate(h.free_cancellation_local, lang)} {h.free_cancellation_local.slice(11, 16)}</span></p>}
        {!share && warn.length > 0 && <p className="text-xs text-risk"><AlertTriangle size={12} className="mr-1 inline" aria-hidden />{warn.join(' · ')}</p>}
      </div>
    </li>
  );
}

function GiftPanel({ h, it, lang }: { h: Hotel; it: ItineraryBase; lang: Lang }) {
  const note = loc(it.editorial.national_note, lang) ?? T.gift_body[lang];
  return (
    <aside className="mt-6 grid overflow-hidden rounded-3xl bg-[#20383e] text-[#fff5e5] md:grid-cols-2" aria-labelledby="gift-title" data-testid="national-gift">
      <Figure img={h.image} lang={lang} concept className="aspect-[4/3] md:aspect-auto md:h-full" sizes="(min-width: 768px) 50vw, 100vw" />
      <div className="flex flex-col gap-3 p-6 sm:p-8">
        <p className="eyebrow text-[#d6b77c]"><Gift size={13} className="mr-1 inline" aria-hidden />{T.gift_kicker[lang]}</p>
        <h4 id="gift-title" className="display text-3xl font-semibold leading-tight">{T.gift_title[lang]}</h4>
        <p className="num text-sm text-[#d6c6a9]">{fmtDate(h.checkin, lang)}–{fmtDate(h.checkout, lang)} · {h.room}</p>
        <p className="text-lg leading-relaxed">{note}</p>
        {lang !== 'ru' && loc(it.editorial.national_note, 'ru') && <p className="text-sm text-[#d6c6a9]" lang="ru">{loc(it.editorial.national_note, 'ru')}</p>}
        <p className="text-xs text-[#d6c6a9]">{h.possible_gift_from} → {h.gift_recipient} · {T.gift_body[lang]}</p>
      </div>
    </aside>
  );
}

/** Accommodation ledger in BRL / EUR / RUB (costs.accommodation_ledger) and the four balances kept apart. Working view only. */
export function Money({ it, lang }: { it: Itinerary; lang: Lang }) {
  const A = it.accommodation_ledger;
  const C = A.confirmed_commitments;
  const P = A.actual_paid_verified;
  const name = (id: string) => it.hotels.find((h) => h.id === id)?.name ?? id;
  return (
    <>
      <p className="mb-4 max-w-3xl text-sm text-ink-2">{T.money_lede[lang]}</p>
      <section aria-labelledby="acc-title" className="rounded-3xl border border-line bg-surface p-5 sm:p-6" data-testid="accommodation-ledger">
        <p className="eyebrow">{C.hotels.length} {T.ledger_hotels[lang]} · <span className="num">{C.nights}</span> {T.nights[lang]} · <span className="num">{C.guest_nights}</span> {T.guest_nights[lang]}</p>
        <h3 id="acc-title" className="display mt-1 text-2xl font-semibold">{T.ledger_title[lang]}</h3>
        <dl className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Stat k={T.ledger_total[lang]} v={C.total} lang={lang} big />
          <Stat k={T.equal_share[lang]} v={C.per_person_equal_share} lang={lang} />
          <Stat k={T.room_night[lang]} v={C.per_room_night} lang={lang} />
          <Stat k={T.guest_night[lang]} v={C.per_person_night} lang={lang} />
        </dl>
        <ul className="mt-5 grid gap-3 md:grid-cols-2">
          {A.people.map((p) => (
            <li key={p} className="rounded-2xl bg-surface-2 p-4" data-person={p}>
              <p className="font-semibold">{p} <span className="text-sm font-normal text-ink-2">· {T.contributes[lang]}{C.shares_pct ? ` · ${C.shares_pct[p]}% ${T.share_pct[lang]}` : ''}</span></p>
              <p className="num mt-1 text-lg">{fmtMoney(C.by_person[p]?.BRL ?? null, 'BRL', lang)}</p>
              <p className="num text-xs text-ink-2">{tri(C.by_person[p], lang)}</p>
              <p className="mt-2 text-xs"><span className="font-semibold">{T.verified_paid[lang]}:</span> <span className="num">{P.by_person[p] ? tri(P.by_person[p], lang) : T.not_verified[lang]}</span></p>
            </li>
          ))}
        </ul>
        {C.equalization && (
          <p className="mt-4 rounded-xl border border-dashed border-line px-3 py-2 text-sm" data-testid="equalization">
            <Scale size={14} className="mr-1 inline" aria-hidden /><span className="font-semibold">{T.equalization[lang]}:</span>{' '}
            {C.equalization.from} {T.would_move[lang]} <span className="num">{tri(C.equalization.amount, lang)}</span> {T.to[lang]} {C.equalization.to}
          </p>
        )}
        {(P.unverified.length > 0 || P.scheduled.length > 0) && (
          <p className="mt-2 text-xs text-risk">{T.unverified_pay[lang]} {P.unverified.map(name).join(', ')}
            {P.scheduled.length > 0 && <span className="text-ink-2"> · {P.scheduled.map((s) => `${name(s.id)}: ${it.labels.scheduled?.[lang] ?? 'scheduled'} ${fmtDate(s.date, lang)}`).join(', ')}</span>}</p>
        )}
        <p className="mt-2 text-xs text-ink-2">{T.fx_note[lang]}: {Object.entries(A.fx.rates).map(([k, r]) => `${k.replace('_', '/')} ${r.rate} (${r.date})`).join(' · ')}.</p>
      </section>

      <ol className="mt-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {VIEWS.map((v, i) => {
          const lv = A.views[v];
          const s = lv.settlement;
          const missing = [...lv.unknown_amount, ...lv.unassigned_payer];
          return (
            <li key={v} className={clsx('flex flex-col rounded-2xl border p-4', lv.is_debt ? 'border-teal/50 bg-surface' : 'border-dashed border-line bg-surface-2')} data-ledger={v}>
              <p className="eyebrow"><span className="num mr-1">{i + 1}</span>{T[`v_${v}`][lang]}</p>
              <p className="num display mt-1 text-xl font-semibold">{fmtMoney(lv.total.BRL, 'BRL', lang)}</p>
              <p className="num text-xs text-ink-2">{fmtMoney(lv.total.EUR, 'EUR', lang)} · {fmtMoney(lv.total.RUB, 'RUB', lang)}</p>
              <ul className="num mt-2 text-sm">
                {A.people.map((p) => {
                  const paidView = v === 'actual_paid';
                  const unverifiedMine = paidView && lv.unverified_payment.some((id) => it.hotels.find((h) => h.id === id)?.payer === p);
                  const nothing = paidView && Number(lv.shared_by[p]?.BRL ?? 0) === 0;
                  return <li key={p}>{p} {nothing && unverifiedMine ? <span className="text-risk">{T.not_verified[lang]}</span> : fmtMoney(lv.shared_by[p]?.BRL ?? null, 'BRL', lang)}
                    {!paidView && <span className="text-xs text-ink-2"> · {T.v_target_share[lang]} {fmtMoney(lv.target_share[p]?.BRL ?? null, 'BRL', lang)}</span>}</li>;
                })}
              </ul>
              <p className="mt-2 text-sm">
                {s ? <>{s.from} {lv.is_debt ? T.owes[lang] : T.would_move[lang]} <span className="num">{fmtMoney(s.amount.BRL, 'BRL', lang)}</span> {T.to[lang]} {s.to}</> : lv.unverified_payment.length ? '—' : T.even[lang]}
              </p>
              <p className="mt-1 text-xs text-ink-2">{T[`v_${v}_note`][lang]}</p>
              {lv.unverified_payment.length > 0 && <p className="mt-1 text-xs text-risk">{T.unverified_pay[lang]} {lv.unverified_payment.map(name).join(', ')}</p>}
              {missing.length > 0 && <p className="mt-1 text-xs text-risk">{T.incomplete[lang]} {missing.map(name).join(', ')}</p>}
            </li>
          );
        })}
      </ol>
      <div className="mt-5 grid gap-4 md:grid-cols-2">
        <section aria-labelledby="missing-title" className="rounded-2xl border border-line bg-surface p-4">
          <h4 id="missing-title" className="font-semibold">{T.missing_costs[lang]}</h4>
          <p className="mt-1 text-sm text-ink-2">{A.projection.missing.join(' · ')}</p>
        </section>
        <section aria-labelledby="outside-title" className="rounded-2xl border border-line bg-surface p-4">
          <h4 id="outside-title" className="font-semibold">{T.outside[lang]}</h4>
          <ul className="mt-2 divide-y divide-line text-sm">
            {A.excluded.map((x) => {
              const h = it.hotels.find((y) => y.id === x.id);
              return <li key={x.id} className="py-1.5">{x.why === 'gift' && <Gift size={13} className="mr-1 inline text-gold" aria-hidden />}{x.name ?? `${h?.city ?? x.id} · ${T.to_choose[lang]}`}
                <span className="text-ink-2"> · {x.why === 'gift' ? `${h?.possible_gift_from} → ${h?.gift_recipient}` : T.solo[lang]}</span></li>;
            })}
          </ul>
        </section>
      </div>
    </>
  );
}

function Stat({ k, v, lang, big }: { k: string; v: Ccy3; lang: Lang; big?: boolean }) {
  return (
    <div>
      <dt className="text-xs text-ink-2">{k}</dt>
      <dd className={clsx('num font-semibold', big ? 'display text-3xl' : 'text-xl')}>{fmtMoney(v.BRL, 'BRL', lang)}</dd>
      <dd className="num text-xs text-ink-2">{fmtMoney(v.EUR, 'EUR', lang)} · {fmtMoney(v.RUB, 'RUB', lang)}</dd>
    </div>
  );
}
