import { useQuery } from '@tanstack/react-query';
import { api } from './client';

/** CA720 on the Air China Hungary storefront (GET /api/intel/ca720). Native HUF as read; USD/EUR are dated ECB reference conversions; null = UNKNOWN. */
export interface Brl { amount: string; historical_gross_brl: string; historical_net_brl: string; replacement_brl: string; lot_gross_rate: string; replacement_rate: string; basis: string }
export interface Target {
  target_usd: string; price_usd: string; gap_usd: string; gap_pct: string; met: boolean; rate_day: string; huf_per_usd: string; target_in_huf_today: string;
  target_in_eur_today: string; fare_drop_needed_huf: string; fare_drop_needed_pct: string; huf_per_usd_needed_for_same_fare: string; fx_move_needed_pct: string;
}
export interface FarePoint { at: string; huf: string; reference_huf: string | null; change_huf: string | null; change_pct: string | null; usd: string | null; eur: string | null; huf_per_usd: string | null }
export interface Fare {
  product: string; cabin: 'ECONOMY' | 'PREMIUM_ECONOMY'; family: string; class: string | null; latest: FarePoint; series: FarePoint[];
  baggage: string | null; change_fee: string | null; refund_fee: string | null; miles: string | null; advertised_reference_huf: string | null;
  reference_note: string; target: Target | null;
}
export interface OtaSpread { provider: string; at?: string; usd: string | null; spread_usd: string | null; spread_pct: string | null }
export interface Upgrade {
  versus: string; economy_at: string; premium_at: string; economy_huf: string; premium_huf: string; upgrade_huf: string; upgrade_pct: string | null;
  upgrade_usd: string | null; upgrade_eur: string | null; usd_per_flight_hour: string | null; premium_costs_more: boolean;
}
export interface Departure {
  date: string; ca720_nonstop: { offered: boolean; huf: string | null; family: string | null }; ca720_not_in_results: boolean;
  cheapest_connection: { product: string; huf: string; usd: string | null; itinerary: { flights: string; dep: string; arr: string; arrive_date: string; duration: string; layover: string } | null } | null;
  arrives: string | null; meets_entry_target: boolean | null;
}
export interface Ca720Data {
  status: 'OK' | 'NO_DATA'; day?: string; fx_basis?: string; note?: string;
  fx_today?: { huf_per_usd: string; usd_per_eur: string; brl_per_usd: string };
  execution_rates?: { status: 'UNKNOWN' | 'RECORDED'; note: string; how_to_record: string };
  fares: Fare[];
  brl_economy_standard?: { USD: Brl | null; EUR: Brl | null } | null;
  spread?: { economy_standard: { official_at: string; official_huf: string; official_usd: string | null; ota: OtaSpread[] }[]; note: string };
  upgrade?: Upgrade[] | null;
  cabin_quality?: {
    flight_hours: string; benefits_gained: string[]; benefits_lost: string[]; unverified: string[]; quality_premium_status: string; note: string;
    comfort: { score: number | null; status: string; needs: string[]; how_to_close: string };
    verified: Record<string, { value: string | number; level: string; source: string }>; aircraft: { type: string; level: string };
    third_party_conflicting: { source: string; claim: string; level: string }[];
  };
  departure_test?: Departure[];
}

export const useCa720 = () => useQuery({ queryKey: ['intel', 'ca720'], queryFn: () => api.get<Ca720Data>('/api/intel/ca720'), staleTime: 5 * 60_000 });
