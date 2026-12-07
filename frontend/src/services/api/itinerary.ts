import { useQuery } from '@tanstack/react-query';
import { api } from './client';

/** Canonical itinerary (GET /api/intel/itinerary, schema 2.0 manifest + repo overlay). Decimals arrive as strings; null = UNKNOWN (never zero).
 *  GET /api/intel/itinerary/share returns the allow-listed presentation subset (no payment details, history or internals). */
export type Lang = 'en' | 'pt' | 'ru';
export type Money = string | null;
export type Localized = Partial<Record<Lang, string>>;
export interface Norm {
  kind: 'observed' | 'historical_reference' | 'estimated' | 'target' | 'confirmed_booking' | 'actual_payment';
  declared_kind?: string;
  native: { amount: Money; currency: string | null; basis: string };
  per_person: Record<string, Money>; party_total: Record<string, Money>; per_night: Record<string, Money>;
  observed_at: string | null; provider: string | null; completeness: 'complete' | 'lower_bound'; unknown_components: string[];
  live_availability: boolean; product?: string; travelers?: number; times?: { departure_local?: string; arrival_local?: string } | null;
}
export interface Img {
  rel: string; src: string; srcset?: string; width: number; height: number; kind: string; role: string; note?: string;
  alt: Localized; listing: boolean; generated: boolean; derived_from?: string; derivation?: string;
}
export interface Assets {
  stays: Record<string, { hero: Img | null; gallery: Img[]; concept: Img | null; hero_override_reason?: string | null }>;
  hotels: Record<string, Img | null>; missing: string[]; privacy?: string;
}
export interface Stay {
  id: string; destination: string; arrival: string | null; departure: string; nights: number | null; lat: number; lon: number;
  names?: Localized; hotels: string[]; travelers?: string[]; status?: string; country?: string;
  arrival_depends_on?: string; meeting_date_confirmed?: boolean; onward_date_flexible?: boolean;
}
export interface RailWindow {
  id: string; date: string; origin: string; destination: string; state: string; mode?: string; opens_on: string; days_until_open?: number; note?: string;
  preferred_train?: string | null; preferred_train_verified?: boolean | null; comparison_only?: boolean; suggested_sample_date?: string | null;
  reference?: Record<string, unknown> | null; samples?: Record<string, unknown>[];
}
export interface Leg {
  id: string; kind: 'flight' | 'rail' | 'transfer'; connects: (string | null)[] | null; origin: string | string[]; destination: string | string[];
  date?: string; date_range?: { start: string; end: string } | null; alternative_dates?: string[] | null; preferred_flight?: string | null;
  preferred_train?: string | null; priority?: string | null; payer?: string | null; flight?: string | null; booking_status: string; tracked?: boolean;
  alternative_group?: string | null; mode?: string | null; estimated_minutes?: number | null; history_count?: number; travelers?: string[];
  comparison_only?: boolean | null; prices?: { latest?: Norm; target?: Norm; reference?: Norm }; booking_window?: RailWindow;
}
export interface Hotel {
  id: string; name?: string | null; city: string; stay: string; checkin: string; checkout: string; nights?: number; guests?: number;
  payer: string | null; booking_status: string; payment_status?: string; payment_date?: string; room?: string | null; requires_requote?: boolean;
  shared_cost?: boolean; river_view?: boolean; private_balcony?: boolean; prepayment_required?: boolean; cancellation_window_minutes?: number;
  smoking_permitted?: boolean; accommodation_type?: string; possible_gift_from?: string; gift_recipient?: string; gift_optional?: boolean;
  preferred_area?: string; prices?: Norm[]; image?: Img | null;
  room_size_m2?: number; window?: boolean; private_bathroom?: boolean; non_smoking?: boolean; area?: string;
  nearby?: string | Record<string, number>; free_cancellation_local?: string; rating?: { value: number; count: number; source: string };
}
/** One recommended day (kit 2026-12-07): PT/RU text only; English falls back to Portuguese with a visible label. Never a booking. */
export interface JourneyDay { date: string; stay_id: string; status: 'recommended' | 'recommended_conditional'; conditional: boolean; text: { pt: string; ru: string } }
export type Ccy3 = Record<'BRL' | 'EUR' | 'RUB', Money>;
/** Shared accommodation ledger (costs.accommodation_ledger): original currencies + BRL/EUR/RUB at the manifest planning FX. */
export interface AccommodationLedger {
  currencies: ('BRL' | 'EUR' | 'RUB')[]; people: string[]; split: Record<string, string>;
  fx: { pivot: string; as_of: string | null; rates: Record<string, { rate: number; date: string; source: string }>; note: string };
  rows: { id: string; name: string | null; city: string; nights: number | null; guests: number | null; payer: string | null; payer_is_proposal: boolean;
    booking_status: string; payment_status: string | null; payment_date: string | null; original: { amount: Money; currency: string | null; kind: string | null };
    normalized: Ccy3; per_room_night: Ccy3; per_person_night: Ccy3 }[];
  confirmed_commitments: { hotels: string[]; nights: number; guest_nights: number; by_person: Record<string, Ccy3>; total: Ccy3; per_person_equal_share: Ccy3;
    per_room_night: Ccy3; per_person_night: Ccy3; shares_pct: Record<string, string> | null;
    equalization: { from: string; to: string; amount: Ccy3; kind: string } | null; complete: boolean; note: string };
  actual_paid_verified: { by_person: Record<string, Ccy3 | null>; unverified: string[]; scheduled: { id: string; date: string | null }[]; complete: boolean; note: string };
  views: Record<LedgerViewName, { hotels: string[]; unknown_amount: string[]; unassigned_payer: string[]; unverified_payment: string[]; complete: boolean; is_debt: boolean;
    kind: string; shared_by: Record<string, Ccy3>; total: Ccy3; target_share: Record<string, Ccy3>; settlement: { from: string; to: string; amount: Ccy3 } | null }>;
  projection: { missing: string[]; not_full_trip_total: boolean; payer_targets: Record<string, string[]> };
  excluded: { id: string; name: string | null; why: 'gift' | 'solo' }[];
}
export interface Issue { severity: 'error' | 'warning' | 'unverified' | 'info'; code: string; ids: string[]; message: string }
export type LedgerViewName = 'actual_paid' | 'confirmed_commitments' | 'projected_shared_costs' | 'ownership_target';
export interface LedgerView {
  shared_by: Record<string, Money>; equalization: Money; settlement: { from: string; to: string; amount: Money } | null; complete: boolean; is_debt: boolean;
  hotels?: string[]; total?: Money; difference?: Money; unknown_amount?: string[]; unassigned_payer?: string[]; unverified_payment?: string[]; target_share?: Record<string, Money>;
}
export interface Ledger extends Record<LedgerViewName, LedgerView> {
  base_currency: string; formula: string; split?: Record<string, string>;
  gifts: { id: string; name: string | null; gift_from: string; gift_to: string; optional: boolean }[];
  deferred_payments?: { id: string; name: string | null; payer: string | null; payment_status: string | null; payment_date: string | null; EUR?: Money; native: { amount: number | null; currency: string | null } }[];
  solo_costs?: { id: string; name: string | null; city: string; payer: string | null }[];
  hotels?: { id: string; name: string | null; city: string; payer: string | null; booking_status: string; price_kind?: string | null; native: { amount: number | null; currency: string | null }; EUR?: Money; payer_is_proposal?: boolean; shared_cost?: boolean }[];
}
export interface HistoryPoint { observed_at: string; provider: string; product: string; price: number; currency: string; usd: number | null; kind: string }
export interface Comparison {
  group: string; missing: string[]; note: string | null;
  verdict: { fastest?: string; cheapest?: string; lowest_risk?: string; time_saved_min?: number; recommendation: string | null };
  options: { id: string; mode: string; door_to_door_min: number | null; in_vehicle_min: number | null; luggage: string; luggage_rule?: string | null; connection_risk: string | null; risk_notes: string[]; price_pp_eur: Money; estimate_basis: string | null }[];
}
export interface Contingency { id: string; condition: string; action: string; state: string; derived: Record<string, unknown>[]; f08_ticket_routing?: string }
export interface Editorial {
  title?: Partial<Record<'pt-BR' | 'ru-RU' | 'en', string>>;
  chapters?: { id: string; stays: string[]; emphasis?: string }[];
  national_note?: Partial<Record<'pt-BR' | 'ru-RU' | 'en', string>>;
}
export interface EventItem { id: string; date?: string; date_range?: string[]; city: string; event?: string; name?: string; program_status?: string; seasonal?: boolean }

/** Fields present in both payloads (full and share). */
export interface ItineraryBase {
  trip_id: string; version: string; traveler_names: string[]; travel_period: { start: string; end: string };
  stays: Stay[]; legs: Leg[]; hotels: Hotel[]; ledger?: Ledger; rail: RailWindow[]; journey: JourneyDay[]; labels: Record<string, Record<Lang, string>>;
  editorial: Editorial; map: { ordered_stay_ids?: string[]; include_transfer_waypoints?: string[]; probable_legs_dashed?: boolean; traveler_filter?: boolean };
  waypoints: Record<string, { lat: number; lon: number }>; assets: Assets;
}
export interface Itinerary extends ItineraryBase {
  share?: false; ledger: Ledger; accommodation_ledger: AccommodationLedger; schema_version: string; revision: string; mode?: string; itinerary_locked?: boolean; travelers: number; base_currency: string; today: string;
  excluded_destinations: string[];
  anchors: { id: string; flight: string | null; origin: string; destination: string; date: string; depart_local?: string; arrive_local?: string; booking_status: string; travelers?: string[]; verify_full_ticket_routing?: boolean }[];
  experiences: EventItem[]; validation: { ok: boolean; counts: Record<string, number>; issues: Issue[] };
  beijing_scenarios: { flight_date: string; beijing_arrival: string; nights: number; budapest_nights: number; uncovered_nights: string[]; budapest_uncovered_nights: string[] }[];
  contingencies: Contingency[]; comparisons: Comparison[]; history: Record<string, { products: string[]; points: HistoryPoint[]; count: number }>;
  rail_policy?: { user_reported_visible_through?: string; opening_rule?: string; booking_window_days_inclusive?: number };
  decisions: { priority: 'P0' | 'P1' | 'P2' | 'P3'; ids: string[]; text: string }[];
  tracking: { source: string | null; active_jobs: number }; note: string;
}
export interface ItineraryShare extends ItineraryBase { share: true; events: EventItem[] }

export const useItinerary = () => useQuery({ queryKey: ['intel', 'itinerary'], queryFn: () => api.get<Itinerary>('/api/intel/itinerary'), staleTime: 5 * 60_000 });
export const useItineraryShare = () => useQuery({ queryKey: ['intel', 'itinerary', 'share'], queryFn: () => api.get<ItineraryShare>('/api/intel/itinerary/share'), staleTime: 5 * 60_000 });
