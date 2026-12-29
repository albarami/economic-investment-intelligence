import type { Locator, Page } from '@playwright/test';
import { test, expect } from '../e2e/opening-fixture';
import { waitForOpening } from './opening-ready';

const sizes = [
  [360, 640],
  [390, 844],
  [1440, 900],
  [1920, 1080],
] as const;
const names = {
  en: { drawn: 'INVENTED-Aster', listed: 'INVENTED-Garden' },
  ar: { drawn: 'مركز مخترع', listed: 'حديقة مخترعة' },
};

/** A target must be reachable, including inside both scrolling containers. */
async function target(locator: Locator) {
  await expect(locator).toBeInViewport({ ratio: 1 });
  const box = await locator.evaluate((node) => {
    const rect = node.getBoundingClientRect();
    const visible = window.visualViewport;
    const bottom = visible
      ? visible.offsetTop + visible.height
      : window.innerHeight;
    return {
      width: rect.width,
      height: rect.height,
      aboveKeyboard: rect.bottom <= bottom,
      fits:
        node.scrollWidth <= node.clientWidth &&
        node.scrollHeight <= node.clientHeight,
      clear: node.contains(
        document.elementFromPoint(
          rect.x + rect.width / 2,
          rect.y + rect.height / 2,
        ),
      ),
    };
  });
  expect(box.width).toBeGreaterThanOrEqual(44);
  expect(box.height).toBeGreaterThanOrEqual(44);
  expect(box.aboveKeyboard).toBe(true);
  expect(box.fits).toBe(true);
  expect(box.clear).toBe(true);
}

async function layout(page: Page) {
  const form = page.locator('.name-search');
  const field = form.getByRole('combobox');
  const list = form.getByRole('listbox');
  const option = list.getByRole('option');
  await expect(option).toHaveCount(1);
  await expect(field).toBeFocused();
  await target(field);
  await target(form.locator('button[type=submit]'));
  await target(option);
  const fieldBox = (await field.boundingBox())!;
  const listBox = (await list.boundingBox())!;
  expect(listBox.y).toBeGreaterThanOrEqual(fieldBox.y + fieldBox.height);
  expect(
    await form.evaluate((node) => node.scrollWidth <= node.clientWidth),
  ).toBe(true);
}

async function checkPreview(page: Page) {
  const mark = page.locator('[data-mark="health_centres"]');
  await expect(mark).toBeVisible();
  await expect(page.locator('.stage-credits [data-source]')).toHaveCount(1);
  await expect(
    page.locator('.opening-feature,[data-part="place-card"]'),
  ).toHaveCount(0);
  await expect
    .poll(() =>
      mark.evaluate((node) => {
        const rect = node.getBoundingClientRect();
        return node.contains(
          document.elementFromPoint(
            rect.x + rect.width / 2,
            rect.y + rect.height / 2,
          ),
        );
      }),
    )
    .toBe(true);
  await expect(mark).toBeInViewport({ ratio: 1 });
}

for (const [width, height] of sizes)
  for (const lang of ['en', 'ar'] as const)
    for (const source of ['drawn', 'listed'] as const)
      test(`choose ${source} name ${width}x${height} ${lang}`, async ({
        page,
        mounted,
      }) => {
        const mobile = width < 768;
        const name = names[lang][source];
        const requests: string[] = [];
        await page.setViewportSize({ width, height });
        await page.emulateMedia({ reducedMotion: 'reduce' });
        await page.goto(`${mounted.origin}/?lang=${lang}`);
        await waitForOpening(page);
        await page.evaluate(() => document.fonts.ready);
        page.on('request', (request) => {
          const path = new URL(request.url()).pathname;
          if (path.startsWith('/api/tools/')) requests.push(path);
        });
        const field = page.locator('.name-search').getByRole('combobox');
        const option = page.getByRole('listbox').getByRole('option');
        await field.pressSequentially(name);
        expect(requests).toEqual([]);
        if (source === 'listed') {
          await expect(option).toHaveCount(0);
          await field.press('Enter');
        }
        await expect(option).toHaveText(name);
        await layout(page);
        if (mobile) {
          // Exercise a reduced content viewport without pretending to operate a native IME.
          await page.setViewportSize({
            width,
            height: Math.ceil(height * 0.64),
          });
          await layout(page);
          await page.screenshot({
            path: `../.overnight/OUT/shots/names-small-${source}-${lang}-${width}.png`,
          });
          await page.setViewportSize({ width, height });
        }
        await field.press('ArrowDown');
        await expect(option).toHaveAttribute('aria-selected', 'true');
        await expect(field).toHaveAttribute(
          'aria-activedescendant',
          (await option.getAttribute('id'))!,
        );
        if (source === 'drawn') await checkPreview(page);
        else await expect(page.locator('[data-mark]')).toHaveCount(0);
        await layout(page);
        const prior = source === 'listed' ? ['/api/tools/resolve'] : [];
        expect(requests).toEqual(prior);
        await page.screenshot({
          path: `../.overnight/OUT/shots/names-${source}-${lang}-${width}.png`,
        });
        if (source === 'listed') await field.press('Enter');
        else if (mobile) await option.tap();
        else await option.click();
        const card = page.locator('[data-part="place-card"]');
        await expect(card).toHaveAttribute('data-phase', 'accepted');
        await expect(card.locator('h1')).toBeFocused();
        await expect(card.locator('h1 bdi').first()).toHaveText(name);
        await expect(field).toHaveValue('');
        await expect(option).toHaveCount(0);
        await expect(page.locator('[data-part="pin"]')).toHaveCount(1);
        await expect(page.locator('[data-part="outline"]')).toBeVisible();
        await expect
          .poll(() => requests)
          .toEqual([
            ...prior,
            '/api/tools/make_area',
            '/api/tools/point_context',
          ]);
        await page.screenshot({
          path: `../.overnight/OUT/shots/names-card-${source}-${lang}-${width}.png`,
        });
      });
