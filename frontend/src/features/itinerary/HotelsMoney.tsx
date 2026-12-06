import { AlertTriangle, BedDouble, Gift, Scale, User } from 'lucide-react';
import { clsx } from 'clsx';
import { Chip } from '@/components/ui/primitives';
import type { Hotel, ItineraryBase, Lang, LedgerViewName } from '@/services/api/itinerary';
import { Figure } from './Figure';
import { T, TONE, fmtDate, fmtMoney, loc } from './i18n';

const VIEWS: LedgerViewName[] = ['actual_paid', 'confirmed_commitments', 'projected_shared_costs', 'ownership_target'];

/** Hotel cards with listing imagery. Hotel National is pulled out into a special gift panel. `share` hides prices and payment details. */
export function Hotels({ it, lang, share }: { it: ItineraryBase; lang: Lang; share: boolean }) {
  const regular = it.hotels.filter((h) => !h.possible_gift_from);
  const gift = it.hotels.find((h) => h.possible_gift_from);
  const proposal = new Set((it.ledger.hotels ?? []).filter((h) => h.payer_is_proposal).map((h) => h.id));
  return (
    <>
      <p className="mb-4 max-w-3xl text-sm text-ink-2">{T.hotels_lede[lang]}</p>
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {regular.map((h) => <HotelCard key={h.id} h={h} it={it} lang={lang} share={share} proposed={proposal.has(h.id)} />)}
      </ul>
      {gift && <GiftPanel h={gift} it={it} lang={lang} />}
    </>
  );
}

function HotelCard({ h, it, lang, share, proposed }: { h: Hotel; it: ItineraryBase; lang: Lang; share: boolean; proposed: boolean }) {
  const price = h.prices?.[0];
  const label = (k: string) => it.labels[k]?.[lang] ?? k;
  const stay = it.stays.find((s) => s.id === h.stay);
  const warn = [h.prepayment_required && T.prepay[lang], h.cancellation_window_minutes != null && `${T.cancel_win[lang]}: ${h.cancellation_window_minutes}`, h.smoking_permitted && T.smoking[lang]].filter(Boolean) as string[];
  return (
    <li className="flex flex-col overflow-hidden rounded-2xl border border-line bg-surface" data-hotel={h.id}>
      {h.image ? <Figure img={h.image} lang={lang} className="aspect-[16/9]" sizes="(min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw" />
        : <div className="grid aspect-[16/9] place-items-center bg-surface-2 text-sm text-ink-2"><span className="flex items-center gap-2"><BedDouble size={16} aria-hidden />{T.to_choose[lang]}</span></div>}
      <div className="flex flex-1 flex-col gap-1.5 p-4">
        <p className="eyebrow">{stay ? (stay.names?.[lang] ?? stay.destination) : h.city} · <span className="num">{fmtDate(h.checkin, lang)}–{fmtDate(h.checkout, lang)}</span></p>
        <h4 className="display text-xl font-semibold leading-snug">{h.name ?? T.to_choose[lang]}</h4>
        {h.room && <p className="text-sm text-ink-2">{h.room}</p>}
        {h.preferred_area && <p className="text-sm text-ink-2">{h.preferred_area}</p>}
        <div className="mt-auto flex flex-wrap items-center gap-1.5 pt-2">
          <Chip tone={TONE[h.booking_status] ?? 'neutral'}>{label(h.booking_status)}</Chip>
          {h.shared_cost === false ? <Chip tone="neutral"><User size={11} aria-hidden />{T.solo[lang]}</Chip>
            : h.payer ? <Chip tone="teal">{h.payer} {T.pays[lang]}{proposed ? ` · ${T.proposed[lang]}` : ''}</Chip>
              : <Chip tone="risk">{T.payer_open[lang]}</Chip>}
          {h.requires_requote && <Chip tone="gold">{T.requote[lang]}</Chip>}
        </div>
        {!share && price && (
          <p className="num text-sm">
            {fmtMoney(price.native.amount, price.native.currency ?? '', lang)} <span className="text-ink-2">· {label(price.kind)}{price.declared_kind && price.declared_kind !== price.kind ? ` (${price.declared_kind})` : ''}</span>
          </p>
        )}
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
        <p className="text-xs text-[#d6c6a9]">{h.possible_gift_from} → {h.gift_recipient} · {T.outside[lang]}</p>
      </div>
    </aside>
  );
}

/** Four ledger views kept apart (paid / confirmed / about to be booked / ownership target), deferred payments and costs outside the split. */
export function Money({ it, lang, share }: { it: ItineraryBase; lang: Lang; share: boolean }) {
  const L = it.ledger;
  const ccy = L.base_currency;
  return (
    <>
      <p className="mb-4 max-w-3xl text-sm text-ink-2">{T.money_lede[lang]}</p>
      <ol className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {VIEWS.map((v, i) => {
          const lv = L[v];
          const s = lv.settlement;
          const nothing = v === 'actual_paid' && Object.values(lv.shared_by).every((x) => Number(x) === 0);
          return (
            <li key={v} className={clsx('rounded-2xl border p-4', lv.is_debt ? 'border-teal/50 bg-surface' : 'border-dashed border-line bg-surface-2')} data-ledger={v}>
              <p className="eyebrow"><span className="num mr-1">{i + 1}</span>{T[`v_${v}`][lang]}</p>
              <p className="display mt-1 text-xl font-semibold leading-snug">
                {nothing ? T.nothing_paid[lang] : s ? <>{s.from} {lv.is_debt ? T.owes[lang] : T.would_owe[lang]} {s.to} <span className="num">{fmtMoney(s.amount, ccy, lang)}</span></> : T.even[lang]}
              </p>
              <p className="num mt-1 text-sm text-ink-2">{Object.entries(lv.shared_by).map(([p, x]) => `${p} ${fmtMoney(x, ccy, lang)}`).join(' · ')}</p>
              <p className="mt-1 text-xs text-ink-2">{T[`v_${v}_note`][lang]}</p>
              {!lv.complete && <p className="mt-1 text-xs text-risk">{T.incomplete[lang]} {[...(lv.unknown_amount ?? []), ...(lv.unassigned_payer ?? [])].map((id) => it.hotels.find((h) => h.id === id)?.name ?? id).join(', ') || '—'}</p>}
            </li>
          );
        })}
      </ol>
      <p className="mt-2 text-xs text-ink-2"><Scale size={12} className="mr-1 inline" aria-hidden />{L.formula}</p>
      <div className="mt-5 grid gap-4 md:grid-cols-2">
        {!share && L.deferred_payments && (
          <section aria-labelledby="deferred-title" className="rounded-2xl border border-line bg-surface p-4">
            <h4 id="deferred-title" className="font-semibold">{T.deferred[lang]}</h4>
            <ul className="mt-2 divide-y divide-line text-sm">
              {L.deferred_payments.map((d) => (
                <li key={d.id} className="flex flex-wrap items-baseline justify-between gap-2 py-1.5">
                  <span>{d.name} <span className="text-ink-2">· {d.payer}</span></span>
                  <span className="num text-ink-2">{fmtMoney(d.native.amount, d.native.currency ?? '', lang)} · {it.labels[d.payment_status ?? 'unknown']?.[lang] ?? d.payment_status}{d.payment_date ? ` ${fmtDate(d.payment_date, lang)}` : ''}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
        <section aria-labelledby="outside-title" className="rounded-2xl border border-line bg-surface p-4">
          <h4 id="outside-title" className="font-semibold">{T.outside[lang]}</h4>
          <ul className="mt-2 divide-y divide-line text-sm">
            {(L.solo_costs ?? []).map((x) => <li key={x.id} className="py-1.5">{x.name ?? `${x.city} · ${T.to_choose[lang]}`} <span className="text-ink-2">· {T.solo[lang]}</span></li>)}
            {L.gifts.map((g) => <li key={g.id} className="py-1.5"><Gift size={13} className="mr-1 inline text-gold" aria-hidden />{g.name} <span className="text-ink-2">· {g.gift_from} → {g.gift_to}</span></li>)}
          </ul>
        </section>
      </div>
    </>
  );
}
