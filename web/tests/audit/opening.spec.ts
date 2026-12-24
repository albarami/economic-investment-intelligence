import { test, expect } from '../e2e/opening-fixture';
import {
  openingProblems,
  openingReport,
  mapView,
  restingControls,
} from './opening-audit';
import path from 'node:path';
import { mkdirSync, writeFileSync } from 'node:fs';

import type { Page } from '@playwright/test';
import { ARABIC_LINE_HEIGHT_FLOOR } from './floors';

// Observe both startup signals on the same frame instead of backing off
// independently while the map and the two layers finish in parallel.
async function waitForOpening(page: Page) {
  const ready =
    '.mounted-opening:not([data-loading]) .stage[data-state="ready"]';
  await page.waitForFunction(
    (selector) => !!document.querySelector(selector),
    ready,
  );
  await page.locator('.stage[data-state="ready"]').waitFor();
  await page.locator('.mounted-opening:not([data-loading])').waitFor();
}

async function checkRestingOpening(page: Page, width: number) {
  expect(await page.locator('h1:visible').count(), 'opening headlines').toBe(1);
  expect(
    await openingProblems(page),
    'lit opening and uncovered credits',
  ).toEqual([]);
  await expect(page.locator('[data-question="site"]')).toBeVisible();
  await expect(
    page.locator('[data-fragment="opening_electricity_unavailable"]'),
  ).toHaveCount(0);
  const visible = (selectors: string) =>
    page.locator(selectors).filter({ visible: true }).count();
  expect(
    await visible(
      '.public-context-card,[data-context-family],[data-size="hero"],[data-scene]:not([data-scene="opening"]),details[open],[role="dialog"],[aria-expanded="true"]',
    ),
    'another scene',
  ).toBe(0);
  expect(
    await visible(
      '[data-part="outline"],[data-part="context-ring"],.active-legend,.context-legend,.buildings-legend,.layer-inspector,[data-action="source-chain"]',
    ),
    'quiet map',
  ).toBe(0);
  const readings = await page.evaluate(() => {
    const title = document.querySelector('.public-opening h1')!;
    const sizes = new Set<number>();
    const walker = document.createTreeWalker(
      document.body,
      NodeFilter.SHOW_TEXT,
    );
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const parent = node.parentElement!;
      if (
        !node.textContent?.trim() ||
        !parent.checkVisibility({
          opacityProperty: true,
          visibilityProperty: true,
        }) ||
        parent.closest('script,style,option,.visually-hidden')
      )
        continue;
      sizes.add(parseFloat(getComputedStyle(parent).fontSize));
    }
    const margins = [
      ...document.querySelectorAll(
        '.public-opening h1,.public-opening button,.public-opening p,.topbar :is(button,input,select,a[href])',
      ),
    ]
      .filter((node) => node.checkVisibility())
      .map((node) => {
        const { left, right } = node.getBoundingClientRect();
        return [
          node.closest('.topbar') ? 'bar' : node.tagName,
          Math.min(left, innerWidth - right),
        ] as const;
      });
    return {
      title: parseFloat(getComputedStyle(title).fontSize),
      sizes: [...sizes],
      margins,
    };
  });
  console.log('resting', JSON.stringify(readings));
  expect(Math.max(...readings.sizes), 'headline hierarchy').toBeLessThanOrEqual(
    readings.title,
  );
  expect(
    Math.min(...readings.sizes),
    'opening size floor',
  ).toBeGreaterThanOrEqual(14);
  if (width >= 768) {
    const floor = width < 1200 ? 24 : 32;
    expect
      .soft(
        readings.margins.filter(([, gap]) => gap < floor),
        `inline margin ${floor}px`,
      )
      .toEqual([]);
  }
}

async function checkOpeningType(page: Page, width: number) {
  // DES-01 and section 5.1: the Brief section title, body, labels and credits.
  const roles = {
    '.public-opening h1': width < 1200 ? 20 : 22,
    '.public-opening p,.wordmark': 16,
    '.topbar button,.sheet-toggle,.public-opening button,.map-control-panel > summary,.stage-credits bdi': 14,
  };
  const rows = await page.evaluate((roles) => {
    const loaded = [...document.fonts].filter(
      (face) => face.status === 'loaded',
    );
    return Object.entries(roles).flatMap(([selector, latin]) =>
      [...document.querySelectorAll(selector)]
        .filter((node) => node.checkVisibility())
        .map((node) => {
          const ar = node.matches(':lang(ar)');
          const style = getComputedStyle(node);
          const family = style.fontFamily.split(',')[0]!.replace(/["']/g, '');
          const weight = style.fontWeight;
          return {
            role:
              node.getAttribute('data-control') ??
              (node.className || node.localName),
            ar,
            latin,
            family,
            weight,
            size: parseFloat(style.fontSize),
            leading: parseFloat(style.lineHeight),
            ready:
              loaded.some(
                (face) =>
                  face.family.replace(/["']/g, '') === family &&
                  face.weight === weight,
              ) &&
              document.fonts.check(
                `${weight} ${style.fontSize} "${family}"`,
                node.textContent ?? '',
              ),
          };
        }),
    );
  }, roles);
  console.log('opening type', JSON.stringify(rows));
  for (const row of rows) {
    expect
      .soft(row.family, row.role)
      .toBe(row.ar ? 'IBM Plex Sans Arabic' : 'IBM Plex Sans');
    expect
      .soft(row.size, `${row.role} role size`)
      .toBe(row.ar ? Math.round(1.12 * row.latin) : row.latin);
    if (row.ar)
      expect
        .soft(row.leading / row.size, row.role)
        .toBeGreaterThanOrEqual(ARABIC_LINE_HEIGHT_FLOOR);
    expect.soft(row.ready, `${row.role} ${row.weight}`).toBe(true);
  }
}

async function tabOpening(page: Page, lang: string) {
  const controls = restingControls(page);
  const count = await controls.count();
  const visited = new Set<number>();
  let last: { left: number; right: number; bottom: number } | undefined;
  // The map canvas can also be a tab stop, but has no application action.
  const stops = await page
    .locator('button,summary,input,select,a[href],[tabindex]')
    .count();
  for (let i = 0; i < stops && visited.size < count; i++) {
    await page.keyboard.press('Tab');
    const hit = await controls.evaluateAll((nodes) => {
      const node = document.activeElement;
      if (!node || !nodes.includes(node)) return null;
      const { left, right, top, bottom } = node.getBoundingClientRect();
      const style = getComputedStyle(node);
      return {
        index: nodes.indexOf(node),
        bar: !!node.closest('.topbar'),
        left,
        right,
        top,
        bottom,
        ring: style.outlineStyle,
        width: style.outlineWidth,
        token: style.getPropertyValue('--eii-focus-ring').trim(),
        color: style.outlineColor,
      };
    });
    if (!hit) continue;
    expect(visited.has(hit.index), 'Tab did not repeat a control').toBe(false);
    visited.add(hit.index);
    expect(hit.ring, 'Tab focus ring').not.toBe('none');
    expect(hit.width, 'Tab ring width').toBe(hit.token);
    expect(hit.color).not.toBe('rgba(0, 0, 0, 0)');
    if (hit.bar) {
      if (last && hit.top < last.bottom)
        expect(
          lang === 'ar' ? last.left - hit.right : hit.left - last.right,
          'top bar reading order',
        ).toBeGreaterThanOrEqual(0);
      last = hit;
    }
  }
  expect(visited.size, 'Tab visits all opening controls').toBe(count);
}

async function keyboardOpening(page: Page, lang: string) {
  await tabOpening(page, lang);
  const display = page.locator('.display-toggle');
  if (await display.isVisible()) {
    await display.press('Enter');
    await page.keyboard.press('Tab');
    await expect(page.locator('[data-control="theme-dark"]')).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(display).toBeFocused();
    await expect(display).toHaveAttribute('aria-expanded', 'false');
  }
  for (const key of ['Enter', 'Space']) {
    for (const guided of [false, true]) {
      await page
        .locator(
          guided ? '[data-action="guided-story"]' : '[data-question="site"]',
        )
        .press(key);
      await expect(page.locator('[data-scene="area"]')).toBeVisible();
      await expect(page.locator('[data-part="guided"]')).toHaveCount(
        guided ? 1 : 0,
      );
      await page.locator('[data-control="reset"]').press('Enter');
      await expect(page.locator('[data-scene="opening"]')).toBeVisible();
    }
  }
}

/** The guided story from its activity picker to the night-lights answer. */
async function reachAnswer(page: Page, lang: string) {
  await page
    .locator('[data-picker="activity"] input')
    .fill(lang === 'en' ? 'INVENTED-Craft' : 'حرفة مخترعة');
  await page.locator('[data-picker="activity"] button[type="submit"]').click();
  await page.locator('[data-picker="activity"] [data-candidate]').click();
  await page
    .locator('[data-picker="place"] input')
    .fill(lang === 'en' ? 'INVENTED-Garden' : 'حديقة مخترعة');
  await page.locator('[data-picker="place"] button[type="submit"]').click();
  await page.locator('[data-picker="place"] [data-candidate]').click();
  await page.locator('[data-place-preset="walk-a"]').click();
  await expect(page.locator('[data-action="story-next"]')).toBeEnabled();
  await page.locator('[data-action="story-next"]').click();
  const card = page.locator('[data-context-family="night_lights"]');
  await expect(card).toBeVisible();
  return card;
}

/** The open source drawer, once its slide has ended. */
async function settledDrawer(page: Page) {
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await dialog.evaluate((node) =>
    Promise.all(node.getAnimations().map((animation) => animation.finished)),
  );
  return dialog;
}

/**
 * S3-T10, the rule of the open source drawer by window width. Laptop and
 * wall: it starts at or below the bar's lower edge, ends inside the window
 * and scrolls in itself, and Reset beside it is live and hit at its centre.
 * Below 1200 px: the modal sheet, with Reset held behind it.
 */
async function expectDrawerRule(page: Page, width: number) {
  const found = await page.getByRole('dialog').evaluate((node) => {
    const bar = document.querySelector('[data-part="topbar"]')!;
    const reset = bar.querySelector('[data-control="reset"]')!;
    const box = reset.getBoundingClientRect();
    const drawer = node.getBoundingClientRect();
    return {
      top: drawer.top,
      bottom: drawer.bottom,
      barBottom: bar.getBoundingClientRect().bottom,
      windowBottom: innerHeight,
      scroll: getComputedStyle(node).overflowY,
      modal: node.getAttribute('aria-modal'),
      held: reset.closest('[inert]') !== null,
      hit: reset.contains(
        document.elementFromPoint(
          box.x + box.width / 2,
          box.y + box.height / 2,
        ),
      ),
    };
  });
  const label = `drawer ${JSON.stringify(found)}`;
  if (width < 1200) {
    expect(found.modal, label).toBe('true');
    expect(found.held, label).toBe(true);
    expect(found.hit, label).toBe(false);
    return;
  }
  expect(found.top, label).toBeGreaterThanOrEqual(found.barBottom);
  expect(found.bottom, label).toBeLessThanOrEqual(found.windowBottom);
  expect(found.scroll, label).toBe('auto');
  expect(found.modal, label).toBeNull();
  expect(found.held, label).toBe(false);
  expect(found.hit, label).toBe(true);
}

/** Every visible control outside the open drawer that is live, and that is hit. */
async function besideDrawer(page: Page) {
  return page.getByRole('dialog').evaluate((dialog) => {
    const name = (node: Element) =>
      node.getAttribute('data-control') ??
      node.getAttribute('data-action') ??
      (node.className || node.localName);
    const controls = [
      ...document.querySelectorAll(
        'button,summary,a[href],input,select,textarea,[tabindex]',
      ),
    ].filter((node) => !dialog.contains(node) && node.checkVisibility());
    return {
      live: controls.filter((node) => !node.closest('[inert]')).map(name),
      hit: controls
        .filter((node) => {
          const box = node.getBoundingClientRect();
          return node.contains(
            document.elementFromPoint(
              box.x + box.width / 2,
              box.y + box.height / 2,
            ),
          );
        })
        .map(name),
    };
  });
}

/** Where the focus is while the drawer is open: Reset, the drawer, or elsewhere. */
async function focusPlace(page: Page) {
  return page.evaluate(() => {
    const active = document.activeElement;
    if (active?.matches('[data-control="reset"]')) return 'reset';
    return document.querySelector('[role="dialog"]')?.contains(active)
      ? 'drawer'
      : (active?.localName ?? 'nothing');
  });
}

/** After Reset: no drawer and no answer, the opening again, the focus on Reset. */
async function expectStartedOver(page: Page) {
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.locator('[data-scene="opening"]')).toBeVisible();
  await expect(page.locator('[data-scene="area"]')).toHaveCount(0);
  await expect(page.locator('[data-context-family]')).toHaveCount(0);
  const reset = page.locator('[data-control="reset"]');
  await expect(reset).toBeFocused();
  await expect(reset).toBeInViewport({ ratio: 1 });
  await expect(page.locator('.topbar [inert]')).toHaveCount(0);
}

const SIZES = [
  [360, 640],
  [640, 360],
  [390, 844],
  [844, 390],
  [768, 1024],
  [1024, 768],
  [1366, 768],
  [1440, 900],
  [1920, 1080],
  [2560, 1440],
  [3440, 1440],
  [3840, 2160],
] as const;
const EVIDENCE = path.resolve('../.overnight/tmp/S3-T10-captures');
for (const [width, height] of SIZES)
  for (const lang of ['en', 'ar'] as const)
    for (const theme of ['dark', 'light'] as const) {
      test(`opening audit ${width}x${height} ${lang} ${theme}`, async ({
        page,
        mounted,
      }) => {
        await page.setViewportSize({ width, height });
        await page.goto(`${mounted.origin}/?lang=${lang}&theme=${theme}`);
        await waitForOpening(page);
        await page.evaluate(() => document.fonts.ready);
        await checkRestingOpening(page, width);
        if ([390, 768, 1440, 2560].includes(width))
          await checkOpeningType(page, width);
        const report = await openingReport(page);
        mkdirSync(EVIDENCE, { recursive: true });
        writeFileSync(
          path.join(
            EVIDENCE,
            `contrast-${width}x${height}-${lang}-${theme}.json`,
          ),
          JSON.stringify(report.contrast, null, 2) + '\n',
        );
        console.log(
          'attribution contrast ' +
            JSON.stringify(
              report.contrast.filter(
                (row) => row.selector === '.stage-credits',
              ),
            ),
        );
        await expect(page.locator('[data-scene="opening"] h1')).toBeVisible();
        await expect(
          page.locator('[data-action="guided-story"]'),
        ).toBeVisible();
        expect(await openingProblems(page)).toEqual([]);
        await page.screenshot({
          path: path.join(
            EVIDENCE,
            `opening-${width}x${height}-${lang}-${theme}.png`,
          ),
        });

        if (width === 390 || width === 1440) await keyboardOpening(page, lang);
        const language = page.locator('[data-action="language"]');
        await language.focus();
        expect(
          await language.evaluate(
            (node) => getComputedStyle(node).outlineStyle,
          ),
        ).not.toBe('none');
        mkdirSync(EVIDENCE, { recursive: true });
        const checkControl = async (control: typeof language) => {
          await expect(control).toBeVisible();
          await expect(control).toBeEnabled();
          await expect(control).toBeInViewport({ ratio: 1 });
          const box = await control.evaluate((node) => {
            const { x, y, width, height } = node.getBoundingClientRect();
            const hit = document.elementFromPoint(
              x + width / 2,
              y + height / 2,
            );
            return { width, height, reachable: node.contains(hit) };
          });
          expect(box.reachable, control.toString()).toBe(true);
          expect(box.width).toBeGreaterThanOrEqual(24);
          expect(box.height).toBeGreaterThanOrEqual(24);
        };
        await checkControl(
          page.locator('.public-opening input[type="search"]'),
        );
        await checkControl(language);

        await page.locator('[data-action="guided-story"]').click();
        await expect(page.locator('[data-scene="area"]')).toBeVisible();
        expect(await openingProblems(page)).toEqual([]);
        await page.screenshot({
          path: path.join(
            EVIDENCE,
            `area-${width}x${height}-${lang}-${theme}.png`,
          ),
        });
        const card = await reachAnswer(page, lang);
        if (width === 1440 || width === 3840)
          console.log(
            'story scroll',
            width,
            lang,
            theme,
            await card.evaluate((node) => {
              const brief = node.closest('.brief-column')!;
              const top = brief.getBoundingClientRect().top;
              return {
                scrollTop: brief.scrollTop,
                cardTop: node.getBoundingClientRect().top - top,
                above: [
                  ...brief.querySelectorAll(
                    '.guided-story,h1,[data-part$="-selected"],.story-selection,[data-action="story-next"],.context-tabs',
                  ),
                ]
                  .filter(
                    (el) =>
                      el.checkVisibility() &&
                      el.getBoundingClientRect().top < top,
                  )
                  .map(
                    (el) =>
                      el.getAttribute('data-part') ||
                      el.className ||
                      el.localName,
                  ),
              };
            }),
          );
        const creditStack = await page
          .locator('.stage-credits')
          .evaluate((node) => {
            const overlay = node
              .closest('.stage')!
              .querySelector('.area-overlay')!;
            return {
              credits: getComputedStyle(node).zIndex,
              overlay: getComputedStyle(overlay).zIndex,
            };
          });
        expect(Number(creditStack.credits)).toBeGreaterThan(
          Number(creditStack.overlay),
        );
        const caveat = card.locator(
          '[data-caveat="night_lights_not_activity"] bdi',
        );
        expect(
          await caveat.evaluate((node) => getComputedStyle(node).direction),
        ).toBe(lang === 'ar' ? 'rtl' : 'ltr');
        const chip = card.locator('[data-fact-chip="value"]');
        await chip.scrollIntoViewIfNeeded();
        expect(await openingProblems(page)).toEqual([]);
        await page.screenshot({
          path: path.join(
            EVIDENCE,
            `answer-${width}x${height}-${lang}-${theme}.png`,
          ),
        });
        for (const level of ['comparison', 'evidence']) {
          await card
            .locator(`[data-context-level="${level}"] > button`)
            .click();
          await card
            .locator(`[data-context-level="${level}"] > button`)
            .scrollIntoViewIfNeeded();
          expect(await openingProblems(page)).toEqual([]);
          await page.screenshot({
            path: path.join(
              EVIDENCE,
              `${level}-${width}x${height}-${lang}-${theme}.png`,
            ),
          });
        }
        await chip.click();
        const dialog = await settledDrawer(page);
        const drawer = await dialog.boundingBox();
        expect(drawer).not.toBeNull();
        if (width >= 1200)
          expect(
            lang === 'ar' ? drawer!.x : drawer!.x + drawer!.width,
          ).toBeCloseTo(lang === 'ar' ? 0 : width, 0);
        await expectDrawerRule(page, width);
        const pairs = await dialog.locator('.chain-pair').evaluateAll((nodes) =>
          nodes.map((node) => ({
            align: getComputedStyle(node).alignItems,
            value: getComputedStyle(node.querySelector('.chain-value')!)
              .textAlign,
          })),
        );
        expect(pairs.length).toBeGreaterThan(0);
        for (const pair of pairs)
          expect(pair).toEqual({ align: 'flow-start', value: 'start' });
        if (lang === 'ar') {
          await caveat.evaluate((node) => node.setAttribute('dir', 'ltr'));
          expect(await openingProblems(page)).toContain(
            'wrong-caveat-direction',
          );
          await caveat.evaluate((node) => node.removeAttribute('dir'));
        }
        expect(await openingProblems(page)).toEqual([]);
        await page.screenshot({
          path: path.join(
            EVIDENCE,
            `drawer-${width}x${height}-${lang}-${theme}.png`,
          ),
        });
        await page.keyboard.press('Escape');
        await expect(chip).toBeFocused();

        // The keyless opening above offers the offline place list. On a fresh
        // opening, exercise the address control with only its capability stubbed.
        await page.route(`${mounted.origin}/api/map-modes`, (route) =>
          route.fulfill({
            json: {
              open: { available: true, reason: null },
              satellite: { available: false, reason: 'no_address' },
              photoreal: { available: false, reason: 'no_key', meter: null },
            },
          }),
        );
        await page.goto(`${mounted.origin}/?lang=${lang}&theme=${theme}`);
        await waitForOpening(page);
        await page.evaluate(() => document.fonts.ready);
        const field = page.getByRole('searchbox');
        await checkControl(field);
        if (width === 390 || width === 1440) await tabOpening(page, lang);
        await checkControl(language);
        expect(await openingProblems(page)).toEqual([]);
        await field.click();
        await page.keyboard.type('INVENTED-Street');
        await expect(field).toHaveValue('INVENTED-Street');
        await page.keyboard.press('Escape');
        await expect(field).toHaveValue('');
        await expect(field).toBeFocused();
        await page.locator('[data-question="site"]').click();
        const toggle = page.locator(
          '.topbar .address-search > button[aria-expanded]',
        );
        await checkControl(toggle);
        await toggle.click();
        const input = page.locator(
          '.topbar .address-search input[type="search"]',
        );
        await expect(input).toBeVisible();
        await expect(input).toBeInViewport({ ratio: 1 });
        await expect(input).toBeFocused();
        await page.keyboard.type('INVENTED-Street');
        await expect(input).toHaveValue('INVENTED-Street');
        await page.keyboard.press('Escape');
        await expect(page.locator('.topbar .address-search form')).toBeHidden();
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await expect(toggle).toBeFocused();
        expect(await openingProblems(page)).toEqual([]);
      });
    }

// S3-T10: Reset beside the open source drawer on a laptop, in both scenes.
const LAPTOPS = [
  [1366, 768],
  [1440, 900],
] as const;
for (const [width, height] of LAPTOPS)
  for (const lang of ['en', 'ar'] as const)
    for (const theme of ['dark', 'light'] as const) {
      test(`Reset beside the open drawer ${width}x${height} ${lang} ${theme}`, async ({
        page,
        mounted,
      }) => {
        await page.setViewportSize({ width, height });
        const reset = page.locator('[data-control="reset"]');
        // A fresh page each time, then the answer and its source drawer.
        const openSources = async () => {
          await page.goto(`${mounted.origin}/?lang=${lang}&theme=${theme}`);
          await waitForOpening(page);
          await page.evaluate(() => document.fonts.ready);
          await page.locator('[data-action="guided-story"]').click();
          const card = await reachAnswer(page, lang);
          await card.locator('[data-fact-chip="value"]').click();
          return settledDrawer(page);
        };

        // By pointer: only Reset is live and hit, and a press starts over.
        await openSources();
        await expectDrawerRule(page, width);
        expect(await besideDrawer(page)).toEqual({
          live: ['reset'],
          hit: ['reset'],
        });
        await reset.click();
        await expectStartedOver(page);

        // By keyboard: backwards from Close to Reset and into the drawer,
        // forwards through the drawer to Reset and to Close again.
        const dialog = await openSources();
        const close = dialog.locator('.drawer-close');
        await expect(close).toBeFocused();
        await page.keyboard.press('Shift+Tab');
        await expect(reset).toBeFocused();
        expect(
          await reset.evaluate((node) => getComputedStyle(node).outlineStyle),
        ).not.toBe('none');
        await page.keyboard.press('Shift+Tab');
        expect(await focusPlace(page)).toBe('drawer');
        await page.keyboard.press('Tab');
        await expect(reset).toBeFocused();
        await page.keyboard.press('Tab');
        await expect(close).toBeFocused();
        const stops = await dialog
          .locator('a[href],button,summary,input,select,textarea,[tabindex]')
          .count();
        const walk: string[] = [];
        while (walk.at(-1) !== 'reset' && walk.length <= stops) {
          await page.keyboard.press('Tab');
          walk.push(await focusPlace(page));
        }
        expect(walk.at(-1), walk.join(' ')).toBe('reset');
        expect(
          walk.slice(0, -1).filter((place) => place !== 'drawer'),
          walk.join(' '),
        ).toEqual([]);
        await page.keyboard.press('Enter');
        await expectStartedOver(page);
      });
    }

for (const [width, height] of LAPTOPS)
  for (const lang of ['en', 'ar'] as const) {
    test(`Reset beside the open drawer of the opening ${width}x${height} ${lang}`, async ({
      page,
      mounted,
    }) => {
      await page.setViewportSize({ width, height });
      await page.goto(`${mounted.origin}/?lang=${lang}`);
      await waitForOpening(page);
      await page.evaluate(() => document.fonts.ready);
      // The keys open the mark's card and its sources: no pointer is needed
      // before the press on Reset that this case is about.
      await page.locator('[data-mark="health_centres"]').first().press('Enter');
      await page
        .locator('.opening-feature [data-action="source-chain"]')
        .press('Enter');
      await settledDrawer(page);
      // An open mark's card hides the Brief, so the page's scene mark is read.
      await expect(
        page.locator('.mounted-opening[data-opening-scene="opening"]'),
      ).toBeVisible();
      await expectDrawerRule(page, width);
      expect(await besideDrawer(page)).toEqual({
        live: ['reset'],
        hit: ['reset'],
      });
      await page.locator('[data-control="reset"]').click();
      await expectStartedOver(page);
    });
  }

test('overflow, numeral, origin, Arabic clipping and mirrored-map plants fail their own guards', async ({
  page,
  mounted,
}) => {
  await page.goto(mounted.origin + '/?lang=ar');
  await waitForOpening(page);
  expect(await openingProblems(page)).toEqual([]);
  const probe = await page.evaluateHandle(() => {
    const chip = document.createElement('button');
    chip.dataset.factChip = 'value';
    chip.textContent = '1';
    document.body.append(chip);
    return chip;
  });
  expect(await openingProblems(page)).toEqual([]);
  for (const digit of ['\u0661', '\u06f1']) {
    await probe.evaluate((node, digit) => {
      node.textContent = digit;
    }, digit);
    expect(await openingProblems(page)).toContain('chip-non-western-digit');
    await probe.evaluate((node, digit) => {
      node.textContent = '1';
      node.setAttribute('aria-label', digit);
    }, digit);
    expect(await openingProblems(page)).toContain('chip-non-western-name');
    await probe.evaluate((node) => node.removeAttribute('aria-label'));
    await probe.evaluate((node, digit) => {
      const label = document.createElement('span');
      label.hidden = true;
      label.id = 'chip-label';
      label.textContent = digit;
      node.after(label);
      node.setAttribute('aria-labelledby', label.id);
    }, digit);
    expect(await openingProblems(page)).toContain('chip-non-western-name');
    await probe.evaluate((node) => {
      document.getElementById('chip-label')!.remove();
      node.removeAttribute('aria-labelledby');
    });
    expect(await openingProblems(page)).toEqual([]);
  }
  await probe.evaluate((node) => node.remove());

  await page.evaluate(() => {
    const title = document.querySelector<HTMLElement>('.public-opening h1')!;
    title.textContent += ' 123 Synthetic';
    title.setAttribute('aria-label', 'INVENTED 123');
    title.style.width = '5000px';
    title.style.height = '4px';
    title.style.overflow = 'hidden';
    title.style.lineHeight = '1';
    const overflow = document.createElement('div');
    overflow.style.width = '5000px';
    overflow.style.height = '1px';
    document.body.append(overflow);
    document.querySelector('.stage')!.setAttribute('dir', 'rtl');
    document.querySelector('.shell')!.setAttribute('dir', 'ltr');
    const action = document.querySelector<HTMLElement>(
      '[data-action="guided-story"]',
    )!;
    action.style.cssText =
      `position:fixed;left:${innerWidth + 20}px;top:0;` +
      'min-width:0;min-height:0;width:4px;height:4px;padding:0;border:0';
  });
  const found = await openingProblems(page);
  for (const problem of [
    'page-overflow',
    'loose-numeral',
    'accessible-numeral',
    'origin-word',
    'clipped-copy',
    'arabic-type',
    'mirrored-map',
    'wrong-reading-direction',
    'opening-outside-viewport',
    'small-target',
    'control-overflow',
  ])
    expect(found).toContain(problem);
});

async function controlList(page: Page) {
  return restingControls(page).evaluateAll((nodes) =>
    nodes.map(
      (node) =>
        node.getAttribute('data-control') ??
        node.getAttribute('data-journey') ??
        node.getAttribute('data-action') ??
        node.textContent?.trim(),
    ),
  );
}

for (const theme of ['dark', 'light']) {
  test(`wall greyscale and reduced-motion opening preserve the same controls ${theme}`, async ({
    page,
    mounted,
  }) => {
    await page.setViewportSize({ width: 3840, height: 2160 });
    for (const lang of ['en', 'ar']) {
      const url = `${mounted.origin}/?lang=${lang}&theme=${theme}`;
      await page.emulateMedia({ reducedMotion: 'no-preference' });
      await page.goto(url);
      await waitForOpening(page);
      const controls = await controlList(page);
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await page.goto(url);
      await waitForOpening(page);
      await expect(page.locator('html')).toHaveAttribute(
        'data-motion',
        'reduced',
      );
      expect(await controlList(page), 'reduced controls').toEqual(controls);
      const before = await mapView(page);
      const running = () =>
        page.evaluate(
          () =>
            document
              .getAnimations()
              .filter((animation) => animation.playState === 'running').length,
        );
      expect(await running()).toBe(0);
      await page.addStyleTag({ content: 'html { filter: grayscale(1); }' });
      expect(await openingProblems(page)).toEqual([]);
      await page.screenshot({
        path: path.join(
          EVIDENCE,
          `wall-greyscale-${lang}${theme === 'dark' ? '' : '-light'}.png`,
        ),
      });
      expect(await running()).toBe(0);
      expect(await mapView(page)).toEqual(before);
    }
  });
}

test('a planted unreadable control fails the contrast audit', async ({
  page,
  mounted,
}) => {
  await page.goto(mounted.origin);
  await waitForOpening(page);
  await page.locator('[data-action="guided-story"]').evaluate((node) => {
    const button = node as HTMLElement;
    button.style.color = 'rgb(20,20,20)';
    button.style.backgroundColor = 'rgb(20,20,20)';
  });
  expect(await openingProblems(page)).toContain('contrast');
});

test('map attribution has its own measured plate and a transparent plant is refused', async ({
  page,
  mounted,
}) => {
  for (const theme of ['dark', 'light']) {
    await page.goto(mounted.origin + '/?theme=' + theme);
    await waitForOpening(page);
    const report = await openingReport(page);
    expect(report.problems).toEqual([]);
    const measured = report.contrast.filter(
      (row) => row.selector === '.stage-credits',
    );
    expect(measured).toHaveLength(1);
    console.log(
      'attribution contrast ' + theme + ' ' + JSON.stringify(measured),
    );
    expect(measured[0]!.ratio).toBeGreaterThanOrEqual(4.5);
    await page.locator('.stage-credits').evaluate((node) => {
      (node as HTMLElement).style.backgroundColor = 'transparent';
    });
    expect(await openingProblems(page)).toContain('attribution-plate');
  }
});

test('a planted control cover is rejected when it hides the usable map', async ({
  page,
  mounted,
}) => {
  await page.goto(mounted.origin);
  await waitForOpening(page);
  await page.evaluate(() => {
    const cover = document.createElement('div');
    cover.style.cssText =
      'position:absolute;inset:0;z-index:99;background:black';
    document.querySelector('.stage')!.append(cover);
  });
  expect(await openingProblems(page)).toContain('map-hidden-by-controls');
});
