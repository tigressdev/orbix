import { useQuery } from '@tanstack/react-query';
import { api } from './client';

/** Travel Intelligence API (GET /api/intel/*). Money is an exact decimal STRING; null means UNKNOWN (never zero). */
export type Dec = string;
export type ValueBasis = 'OBSERVED' | 'CONVERTED' | 'ESTIMATED' | 'UNKNOWN';
export type Signal = 'BUY_CANDIDATE' | 'REVIEW_NOW' | 'WATCH' | 'WAIT_WITH_DEADLINE' | 'PRICE_TOO_HIGH' | 'INVALID_QUOTE' | 'NOT_COMPARABLE' | 'INSUFFICIENT_EVIDENCE';
export type MemoryKind = 'DISCOVERED' | 'NEW_LOW' | 'LOST' | 'REAPPEARED';

export interface IntelEvidence {
  source: string; point_of_sale: string; stage: string; info_class: string; path: string; line: number; sha256: string;
  quality_flags: string[]; blocking_flags: string[]; calculation: string; reason: string;
}
export interface IntelPoint {
  obs_id: string; capture_day: string; captured_at: string; price: Dec; currency: string; currency_source: string;
  price_usd: Dec | null; value_basis: ValueBasis; reliable: boolean; in_metrics: boolean; is_reliable_min: boolean;
  flight: { origin: string; destination: string; flight_date: string; dep_local: string; arr_local: string; plus_days: number; stops: number;
    duration_min: number; carriers: string | null; baggage: Record<string, string> };
  evidence: IntelEvidence;
}
export interface IntelMetrics {
  observation_count: number; first_reliable_day?: string; latest_day?: string; latest_price?: Dec; historical_min?: Dec; historical_min_day?: string;
  historical_max?: Dec; opportunity_decay?: Dec; opportunity_decay_pct?: Dec; latest_delta?: Dec; latest_delta_pct?: Dec;
  price_age_days?: number; freshness?: 'FRESH' | 'RECENT' | 'AGING' | 'STALE';
}
export interface IntelEvent { kind: MemoryKind; at: string; price_usd: Dec; reference_usd: Dec | null }
export interface IntelSeries {
  series_key: string; origin: string | null; dest_city: string | null; flight_date: string | null; points: IntelPoint[];
  metrics: IntelMetrics; regime: string; regimes: string[]; signal: Signal; signal_reason: string;
  confidence: { score: Dec | null; label: 'HIGH' | 'MEDIUM' | 'LOW' | 'UNKNOWN' };
  comparability: null | { same_flight: boolean; comparable: boolean; reasons: string[]; latest_flight_track: { capture_day: string; price_usd: Dec }[] };
  memory: null | { best_price_usd: Dec; best_day: string; currently_open: boolean; window_days_observed: number; losses: number;
    reappearances: number; decay_usd: Dec | null; events: IntelEvent[] };
}
export interface IntelOpportunities {
  schema_version: string; as_of: string; currency: 'USD'; series: IntelSeries[]; captured_at_basis: string; blocking_flags: string[]; note: string;
}

export const useIntelOpportunities = () =>
  useQuery({ queryKey: ['intel', 'opportunities'], queryFn: () => api.get<IntelOpportunities>('/api/intel/opportunities'), staleTime: 5 * 60_000 });
