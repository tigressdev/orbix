import type { Feature, FeatureCollection, LineString, Point } from 'geojson';
import type { Leg, Stay } from '@/services/api/itinerary';

/**
 * Pure adapter: canonical itinerary payload (stays, legs incl. purchased anchors, waypoints) -> GeoJSON for the world map.
 * Coordinates come only from the manifest/overlay (stays, waypoints) or the airport config (anchor ends with no stay).
 * Lines are schematic connections between places, never flight paths or rail geometry. Nothing is inferred:
 * a leg whose end cannot be placed is listed in `unresolved` instead of being drawn.
 */
export type LonLat = [number, number];
/** booked = ticketed / confirmed; authorized = payment approved, ticket NOT issued yet (never drawn as booked). */
export type LineStatus = 'booked' | 'authorized' | 'reported' | 'pending' | 'probable' | 'comparison';
export type Mode = 'flight' | 'rail' | 'road';

export interface StopProps {
  id: string; order: number | null; kind: 'stay' | 'anchor' | 'transit'; code?: string | null; label: string; arrival: string | null; departure: string | null;
  travelers: string[]; status: string | null; anchors: string[]; dimmed: boolean;
}
export interface LineProps { id: string; mode: Mode; status: LineStatus; from: string; to: string; via: string[]; date: string | null; travelers: string[]; dimmed: boolean }
export interface Unresolved { id: string; reason: 'end_not_placeable' | 'no_inbound_leg' | 'unknown_arrival'; detail: string }
export interface RouteGeometry {
  stops: FeatureCollection<Point, StopProps>; lines: FeatureCollection<LineString, LineProps>;
  unresolved: Unresolved[]; bounds: [LonLat, LonLat] | null;
}
export interface GeometryInput {
  stays: Stay[]; legs: Leg[]; waypoints?: Record<string, Waypoint>;
  orderedStayIds?: string[]; transferWaypoints?: string[];
  /** airport code -> [lon, lat] from the airport config, null when unknown */
  airport: (code: string) => LonLat | null;
  /** display name of a stay or airport */
  name: (stay: Stay) => string;
  who?: string | null; showComparison?: boolean;
}

export interface Waypoint { lat: number; lon: number; code?: string; kind?: string; overnight?: boolean; leg?: string }

const BOOKED = new Set(['confirmed', 'booked', 'paid', 'confirmed_booking', 'ticketed']);
const AUTHORIZED = new Set(['payment_approved_ticketing_pending', 'authorized']);
export function lineStatus(leg: Pick<Leg, 'booking_status' | 'comparison_only'>): LineStatus {
  if (leg.comparison_only) return 'comparison';
  const s = leg.booking_status ?? '';
  if (BOOKED.has(s)) return 'booked';
  if (AUTHORIZED.has(s)) return 'authorized';
  if (s.startsWith('reported')) return 'reported';
  if (s.startsWith('probable')) return 'probable';
  return 'pending';
}

const first = (v: string | string[] | null | undefined) => (Array.isArray(v) ? v[0] : v) ?? null;
const near = (a: LonLat, b: LonLat) => Math.abs(a[0] - b[0]) < 0.6 && Math.abs(a[1] - b[1]) < 0.6;

/** Great-circle interpolation, longitudes unwrapped so a line never jumps across the antimeridian. */
export function arc(a: LonLat, b: LonLat, n = 48): LonLat[] {
  const r = Math.PI / 180;
  const [l1, p1, l2, p2] = [a[0] * r, a[1] * r, b[0] * r, b[1] * r];
  const d = 2 * Math.asin(Math.sqrt(Math.sin((p2 - p1) / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin((l2 - l1) / 2) ** 2));
  if (d < 1e-6) return [a, b];
  const out: LonLat[] = [];
  for (let i = 0; i <= n; i++) {
    const f = i / n;
    const A = Math.sin((1 - f) * d) / Math.sin(d);
    const B = Math.sin(f * d) / Math.sin(d);
    const x = A * Math.cos(p1) * Math.cos(l1) + B * Math.cos(p2) * Math.cos(l2);
    const y = A * Math.cos(p1) * Math.sin(l1) + B * Math.cos(p2) * Math.sin(l2);
    const z = A * Math.sin(p1) + B * Math.sin(p2);
    let lon = Math.atan2(y, x) / r;
    const prev = out[i - 1];
    if (prev) { while (lon - prev[0] > 180) lon -= 360; while (lon - prev[0] < -180) lon += 360; }
    out.push([lon, Math.atan2(z, Math.sqrt(x * x + y * y)) / r]);
  }
  return out;
}

export function buildRouteGeometry(inp: GeometryInput): RouteGeometry {
  const { stays, legs, airport, who = null, showComparison = false } = inp;
  const order = inp.orderedStayIds?.length ? inp.orderedStayIds : stays.map((s) => s.id);
  const byId = new Map(stays.map((s) => [s.id, s]));
  const wps = Object.entries(inp.waypoints ?? {}).filter(([n]) => !inp.transferWaypoints || inp.transferWaypoints.includes(n));
  const on = (list?: string[] | null) => !who || !list || list.length === 0 || list.includes(who);
  const unresolved: Unresolved[] = [];

  // stops: every stay in manifest order, then anchor airports that are not already a stay (e.g. São Paulo)
  const stops: Feature<Point, StopProps>[] = order.map((id) => byId.get(id)).filter((s): s is Stay => !!s).map((s) => ({
    type: 'Feature', geometry: { type: 'Point', coordinates: [s.lon, s.lat] },
    properties: { id: s.id, order: order.indexOf(s.id) + 1, kind: 'stay', label: inp.name(s), arrival: s.arrival, departure: s.departure,
      travelers: s.travelers ?? [], status: s.status ?? null, anchors: [], dimmed: !on(s.travelers) },
  }));
  const placeEnd = (stayId: string | null | undefined, code: string | null, leg: Leg): { p: LonLat; key: string } | null => {
    if (stayId && byId.has(stayId)) {
      const s = byId.get(stayId)!;
      const st = stops.find((f) => f.properties.id === s.id);
      if (st && leg.connects?.includes(null) && !st.properties.anchors.includes(leg.id)) st.properties.anchors.push(leg.id);   // anchor leg (one end outside the stays)
      return { p: [s.lon, s.lat], key: s.id };
    }
    const wp = wps.find(([n]) => code?.includes(n));
    if (wp) return { p: [wp[1].lon, wp[1].lat], key: wp[0] };
    if (!code) return null;
    const p = airport(code);
    if (!p) return null;
    const stay = stops.find((f) => f.properties.kind === 'stay' && near(f.geometry.coordinates as LonLat, p));
    if (stay) { if (!stay.properties.anchors.includes(leg.id)) stay.properties.anchors.push(leg.id); return { p: stay.geometry.coordinates as LonLat, key: stay.properties.id }; }
    let a = stops.find((f) => f.properties.kind === 'anchor' && near(f.geometry.coordinates as LonLat, p));
    if (!a) {
      a = { type: 'Feature', geometry: { type: 'Point', coordinates: p }, properties: { id: code, order: null, kind: 'anchor', label: code, arrival: null, departure: null, travelers: [], status: null, anchors: [], dimmed: false } };
      stops.push(a);
    }
    a.properties.anchors.push(leg.id);
    a.properties.travelers = [...new Set([...a.properties.travelers, ...(leg.travelers ?? [])])];
    a.properties.dimmed = !on(a.properties.travelers);
    return { p, key: a.properties.id };
  };

  const lines: Feature<LineString, LineProps>[] = [];
  for (const leg of legs) {
    if (leg.comparison_only && !showComparison) continue;
    if (leg.kind === 'transfer' && !wps.some(([n]) => String(leg.origin).includes(n) || String(leg.destination).includes(n))) continue; // intra-city transfers are not drawn
    const [ca, cb] = leg.connects ?? [null, null];
    const viaStart = leg.kind === 'transfer' ? wps.find(([n]) => String(leg.origin).includes(n)) : undefined;
    const a = viaStart ? { p: [viaStart[1].lon, viaStart[1].lat] as LonLat, key: viaStart[0] } : placeEnd(ca, first(leg.origin), leg);
    const viaEnd = leg.kind === 'rail' ? wps.find(([n]) => String(leg.destination).includes(n)) : undefined;
    const b = viaEnd ? { p: [viaEnd[1].lon, viaEnd[1].lat] as LonLat, key: viaEnd[0] } : placeEnd(cb, first(leg.destination), leg);
    if (!a || !b) {
      unresolved.push({ id: leg.id, reason: 'end_not_placeable', detail: `${first(leg.origin) ?? '?'} → ${first(leg.destination) ?? '?'}` });
      continue;
    }
    const mode: Mode = leg.kind === 'flight' ? 'flight' : leg.kind === 'rail' ? 'rail' : 'road';
    // connections (e.g. Istanbul on the Turkish BUD→IST→PEK order) are transit points, never stays and never numbered
    const via = (leg.via ?? []).map((code) => {
      const w = Object.entries(inp.waypoints ?? {}).find(([n, v]) => v.code === code || n === code);
      if (!w) { unresolved.push({ id: leg.id, reason: 'end_not_placeable', detail: `via ${code}` }); return null; }
      const [n, v] = w;
      let t = stops.find((f) => f.properties.kind === 'transit' && f.properties.id === n);
      if (!t) {
        t = { type: 'Feature', geometry: { type: 'Point', coordinates: [v.lon, v.lat] }, properties: { id: n, order: null, kind: 'transit', code: v.code ?? code, label: n,
          arrival: null, departure: null, travelers: [], status: null, anchors: [], dimmed: false } };
        stops.push(t);
      }
      if (!t.properties.anchors.includes(leg.id)) t.properties.anchors.push(leg.id);
      t.properties.travelers = [...new Set([...t.properties.travelers, ...(leg.travelers ?? [])])];
      t.properties.dimmed = !on(t.properties.travelers);
      return { p: [v.lon, v.lat] as LonLat, key: n };
    }).filter((x): x is { p: LonLat; key: string } => !!x);
    const pts = [a.p, ...via.map((v) => v.p), b.p];
    const coords = mode === 'flight' ? pts.slice(1).flatMap((p, i) => { const seg = arc(pts[i]!, p); return i ? seg.slice(1) : seg; }) : pts;
    // keep the line continuous across segments (arc unwraps each segment on its own)
    for (let i = 1; i < coords.length; i++) { while (coords[i]![0] - coords[i - 1]![0] > 180) coords[i] = [coords[i]![0] - 360, coords[i]![1]]; while (coords[i]![0] - coords[i - 1]![0] < -180) coords[i] = [coords[i]![0] + 360, coords[i]![1]]; }
    lines.push({
      type: 'Feature', geometry: { type: 'LineString', coordinates: coords },
      properties: { id: leg.id, mode, status: lineStatus(leg), from: a.key, to: b.key, via: via.map((v) => v.key), date: leg.date ?? leg.date_range?.start ?? null, travelers: leg.travelers ?? [], dimmed: !on(leg.travelers) },
    });
  }

  // a stay someone is on with no inbound leg for that person (e.g. Dmitriy's arrival in Beijing) stays unknown, never invented
  for (const id of order) {
    const s = byId.get(id);
    if (!s) continue;
    if (s.arrival == null) unresolved.push({ id: s.id, reason: 'unknown_arrival', detail: inp.name(s) });
    for (const t of s.travelers ?? []) {
      if (who && t !== who) continue;
      const inbound = legs.some((l) => !l.comparison_only && l.kind !== 'transfer' && l.connects?.[1] === s.id && (!l.travelers?.length || l.travelers.includes(t)));
      if (!inbound) unresolved.push({ id: s.id, reason: 'no_inbound_leg', detail: `${t} · ${inp.name(s)}` });
    }
  }

  const pts = [...stops.filter((f) => !f.properties.dimmed).map((f) => f.geometry.coordinates as LonLat), ...lines.filter((l) => !l.properties.dimmed).flatMap((l) => l.geometry.coordinates as LonLat[])];
  const bounds: [LonLat, LonLat] | null = pts.length
    ? [[Math.min(...pts.map((p) => p[0])), Math.min(...pts.map((p) => p[1]))], [Math.max(...pts.map((p) => p[0])), Math.max(...pts.map((p) => p[1]))]]
    : null;
  return { stops: { type: 'FeatureCollection', features: stops }, lines: { type: 'FeatureCollection', features: lines }, unresolved, bounds };
}

/** One movement of the journey in chronological order (what actually happens, day after day). */
export interface Step { n: number; id: string; date: string | null; mode: Mode; status: LineStatus; from: string; to: string; via: string[]; fromLabel: string; toLabel: string; dimmed: boolean }

/**
 * The drawn legs as the actual chronological itinerary: sorted by local travel date, ties kept in manifest leg order
 * (e.g. T04 Fenghuang → Guilin North before the X01 road transfer to Yangshuo). Undated legs go last, never guessed.
 */
export function chronology(g: RouteGeometry): Step[] {
  const label = new Map(g.stops.features.map((f) => [f.properties.id, f.properties.label]));
  return g.lines.features
    .map((f, i) => ({ f, i }))
    .sort((a, b) => (a.f.properties.date ?? '9999').localeCompare(b.f.properties.date ?? '9999') || a.i - b.i)
    .map(({ f }, k) => ({ n: k + 1, id: f.properties.id, date: f.properties.date, mode: f.properties.mode, status: f.properties.status, from: f.properties.from,
      to: f.properties.to, via: f.properties.via ?? [], fromLabel: label.get(f.properties.from) ?? f.properties.from, toLabel: label.get(f.properties.to) ?? f.properties.to, dimmed: f.properties.dimmed }));
}

/** Bounds of a subset of stops (and waypoints drawn as line ends), for the map's focus buttons. null when nothing matches. */
export function focusBounds(g: RouteGeometry, ids: string[]): [LonLat, LonLat] | null {
  const pts: LonLat[] = g.stops.features.filter((f) => ids.includes(f.properties.id)).map((f) => f.geometry.coordinates as LonLat);
  for (const l of g.lines.features) {
    const c = l.geometry.coordinates as LonLat[];
    if (ids.includes(l.properties.from) && !g.stops.features.some((f) => f.properties.id === l.properties.to)) pts.push(c[c.length - 1]!);
  }
  if (!pts.length) return null;
  return [[Math.min(...pts.map((p) => p[0])), Math.min(...pts.map((p) => p[1]))], [Math.max(...pts.map((p) => p[0])), Math.max(...pts.map((p) => p[1]))]];
}
