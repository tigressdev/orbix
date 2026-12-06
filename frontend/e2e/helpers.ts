import { expect, type Page } from '@playwright/test';

export const noOverflow = async (page: Page) =>
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);

/** Records every /api request a page makes, so a test can prove which endpoints a screen does (not) call. */
export function apiLog(page: Page) {
  const urls: string[] = [];
  page.on('request', (r) => { const u = new URL(r.url()); if (u.pathname.startsWith('/api/')) urls.push(`${r.method()} ${u.pathname}`); });
  return urls;
}
