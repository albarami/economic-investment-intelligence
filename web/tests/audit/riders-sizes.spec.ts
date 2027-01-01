import type { Locator, Page } from '@playwright/test';
import { matchQuestion } from '../../src/journeys/question-match';
import { test, expect } from '../e2e/opening-fixture';
import { waitForOpening } from './opening-ready';

const questions = {
  transit_users: {
    topic: 'opening.transport',
    en: 'public transport ridership',
    ar: 'مستخدمي المترو',
    tool: 'transit_sheet',
    date: '2025-02',
  },
  activity_profile: {
    topic: 'opening.hotels',
    en: 'How large is the market in Qatar for my line of business?',
    ar: 'ما حجم سوق نشاطي في قطر؟',
    tool: 'business_size_sheet',
    date: '2024',
  },
};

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
  const words = await sheet.evaluate((root) =>
    [
      root.textContent,
      ...Array.from(root.querySelectorAll('[aria-label],[title]'), (el) =>
        [el.getAttribute('aria-label'), el.getAttribute('title')].join(' '),
      ),
    ].join(' '),
  );
  expect(words).not.toMatch(/_|\b(?:NO DATA|551|561|562|563|ratio)\b/iu);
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
  await expect(drawer.locator('[data-part="source"]').first()).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(drawer).toBeHidden();
  await expect(chip).toBeFocused();
}

for (const [width, height] of [
  [360, 640],
  [390, 844],
  [1440, 900],
  [1920, 1080],
] as const)
  for (const lang of ['en', 'ar'] as const)
    for (const key of ['transit_users', 'activity_profile'] as const)
      for (const route of ['topic', 'offline words'] as const)
        test(`national figures ${key} ${route} ${width}x${height} ${lang}`, async ({
          page,
          mounted,
        }, testInfo) => {
          await page.setViewportSize({ width, height });
          await page.goto(`${mounted.origin}/?lang=${lang}`);
          await waitForOpening(page);
          // The mounted search takes places only. Resolve invented words in
          // the runner and use the resulting key on the public page.
          await expect(
            page.locator('[data-follow],[data-part="answer-field"]'),
          ).toHaveCount(0);
          const q = questions[key];
          const keys = route === 'topic' ? [key] : matchQuestion(q[lang]).keys;
          expect(keys).toEqual([key]);
          await page.locator('[data-topics]').click();
          const topics =
            route === 'topic'
              ? page.locator(`[data-group="${q.topic}"]`)
              : page.locator('.topic-list');
          const ready = page.waitForResponse(
            (r) => new URL(r.url()).pathname === '/api/tools/' + q.tool,
          );
          await topics.locator(`[data-topic="${keys[0]}"]`).first().click();
          const answer = page.locator(
            `[data-part="answer-page"][data-question="${key}"]`,
          );
          const sheet = answer.locator('.national-sheet');
          const survey = key === 'activity_profile';
          if (survey) {
            await expect(sheet.locator('[data-choice="size"]')).toHaveCount(4);
            await expect(sheet.locator('[data-fact-chip]')).toHaveCount(0);
            await checkLayout(sheet);
            await sheet
              .getByRole('button', {
                name:
                  lang === 'en'
                    ? 'Restaurants and Mobile Food Service Activities'
                    : 'أنشطة المطاعم وخدمات الأطعمة المتنقله',
                exact: true,
              })
              .click();
          }
          const response = await ready;
          expect(response.ok()).toBe(true);
          expect(response.request().postDataJSON()).toEqual(
            survey ? { table_code: 'sec_hr_size', activity: '561' } : {},
          );
          const { payload } = await response.json();
          const row = payload.entries.find(
            (r: { kind: string; period: string }) =>
              r.kind === (survey ? 'year' : 'all_modes') && r.period === q.date,
          );
          expect(row.status).toBe('OK');
          await expect(answer).toHaveAttribute(
            'dir',
            lang === 'ar' ? 'rtl' : 'ltr',
          );
          const headline = sheet.locator('[data-headline]');
          const figures = headline.locator(
            'button[data-fact-chip="value"][data-state="ready"]',
          );
          await expect(figures).toHaveCount(survey ? 2 : 1);
          expect(
            await figures.evaluateAll((nodes) =>
              nodes.map((n) => n.getAttribute('data-fact-id')),
            ),
          ).toEqual(survey ? [row.fact_id, row.exact_fact_id] : [row.fact_id]);
          await page.evaluate(() => document.fonts.ready.then(() => undefined));
          for (const look of [
            sheet.locator('[data-sheet-lead]'),
            headline,
            headline.locator(`[data-record="${q.date}"]`),
          ])
            await expect(look).toBeInViewport({ ratio: 1 });
          const map = page.locator(
            '.shell[data-answer-room="sheet"] > .stage-column[inert]',
          );
          await expect(map).toHaveCount(1);
          await expect(map).toBeHidden();
          await expect(
            page.locator('.active-legend,[data-layer="transit_riders"]'),
          ).toHaveCount(0);
          await checkLayout(sheet);
          await testInfo.attach('first look', {
            body: await page.screenshot(),
            contentType: 'image/png',
          });
          await sourceByKeyboard(page, figures.first());
          await sheet.locator('details[data-history] > summary').click();
          const detail = survey
            ? sheet.locator('[data-row="size"]')
            : sheet.locator('[data-row="all_modes"] .sheet-bulk');
          await expect(detail).toHaveCount(survey ? 2 : 1);
          await detail.first().scrollIntoViewIfNeeded();
          await expect(detail.first()).toBeVisible();
          await checkLayout(sheet);
          await testInfo.attach('detail', {
            body: await page.screenshot(),
            contentType: 'image/png',
          });
        });
