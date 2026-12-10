import type { Feature, FeatureCollection, Geometry, Position } from 'geojson';

/**
 * ORBIX Flat Atlas projection: plain spherical Mercator in fixed "world units" (no globe, no rotation, no tiles).
 * Country paths are projected ONCE; focusing (World / China / mountain corridor / chapter) only changes the SVG viewBox, so a
 * focus change never re-projects Natural Earth and strokes stay crisp with `vector-effect: non-scaling-stroke`.
 */
export type LonLat = [number, number];
export type Box = [number, number, number, number]; // x0, y0, x1, y1 in world units (y grows downwards)

const S = 100;                       // world units per radian
const MAX_LAT = 84;

export function project([lon, lat]: LonLat | Position): [number, number] {
  const phi = (Math.max(-MAX_LAT, Math.min(MAX_LAT, lat!)) * Math.PI) / 180;
  return [((lon! * Math.PI) / 180) * S, -Math.log(Math.tan(Math.PI / 4 + phi / 2)) * S];
}

const r2 = (v: number) => Math.round(v * 100) / 100;

/** SVG path for a Polygon / MultiPolygon (other geometries give ''). */
export function geoPath(g: Geometry | null | undefined): string {
  if (!g) return '';
  const polys: Position[][][] = g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : [];
  let d = '';
  for (const poly of polys) {
    for (const ring of poly) {
      if (ring.length < 3) continue;
      ring.forEach((p, i) => { const [x, y] = project(p); d += `${i ? 'L' : 'M'}${r2(x)},${r2(y)}`; });
      d += 'Z';
    }
  }
  return d;
}

export function lineString(points: LonLat[]): string {
  return points.map((p, i) => { const [x, y] = project(p); return `${i ? 'L' : 'M'}${r2(x)},${r2(y)}`; }).join('');
}

/** Projected bounding box of lon/lat bounds. */
export function boxOf(bounds: [LonLat, LonLat]): Box {
  const [a, b] = [project(bounds[0]), project(bounds[1])];
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])];
}

/**
 * viewBox that shows `box` with padding inside a container of the given pixel aspect (w/h), never smaller than `minSpan`
 * world units (a single city or a short corridor still gets context around it).
 */
export function fitViewBox(box: Box, aspect: number, pad = 0.12, minSpan = 9): Box {
  let [x0, y0, x1, y1] = box;
  const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  let w = Math.max(x1 - x0, minSpan) * (1 + 2 * pad);
  let h = Math.max(y1 - y0, minSpan / Math.max(aspect, 0.4)) * (1 + 2 * pad);
  if (w / h > aspect) h = w / aspect; else w = h * aspect;
  x0 = cx - w / 2; y0 = cy - h / 2;
  return [x0, y0, x0 + w, y0 + h];
}

export const intersects = (a: Box, b: Box) => !(a[2] < b[0] || a[0] > b[2] || a[3] < b[1] || a[1] > b[3]);

export interface CountryShape { id: string; name: string; d: string; box: Box }

/** Country shapes with their projected bounding box (for culling the detailed layer to the current view). */
export function shapes(fc: FeatureCollection): CountryShape[] {
  return fc.features.map((f: Feature) => {
    const g = f.geometry;
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    const polys: Position[][][] = g?.type === 'Polygon' ? [g.coordinates] : g?.type === 'MultiPolygon' ? g.coordinates : [];
    for (const poly of polys) for (const p of poly[0] ?? []) {
      const [x, y] = project(p);
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    return { id: String(f.id ?? ''), name: String((f.properties as { name?: string } | null)?.name ?? ''), d: geoPath(g), box: [x0, y0, x1, y1] as Box };
  }).filter((s) => s.d);
}
