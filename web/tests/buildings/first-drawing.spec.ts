/**
 * The time from the arrival of the heights to the first picture with
 * buildings, for twenty thousand invented blocks with a tenth in view
 * (S3-T16). A measurement for the record of the task: it runs only when
 * `EII_BUILDINGS_FIRST_DRAWING` is set and no test asserts a duration.
 */
import { test, expect } from '@playwright/test';
import fs from 'node:fs';

import { manyRows } from './geometry';
import { buildScene, heightsBody, openScene, report, SIZES } from './support';

let dist = '';
let body = '';
test.beforeAll(() => {
  dist = buildScene();
  body = heightsBody(manyRows());
});
test.afterAll(() => {
  if (dist) fs.rmSync(dist, { recursive: true, force: true });
});

for (const zoom of [12, 15]) {
  for (const run of [1, 2, 3]) {
    test(`zoom ${zoom} run ${run}: from the heights to the first picture`, async ({
      page,
    }) => {
      await page.setViewportSize(SIZES.desktop);
      await openScene(page, dist, `theme=dark&time=1&zoom=${zoom}`, body);
      await page.waitForFunction(
        () => globalThis.buildingsScene.marks.drawn > 0,
      );
      const marks = await page.evaluate(() => globalThis.buildingsScene.marks);
      const shown = await page.evaluate(() =>
        globalThis.buildingsScene.raisedCount(),
      );
      report('first-drawing', {
        zoom,
        run,
        raised: shown,
        toHandOverMs: Math.round(marks.handed - marks.arrival),
        toPictureMs: Math.round(marks.drawn - marks.arrival),
      });
      expect(marks.arrival, 'heights_arrived').toBeGreaterThan(0);
      expect(marks.handed, 'handed_after_arrival').toBeGreaterThanOrEqual(
        marks.arrival,
      );
      expect(marks.drawn, 'drawn_after_handing').toBeGreaterThanOrEqual(
        marks.handed,
      );
    });
  }
}
