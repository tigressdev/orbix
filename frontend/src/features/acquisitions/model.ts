import type { Hotel, Lang, Leg, Norm, RailWindow, Stay } from '@/services/api/itinerary';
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

export const priceText = (n: Norm | undefined, lang: Lang, unknown: string) => {
  if (!n || n.native.amount == null) return unknown;
  const pp = n.per_person?.native ?? null;
  return fmtMoney(pp ?? n.native.amount, n.native.currency ?? '', lang);
};
export const observedText = (n: Norm | undefined, lang: Lang) => (n?.observed_at ? `${fmtDate(n.observed_at.slice(0, 10), lang)}${n.provider ? ` · ${n.provider}` : ''}` : null);

export type Action = { key: 'none' | 'issue_ticket' | 'wait_window' | 'watch' | 'below_target' | 'choose_hotel' | 'set_payer' | 'requote' | 'confirm_payment' | 'verify'; detail?: string };
export const NEXT_ACTION: Record<Action['key'], Record<Lang, string>> = {
  none: { en: 'Nothing to buy', pt: 'Nada a comprar', ru: 'Покупать нечего' },
  issue_ticket: { en: 'Paid — check that the ticket is issued', pt: 'Pago — conferir a emissão do bilhete', ru: 'Оплачено — проверить выписку билета' },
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
  if (st === 'authorized') return { key: 'issue_ticket' };            // payment approved is not a ticket: never 'watch the price'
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


/** Labels of the acquisition engine states (itinerary/acquisitions.py STATES). Authorized payment is never labelled as a ticket. */
export const STATE_LABEL: Record<string, Record<Lang, string>> = {
  payment_approved_ticketing_pending: { en: 'Payment approved · ticket pending', pt: 'Pagamento aprovado · emissão pendente', ru: 'Оплата одобрена · билет не выписан' },
  ticketed: { en: 'Ticketed', pt: 'Bilhete emitido', ru: 'Билет выписан' },
  reservation_confirmed_payment_scheduled: { en: 'Confirmed · payment scheduled', pt: 'Confirmada · pagamento agendado', ru: 'Подтверждено · оплата запланирована' },
  reservation_confirmed: { en: 'Reservation confirmed', pt: 'Reserva confirmada', ru: 'Бронь подтверждена' },
  unbooked_purchasable: { en: 'Not booked · can buy now', pt: 'Não comprado · dá para comprar', ru: 'Не куплено · можно купить' },
  shortlisted: { en: 'Shortlisted', pt: 'Pré-selecionado', ru: 'В шорт-листе' },
  waiting_for_sales_window: { en: 'Waiting for sales to open', pt: 'Aguardando abrir a venda', ru: 'Ждём начала продаж' },
  availability_unknown: { en: 'Availability unknown', pt: 'Disponibilidade desconhecida', ru: 'Наличие неизвестно' },
  requires_user_decision: { en: 'Needs a decision', pt: 'Requer decisão', ru: 'Нужно решение' },
  historical_superseded: { en: 'History · superseded', pt: 'Histórico · substituído', ru: 'История · заменено' },
};
export const REASON_LABEL: Record<string, Record<Lang, string>> = {
  ticket_issuance_deadline: { en: 'ticket issuance deadline', pt: 'prazo de emissão do bilhete', ru: 'срок выписки билета' },
  authorization_is_not_ticket: { en: 'card authorization is not a ticket', pt: 'autorização no cartão não é bilhete', ru: 'авторизация карты — не билет' },
  confirmed_chain_gap: { en: 'gap between confirmed bookings', pt: 'lacuna entre reservas confirmadas', ru: 'разрыв между подтверждёнными бронями' },
  peak_demand_period: { en: 'peak demand (Spring Festival travel)', pt: 'pico de demanda (Chunyun)', ru: 'пик спроса (Чуньюнь)' },
  limited_supply: { en: 'limited supply', pt: 'oferta limitada', ru: 'мало мест' },
  owner_unassigned: { en: 'payer not agreed', pt: 'pagador não combinado', ru: 'плательщик не определён' },
  requires_requote: { en: 'needs a re-quote', pt: 'precisa recotar', ru: 'нужна новая цена' },
  advance_booking: { en: 'book ahead', pt: 'reservar antes', ru: 'бронировать заранее' },
  payment_scheduled: { en: 'payment scheduled', pt: 'pagamento agendado', ru: 'оплата запланирована' },
  payment_status_unknown: { en: 'payment status unknown', pt: 'status do pagamento desconhecido', ru: 'статус оплаты неизвестен' },
  routing_unverified: { en: 'ticket routing unverified', pt: 'roteamento do bilhete não verificado', ru: 'маршрут билета не проверен' },
  local_transfer: { en: 'arranged locally', pt: 'resolvido no local', ru: 'на месте' },
  optional_gift: { en: 'optional gift', pt: 'presente opcional', ru: 'подарок по желанию' },
  private_hosting_possible: { en: 'private hosting possible', pt: 'hospedagem privada possível', ru: 'возможно частное жильё' },
};
export const KIND_LABEL: Record<string, Record<Lang, string>> = {
  flight: { en: 'Flight', pt: 'Voo', ru: 'Перелёт' }, rail: { en: 'Train', pt: 'Trem', ru: 'Поезд' }, accommodation: { en: 'Lodging', pt: 'Hospedagem', ru: 'Жильё' },
  transfer: { en: 'Transfer', pt: 'Traslado', ru: 'Трансфер' }, experience: { en: 'Experience', pt: 'Experiência', ru: 'Впечатление' },
};
