import { test, expect } from '../e2e/opening-fixture';
import openingConfig from '../../playwright.opening.config';
import { waitForOpening } from './opening-ready';
import type { Page } from '@playwright/test';

test.use({
  launchOptions: {
    ...openingConfig.use?.launchOptions,
    ignoreDefaultArgs: ['--hide-scrollbars'],
  },
});

async function scrollbarSpace(page: Page) {
  return page.evaluate(() => {
    const probe = document.createElement('div');
    probe.style.cssText =
      'position:fixed;inline-size:100px;block-size:100px;overflow:scroll;border:0;padding:0;pointer-events:none';
    document.body.append(probe);
    const space = {
      width: probe.offsetWidth - probe.clientWidth,
      height: probe.offsetHeight - probe.clientHeight,
    };
    probe.remove();
    return space;
  });
}

async function mapFrames(page: Page) {
  return page.evaluate(
    () =>
      new Promise<{ elapsed: number; dimensions: number[] }[]>((resolve) => {
        const stage = document.querySelector<HTMLElement>('.stage')!;
        const canvas = stage.querySelector<HTMLCanvasElement>(
          '.stage-host .maplibregl-canvas',
        )!;
        const frames: { elapsed: number; dimensions: number[] }[] = [];
        const start = performance.now();
        const sample = (now: number) => {
          const elapsed = now - start;
          if (elapsed >= 1000) {
            const mapBox = canvas.getBoundingClientRect();
            const stageBox = stage.getBoundingClientRect();
            frames.push({
              elapsed,
              dimensions: [
                canvas.width,
                canvas.height,
                mapBox.width,
                mapBox.height,
                stageBox.width,
                stageBox.height,
                stage.clientWidth,
                stage.clientHeight,
              ],
            });
          }
          if (elapsed < 4000) requestAnimationFrame(sample);
          else resolve(frames);
        };
        requestAnimationFrame(sample);
      }),
  );
}

for (const [width, height] of [
  [1440, 900],
  [1920, 1080],
  [3413, 1440],
])
  for (const lang of ['en', 'ar'])
    for (const question of ['projects', 'site'])
      test(`map size stays ${width}x${height} ${lang} ${question}`, async ({
        page,
        mounted,
      }, testInfo) => {
        await page.setViewportSize({ width, height });
        await page.goto(`${mounted.origin}/?lang=${lang}`);
        await waitForOpening(page);
        const space = await scrollbarSpace(page);
        expect(space.width, 'vertical scrollbar takes room').toBeGreaterThan(0);
        expect(space.height, 'horizontal scrollbar takes room').toBeGreaterThan(
          0,
        );
        if (question === 'projects') {
          await page.locator('[data-topics]').click();
          await page.locator('[data-topic="foreign_projects"]').first().click();
        } else {
          await page.locator('[data-question="electricity_growth"]').click();
        }
        await expect(
          page.locator('.mounted-opening[data-opening-scene="area"]'),
        ).toBeVisible();
        await page.locator('.stage[data-state="ready"]').waitFor();
        await expect(
          page.locator('.stage-host .maplibregl-canvas'),
        ).toBeVisible();
        expect(
          await page.locator('.stage').evaluate((node) => ({
            x: getComputedStyle(node).overflowX,
            y: getComputedStyle(node).overflowY,
          })),
          'stage remains scrollable',
        ).toEqual({ x: 'auto', y: 'auto' });
        const frames = await mapFrames(page);
        await testInfo.attach('map-frames', {
          body: JSON.stringify(frames),
          contentType: 'application/json',
        });
        expect(
          frames.length,
          'multiple animation frames recorded',
        ).toBeGreaterThan(1);
        expect(
          [
            ...new Set(
              frames.map(({ dimensions }) => JSON.stringify(dimensions)),
            ),
          ],
          'canvas and stage dimensions stay fixed on every frame',
        ).toHaveLength(1);
      });
