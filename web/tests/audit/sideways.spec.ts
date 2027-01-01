import type { Page, TestInfo } from '@playwright/test';
import openingConfig from '../../playwright.opening.config';
import { expect, test } from '../e2e/opening-fixture';
import { mapView } from './opening-audit';
import { waitForOpening } from './opening-ready';

test.use({
  launchOptions: {
    ...openingConfig.use?.launchOptions,
    ignoreDefaultArgs: ['--hide-scrollbars'],
  },
});

async function topic(page: Page, key: string) {
  await page.locator('[data-topics]').click();
  await page.locator(`[data-topic="${key}"]`).first().click();
  const answer = page.locator(`.answer-page[data-question="${key}"]`);
  await expect(answer).toBeVisible();
  return answer;
}

async function picture(page: Page, info: TestInfo, name: string) {
  const path = info.outputPath(`${name}.png`);
  await page.screenshot({ path, animations: 'disabled' });
  await info.attach(name, { path, contentType: 'image/png' });
}

async function checkSheet(page: Page, info: TestInfo, name: string) {
  const stage = page.locator(
    '.shell[data-answer-room="sheet"] > .stage-column',
  );
  await expect(stage).toHaveCSS('visibility', 'hidden');
  await picture(page, info, name);
  const { scrollWidth, width, map, outside } = await stage.evaluate((node) => {
    const scrollWidth = document.documentElement.scrollWidth;
    const map = node.getBoundingClientRect();
    // Hidden items still participate in grid placement and scrollable overflow.
    const outside = [...document.querySelectorAll('*')].flatMap((element) => {
      const { left, right } = element.getBoundingClientRect();
      if (left >= 0 && right <= innerWidth) return [];
      return [
        {
          tag: element.localName,
          classes: [...element.classList],
          parent: element.parentElement?.getAttribute('class'),
          camera: element.getAttribute('data-camera'),
          visibility: getComputedStyle(element).visibility,
          left,
          right,
        },
      ];
    });
    return { scrollWidth, width: innerWidth, map: map.toJSON(), outside };
  });
  const detail = `${name}: ${JSON.stringify(outside)}`;
  expect(scrollWidth, detail).toBeLessThanOrEqual(width);
  expect(map.width, detail).toBeGreaterThan(0);
  expect(map.left, detail).toBeGreaterThanOrEqual(0);
  expect(map.right, detail).toBeLessThanOrEqual(width);
}

async function mapState(page: Page) {
  const canvas = page.locator('.stage-host .maplibregl-canvas');
  const buttons = page.locator(
    '.stage-panels > .camera-controls [data-camera]:visible',
  );
  return {
    box: await canvas.boundingBox(),
    view: await mapView(page),
    controls: await buttons.evaluateAll((nodes) =>
      nodes.map((node) => ({
        command: node.getAttribute('data-camera'),
        box: node.getBoundingClientRect().toJSON(),
      })),
    ),
  };
}

/** A short phone folds the camera buttons into Map controls. Press it as a
 * visitor does; every other window keeps them on the open map. */
async function toggleCamera(page: Page, folded: boolean, open: boolean) {
  if (!folded) return;
  const panels = page.locator('.stage-panels');
  const camera = panels.locator(':scope > .camera-controls');
  const menu = panels.locator(':scope > .map-control-panel > summary');
  await expect(menu).toBeVisible();
  await expect(camera).toBeVisible({ visible: !open });
  await menu.click();
  await expect(camera).toBeVisible({ visible: open });
}

for (const [width, height] of [
  [360, 640],
  [390, 844],
  [1920, 1080],
] as const)
  for (const lang of ['en', 'ar'])
    for (const key of [
      'national_pay',
      'municipality_ages',
      'licences_issued_cancelled',
    ])
      test(`sheet fits and map returns ${width}x${height} ${lang} ${key}`, async ({
        page,
        mounted,
      }, info) => {
        const folded = width === 360;
        await page.setViewportSize({ width, height });
        await page.goto(`${mounted.origin}/?lang=${lang}`);
        await waitForOpening(page);
        const home = await mapView(page);
        await page.locator('[data-camera="zoomIn"]').click();

        // See the map returns to the answer column. Measure that layout
        // before opening a sheet, since the landing map spans the page.
        const column = await topic(page, 'licences');
        await expect(column).toHaveAttribute('data-room', 'column');
        const canvas = page.locator('.stage-host .maplibregl-canvas');
        await expect(canvas).toBeVisible();
        await picture(page, info, 'map-before');
        await toggleCamera(page, folded, true);
        const before = await mapState(page);
        expect(before.view.zoom).toBeGreaterThan(home.zoom);
        expect(before.controls.length).toBeGreaterThan(0);
        await toggleCamera(page, folded, false);
        await column.locator('[data-action="answer-back"]').click();
        await waitForOpening(page);

        const answer = await topic(page, key);
        await expect(answer).toHaveAttribute(
          'dir',
          lang === 'ar' ? 'rtl' : 'ltr',
        );
        if (key === 'licences_issued_cancelled')
          await answer.locator('[data-choice="trade"]').selectOption('medical');
        const chip = answer
          .locator('.market-sheet button[data-fact-chip][data-state="ready"]')
          .first();
        await expect(chip).toBeVisible();
        const drawer = page.locator('aside.drawer');
        await expect(drawer).toHaveCount(0);
        await checkSheet(page, info, 'source-closed');
        const status = answer.locator('.market').getByRole('status');
        if (key === 'municipality_ages') {
          await expect(status).toHaveCount(1);
          const layout = await status.evaluate((el: HTMLElement) => ({
            inColumn: el.closest('.brief-column')?.contains(el.offsetParent),
            width: document.documentElement.clientWidth,
            height: document.documentElement.scrollHeight,
          }));
          expect.soft(layout).toEqual({ inColumn: true, width, height });
        } else if (key === 'national_pay') {
          await expect(status).toHaveCount(0);
        }
        await chip.click();
        await expect(
          drawer.locator('[data-part="source"]').first(),
        ).toBeVisible();
        await checkSheet(page, info, 'source-open');

        await drawer.locator('.drawer-close').click();
        await expect(drawer).toHaveCount(0);
        await answer.locator('[data-action="answer-room"]').click();
        await expect(answer).toHaveAttribute('data-room', 'column');
        await expect(canvas).toBeVisible();
        await toggleCamera(page, folded, true);
        await expect.poll(() => mapState(page)).toEqual(before);
        await picture(page, info, 'map-after');
      });
