/**
 * A press on the map of the opening, in a browser: the built bundle and the
 * actual API of the invented release, with no intercepted request.
 */
import type { Page } from '@playwright/test';
import { ARROW_STEP_PX } from '../../src/controls/draw-session';
import { waitForOpening } from '../audit/opening-ready';
import { test, expect } from './opening-fixture';

const SIZES = [
  [3413, 1440],
  [2560, 1440],
  [1920, 1080],
  [1440, 900],
  [390, 844],
] as const;
const CARD = '[data-part="place-card"]';
/** No coordinate and no identifier of a point stands in an address. */
const POINT_TEXT = /ma1[/%]|latitude|longitude/u;

/** The middle of the map that the sheet of the opening leaves free. */
async function freeGround(page: Page) {
  const stage = (await page.locator('.stage').boundingBox())!;
  const sheet = (await page.locator('.answer-sheet').boundingBox())!;
  const below = sheet.width >= stage.width - 1;
  if (below)
    return {
      x: stage.x + stage.width / 2,
      y:
        stage.y + stage.height - (sheet.y + sheet.height) >= sheet.y - stage.y
          ? (sheet.y + sheet.height + stage.y + stage.height) / 2
          : (stage.y + sheet.y) / 2,
    };
  const left = sheet.x - stage.x;
  const right = stage.x + stage.width - (sheet.x + sheet.width);
  return {
    x: right > left ? sheet.x + sheet.width + right / 2 : stage.x + left / 2,
    y: stage.y + stage.height / 2,
  };
}

async function openMap(page: Page, origin: string, query: string) {
  await page.goto(`${origin}/?${query}`);
  await waitForOpening(page);
  await expect(page.locator('.stage[data-state="ready"]')).toBeVisible();
}

/**
 * On a phone the sheet covers the middle of the map, and the free part below
 * it holds the sea south of the invented country. A visitor pulls the land
 * down into that part before the press, and so does this.
 */
async function pullLandDown(page: Page) {
  const stage = (await page.locator('.stage').boundingBox())!;
  const sheet = (await page.locator('.answer-sheet').boundingBox())!;
  if (sheet.width < stage.width - 1) return;
  const x = stage.x + stage.width / 2;
  const y = sheet.y + sheet.height + 10;
  for (let pull = 0; pull < 2; pull += 1) {
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x, y + 120, { steps: 12 });
    // A finger that rests before it lifts leaves the map without a swing.
    await page.waitForTimeout(300);
    await page.mouse.up();
  }
}

async function pressGround(page: Page) {
  await pullLandDown(page);
  const at = await freeGround(page);
  await page.mouse.click(at.x, at.y);
  await expect(page.locator(CARD)).toBeVisible();
  await expect(page.locator(CARD)).not.toHaveAttribute('data-phase', 'pending');
}

for (const language of ['en', 'ar'] as const) {
  test(`a press on the ground chooses that point and shows the card (${language})`, async ({
    page,
    mounted,
  }) => {
    await openMap(page, mounted.origin, `lang=${language}&theme=light`);
    await expect(page.locator(CARD)).toHaveCount(0);
    await pressGround(page);
    // The invented release holds this ground: a refused read is a fault.
    await expect(page.locator(CARD)).toHaveAttribute('data-phase', 'accepted');
    await expect(page.locator('[data-part="pin"]')).toHaveCount(1);
    await expect(
      page.locator('[data-row="nearest.0"] .place-near'),
    ).not.toBeEmpty();
    await expect(page.locator('[data-row="station.0"] .place-near')).toHaveText(
      language === 'ar' ? 'محطة مخترعة' : 'INVENTED-Orbit',
    );
    await expect(page.locator(`${CARD} h1`)).toBeFocused();
    expect(page.url()).not.toMatch(POINT_TEXT);
  });
}

test('a drag, a wheel zoom and a double press choose nothing', async ({
  page,
  mounted,
}) => {
  await openMap(page, mounted.origin, 'lang=en&theme=light');
  const at = await freeGround(page);
  await page.mouse.move(at.x, at.y);
  await page.mouse.down();
  await page.mouse.move(at.x + 80, at.y + 40, { steps: 6 });
  await page.mouse.up();
  await page.mouse.wheel(0, -240);
  await page.mouse.dblclick(at.x, at.y);
  // Longer than the wait that tells one press from two.
  await page.waitForTimeout(1500);
  await expect(page.locator(CARD)).toHaveCount(0);
  await expect(page.locator('[data-part="pin"]')).toHaveCount(0);
});

test('the keyboard target moves with the arrows and Enter chooses, never mirrored', async ({
  page,
  mounted,
}) => {
  await openMap(page, mounted.origin, 'lang=ar&theme=dark');
  const target = page.locator('[data-part="place-target"]');
  await target.focus();
  await expect(target).toBeVisible();
  const before = (await target.boundingBox())!;
  await page.keyboard.press('ArrowLeft');
  const after = (await target.boundingBox())!;
  // Left is left on the screen on the Arabic page too.
  expect(after.x).toBeLessThan(before.x);
  await page.keyboard.press('Enter');
  await expect(page.locator(CARD)).toBeVisible();
  await expect(page.locator(`${CARD} h1`)).toBeFocused();
});

test('a second press offers compare, change and cancel, and compares side by side', async ({
  page,
  mounted,
}) => {
  await openMap(page, mounted.origin, 'lang=en&theme=light');
  await pressGround(page);
  await expect(page.locator(CARD)).toHaveAttribute('data-phase', 'accepted');
  await expect(page.locator(`${CARD} [data-slot]`).first()).toBeVisible();
  const at = await freeGround(page);
  await page.mouse.click(at.x + 40, at.y + 30);
  const offer = page.locator('[data-part="second-place"]');
  await expect(offer.locator('button')).toHaveCount(3);
  await offer.locator('[data-action="second-compare"]').click();
  await expect(page.locator('[data-part="place-compare"]')).toBeVisible();
  await offer.locator('[data-action="second-cancel"]').click();
  await expect(page.locator('[data-part="place-compare"]')).toHaveCount(0);
  await expect(page.locator('[data-part="pin"]')).toHaveCount(1);
});

for (const [width, height] of SIZES)
  for (const language of ['en', 'ar'] as const)
    test(`the card keeps inside its sheet (${width}x${height} ${language})`, async ({
      page,
      mounted,
    }) => {
      await page.setViewportSize({ width, height });
      await openMap(page, mounted.origin, `lang=${language}&theme=light`);
      await pressGround(page);
      // The short answer for a place outside the country proves no fit.
      await expect(page.locator(CARD)).toHaveAttribute(
        'data-phase',
        'accepted',
      );
      await expect(page.locator(`${CARD} [data-slot]`).first()).toBeVisible();
      const fit = await page.locator(CARD).evaluate((card) => {
        const column = card.closest('.brief-column')!;
        return {
          wide: column.scrollWidth - column.clientWidth,
          small: [...card.querySelectorAll('button')]
            .map((button) => button.getBoundingClientRect())
            .filter((box) => box.width > 0 && box.height < 44).length,
        };
      });
      expect(fit.wide).toBeLessThanOrEqual(1);
      if (width < 1200) expect(fit.small).toBe(0);
    });

/** The sizes at which the map reaches further than its page, and a phone. */
const PLACE_SIZES = [
  [3413, 1440],
  [1920, 1080],
  [844, 390],
  [390, 844],
] as const;
/** A few pixels of the opening's scale over the invented country, in degrees. */
const SAME_GROUND = 0.001;

type Spot = { x: number; y: number };

async function middle(page: Page, selector: string): Promise<Spot> {
  const box = (await page.locator(selector).boundingBox())!;
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

/** The point that the page sends to its own service when `choose` acts. */
async function sentPoint(page: Page, choose: () => Promise<void>) {
  const sent = page.waitForRequest((request) =>
    request.url().endsWith('/api/tools/make_area'),
  );
  await choose();
  const { latitude, longitude } = (await sent).postDataJSON();
  expect(Number.isFinite(latitude) && Number.isFinite(longitude)).toBe(true);
  return { latitude, longitude } as { latitude: number; longitude: number };
}

for (const [width, height] of PLACE_SIZES)
  for (const language of ['en', 'ar'] as const)
    test(`the pin and the keyboard target stand on the ground they name (${width}x${height} ${language})`, async ({
      page,
      mounted,
    }) => {
      const query = `lang=${language}&theme=light`;
      const canvas = '.stage-host .maplibregl-canvas';
      await page.setViewportSize({ width, height });
      await openMap(page, mounted.origin, query);

      // The keyboard target is walked to free ground, and Enter names it.
      const target = '[data-part="place-target"]';
      await page.locator(target).focus();
      const free = await freeGround(page);
      const from = await middle(page, target);
      const across = Math.round((free.x - from.x) / ARROW_STEP_PX);
      const down = Math.round((free.y - from.y) / ARROW_STEP_PX);
      for (let step = 0; step < Math.abs(across); step += 1)
        await page.keyboard.press(across > 0 ? 'ArrowRight' : 'ArrowLeft');
      for (let step = 0; step < Math.abs(down); step += 1)
        await page.keyboard.press(down > 0 ? 'ArrowDown' : 'ArrowUp');
      const seen = await middle(page, target);
      expect(Math.abs(seen.x - free.x)).toBeLessThanOrEqual(ARROW_STEP_PX);
      expect(Math.abs(seen.y - free.y)).toBeLessThanOrEqual(ARROW_STEP_PX);
      const byKey = await sentPoint(page, () => page.keyboard.press('Enter'));

      // A press on the same pixel of a fresh page names the same ground.
      await openMap(page, mounted.origin, query);
      const byPress = await sentPoint(page, () =>
        page.mouse.click(seen.x, seen.y),
      );
      expect
        .soft(Math.abs(byKey.longitude - byPress.longitude))
        .toBeLessThan(SAME_GROUND);
      expect
        .soft(Math.abs(byKey.latitude - byPress.latitude))
        .toBeLessThan(SAME_GROUND);

      // The map brings an accepted place to its middle: the pin stands there.
      const card = page.locator(CARD);
      await expect(card).toHaveAttribute('data-phase', /accepted|outside/u);
      if ((await card.getAttribute('data-phase')) === 'outside') {
        // Only on the phone does the free ground lie beyond the invented land.
        expect(width).toBe(390);
        return;
      }
      await expect
        .poll(async () => {
          const map = await middle(page, canvas);
          const pin = await middle(page, '[data-part="pin"]');
          return Math.max(Math.abs(pin.x - map.x), Math.abs(pin.y - map.y));
        })
        .toBeLessThan(3);
    });

/** The joined opening fixture puts district a's price outline and a covered
 * electricity zone on the same free ground. Use the served chips and chains. */
for (const [width, height] of [
  [360, 640],
  [390, 844],
  [1440, 900],
] as const)
  for (const language of ['en', 'ar'] as const)
    test(`a guide range and the zone's electricity at one place (${width}x${height} ${language})`, async ({
      page,
      mounted,
    }) => {
      await page.setViewportSize({ width, height });
      await openMap(page, mounted.origin, `lang=${language}&theme=light`);
      await pressGround(page);
      const card = page.locator(CARD);
      await expect(card).toHaveAttribute('data-phase', 'accepted');
      const row = card.locator(
        '[data-row="district.0.price.invented_range.per_ft2"]',
      );
      await expect(row.locator('[data-kind="calendar_year"]')).toHaveCount(1);
      const pair = row.locator('.guide-range');
      await expect(pair).toHaveAttribute('dir', 'ltr');
      await expect(pair.locator('.guide-limit')).toHaveCount(2);
      const ends = pair.locator('[data-fact-chip="value"]');
      await expect(ends).toHaveCount(4);
      await expect(ends.nth(1)).toContainText('300');
      await expect(ends.nth(3)).toContainText('400');
      const zone = card
        .locator('[data-slot="multiple"] .place-row')
        .filter({ has: page.locator('[data-fact-chip="value"]') })
        .first();
      await expect(zone).toContainText('2021 – 2025');
      await expect(zone).toContainText('×');
      await expect(zone.locator('.place-near')).not.toBeEmpty();
      const figures = [
        ...(await ends.all()),
        zone.locator('[data-fact-chip="value"]'),
      ];
      for (const figure of figures) {
        const id = await figure.getAttribute('data-fact-id');
        expect(id).toBeTruthy();
        await figure.click();
        const drawer = page.getByRole('dialog');
        await expect(drawer).toHaveAttribute('data-fact-id', id!);
        await expect(
          drawer.locator('[data-part="source"]').first(),
        ).not.toBeEmpty();
        if (figure === figures.at(-1))
          await expect(drawer).toContainText('2021 – 2025');
        await drawer.locator('.drawer-close').click();
      }
      const layout = await card.evaluate((element) => {
        const column = element.closest('.brief-column')!;
        const buttons = element.querySelectorAll(
          '.guide-range button,[data-slot="multiple"] button',
        );
        return {
          excess: column.scrollWidth - column.clientWidth,
          targets: [...buttons].every((button) => {
            const box = button.getBoundingClientRect();
            return box.width >= 44 && box.height >= 44;
          }),
        };
      });
      expect(layout.excess).toBeLessThanOrEqual(1);
      expect(layout.targets).toBe(true);
      expect(page.url()).not.toMatch(POINT_TEXT);
    });
