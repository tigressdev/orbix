import { describe, expect, it } from 'vitest';
import fixture from './fixtures/itinerary.fixture.json';
import { arc, buildRouteGeometry, chronology, focusBounds, lineStatus, type LonLat } from '@/features/home/routeGeometry';
import type { Leg, Stay } from '@/services/api/itinerary';

const AIRPORTS: Record<string, LonLat> = { GRU: [-46.473, -23.435], MAD: [-3.7038, 40.4168], BUD: [19.04, 47.5], PEK: [116.4, 39.9], NKG: [118.8, 32.06],
  DYG: [110.55, 29.35], SZX: [114.06, 22.54], SHA: [121.47, 31.23], SVO: [37.62, 55.76] };
const stays = fixture.stays as unknown as Stay[];
const legs = fixture.legs as unknown as Leg[];
const base = { stays, legs, waypoints: fixture.waypoints, orderedStayIds: fixture.map.ordered_stay_ids, transferWaypoints: fixture.map.include_transfer_waypoints,
  airport: (c: string) => AIRPORTS[c] ?? null, name: (s: Stay) => s.destination };
const line = (g: ReturnType<typeof buildRouteGeometry>, id: string) => g.lines.features.find((f) => f.properties.id === id);

describe('canonical route geometry', () => {
  it('keeps every stay S01–S12 in manifest order, with stable IDs', () => {
    const g = buildRouteGeometry(base);
    const st = g.stops.features.filter((f) => f.properties.kind === 'stay');
    expect(st.map((f) => f.properties.id)).toEqual(fixture.map.ordered_stay_ids);
    expect(st.map((f) => f.properties.order)).toEqual(st.map((_, i) => i + 1));
  });

  it('represents purchased anchors separately and does not duplicate Madrid', () => {
    const g = buildRouteGeometry(base);
    expect(line(g, 'F01')?.properties.status).toBe('reported');
    expect(line(g, 'F02')?.properties.status).toBe('booked');
    expect(line(g, 'F08')?.properties.status).toBe('reported');
    const gru = g.stops.features.find((f) => f.properties.id === 'GRU');
    expect(gru?.properties.kind).toBe('anchor');
    expect(gru?.properties.anchors.sort()).toEqual(['F01', 'F08']);
    const madrid = g.stops.features.filter((f) => f.properties.label === 'Madrid');
    expect(madrid).toHaveLength(1);                                  // the probable return stay S12 carries the MAD anchors
    expect(madrid[0]!.properties.anchors.sort()).toEqual(['F01', 'F02', 'F08']);
  });

  it('marks monitored legs pending and the probable return probable', () => {
    const g = buildRouteGeometry(base);
    for (const id of ['F04', 'F05', 'F06', 'T01', 'T06']) expect(line(g, id)?.properties.status).toBe('pending');
    expect(line(g, 'F07')?.properties.status).toBe('probable');
  });

  it('shows the T07 comparison only on request and never as an actual leg next to F05', () => {
    expect(line(buildRouteGeometry(base), 'T07')).toBeUndefined();
    const g = buildRouteGeometry({ ...base, showComparison: true });
    expect(line(g, 'T07')?.properties.status).toBe('comparison');
    expect(line(g, 'F05')?.properties.status).toBe('pending');
  });

  it('ends T04 at the Guilin North waypoint and draws only the X01 road transfer', () => {
    const g = buildRouteGeometry(base);
    expect(line(g, 'T04')?.properties.to).toBe('Guilin North');
    expect(line(g, 'X01')?.properties).toMatchObject({ mode: 'road', from: 'Guilin North', to: 'S07' });
    for (const id of ['X02', 'X03', 'X04']) expect(line(g, id)).toBeUndefined();     // intra-city transfers
  });

  it('keeps unknown dates unknown: Madrid arrival and Dmitriy inbound are listed, not invented', () => {
    const g = buildRouteGeometry(base);
    expect(g.unresolved).toContainEqual(expect.objectContaining({ id: 'S12', reason: 'unknown_arrival' }));
    const d = buildRouteGeometry({ ...base, who: 'Dmitriy' });
    expect(d.unresolved).toContainEqual(expect.objectContaining({ id: 'S02', reason: 'no_inbound_leg' }));
    expect(d.unresolved.filter((u) => u.reason === 'no_inbound_leg').map((u) => u.id)).toEqual(['S02']);
  });

  it('filters by traveler without removing anything from the route', () => {
    const g = buildRouteGeometry({ ...base, who: 'Dmitriy' });
    expect(g.stops.features.find((f) => f.properties.id === 'S01')?.properties.dimmed).toBe(true);
    expect(line(g, 'F03')?.properties.dimmed).toBe(true);
    expect(line(g, 'F04')?.properties.dimmed).toBe(false);
    expect(g.lines.features.length).toBe(buildRouteGeometry(base).lines.features.length);
  });

  it('propagates changed fixture dates and lists a leg it cannot place', () => {
    const moved = legs.map((l) => (l.id === 'F03' ? { ...l, date: '2027-02-15' } : l));
    expect(line(buildRouteGeometry({ ...base, legs: moved }), 'F03')?.properties.date).toBe('2027-02-15');
    const odd = [...legs, { id: 'F99', kind: 'flight', connects: null, origin: ['XXX'], destination: ['YYY'], booking_status: 'unbooked' } as Leg];
    const g = buildRouteGeometry({ ...base, legs: odd });
    expect(line(g, 'F99')).toBeUndefined();
    expect(g.unresolved).toContainEqual(expect.objectContaining({ id: 'F99', reason: 'end_not_placeable' }));
  });

  it('never introduces an excluded destination', () => {
    const g = buildRouteGeometry({ ...base, showComparison: true });
    const labels = g.stops.features.map((f) => f.properties.label.toLowerCase());
    for (const x of fixture.excluded_destinations) expect(labels).not.toContain(String(x).toLowerCase());
  });

  it('draws continuous arcs across the antimeridian', () => {
    const pts = arc([170, 50], [-170, 52]);
    for (let i = 1; i < pts.length; i++) expect(Math.abs(pts[i]![0] - pts[i - 1]![0])).toBeLessThan(5);
  });

  it('lists the drawn legs as the actual chronological journey (Madrid start included, Guilin North before the road transfer)', () => {
    const steps = chronology(buildRouteGeometry(base));
    expect(steps.map((x) => x.id)).toEqual(['F01', 'F02', 'F03', 'T01', 'F04', 'T02', 'T03', 'T04', 'X01', 'T05', 'T06', 'F05', 'F06', 'F07', 'F08']);
    expect(steps.map((x) => x.n)).toEqual(steps.map((_, i) => i + 1));
    const dates = steps.map((x) => x.date ?? '');
    expect([...dates].sort()).toEqual(dates);
    expect(steps.find((x) => x.id === 'T04')).toMatchObject({ toLabel: 'Guilin North', mode: 'rail' });
    expect(steps.find((x) => x.id === 'F02')).toMatchObject({ fromLabel: 'Madrid', toLabel: 'Budapest', status: 'booked' });
    expect(steps.some((x) => x.id === 'T07')).toBe(false);                            // comparison only, not part of the journey
    expect(chronology(buildRouteGeometry({ ...base, showComparison: true })).some((x) => x.id === 'T07')).toBe(true);
  });

  it('focuses the map on the mountain corridor including the Guilin North waypoint', () => {
    const g = buildRouteGeometry(base);
    const b = focusBounds(g, ['S04', 'S05', 'S06', 'S07'])!;
    expect(b[0][1]).toBeLessThan(25.4);                                                // Yangshuo / Guilin North in the south
    expect(b[1][1]).toBeGreaterThan(29);                                               // Zhangjiajie in the north
    expect(b[1][0] - b[0][0]).toBeLessThan(2);                                         // a narrow corridor, not the whole of China
    expect(focusBounds(g, ['NOPE'])).toBeNull();
  });

  it('draws the Turkish order BUD→IST→PEK as authorized (not ticketed) through an Istanbul transit point', () => {
    const g = buildRouteGeometry(base);
    const f03 = line(g, 'F03')!;
    expect(f03.properties).toMatchObject({ status: 'authorized', from: 'S01', to: 'S02', via: ['Istanbul'] });
    const ist = g.stops.features.find((f) => f.properties.id === 'Istanbul')!;
    expect(ist.properties).toMatchObject({ kind: 'transit', order: null, code: 'IST', anchors: ['F03'] });
    const c = f03.geometry.coordinates as LonLat[];
    expect(c.some((p) => Math.abs(p[0] - 28.75) < 0.01 && Math.abs(p[1] - 41.28) < 0.01)).toBe(true);   // passes through IST
    // a transit point is not an overnight stay: S01→S02 stays consecutive in the numbered stops
    expect(g.stops.features.filter((f) => f.properties.kind === 'stay').map((f) => f.properties.id).slice(0, 2)).toEqual(['S01', 'S02']);
    expect(g.unresolved.some((u) => u.id === 'F03')).toBe(false);
  });

  it('maps booking states without promoting plans', () => {
    expect(lineStatus({ booking_status: 'payment_approved_ticketing_pending' })).toBe('authorized');
    expect(lineStatus({ booking_status: 'ticketed' })).toBe('booked');
    expect(lineStatus({ booking_status: 'planned' })).toBe('pending');
    expect(lineStatus({ booking_status: 'unbooked' })).toBe('pending');
    expect(lineStatus({ booking_status: 'confirmed' })).toBe('booked');
  });
});
