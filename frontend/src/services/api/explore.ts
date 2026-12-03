import { useMutation, useQuery } from '@tanstack/react-query';
import { api } from './client';

/** Quali-T Explore (GET /api/intel/explore). Facts carry a verification level; prices keep currency, nights and conditions. */
export type Relation = 'CONFIRMED' | 'PLANNED' | 'FLEXIBLE_WINDOW' | 'NEARBY_EXCURSION' | 'SPECIAL_OCCASION' | 'OPPORTUNISTIC' | 'INCOMPATIBLE';
export type Category = 'heritage' | 'wellness' | 'seasonal' | 'innovation' | 'taste' | 'nature' | 'occasion';
export type Portfolio = 'strategic' | 'recovery' | 'exceptional';

export interface Destination {
  id: string; name: string; native: string; country: string; region: string; plan_city: string | null; window: string; stay: string;
  categories: Category[]; highlights: string[]; access: string; weather: string; accommodation_budget: string | null; verification: string;
  relation: Relation; opportunistic?: boolean;
}
export interface Experience {
  id: string; category: Category; destination: string; name: string; date_or_window: string; window_basis: string; year_confirmation: string;
  weather_dependent: boolean; access: string; verification: string;
}
export interface Observation {
  kind: 'public' | 'member' | 'package'; source: string; observed_at: string; plan: string; nights: number | null; currency: string;
  total: number | null; per_night: number | null; standalone_total?: number; taxes?: string; breakfast?: boolean | null; free_cancel?: boolean | null;
  pay?: string | null; verified: string; price_basis: 'STAY_TOTAL' | 'NIGHTLY_HEADLINE' | 'UNKNOWN'; usd: { total: number | null; per_night: number | null } | null;
}
export interface Hotel {
  id: string; name: string; destination: string; type: string; stars: number | null; rating: number | null; district: string; portfolios: Portfolio[];
  dates: string; pax: number; property_amenities: Record<string, string>; room_amenities: Record<string, string>; room: string;
  observations: Observation[]; next_action: string | null;
  fit: { criteria: { requirement: string; level: 'VERIFIED' | 'USER_REPORTED' | 'UNKNOWN' }[]; verified: number; reported: number; unknown: number; summary: string };
}
export interface Collection { id: string; title: string; subtitle: string; items: string[]; featured?: boolean }
export interface Bundle {
  id: string; title: string; components: { label: string; hotel_id?: string; currency: string | null; amount: number | null; basis: string; optional?: boolean }[];
  dependencies: string[]; known_total_by_currency: Record<string, number>; unknown_components: string[]; pax: number;
  per_traveller_known: Record<string, number>; complete: boolean;
}
export interface Scenario {
  id: string; title: string; bases: { city: string; nights: number }[]; experiences: string[]; seasonal_confidence: string;
  metrics: { hotel_changes: number; intercity_transfers: number; nights_per_base: Record<string, number>; nights_total: number; fits_window: boolean;
    recovery_bases: number; transfer_time: number | null; transfer_time_basis: string; cost_range: string | null; cost_basis: string;
    shanghai_arrival: string; shenzhen_two_full_days: boolean };
}
export interface ExploreData {
  version: string; fx_reference: { EURUSD: number; basis: string } | null; note: string;
  destinations: Destination[]; experiences: Experience[]; hotels: Hotel[]; watchlist_only: string[]; collections: Collection[];
  birthday: { requirements: string[]; windows: string[] } | null; bundles: Bundle[];
  southern: { window: { from: string; to: string; nights: number; enter_from: string; exit_to: string }; note: string; scenarios: Scenario[] } | null;
  itinerary: { city: string; from: string; to: string | null; nights: number | null; status: string; birthday?: string }[];
}

export const useExplore = () => useQuery({ queryKey: ['intel', 'explore'], queryFn: () => api.get<ExploreData>('/api/intel/explore'), staleTime: 5 * 60_000 });

/** Concierge research request -> local investigation queue (rejected on the hosted read-only app). */
export const useInvestigate = () =>
  useMutation({ mutationFn: (b: { product: string; detail: string; steps?: string[] }) => api.post<{ task_id: string | null; duplicate: boolean }>('/api/intel/investigate', b) });
