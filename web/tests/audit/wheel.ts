import { expect, test, type Locator, type Page } from '@playwright/test';

type KeyBox = Element & {
  wheelWatch?: { wheels: number; furthest: number; stop: AbortController };
};

/** A wheel on the key moves the key's box, and the page stays. */
export async function wheelMovesKey(
  page: Page,
  key: Locator,
  timeout = test.info().timeout,
) {
  const frame = (await key.boundingBox())!;
  await page.mouse.move(frame.x + 6, frame.y + 6);
  try {
    const start = await key.evaluate(async (box: KeyBox) => {
      box.scrollTop = 0;
      const watch = { wheels: 0, furthest: 0, stop: new AbortController() };
      box.wheelWatch = watch;
      const options = { signal: watch.stop.signal, passive: true };
      box.addEventListener('wheel', () => watch.wheels++, options);
      box.addEventListener(
        'scroll',
        () => {
          watch.furthest = Math.max(watch.furthest, box.scrollTop);
        },
        options,
      );
      await new Promise<void>((done) =>
        requestAnimationFrame(() => requestAnimationFrame(() => done())),
      );
      // A scroll during the reset is not an answer to the wheel.
      watch.furthest = 0;
      return box.scrollTop;
    });
    expect(start, 'key did not reset to the top').toBe(0);

    await page.mouse.wheel(0, 48);
    await expect
      .poll(
        () =>
          key.evaluate((box: KeyBox) => {
            const { wheels, furthest } = box.wheelWatch!;
            if (Math.max(furthest, box.scrollTop) > 0) return 'key moved';
            return wheels > 0
              ? 'wheel reached the key but it did not move'
              : 'wheel did not reach the key';
          }),
        { timeout },
      )
      .toBe('key moved');
    expect(await page.evaluate(() => scrollY), 'page scrollY').toBe(0);
  } finally {
    await key.evaluate((box: KeyBox) => {
      box.wheelWatch?.stop.abort();
      delete box.wheelWatch;
    });
  }
}
