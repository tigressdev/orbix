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
