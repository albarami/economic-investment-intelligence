import type { Locator, Page } from '@playwright/test';
import { matchQuestion } from '../../src/journeys/question-match';
import { test, expect } from '../e2e/opening-fixture';
import { waitForOpening } from './opening-ready';

const questions = {
  museums: {
    topic: 'opening.hotels',
    en: 'museum visits',
    ar: 'زيارات المتاحف',
    kind: 'museums',
  },
  health_centres: {
    topic: 'opening.healthcare',
    en: 'visits of health centres',
    ar: 'زيارات المراكز الصحية',
    kind: 'health_centres',
  },
} as const;

async function checkLayout(sheet: Locator) {
  const issues = await sheet.evaluate((root) => {
    const errors: string[] = [];
    const doc = document.documentElement;
    if (doc.scrollWidth > doc.clientWidth) errors.push('document');
    for (const el of [root, ...root.querySelectorAll('*')]) {
      const box = el.getBoundingClientRect();
      if (!box.width || !box.height || !el.checkVisibility()) continue;
      if (
        box.left < -0.5 ||
        box.right > doc.clientWidth + 0.5 ||
        (el.clientWidth && el.scrollWidth > el.clientWidth + 1)
      )
        errors.push('overflow ' + el.outerHTML.slice(0, 120));
      if (
        el.matches('button,select,summary,a[href]') &&
        (box.height < 44 || box.width < 44)
      )
        errors.push('target ' + el.outerHTML.slice(0, 120));
    }
    return errors;
  });
  expect(issues).toEqual([]);
}

async function sourceByKeyboard(page: Page, chip: Locator) {
  await chip.focus();
  await page.keyboard.press('Enter');
  const drawer = page.getByRole('dialog');
  await expect(drawer).toHaveAttribute(
    'data-fact-id',
    (await chip.getAttribute('data-fact-id'))!,
  );
  await expect(drawer.locator('[data-part="method-words"]')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(drawer).toBeHidden();
}

for (const [width, height] of [
  [360, 640],
  [390, 844],
  [1440, 900],
  [1920, 1080],
] as const)
  for (const lang of ['en', 'ar'] as const)
    for (const key of ['museums', 'health_centres'] as const)
      for (const view of ['list', 'venue'] as const)
        test(`visits ${key} ${view} ${width}x${height} ${lang}`, async ({
          page,
          mounted,
        }, testInfo) => {
          await page.setViewportSize({ width, height });
          await page.goto(`${mounted.origin}/?lang=${lang}`);
          await waitForOpening(page);
          const q = questions[key];
          const keys = matchQuestion(q[lang]).keys;
          expect(keys).toEqual(['venue_visits']);
          await page.locator('[data-topics]').click();
          const ready = page.waitForResponse(
            (r) =>
              new URL(r.url()).pathname === '/api/tools/visits_sheet' &&
              r.request().postDataJSON().kind === q.kind,
          );
          await page
            .locator(`[data-group="${q.topic}"]`)
            .locator('[data-topic="venue_visits"]')
            .first()
            .click();
          const answer = page.locator(
            '[data-part="answer-page"][data-question="venue_visits"]',
          );
          const sheet = answer.locator('.national-sheet');
          await sheet
            .locator(
              `button[data-choice="kind"][data-focus-key="kind:${q.kind}"]`,
            )
            .click();
          const response = await ready;
          expect(response.ok()).toBe(true);
          expect(response.request().postDataJSON()).toEqual({ kind: q.kind });
          await expect(answer).toHaveAttribute(
            'dir',
            lang === 'ar' ? 'rtl' : 'ltr',
          );
          await expect(sheet.locator('[data-sheet-lead]')).toBeVisible();
          await expect(
            sheet.locator('button[data-choice="kind"][aria-pressed="true"]'),
          ).toHaveCount(1);
          if (view === 'venue') {
            const venueReady = page.waitForResponse(
              (r) =>
                new URL(r.url()).pathname === '/api/tools/visits_sheet' &&
                'venue_key' in r.request().postDataJSON(),
            );
            await sheet.locator('button.sheet-venue').first().click();
            const venueResponse = await venueReady;
            expect(venueResponse.ok()).toBe(true);
            expect(venueResponse.request().postDataJSON()).toMatchObject({
              kind: q.kind,
            });
            await expect(sheet.locator('[data-headline]')).toBeVisible();
            await expect(
              sheet.locator('button[data-action="visits-back"]'),
            ).toBeVisible();
          }
          await page.evaluate(() => document.fonts.ready.then(() => undefined));
          const figures = sheet.locator(
            'button[data-fact-chip="value"][data-state="ready"]',
          );
          // The first look, before anything is focused or scrolled.
          for (const look of [
            sheet.locator('[data-sheet-lead]'),
            sheet.locator('button[data-choice="kind"]').first(),
            sheet.locator('[data-kind="calendar_year"]').first(),
            figures.first(),
          ])
            await expect(look).toBeInViewport({ ratio: 1 });
          await checkLayout(sheet);
          await sourceByKeyboard(page, figures.first());
          await testInfo.attach('first look', {
            body: await page.screenshot(),
            contentType: 'image/png',
          });
        });
