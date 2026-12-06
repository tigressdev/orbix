import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from './client';
import type { LedgerView } from './itinerary';

/** Travel Cost Intelligence (src/flightintel/itinerary/costs.py). Amounts are strings with 2 decimals; null = UNKNOWN (never zero).
 *  GET  /api/intel/itinerary/finance[?user=]            baseline for you (or another traveler, read-only)
 *  POST /api/intel/itinerary/finance/scenario           same engine with unsaved what-if overrides
 *  GET/PUT /api/intel/itinerary/finance/assumptions     your own persisted cost assumptions (server-validated) */
export type Ccy = 'EUR' | 'BRL' | 'USD' | 'RUB';
export const CCYS: Ccy[] = ['EUR', 'BRL', 'USD', 'RUB'];
export type Amt = Record<Ccy, string | null>;
export type Tier = 'confirmed' | 'projected';
export interface PersonFinance {
  consumption: Record<Tier, Amt>; payment_responsibility: Record<Tier, Amt>; actual_paid: Amt; confirmed_unpaid: Amt; estimated_remaining: Amt;
  projected_out_of_pocket_before_settlement: Amt; proposed_settlement: Amt | null; projected_net_after_settlement: Amt | null;
  complete: boolean; unknown_items: string[]; by_category: Record<string, Amt>;
}
export interface ExpenseRow {
  expense_id: string; source_ref: string | null; category: string; stay_id: string | null; leg_ids: string[]; date_from: string | null; date_to: string | null;
  beneficiaries: string[]; payer: string | null; payer_is_proposal: boolean; basis: string; quantity: Record<string, number | null> | null; kind: string; tier: 'confirmed' | 'projected' | 'unknown';
  optional: boolean; equalizable: boolean; shared: boolean; alternative_group: string | null; selected: boolean; gift: { from: string; to: string } | null; notes: string[];
  name?: string | null; city?: string | null; label?: string | null; allocation: Record<string, string>; native: { amount: string | null; currency: string | null };
  amount: Amt; paid: Amt | null; evidence: Record<string, unknown>; in_baseline: boolean;
}
export interface HotelMetric {
  expense_id: string; hotel_id: string; name: string | null; city: string; stay_id: string; checkin: string; checkout: string; nights: number | null; guests: number | null;
  payer: string | null; payer_is_proposal: boolean; booking_status: string; payment_status: string | null; kind: string; tier: string; native: { amount: string | null; currency: string | null };
  total: Amt; room_night: Amt; person_night: Amt; per_person: Record<string, Amt>; beneficiaries: string[]; optional: boolean; gift: { from: string; to: string } | null; notes: string[];
}
export interface LegMetric {
  expense_id: string; leg_ids: string[]; mode: string; route: (string | string[])[] | null; date_from: string | null; date_to: string | null; travelers: string[]; payer: string | null;
  payer_is_proposal: boolean; basis: string; kind: string; tier: string; native: { amount: string | null; currency: string | null }; party: Amt; per_person: Record<string, Amt | null>;
  evidence: Record<string, unknown>; alternative_group: string | null; selected: boolean; segment_prices: Record<string, null> | null; estimated_minutes: number | null; notes: string[]; in_baseline: boolean;
}
export interface Cashflow { date: string | null; expense_id: string; payer: string; kind: string; status: string; native: { amount: string | null; currency: string | null }; amount: Amt; source: string | null }
export interface Overrides {
  prices?: Record<string, { amount: number | null; currency?: string }>; fx?: Partial<Record<Ccy | 'CNY' | 'HUF', number>>; alternatives?: Record<string, string>;
  include_optional?: boolean | string[]; include_gift?: boolean; use_targets?: boolean;
}
export interface Finance {
  people: string[]; today: string; per_person: Record<string, PersonFinance>;
  combined: { consumption: Record<Tier, Amt>; unallocated: Record<Tier, Amt>; reconciliation_difference_eur: Record<Tier, string>; known_items: number; unknown_items: string[]; unassigned_payer: string[]; overpaid: { expense_id: string; amount_eur: string }[]; settlement_note: string };
  settlement: { confirmed_commitments: { from: string; to: string; amount: string } | null; projected_shared_costs: { from: string; to: string; amount: string } | null; scope: string };
  excluded: { expense_id: string; why: string }[];
  accommodation: { hotels: HotelMetric[]; weighted_person_night: Record<string, { value: Amt; cost: Amt; nights: number }>; party_room_night: { value: Amt; cost: Amt; room_nights: number };
    coverage: { nights_with_price: number; nights_total: number; solo_nights: number; shared_nights: number }; lowest: string | null; highest: string | null; city_ranking: { city: string; expense_id: string; room_night: Amt }[]; method: string };
  transport: { legs: LegMetric[]; subtotal: Record<string, Record<'flight' | 'rail' | 'transfer', Amt>> };
  cashflows: Cashflow[]; expense_rows: ExpenseRow[];
  fx: { base: 'EUR'; what_if: boolean; currencies: Record<string, { per_usd: string | null; as_of: string | null; stale: boolean | null }>; ledger_reference: Record<string, unknown> | null; note: string };
  ledger_views: Record<'actual_paid' | 'confirmed_commitments' | 'projected_shared_costs' | 'ownership_target', LedgerView> | null;
  scenario: { active: boolean; overrides: unknown; baseline_combined?: Record<Tier, Amt>; baseline_per_person?: Record<string, Record<Tier, Amt>>; delta_per_person_projected_eur?: Record<string, string | null>; delta_combined_projected_eur?: string | null };
  assumptions_of: { user: string; read_only: boolean; writable: boolean; backend: string; updated_at: string | null };
}
export interface Assumption { id: string; category: string; label: string; amount: number | null; currency: string | null; basis: 'total' | 'per_person' | 'per_day' | 'per_person_day'; days?: number | null; travelers?: string[]; payer?: string | null; date?: string | null; note?: string | null }
export interface AssumptionsDoc { user: string; read_only: boolean; writable: boolean; backend: string; assumptions: Assumption[]; updated_at: string | null }

const q = (user?: string | null) => (user ? `?user=${encodeURIComponent(user)}` : '');
export const useFinance = (user?: string | null) =>
  useQuery({ queryKey: ['intel', 'finance', user ?? 'me'], queryFn: () => api.get<Finance>(`/api/intel/itinerary/finance${q(user)}`), staleTime: 5 * 60_000 });
export const useScenario = (overrides: Overrides | null, user?: string | null) =>
  useQuery({ queryKey: ['intel', 'finance', 'scenario', user ?? 'me', overrides], enabled: !!overrides, placeholderData: keepPreviousData, staleTime: 60_000,
    queryFn: () => api.post<Finance>('/api/intel/itinerary/finance/scenario', { overrides, user: user ?? undefined }) });
export const useAssumptions = (user?: string | null) =>
  useQuery({ queryKey: ['intel', 'finance', 'assumptions', user ?? 'me'], queryFn: () => api.get<AssumptionsDoc>(`/api/intel/itinerary/finance/assumptions${q(user)}`) });
export function useSaveAssumptions() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (assumptions: Assumption[]) => api.put<{ ok: boolean; count: number }>('/api/intel/itinerary/finance/assumptions', { assumptions }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['intel', 'finance'] }),
  });
}
