import { expect, test, type Page } from '@playwright/test';

/** Itinerary atlas: every registry image loads (desktop + mobile projects), alt text is localized, the share view hides private data. */
async function loadAllImages(page: Page) {
  await page.evaluate(async () => {
    for (let y = 0; y < document.body.scrollHeight; y += 500) { window.scrollTo(0, y); await new Promise((r) => setTimeout(r, 60)); }
  });
  return page.evaluate(async () => {
    const imgs = [...document.querySelectorAll('img')].filter((i) => i.src.includes('/images/orbix/'));
    imgs.forEach((i) => { i.loading = 'eager'; });
    await Promise.all(imgs.map((i) => (i.complete ? null : new Promise((r) => { i.onload = i.onerror = r; setTimeout(r, 10_000); }))));
    return { total: imgs.length, broken: imgs.filter((i) => !i.naturalWidth).map((i) => i.src), noAlt: imgs.filter((i) => !i.alt).map((i) => i.src),
      kinds: [...new Set(imgs.map((i) => i.dataset.kind))] };
  });
}

test('registry: every asset path and responsive variant is served', async ({ request }) => {
  const reg = await (await request.get('/images/orbix/assets.json')).json();
  for (const a of reg.assets as { path: string; width: number }[]) {
    const url = '/' + a.path.replace(/^public\//, '');
    const r = await request.get(url);
    expect(r.status(), url).toBe(200);
    expect(r.headers()['content-type'], url).toContain('image');
    if (a.width > 900 && url.includes('/scenic/')) expect((await request.get(url.replace(/\.webp$/, '.720.webp'))).status(), url).toBe(200);
  }
});

test('itinerary atlas: no broken images, provenance labelled, no overflow', async ({ page }, info) => {
  await page.goto('/itinerary');
  await expect(page.getByTestId('route-map')).toBeVisible({ timeout: 30_000 });
  const r = await loadAllImages(page);
  expect(r.broken).toEqual([]);
  expect(r.noAlt).toEqual([]);
  expect(r.total).toBeGreaterThanOrEqual(20);
  expect(r.kinds).toEqual(expect.arrayContaining(['generated_illustration', 'user_supplied_listing_crop']));
  await expect(page.getByTestId('img-missing')).toHaveCount(1);                                   // Madrid: no verified image in the kit
  await expect(page.getByTestId('national-gift')).toContainText('Dmitriy');
  for (const name of ['Chengdu', 'Hong Kong', 'Bangkok', 'Wangxian']) await expect(page.locator('main')).not.toContainText(name);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
  await page.screenshot({ path: `e2e/shots/itinerary-${info.project.name}.png` });
});

test('alt text and labels follow the language toggle', async ({ page }) => {
  await page.goto('/itinerary');
  await expect(page.getByTestId('route-map')).toBeVisible({ timeout: 30_000 });
  await page.getByRole('button', { name: 'ru', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Между империями и горами');
  await expect(page.locator('img[alt^="Иллюстрация: песчаниковые столбы"]').first()).toBeAttached();
  await page.getByRole('button', { name: 'en', exact: true }).click();
  await expect(page.locator('img[alt^="Illustration: Zhangjiajie"]').first()).toBeAttached();
});

test('share view: presentation without payment details or tracking', async ({ page }, info) => {
  await page.goto('/itinerary/share');
  await expect(page.getByTestId('route-map')).toBeVisible({ timeout: 30_000 });
  const r = await loadAllImages(page);
  expect(r.broken).toEqual([]);
  const text = await page.locator('main').innerText();
  for (const s of ['Pagamento agendado', 'Pagamentos ainda a acontecer', 'Pendências', 'Histórico de preços', 'Observado']) expect(text).not.toContain(s);
  await expect(page.getByTestId('national-gift')).toBeVisible();
  await page.screenshot({ path: `e2e/shots/itinerary-share-${info.project.name}.png`, fullPage: false });
});

test('42-day agenda renders in PT and RU; EN shows a labelled Portuguese fallback', async ({ page }, info) => {
  await page.addInitScript(() => localStorage.setItem('orbix.lang', 'pt'));
  await page.goto('/itinerary');
  await expect(page.getByTestId('route-map')).toBeVisible({ timeout: 30_000 });
  await expect(page.locator('[data-day]')).toHaveCount(42);
  await expect(page.locator('[data-day="2027-02-12"]')).toContainText('Chegada, Parlamento');
  await expect(page.locator('[data-day="2027-03-19"]')).toContainText('condicional');
  await page.getByRole('button', { name: 'ru', exact: true }).first().click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Между империями и горами');
  await expect(page.locator('[data-day="2027-02-23"] [lang="ru"]').first()).toContainText('Улинъюань');
  await expect(page.getByTestId('en-fallback')).toHaveCount(0);
  await page.locator('#chapter-S04').scrollIntoViewIfNeeded();
  await page.screenshot({ path: `e2e/shots/itinerary-ru-${info.project.name}.png` });
  await page.getByRole('button', { name: 'en', exact: true }).first().click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Between Empires and Mountains');
  await expect(page.getByTestId('en-fallback').first()).toContainText('English is partial');
  await expect(page.locator('[data-day]')).toHaveCount(42);
  await page.getByRole('button', { name: 'pt', exact: true }).first().click();
});

test('hotel cards and the BRL/EUR/RUB ledger match the API, unknown never zero', async ({ page, request }, info) => {
  const it = await (await request.get('/api/intel/itinerary')).json();
  const c = it.accommodation_ledger.confirmed_commitments;
  expect(c.total).toEqual({ BRL: '1400.28', EUR: '227.30', RUB: '20490.97' });
  expect(c.per_person_night.BRL).toBe('77.79');
  expect(it.accommodation_ledger.actual_paid_verified.by_person.Helen).toBeNull();
  await page.addInitScript(() => localStorage.setItem('orbix.lang', 'pt'));
  await page.goto('/itinerary#hotels');
  for (const id of ['H_BEIJING_01', 'H_NANJING_01', 'H_NANJING_02', 'H_ZHANGJIAJIE_01']) await expect(page.locator(`[data-hotel="${id}"]`)).toHaveAttribute('data-status', 'confirmed');
  await expect(page.locator('[data-hotel="H_ZHANGJIAJIE_01"] img')).toHaveAttribute('src', '/images/orbix/hotels/shile.webp');
  await expect(page.getByTestId('tianmen-note')).toContainText('Wulingyuan');
  await expect(page.locator('[data-hotel="H_NANJING_02"]')).toContainText('pagamento: Pago');
  await expect(page.locator('[data-hotel="H_ZHANGJIAJIE_01"]')).toContainText('pagamento: Desconhecido');
  const L = page.getByTestId('accommodation-ledger');
  await L.scrollIntoViewIfNeeded();
  await expect(L).toContainText('1.400,28');
  await expect(L).toContainText('77,79');
  await expect(L).toContainText('20.490,97');
  await expect(page.getByTestId('equalization')).toContainText('ilustrativa');
  await expect(page.locator('[data-ledger="actual_paid"]')).toContainText('nada verificado');                // Helen: unknown, not 0
  await expect(page.getByTestId('national-gift')).toContainText('Dmitriy');
  await page.screenshot({ path: `e2e/shots/itinerary-ledger-${info.project.name}.png` });
});

test('share payload and page carry no prices, payments, payers or booking data', async ({ page, request }) => {
  const sv = await (await request.get('/api/intel/itinerary/share')).json();
  const blob = JSON.stringify(sv);
  for (const s of ['payment_status', 'payment_date', '"payer"', 'accommodation_ledger', '"ledger"', '6960.69', '3762.33', '85.01', '143.81', 'voucher', 'cancellation_fee', '2768.63', '2675', 'card_authorization', 'ticket_number', 'booking_reference', 'issue_deadline']) expect(blob).not.toContain(s);
  expect(sv.journey).toHaveLength(42);
  await page.addInitScript(() => localStorage.setItem('orbix.lang', 'pt'));
  await page.goto('/itinerary/share');
  await expect(page.getByTestId('route-map')).toBeVisible({ timeout: 30_000 });
  const text = await page.locator('main').innerText();
  for (const s of ['BRL', 'RUB', 'Pagamento', 'pagamento:', 'Pago verificado', 'Helen × Dmitriy', '6.960', 'Desconhecido', '2.768', 'IOF']) expect(text).not.toContain(s);
  await expect(page.locator('[data-day]')).toHaveCount(42);
  await expect(page.getByTestId('route-map').locator('.pin[data-stop="Istanbul"]')).toHaveAttribute('data-kind', 'transit');
  await expect(page.locator('[data-booking]').first()).toHaveAttribute('data-recommendation-only', 'true');
});
