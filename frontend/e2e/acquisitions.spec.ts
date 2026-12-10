import { expect, test } from '@playwright/test';
import { noOverflow } from './helpers';

test.beforeEach(async ({ page }) => { await page.addInitScript(() => localStorage.clear()); });

test('acquisitions list only manifest IDs, with status, evidence and next action', async ({ page, request }, info) => {
  const it = await (await request.get('/api/intel/itinerary')).json();
  await page.goto('/acquisitions');
  const queue = page.getByTestId('acq-queue');                                         // default: one ranked queue, not date order
  await expect(queue).toBeVisible({ timeout: 30_000 });
  const ranked = await queue.locator('[data-acq]').evaluateAll((r) => r.map((x) => (x as HTMLElement).dataset.acq));
  expect(ranked.slice(0, it.acquisitions.queue.length)).toEqual(it.acquisitions.queue);
  expect(ranked.slice(0, 3)).toEqual(['F03', 'F04', 'H_BEIJING_02']);                  // Turkish ticket issuance, NKG–DYG, the extra Beijing night
  expect(ranked).not.toContain('CA720');
  await expect(queue.locator('[data-acq="F03"]')).toHaveAttribute('data-state', 'payment_approved_ticketing_pending');
  await page.screenshot({ path: `e2e/shots/acquisitions-queue-${info.project.name}.png` });
  await page.getByTestId('acq-tab-calendar').click();
  await expect(page.getByTestId('acq-calendar').locator('[data-rail]')).toHaveCount(it.acquisitions.rail_calendar.length);
  await page.getByTestId('acq-tab-history').click();
  await expect(page.getByTestId('acq-history').locator('[data-superseded="CA720"]')).toBeVisible();
  await page.getByTestId('acq-tab-flights').click();
  const flights = page.getByTestId('acq-flights');
  await expect(flights.locator('[data-leg="F03"]')).toContainText('conferir a emissão do bilhete');
  await expect(flights).toBeVisible({ timeout: 30_000 });
  const ids = await flights.locator('[data-leg]').evaluateAll((r) => r.map((x) => (x as HTMLElement).dataset.leg));
  const open = it.legs.filter((l: { kind: string; booking_status: string; comparison_only?: boolean }) => l.kind === 'flight' && !/confirmed|reported/.test(l.booking_status)).map((l: { id: string }) => l.id);
  expect(new Set(ids)).toEqual(new Set(open));
  await noOverflow(page);
  await page.screenshot({ path: `e2e/shots/acquisitions-${info.project.name}.png` });
  await page.getByTestId('acq-tab-trains').click();
  await expect(page.getByTestId('acq-trains')).toBeVisible();
  await page.getByTestId('acq-tab-hotels').click();
  await expect(page.getByTestId('acq-hotels').locator('[data-hotel]')).toHaveCount(it.hotels.length);
  await page.getByTestId('acq-tab-exp').click();
  await expect(page.getByRole('link', { name: /catálogo de experiências/ })).toBeVisible();
});

test('price pulse: itinerary legs by default, history on request, research collapsed', async ({ page }, info) => {
  await page.goto('/pulse');
  await expect(page.getByRole('heading', { name: 'Where prices are moving' })).toBeVisible();
  const legs = page.getByTestId('pulse-legs');
  await expect(legs.first()).toBeVisible();
  for (const t of await legs.allInnerTexts()) expect(t).toMatch(/^F\d\d/);              // active = tied to an open manifest leg
  await page.getByRole('button', { name: /All tracked routes/ }).click();
  await expect(page.getByText('history · not in itinerary').first()).toBeVisible();
  await expect(page.getByTestId('pulse-research')).not.toHaveAttribute('open', '');
  await expect(page.getByText(/Needs 2 days|Baseline only/).first()).toBeVisible();      // a one-day baseline is never called a trend
  await noOverflow(page);
  await page.screenshot({ path: `e2e/shots/pulse-${info.project.name}.png` });
});
