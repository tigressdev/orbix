import { useEffect, useRef, useState } from 'react';
import * as maplibregl from 'maplibre-gl';
import type { GeoJSONSource, Map as MLMap, Marker } from 'maplibre-gl';
import { Chip } from '@/components/ui/primitives';
import { loadCountries } from '@/features/atlas/geo';
import { useStudio } from '@/stores/studio';
import type { Lang } from '@/services/api/itinerary';
import type { LonLat, RouteGeometry } from './routeGeometry';
import { H } from './i18n';

const css = (n: string) => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || '#888';
export const supportsWebGL = () => { try { const c = document.createElement('canvas'); return !!(c.getContext('webgl2') || c.getContext('webgl')); } catch { return false; } };

export interface MapEvent { id: string; at: LonLat; label: string; kind: 'birthday' | 'gift' | 'event' }

/**
 * World map of the canonical itinerary (MapLibre, same-origin Natural Earth outlines, no tiles or paid service).
 * Stroke style = booking status, colour = transport mode. Stops are numbered in manifest order; anchors carry their airport code.
 * Events (birthday, optional National) are small markers beside the city, never extra route nodes.
 */
export default function WorldRouteMap({ geo, lang, selected, onSelect, events = [], focus = null, notes = {} }: {
  geo: RouteGeometry; lang: Lang; selected: string | null; onSelect: (id: string) => void; events?: MapEvent[];
  /** bounds to fit instead of the whole journey (focus buttons) */ focus?: [LonLat, LonLat] | null;
  /** extra accessible text per stop id, e.g. Madrid is also the start of the journey */ notes?: Record<string, string>;
}) {
  const theme = useStudio((s) => s.prefs.theme);
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MLMap | null>(null);
  const markers = useRef<Marker[]>([]);
  const [ready, setReady] = useState(false);
  const [status, setStatus] = useState<'loading' | 'ready' | 'geo-failed' | 'no-webgl'>(supportsWebGL() ? 'loading' : 'no-webgl');

  useEffect(() => {
    if (!box.current || status === 'no-webgl') return;
    let disposed = false;
    setReady(false);
    let map: MLMap;
    try {
      map = new maplibregl.Map({
        container: box.current, center: [60, 38], zoom: 1, minZoom: 0.6, maxZoom: 7, attributionControl: false, dragRotate: false, pitchWithRotate: false, touchPitch: false,
        cooperativeGestures: true, renderWorldCopies: false,
        style: { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': css('--surface-2') } }] },
      });
    } catch { setStatus('no-webgl'); return; }
    mapRef.current = map;
    if (import.meta.env.DEV || location.search.includes('debug')) (window as unknown as { __homeMap?: MLMap }).__homeMap = map;
    map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: 'Boundaries: Natural Earth' }), 'bottom-left');
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    const ro = new ResizeObserver(() => map.resize());
    ro.observe(box.current);
    map.on('load', async () => {
      if (disposed) return;
      try {
        map.addSource('countries', { type: 'geojson', data: await loadCountries() });
        map.addLayer({ id: 'land', type: 'fill', source: 'countries', paint: { 'fill-color': css('--sage'), 'fill-opacity': 0.3 } });
        map.addLayer({ id: 'borders', type: 'line', source: 'countries', paint: { 'line-color': css('--surface'), 'line-width': 0.7 } });
        setStatus('ready');
      } catch { if (!disposed) setStatus('geo-failed'); }
      if (disposed) return;
      map.addSource('route', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } });
      const color = ['match', ['get', 'mode'], 'flight', css('--gold'), 'rail', css('--teal'), css('--ink-2')] as unknown as string;
      const opacity = ['case', ['get', 'dimmed'], 0.14, 0.95] as unknown as number;
      const width = ['match', ['get', 'status'], 'booked', 3.4, 'reported', 3, 'comparison', 1.6, 2.4] as unknown as number;
      // one layer per stroke style (MapLibre cannot drive line-dasharray from data)
      const layer = (id: string, filter: unknown[], dash?: number[]) => map.addLayer({
        id, type: 'line', source: 'route', filter: filter as never, layout: { 'line-cap': dash ? 'butt' : 'round', 'line-join': 'round' },
        paint: { 'line-color': color, 'line-width': width, 'line-opacity': opacity, ...(dash ? { 'line-dasharray': dash } : {}) },
      });
      layer('route-solid', ['in', ['get', 'status'], ['literal', ['booked', 'reported']]]);
      layer('route-pending', ['==', ['get', 'status'], 'pending'], [2.2, 1.4]);
      layer('route-probable', ['==', ['get', 'status'], 'probable'], [0.8, 1.8]);
      layer('route-comparison', ['==', ['get', 'status'], 'comparison'], [0.4, 2.2]);
      setReady(true);
    });
    map.on('error', () => { /* tile-less style: only the geojson fetch can fail and is handled above */ });
    return () => { disposed = true; ro.disconnect(); markers.current.forEach((m) => m.remove()); markers.current = []; map.remove(); mapRef.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [theme]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready || !map.getSource('route')) return;
    (map.getSource('route') as GeoJSONSource).setData(geo.lines);
    markers.current.forEach((m) => m.remove());
    markers.current = [];
    for (const f of geo.stops.features) {
      const p = f.properties;
      const el = document.createElement('button');
      el.type = 'button';
      el.className = 'pin';
      el.dataset.stop = p.id;
      el.style.background = p.kind === 'anchor' ? css('--ink-2') : css('--teal');
      el.style.opacity = p.dimmed ? '0.35' : '1';
      el.textContent = p.kind === 'anchor' ? p.label : String(p.order);
      if (p.kind === 'anchor') { el.style.width = 'auto'; el.style.padding = '0 6px'; el.style.borderRadius = '8px'; }
      el.setAttribute('aria-label', p.kind === 'anchor' ? `${p.label} · ${H.anchors[lang]} ${p.anchors.join(', ')}` : `${p.order}. ${p.label}${notes[p.id] ? ` · ${notes[p.id]}` : ''}`);
      if (notes[p.id]) el.title = notes[p.id]!;
      if (selected === p.id) el.style.outline = `3px solid ${css('--gold')}`;
      el.onclick = (e) => { e.stopPropagation(); onSelect(p.id); };
      markers.current.push(new maplibregl.Marker({ element: el, anchor: 'center' }).setLngLat(f.geometry.coordinates as LonLat).addTo(map));
    }
    for (const ev of events) {
      const el = document.createElement('span');
      el.className = 'grid size-5 place-items-center rounded-full text-[11px] shadow';
      el.style.background = css('--gold');
      el.style.color = '#fff';
      el.textContent = ev.kind === 'birthday' ? '★' : ev.kind === 'gift' ? '♦' : '•';
      el.setAttribute('role', 'img');
      el.setAttribute('aria-label', ev.label);
      el.title = ev.label;
      markers.current.push(new maplibregl.Marker({ element: el, anchor: 'center', offset: [16, -16] }).setLngLat(ev.at).addTo(map));
    }
    const fit = focus ?? geo.bounds;
    if (fit) {
      const h = box.current?.clientHeight ?? 320;
      map.fitBounds(fit, { padding: { top: 40, bottom: Math.min(60, h * 0.14), left: 30, right: 44 }, maxZoom: focus ? 6.2 : 5, duration: matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 500 });
    }
  }, [geo, ready, selected, lang, events, onSelect, focus, notes]);

  if (status === 'no-webgl') return <div className="grid size-full place-items-center bg-surface-2 p-4 text-center text-sm text-ink-2" role="note" data-testid="home-map-fallback">{H.no_webgl[lang]}</div>;
  return (
    <div className="relative size-full">
      <div ref={box} style={{ position: 'absolute', inset: 0 }} role="application" aria-label={H.map_label[lang]} data-testid="home-map" data-status={status} data-lines={geo.lines.features.length} data-stops={geo.stops.features.length} />
      {status === 'geo-failed' && <div className="absolute inset-x-3 top-3"><Chip tone="risk">{H.geo_failed[lang]}</Chip></div>}
      {status === 'loading' && <div className="absolute inset-0 grid place-items-center text-sm text-ink-2" aria-live="polite">{H.loading_map[lang]}</div>}
    </div>
  );
}
