import { useQuery } from '@tanstack/react-query';
import { api } from './client';

/** Quali-T Flight Concierge (GET /api/intel/concierge). Prices are USD list prices from browser reads; null = UNKNOWN. */
export type Eligibility = 'QUALIFIED' | 'CONDITIONAL' | 'ACCEPTED_EXCEPTION' | 'UNKNOWN' | 'REJECTED';

export interface ConciergeOption {
  id: string; status: Eligibility; reasons: string[]; price: number; currency: string | null;
  burden: number; elapsed_h: number | null; transit_h: number; connections: number; confidence: number;
  nonstop: boolean; ticketing: 'single' | 'separate' | null; source: string | null;
  dep: string | null; arr: string | null; layovers: { airport: string; minutes: number | null }[];
  checked_kg: number | null; note: string; verified: boolean;
}
export interface ConciergePick { kind: string; label: string; id: string; price: number; basis: 'QUALIFIED' | 'CONDITIONAL_ONLY'; why: string }
export interface QualityPremium {
  better: string; versus: string; versus_status: Eligibility; premium: number; premium_pct: number;
  transit_hours_saved: number | null; destination_hours_preserved: number; hours_saved: number | null;
  usd_per_hour_saved: number | null; connections_removed: number; within_default_wtp: boolean | null;
}
export interface ConciergeRoute {
  route: string; counts: Record<Eligibility, number>; picks: ConciergePick[]; premium: QualityPremium | null; options: ConciergeOption[];
}
export interface CoverageRow {
  route: string; source: string; status: string; observed: string; qualified_or_conditional: string;
  min_qualified_usd: string; exact_target_found: string; note: string;
}
export interface Concierge {
  profile: string; version: string; data_file: string; note: string;
  policy: { max_total_h: number; max_connections: number; max_connection_h: number; min_checked_kg: number; excluded_countries: string[];
    excluded_airports: string[]; no_overnight_layover: boolean; no_self_transfer: boolean; wtp_usd_per_hour: number };
  routes: ConciergeRoute[]; coverage: CoverageRow[];
}

export const useConcierge = () =>
  useQuery({ queryKey: ['intel', 'concierge'], queryFn: () => api.get<Concierge>('/api/intel/concierge'), staleTime: 5 * 60_000 });
