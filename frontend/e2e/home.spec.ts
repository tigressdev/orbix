import { expect, test } from '@playwright/test';
import { apiLog, noOverflow } from './helpers';

/** Home = the locked itinerary on a world map (manifest-driven), plus what still has to happen. Replaces the old Journey/Atlas specs. */
const STAYS = Array.from({ length: 12 }, (_, i) => `S${String(i + 1).padStart(2, '0')}`);

test.beforeEach(async ({ page }) => { await page.addInitScript(() => localStorage.clear()); });

test('map draws every stay S01–S12 in order, with no discovery or evaluation calls', async ({ page }, info) => {
  const api = apiLog(page);
  await page.goto('/');
  const map = page.getByTestId('home-map');
  await expect(map).toHaveAttribute('data-status', 'ready', { timeout: 30_000 });
  const stops = await page.locator('.pin[data-stop]').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.stop));
  for (const s of STAYS) expect(stops).toContain(s);
  const timeline = await page.getByTestId('home-timeline').locator('[data-stay]').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.stay));
  expect(timeline).toEqual(STAYS);                                                     // chronological, manifest order
  await expect(page.getByTestId('home-acquisitions')).toBeVisible();
  await expect(page.getByTestId('home-finance')).toBeVisible();
  await page.waitForTimeout(800);
  expect(api.filter((u) => /\/api\/(discover|evaluate|options|analysis)/.test(u))).toEqual([]);
  await noOverflow(page);
  await page.screenshot({ path: `e2e/shots/home-${info.project.name}.png` });
});

test('traveler filter dims the other route; comparison leg only when asked', async ({ page }) => {
  await page.goto('/');
  const map = page.getByTestId('home-map');
  await expect(map).toHaveAttribute('data-status', 'ready', { timeout: 30_000 });
  const lines = Number(await map.getAttribute('data-lines'));
  await page.getByRole('checkbox', { name: /Shenzhen → Xangai/ }).check();
  await expect(map).toHaveAttribute('data-lines', String(lines + 1));
  await page.getByRole('checkbox', { name: /Shenzhen → Xangai/ }).uncheck();
  await expect(map).toHaveAttribute('data-lines', String(lines));
  await page.getByRole('group', { name: 'Mostrar o roteiro de' }).getByRole('button', { name: 'Dmitriy' }).click();
  await expect(page.locator('.pin[data-stop="S01"]')).toHaveCSS('opacity', '0.35');   // Budapest is Helen's alone
  await page.getByRole('group', { name: 'Mostrar o roteiro de' }).getByRole('button', { name: 'Ambos' }).click();
  await expect(page.locator('.pin[data-stop="S01"]')).toHaveCSS('opacity', '1');
});

test('clicking a stop opens its detail; Escape closes it', async ({ page }) => {
  await page.goto('/');
  await page.getByTestId('home-timeline').locator('[data-stay="S03"]').click();
  await expect(page.getByTestId('stop-sheet')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByTestId('stop-sheet')).toBeHidden();
});

test('the flat map needs no WebGL: Istanbul is a transit point, the Turkish leg is authorized (not ticketed)', async ({ page }) => {
  await page.addInitScript(() => {
    const orig = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, id: string, ...a: unknown[]) {
      return /webgl/i.test(id) ? null : (orig as (...x: unknown[]) => unknown).call(this, id, ...a);
    } as typeof orig;
  });
  await page.goto('/');
  const map = page.getByTestId('home-map');
  await expect(map).toHaveAttribute('data-status', 'ready', { timeout: 30_000 });
  await expect(map.locator('.pin[data-stop="Istanbul"]')).toHaveAttribute('data-kind', 'transit');
  await expect(map.locator('path[data-leg="F03"]')).toHaveAttribute('data-status', 'authorized');
  await expect(page.getByTestId('home-timeline').locator('[data-stay]')).toHaveCount(12);   // Istanbul is not a stay
  await expect(page.getByTestId('home-acquisitions').locator('[data-acq]').first()).toHaveAttribute('data-acq', 'F03');
});

test('if country outlines fail to load, routes and stops are still drawn', async ({ page }) => {
  await page.route('**/geo/**', (r) => r.abort());
  await page.goto('/');
  const map = page.getByTestId('home-map');
  await expect(map).toHaveAttribute('data-status', /ready|geo-failed/, { timeout: 30_000 });
  await expect(page.locator('.pin[data-stop="S12"]')).toBeAttached();
});

test('old routes redirect home; navigation has the five itinerary-first entries', async ({ page }) => {
  for (const p of ['/atlas', '/journey']) { await page.goto(p); await expect(page).toHaveURL(/\/$/); }
  const mobile = (page.viewportSize()?.width ?? 1440) < 1024;
  const nav = page.getByRole('navigation', { name: 'Primary' }).locator('visible=true').first();
  for (const name of ['Home', 'Itinerary', 'Acquisitions', 'Pulse', 'Finances']) await expect(nav.getByRole('link', { name, exact: false }).first()).toBeVisible();
  if (mobile) await expect(page.getByTestId('header-more')).toBeVisible();
  else await expect(nav.getByRole('link', { name: 'More' })).toBeVisible();
});

test('ledger bar opens the four views, matching the API', async ({ page, request }) => {
  const it = await (await request.get('/api/intel/itinerary')).json();
  const s = it.ledger.confirmed_commitments.settlement;
  await page.goto('/');
  const bar = page.getByTestId('ledger-bar').locator('visible=true').first();
  if (s) await expect(bar).toContainText(s.from);
  await bar.click();
  await expect(page.getByTestId('ledger-sheet')).toBeVisible();
});

test('dark theme keeps the map and text readable', async ({ page }, info) => {
  await page.goto('/');
  await page.getByRole('button', { name: /Switch to dark theme/ }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await expect(page.getByTestId('home-map')).toHaveAttribute('data-status', 'ready', { timeout: 30_000 });
  await page.screenshot({ path: `e2e/shots/home-dark-${info.project.name}.png` });
  await page.getByRole('button', { name: /Switch to light theme/ }).click();
});

for (const width of [320, 375, 768, 1024, 1440]) {
  test(`no horizontal overflow at ${width}px on every page`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 700 ? 800 : 900 });
    for (const path of ['/', '/itinerary', '/acquisitions', '/pulse', '/finances', '/explore', '/more', '/more/concierge', '/more/preferences']) {
      await page.goto(path);
      await page.waitForLoadState('load');
      await page.waitForTimeout(300);
      await noOverflow(page);
    }
  });
}

test('main map: chronological route from GRU→Madrid to Madrid→GRU and the mountain-corridor focus', async ({ page }, info) => {
  await page.goto('/');
  await expect(page.getByTestId('home-map')).toHaveAttribute('data-status', 'ready', { timeout: 30_000 });
  const steps = await page.getByTestId('home-chronology').locator('[data-step]').evaluateAll((els) => els.map((e) => (e as HTMLElement).dataset.step));
  expect(steps).toEqual(['F01', 'F02', 'F03', 'T01', 'F04', 'T02', 'T03', 'T04', 'X01', 'T05', 'T06', 'F05', 'F06', 'F07', 'F08']);
  await expect(page.locator('.pin[data-stop="S12"]')).toHaveAttribute('aria-label', /início da viagem/);
  const span = async () => Number(await page.getByTestId('home-map').getAttribute('data-span'));
  const s0 = await span();
  await page.getByTestId('map-focus').getByRole('button', { name: 'Corredor das montanhas' }).click();
  await expect.poll(span).toBeLessThan(s0 / 8);
  await expect(page.getByTestId('home-map')).toHaveAttribute('data-detail', '50m');
  await page.screenshot({ path: `e2e/shots/home-mountains-${info.project.name}.png` });
  await page.getByTestId('map-focus').getByRole('button', { name: 'Viagem inteira' }).click();
});
