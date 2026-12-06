import type { Hotel, Itinerary, Lang, Leg, Norm, RailWindow, Stay } from '@/services/api/itinerary';
import { arr, cityName, fmtDate, fmtMoney } from '@/features/itinerary/i18n';
import { lineStatus } from '@/features/home/routeGeometry';

/** Shared, pure helpers for Home and Acquisitions. Everything is read from the canonical payload; nothing is inferred or promoted. */
export const legRoute = (l: Leg, stays: Stay[], lang: Lang) => {
  const name = (id: string | null | undefined, fallback: string | string[]) => {
    const s = id ? stays.find((x) => x.id === id) : undefined;
    return s ? cityName(s, lang) : arr(fallback);
  };
  return `${name(l.connects?.[0], l.origin)} → ${name(l.connects?.[1], l.destination)}`;
};
export const legDate = (l: Leg) => l.date ?? l.date_range?.start ?? null;
export const isOpen = (l: Leg) => ['pending', 'probable'].includes(lineStatus(l)) && l.kind !== 'transfer';

export const priceText = (n: Norm | undefined, lang: Lang, unknown: string) => {
  if (!n || n.native.amount == null) return unknown;
  const pp = n.per_person?.native ?? null;
  return fmtMoney(pp ?? n.native.amount, n.native.currency ?? '', lang);
};
export const observedText = (n: Norm | undefined, lang: Lang) => (n?.observed_at ? `${fmtDate(n.observed_at.slice(0, 10), lang)}${n.provider ? ` · ${n.provider}` : ''}` : null);

export type Action = { key: 'none' | 'wait_window' | 'watch' | 'below_target' | 'choose_hotel' | 'set_payer' | 'requote' | 'confirm_payment' | 'verify'; detail?: string };
export const NEXT_ACTION: Record<Action['key'], Record<Lang, string>> = {
  none: { en: 'Nothing to buy', pt: 'Nada a comprar', ru: 'Покупать нечего' },
  wait_window: { en: 'Wait for sales to open', pt: 'Esperar abrir a venda', ru: 'Ждать начала продаж' },
  watch: { en: 'Keep watching the price', pt: 'Seguir acompanhando o preço', ru: 'Следить за ценой' },
  below_target: { en: 'Observed at or below target — check and decide', pt: 'Observado no alvo ou abaixo — conferir e decidir', ru: 'Цена на уровне цели или ниже — проверить и решить' },
  choose_hotel: { en: 'Choose the hotel', pt: 'Escolher o hotel', ru: 'Выбрать отель' },
  set_payer: { en: 'Agree who pays', pt: 'Combinar quem paga', ru: 'Решить, кто платит' },
  requote: { en: 'Re-quote for the right nights', pt: 'Recotar para as noites certas', ru: 'Переоценить на нужные ночи' },
  confirm_payment: { en: 'Confirm the payment status', pt: 'Confirmar o status do pagamento', ru: 'Уточнить статус оплаты' },
  verify: { en: 'Verify the train number', pt: 'Verificar o número do trem', ru: 'Проверить номер поезда' },
};

export function flightAction(l: Leg): Action {
  const st = lineStatus(l);
  if (st === 'booked' || st === 'reported') return { key: 'none' };
  const latest = l.prices?.latest?.native.amount;
  const target = l.prices?.target?.native.amount;
  const sameCcy = l.prices?.latest?.native.currency && l.prices.latest.native.currency === l.prices?.target?.native.currency;
  if (latest != null && target != null && sameCcy && l.prices?.latest?.kind === 'observed' && Number(l.prices.latest.per_person?.native ?? latest) <= Number(target)) return { key: 'below_target' };
  return { key: 'watch' };
}
export function railAction(r: RailWindow | undefined, l: Leg): Action {
  if (lineStatus(l) === 'booked') return { key: 'none' };
  if (l.preferred_train && r?.preferred_train_verified === false) return { key: 'verify' };
  if (r && (r.state === 'not_yet_on_sale' || r.mode === 'reference_only')) return { key: 'wait_window', detail: r.opens_on };
  return { key: 'watch' };
}
export function hotelAction(h: Hotel): Action {
  if (!h.name) return { key: 'choose_hotel' };
  if (h.requires_requote) return { key: 'requote' };
  if (h.shared_cost !== false && !h.payer && !h.possible_gift_from) return { key: 'set_payer' };
  if (['confirmed', 'purchased'].includes(h.booking_status) && (!h.payment_status || h.payment_status === 'unknown')) return { key: 'confirm_payment' };
  return { key: 'none' };
}

/** Open acquisitions in date order (flights and trains of the itinerary scope only). */
export function upcoming(it: Itinerary) {
  return it.legs.filter(isOpen).sort((a, b) => String(legDate(a)).localeCompare(String(legDate(b))));
}
