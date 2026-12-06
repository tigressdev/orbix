import { useQuery } from '@tanstack/react-query';
import { api } from './client';

/** Asian gateway intelligence (GET /api/intel/gateways). USD strings; fares are list prices, never purchase totals; null = UNKNOWN. */
export interface GatewayRow {
  id: string; label: string; gateway: string; kind: 'SINGLE_TICKET' | 'GATEWAY_ONWARD'; dep_date: string; carriers: string; status: string; reasons: string[];
  modifies_itinerary: string[]; ticketing: string; checked_kg: number | null; bag_note: string; fare_native: string; fare_source: string; fare_usd: string | null;
  onward_usd: string | null; effective_usd: string; unknown_components: string[]; lower_bound: boolean; components: Record<string, string | null>;
  dep: string; arrives: string; elapsed_h: number; connections: number; burden: number; quality_adjusted_usd: string; rank?: number;
  vs_reference: { effective_usd: string; elapsed_h: number; quality_adjusted_usd: string };
}
export interface ScanRow { gw: string; tier: 1 | 2; d14: string; d15: string; note: string }
export interface EntryRow { country: string; airports: string[]; status: string; confidence: string; basis: string; valid_until?: string; note?: string; sources?: string[] }
export interface GatewayData {
  status: 'OK' | 'NO_DATA'; note?: string; day?: string; fx_basis?: string; value_usd_per_burden_point?: number; more_qualified?: number;
  reference?: GatewayRow; ranking?: GatewayRow[]; rejected?: GatewayRow[]; scan?: ScanRow[]; entry?: EntryRow[]; notes?: string[];
  estimates?: { hotel_night_beijing: string; hotel_night_budapest: string; transfer_per_arrival: string; extra_bag_separate_ticket: string; basis: string };
}

export const useGateways = () => useQuery({ queryKey: ['intel', 'gateways'], queryFn: () => api.get<GatewayData>('/api/intel/gateways'), staleTime: 5 * 60_000 });
