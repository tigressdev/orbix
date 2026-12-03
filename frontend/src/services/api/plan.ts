import { useQuery } from '@tanstack/react-query';
import { api } from './client';

/** Defined trip plan (GET /api/intel/plan): stops, inbound legs and booking status. No amounts. */
export type BookingStatus = 'PURCHASED' | 'VERIFIED' | 'COMPLETED' | 'OPEN' | 'TO_DEFINE' | 'UNKNOWN';
export interface PlanStatus { status: BookingStatus; status_label: string; payer: string | null; responsibility?: string; action: string | null }
export interface PlanStop {
  city: string; from: string; to: string | null; nights: number | null; note?: string; mandatory?: boolean; hosted?: boolean;
  pax?: number; birthday?: string;
  inbound: { label: string; dep?: string; arr?: string; procurement_id: string | null } & PlanStatus;
  stay: PlanStatus | null;
}
export interface Plan {
  version: string | null; stops: PlanStop[]; anchor_rule: string | null; singapore: string | null;
  open: { id: string; segment: string; payer: string | null; action: string | null }[];
}

export const usePlan = () => useQuery({ queryKey: ['intel', 'plan'], queryFn: () => api.get<Plan>('/api/intel/plan'), staleTime: 5 * 60_000 });
