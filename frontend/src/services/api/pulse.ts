import { useQuery } from '@tanstack/react-query';
import { api } from './client';

/** Price Pulse market dimensions (GET /api/intel/pulse). Amounts are observed USD as exact strings; null = UNKNOWN, never zero. */
export interface Intraday {
  product: string; provider: string; day: string | null; readings: { at: string; usd: string }[]; unavailable: string[];
  open?: string; last?: string; low?: string; high?: string; change?: string; change_pct?: string | null;
}
export interface SpreadDate { date: string; usd: string; reference_premium: string | null; reference_premium_pct: string | null; latest_unavailable: boolean }
export interface SpreadDay { day: string; reference_usd: string | null; reference_latest_unavailable: boolean; dates: SpreadDate[]; unavailable: string[] }
export interface QualitySweep {
  at: string; preferred_usd: string; cheapest_alternative: string | null; alternative_usd: string | null;
  premium: string | null; premium_pct: string | null; alternatives: number;
}
export interface PulseSegment {
  id: string; label: string; reference_date: string; focus: string; payer: string | null; intraday: Intraday[];
  spread: { family: string; provider: string; days: SpreadDay[] } | null;
  quality: { preferred: string; provider: string; why: string[]; sweeps: QualitySweep[] } | null;
}
export interface PulseData { segments: PulseSegment[]; basis: string; observations: number }

export const usePulse = () => useQuery({ queryKey: ['intel', 'pulse'], queryFn: () => api.get<PulseData>('/api/intel/pulse'), staleTime: 5 * 60_000 });
