import { readFileSync } from 'node:fs';
import path from 'node:path';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, describe, expect, it, vi } from 'vitest';
import fixture from './fixtures/itinerary.fixture.json';
import { FlatAtlas } from '@/features/atlas/FlatAtlas';
import { boxOf, fitViewBox, project } from '@/features/atlas/projection';
import { buildRouteGeometry, focusBounds, type LonLat } from '@/features/home/routeGeometry';
import type { Leg, Stay } from '@/services/api/itinerary';

const AIRPORTS: Record<string, LonLat> = { GRU: [-46.473, -23.435], MAD: [-3.7038, 40.4168] };
const geo = (who: string | null = null) => buildRouteGeometry({
  stays: fixture.stays as unknown as Stay[], legs: fixture.legs as unknown as Leg[], waypoints: fixture.waypoints, orderedStayIds: fixture.map.ordered_stay_ids,
  transferWaypoints: fixture.map.include_transfer_waypoints, airport: (c) => AIRPORTS[c] ?? null, name: (s) => s.destination, who,
});
const world = readFileSync(path.resolve(import.meta.dirname, '../public/geo/countries-110m.json'), 'utf-8');

function mount(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}
afterEach(() => vi.unstubAllGlobals());

describe('Flat Atlas projection', () => {
  it('is a flat Mercator: east is right, north is up, Beijing right of Budapest', () => {
    const [bx, by] = project([19.04, 47.5]);
    const [px, py] = project([116.4, 39.9]);
    expect(px).toBeGreaterThan(bx);
    expect(py).toBeGreaterThan(by);               // SVG y grows downwards: Beijing is south of Budapest
  });
  it('fits a focus box to any aspect (mobile portrait and desktop) without cropping it', () => {
    const box = boxOf([[109.5, 24.7], [111.2, 29.4]]);
    for (const aspect of [375 / 340, 1440 / 500]) {
      const v = fitViewBox(box, aspect);
      expect(v[0]).toBeLessThanOrEqual(box[0]); expect(v[2]).toBeGreaterThanOrEqual(box[2]);
      expect(v[1]).toBeLessThanOrEqual(box[1]); expect(v[3]).toBeGreaterThanOrEqual(box[3]);
      expect((v[2] - v[0]) / (v[3] - v[1])).toBeCloseTo(aspect, 5);
    }
  });
});

describe('Flat Atlas component', () => {
  it('renders the Natural Earth base, every stop and Istanbul as a transit point (not a numbered stay)', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(world, { status: 200 })));
    mount(<FlatAtlas geo={geo()} lang="pt" testId="atlas" />);
    const atlas = screen.getByTestId('atlas');
    await waitFor(() => expect(atlas).toHaveAttribute('data-status', 'ready'));
    expect(atlas.querySelectorAll('g[aria-hidden] > path:not([data-leg])').length).toBeGreaterThan(100);     // country outlines
    for (const s of fixture.map.ordered_stay_ids) expect(atlas.querySelector(`.pin[data-stop="${s}"]`)).not.toBeNull();
    const ist = atlas.querySelector('.pin[data-stop="Istanbul"]')!;
    expect(ist.getAttribute('data-kind')).toBe('transit');
    expect(ist.getAttribute('aria-label')).toMatch(/IST.*sem pernoite/);
    expect(atlas.querySelector('path[data-leg="F03"]')?.getAttribute('data-status')).toBe('authorized');
    expect(atlas.querySelector('path[data-leg="T07"]')).toBeNull();                                       // comparison hidden by default
    expect(String((fetch as unknown as ReturnType<typeof vi.fn>).mock.calls[0]![0])).toBe('/geo/countries-110m.json');                             // same origin, no tiles
  });

  it('shows an explicit error with retry when the base fails, and still draws the route', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('nope', { status: 503 })));
    mount(<FlatAtlas geo={geo()} lang="en" testId="atlas" />);
    await waitFor(() => expect(screen.getByTestId('atlas')).toHaveAttribute('data-status', 'geo-failed'), { timeout: 5000 });
    expect(screen.getByRole('alert')).toHaveTextContent('could not be loaded');
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument();
    expect(screen.getByTestId('atlas').querySelector('path[data-leg="F04"]')).not.toBeNull();
  });

  it('is keyboard accessible: stops are focusable buttons, arrows move between them, Enter selects', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(world, { status: 200 })));
    const onSelect = vi.fn();
    mount(<FlatAtlas geo={geo()} lang="en" onSelect={onSelect} testId="atlas" />);
    const s1 = screen.getByTestId('atlas').querySelector<SVGGElement>('.pin[data-stop="S01"]')!;
    expect(s1.getAttribute('tabindex')).toBe('0');
    expect(s1.getAttribute('role')).toBe('button');
    s1.focus();
    fireEvent.keyDown(s1, { key: 'ArrowRight' });
    expect((document.activeElement as HTMLElement).dataset.stop).toBe('S02');
    fireEvent.keyDown(document.activeElement!, { key: 'Enter' });
    expect(onSelect).toHaveBeenCalledWith('S02');
  });

  it('never captures the page scroll (no wheel handler) and zooms only through focus', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(world, { status: 200 })));
    const g = geo();
    const { rerender } = mount(<FlatAtlas geo={g} lang="en" testId="atlas" />);
    const atlas = screen.getByTestId('atlas');
    const before = Number(atlas.dataset.span);
    const ev = new WheelEvent('wheel', { deltaY: 400, cancelable: true, bubbles: true });
    atlas.querySelector('svg')!.dispatchEvent(ev);
    expect(ev.defaultPrevented).toBe(false);
    rerender(<QueryClientProvider client={new QueryClient()}><FlatAtlas geo={g} lang="en" testId="atlas" focus={focusBounds(g, ['S04', 'S05', 'S06', 'S07'])} /></QueryClientProvider>);
    await waitFor(() => expect(Number(screen.getByTestId('atlas').dataset.span)).toBeLessThan(before / 5), { timeout: 3000 });
  });

  it('fades the route of the other traveler', () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(world, { status: 200 })));
    mount(<FlatAtlas geo={geo('Dmitriy')} lang="en" testId="atlas" />);
    expect((screen.getByTestId('atlas').querySelector('.pin[data-stop="S01"]') as SVGGElement).style.opacity).toBe('0.35');
  });
});

describe('Flat Atlas viewBox', () => {
  it('writes the SVG viewBox as min-x min-y width height (never x1/y1)', () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(world, { status: 200 })));
    mount(<FlatAtlas geo={geo()} lang="en" testId="atlas" />);
    const atlas = screen.getByTestId('atlas');
    const [, , w, h] = atlas.querySelector('svg')!.getAttribute('viewBox')!.split(' ').map(Number);
    expect(w).toBeCloseTo(Number(atlas.dataset.span), 0);
    expect(h).toBeGreaterThan(0);
    const [bx] = project([-46.47, -23.43]); const [px] = project([121.47, 31.23]);
    expect(w).toBeGreaterThan(px - bx);                          // São Paulo and Shanghai both inside the whole-journey view
  });
});
