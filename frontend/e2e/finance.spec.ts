import { expect, test } from '@playwright/test';
import { noOverflow } from './helpers';

/** /finances: one engine, two travelers, four currencies; scenarios never persist; finance never leaks into the share view. */
test.beforeEach(async ({ page }) => { await page.addInitScript(() => localStorage.clear()); });

test('Helen (BRL) and Dmitriy (RUB) cards show all four currencies, matching the API', async ({ page, request }, info) => {
  const api = await (await request.get('/api/intel/itinerary/finance')).json();
  await page.goto('/finances');
  for (const [p, primary] of [['Helen', 'BRL'], ['Dmitriy', 'RUB']] as const) {
    const card = page.getByTestId(`finance-card-${p}`);
    await expect(card).toBeVisible({ timeout: 30_000 });
    const big = card.locator(`.text-2xl[data-ccy="${primary}"]`);
    await expect(big).toContainText(primary);
    for (const c of ['EUR', 'BRL', 'USD', 'RUB']) await expect(card.locator(`[data-ccy="${c}"]`).first()).toBeVisible();
    const v = api.per_person[p].consumption.projected[primary];
    if (v != null) await expect(big).toContainText(Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
  }
  await expect(page.getByTestId('reconciliation')).toHaveAttribute('data-ok', 'true');
  await expect(page.getByTestId('finance-unknown')).toBeVisible();                       // unknown items are listed, never zeroed
  await noOverflow(page);
  await page.screenshot({ path: `e2e/shots/finances-${info.project.name}.png` });
});

test('tabs: accommodation weighted average, transport bundle shown once, payments with four ledger views', async ({ page }, info) => {
  await page.goto('/finances');
  await page.getByTestId('finance-tab-lodging').click();
  await expect(page.getByTestId('coverage')).toContainText('/');
  await page.getByTestId('finance-tab-transport').click();
  await expect(page.locator('[data-leg="F01+F08"]')).toHaveCount(1);                     // round trip = one row
  await expect(page.locator('[data-leg="F01"], [data-leg="F08"]')).toHaveCount(0);
  await page.screenshot({ path: `e2e/shots/finances-transport-${info.project.name}.png` });
  await page.getByTestId('finance-tab-payments').click();
  await expect(page.getByTestId('cashflows')).toBeVisible();
  await expect(page.getByTestId('finance-ledger4')).toBeVisible();
  await noOverflow(page);
});

test('scenario calculator changes only the preview and resets to the baseline', async ({ page, request }, info) => {
  const before = await (await request.get('/api/intel/itinerary/finance')).json();
  await page.goto('/finances');
  await page.getByTestId('finance-tab-assumptions').click();
  await page.getByTestId('calc-row').selectOption('EXP_F05');
  await page.getByTestId('calc-amount').fill('200');
  await expect(page.getByTestId('finance-page')).toHaveAttribute('data-mode', 'what-if', { timeout: 15_000 });
  await expect(page.getByTestId('scenario-delta')).toContainText('+EUR 200,00');
  await page.screenshot({ path: `e2e/shots/finances-scenario-${info.project.name}.png` });
  await page.getByTestId('scenario-reset').click();
  await expect(page.getByTestId('finance-page')).toHaveAttribute('data-mode', 'baseline');
  const after = await (await request.get('/api/intel/itinerary/finance')).json();
  expect(after.per_person).toEqual(before.per_person);                                   // nothing was saved
});

test('choosing the train instead of the flight never counts both', async ({ page }) => {
  await page.goto('/finances');
  await page.getByTestId('finance-tab-assumptions').click();
  await page.getByTestId('calc-row').selectOption('EXP_F05');
  await page.getByTestId('calc-amount').fill('200');
  await expect(page.getByTestId('scenario-delta')).toContainText('+EUR 200,00');
  await page.getByTestId('alt-T07').check();                                             // F05 is now the unselected alternative
  await expect(page.getByTestId('scenario-delta')).toContainText('EUR 0,00');
});

test('confirmed bookings are not offered to the calculator', async ({ page }) => {
  await page.goto('/finances');
  await page.getByTestId('finance-tab-assumptions').click();
  const opts = await page.getByTestId('calc-row').locator('option').evaluateAll((o) => o.map((x) => (x as HTMLOptionElement).value));
  expect(opts).not.toContain('EXP_F01_F08_BUNDLE');
  expect(opts).not.toContain('EXP_F02');
});

test('share view has no finance at all', async ({ page }) => {
  await page.goto('/itinerary/share');
  await expect(page.getByTestId('route-map')).toBeVisible({ timeout: 30_000 });
  const text = await page.locator('main').innerText();
  for (const s of ['Finanças', 'Quem paga', 'Já pago', 'Calculadora']) expect(text).not.toContain(s);
  await expect(page.getByTestId('finance-page')).toHaveCount(0);
  await expect(page.getByTestId('home-finance')).toHaveCount(0);
});
