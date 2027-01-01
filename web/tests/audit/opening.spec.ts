import { test, expect } from '../e2e/opening-fixture';
import {
  auditReport,
  openingProblems,
  openingReport,
  mapView,
  restingControls,
} from './opening-audit';
import path from 'node:path';
import { mkdirSync, writeFileSync } from 'node:fs';

import type { Locator, Page, Route } from '@playwright/test';
import type { LayerPayload } from '../../src/stage/layers/payload';
import fixture from '../fixtures/building-heights.json' with { type: 'json' };
import { plain } from '../fixtures/layers';
import { addressAnswer, building } from '../fixtures/address';
import { text } from '../../src/i18n';
import react from '@vitejs/plugin-react';
import { build } from 'vite';
import { ARABIC_LINE_HEIGHT_FLOOR } from './floors';
import { waitForOpening } from './opening-ready';
import { wheelMovesKey } from './wheel';

async function checkRestingOpening(page: Page, width: number) {
  expect(await page.locator('h1:visible').count(), 'opening headlines').toBe(1);
  expect(
    await openingProblems(page),
    'clear opening and uncovered basemap credit',
  ).toEqual([]);
  await expect(
    page.locator('[data-question="electricity_growth"]'),
  ).toBeVisible();
  await expect(
    page.locator(
      '[data-mark],.opening-feature,.opening-legend,.stage-credits [data-source],[data-action="sources"],[data-missing-layer]',
    ),
  ).toHaveCount(0);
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
  // Keep the size checks exact, including the larger decision and examples.
  const headline =
    width >= 2400
      ? 88
      : width >= 1800
        ? 74
        : width >= 1400
          ? 56
          : width >= 1200
            ? 48
            : width >= 768
              ? 30
              : 20;
  const example =
    width >= 2400 ? 24 : width >= 1800 ? 20 : width >= 1200 ? 18 : 14;
  const roles = {
    '.public-opening h1': headline,
    '.public-opening nav button,.opening-links button': example,
    '.public-opening p,.wordmark': 16,
    '.topbar button,.sheet-toggle,.public-opening button:not(nav button,.opening-links button),.map-control-panel > summary,.stage-credits bdi': 14,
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

async function keyboardTopics(page: Page) {
  const topics = page.locator('[data-topics]');
  const panel = page.locator('.opening-topics');
  await topics.press('Enter');
  const close = panel.locator('header button');
  await expect(close).toBeFocused();
  await expect(panel.locator('[data-group]')).toHaveCount(15);
  const report = await auditReport(page, {
    name: 'topics',
    critical: '.opening-topics header',
    clipped: '.opening-topics :is(h2,h3,h4,button)',
    contrast: '.opening-topics :is(h2,h3,h4,button)',
    controls: '.opening-topics button',
    groups: '.opening-topics',
  });
  expect(report.problems).toEqual([]);
  await page.keyboard.press('Tab');
  await expect(panel.locator('[data-topic]').first()).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(topics).toBeFocused();
  await topics.press('Space');
  await close.press('Enter');
  await expect(topics).toBeFocused();

  for (const [question, layer] of [
    ['electricity_growth', 'zone_electricity_growth'],
    ['health_centres', 'health_centres'],
    ['planned_rail', 'rail_plan'],
    ['land_prices', 'land_prices'],
    ['sale_prices', 'property_prices'],
    ['building_permits', 'construction_pipeline'],
    ['foreign_projects', 'fdi_projects'],
  ] as const) {
    await topics.press('Enter');
    await panel.locator(`[data-topic="${question}"]`).first().press('Enter');
    await expect(page.locator('.layer-chooser select')).toHaveValue(layer);
    await expect(page.locator('[data-part="guided"]')).toHaveCount(0);
    await page.locator('[data-control="reset"]').press('Enter');
  }
  await topics.press('Enter');
  const last = panel.getByRole('button').last();
  await expect(last).toHaveAttribute('data-action', 'guided-story');
  await last.press('Space');
  await expect(page.locator('[data-part="guided"]')).toHaveCount(1);
  await page.locator('[data-control="reset"]').press('Enter');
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
  await keyboardTopics(page);
  for (const key of ['Enter', 'Space']) {
    for (const guided of [false, true]) {
      await page
        .locator(
          guided
            ? '[data-action="guided-story"]'
            : '[data-question="electricity_growth"]',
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

/** The guided story's place and its area of one preset, up to the enabled Next. */
async function placeArea(page: Page, lang: string, preset = 'walk-a') {
  await page
    .locator('[data-picker="place"] input')
    .fill(lang === 'en' ? 'INVENTED-Garden' : 'حديقة مخترعة');
  await page.locator('[data-picker="place"] button[type="submit"]').click();
  await page.locator('[data-picker="place"] [data-candidate]').click();
  await page.locator(`[data-place-preset="${preset}"]`).click();
  await expect(page.locator('[data-action="story-next"]')).toBeEnabled();
}

/** The guided story from its place picker to the night-lights answer. */
async function reachAnswer(page: Page, lang: string, preset = 'walk-a') {
  await placeArea(page, lang, preset);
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
  await expect(
    page.locator(
      '[data-mark],.opening-feature,.opening-legend,.stage-credits [data-source],[data-action="sources"]',
    ),
  ).toHaveCount(0);
  await expect(page.getByRole('combobox')).toHaveValue('');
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
  [3413, 1440],
  [3440, 1440],
  [3840, 2160],
] as const;
const EVIDENCE = path.resolve('../.overnight/tmp/S3-T10-captures');

async function checkControl(control: Locator, minimum = 24) {
  await expect(control).toBeVisible();
  await expect(control).toBeEnabled();
  await expect(control).toBeInViewport({ ratio: 1 });
  const box = await control.evaluate((node) => {
    const { x, y, width, height } = node.getBoundingClientRect();
    const hit = document.elementFromPoint(x + width / 2, y + height / 2);
    return { width, height, reachable: node.contains(hit) };
  });
  expect(box.reachable, control.toString()).toBe(true);
  expect(box.width).toBeGreaterThanOrEqual(minimum);
  expect(box.height).toBeGreaterThanOrEqual(minimum);
}

async function disableOutsideMaps(
  page: Page,
  origin: string,
  reason: 'no_key' | 'no_address',
) {
  await page.route(`${origin}/api/map-modes`, (route) =>
    route.fulfill({
      json: {
        open: { available: true, reason: null },
        satellite: { available: false, reason },
        photoreal: { available: false, reason: 'no_key', meter: null },
      },
    }),
  );
}

for (const [width, height] of [
  [360, 640],
  [1920, 1080],
] as const)
  for (const lang of ['en', 'ar'] as const)
    test(`building numbers with both maps off ${width}x${height} ${lang}`, async ({
      page,
      mounted,
    }) => {
      await page.setViewportSize({ width, height });
      await disableOutsideMaps(page, mounted.origin, 'no_key');
      await page.goto(`${mounted.origin}/?lang=${lang}`);
      await waitForOpening(page);
      await page.evaluate(() => document.fonts.ready);
      const opening = page.locator('.public-opening');
      const toggle = opening.locator('.address-toggle');
      const checkWidth = async () =>
        expect(
          await page.evaluate(() =>
            [
              document.documentElement,
              ...document.querySelectorAll(
                '.brief-column,.public-opening,.address-search,.address-fields,.address-numbers',
              ),
            ].every((node) => node.scrollWidth <= node.clientWidth),
          ),
          'no horizontal scrolling',
        ).toBe(true);
      await expect(toggle).toHaveAccessibleName(
        text(lang, 'field.label.address'),
      );
      await expect(opening.locator('.search-hint')).toHaveText(
        text(lang, 'atlas.scope'),
      );
      await checkControl(toggle, 44);
      await checkWidth();
      await toggle.click();
      await expect(toggle).toHaveAttribute('aria-expanded', 'true');
      const fields = opening.locator('.address-numbers input');
      await expect(fields).toHaveCount(3);
      for (const field of await fields.all()) await checkControl(field, 44);
      await checkControl(opening.locator('.address-fields button'), 44);
      await checkWidth();
      await page.screenshot({
        path: path.join(EVIDENCE, `address-${width}x${height}-${lang}.png`),
      });
      const name = page.locator('.atlas-brand .wordmark');
      const display = page.locator('.topbar .display-toggle');
      await expect(name).toBeVisible();
      await checkControl(display, 44);
      await checkControl(page.locator('.topbar [data-control="language"]'), 44);
      await checkControl(page.locator('.topbar [data-control="reset"]'), 44);
      const word = (await name.boundingBox())!;
      const button = (await display.boundingBox())!;
      const gap =
        lang === 'ar'
          ? word.x - (button.x + button.width)
          : button.x - (word.x + word.width);
      expect(gap, 'site name clear of display').toBeGreaterThanOrEqual(0);

      const links = opening.locator('.opening-links > button');
      await expect(links).toHaveCount(3);
      for (const link of await links.all()) {
        await link.scrollIntoViewIfNeeded();
        await checkControl(link, 44);
      }

      if (width === 360) {
        // A map button can cover the lower edge and still miss the centre.
        const camera = (await page.locator('.opening-camera').boundingBox())!;
        const row = (await links.last().boundingBox())!;
        expect(row.y + row.height, 'links above map tools').toBeLessThanOrEqual(
          camera.y,
        );
      } else {
        await settled(page, 1440, 900);
        await checkWidth();
        await toggle.click();
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await checkWidth();
      }
    });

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
            lang === 'en' ? drawer!.x : drawer!.x + drawer!.width,
            'Drawer stays on the reading side of the map',
          ).toBeCloseTo(lang === 'en' ? 0 : width, 0);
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

        // Also exercise the offline lookup when a tile address is absent.
        await disableOutsideMaps(page, mounted.origin, 'no_address');
        await page.goto(`${mounted.origin}/?lang=${lang}&theme=${theme}`);
        await waitForOpening(page);
        await page.evaluate(() => document.fonts.ready);
        const field = page.getByRole('combobox');
        await checkControl(field);
        if (width === 390 || width === 1440) await tabOpening(page, lang);
        await checkControl(language);
        const address = page.locator('.public-opening .address-toggle');
        const numbers = page.locator('.public-opening .address-numbers input');
        const result = page.locator('.public-opening [data-option="address"]');
        const target = building('only', { longitude: 51.45, latitude: 25.25 });
        await page.route(
          `${mounted.origin}/api/address-search/structured`,
          (route) => route.fulfill({ json: addressAnswer('found', [target]) }),
        );
        if (width === 640 && height === 360) {
          await test.step('landscape address by touch', async () => {
            expect(await address.isVisible(), 'address entry').toBe(true);
            await checkControl(address, 44);
            expect(await openingProblems(page), 'before tap').toEqual([]);
            const credit = page.locator('.stage-credits');
            const checkCredit = async () => {
              const bottom = await credit.evaluate(
                (node) => node.getBoundingClientRect().bottom,
              );
              expect(bottom, 'open credit').toBeLessThanOrEqual(height);
              await expect(credit).toBeInViewport({ ratio: 1 });
            };

            await address.tap();
            await expect(address).toHaveAttribute('aria-expanded', 'true');
            await checkControl(address, 44);
            for (const [index, value] of ['07', '045', '0012'].entries()) {
              const input = numbers.nth(index);
              if (index) await input.tap();
              await expect(input).toBeFocused();
              await checkControl(input, 44);
              await page.keyboard.type(value);
              await checkCredit();
            }
            const submit = page.locator('.address-fields button');
            await checkControl(submit, 44);
            await submit.tap();
            await expect(result).toHaveText('07 045 0012');
            await checkCredit();
            await result.scrollIntoViewIfNeeded();
            await checkControl(result, 44);
            await checkCredit();
            await address.scrollIntoViewIfNeeded();
            await checkControl(address, 44);
            await address.tap();
            await expect(address).toHaveAttribute('aria-expanded', 'false');
            await expect(result).toHaveCount(0);
            expect(await openingProblems(page), 'after close').toEqual([]);
          });
        }
        expect(await openingProblems(page)).toEqual([]);
        await field.click();
        await page.keyboard.type('INVENTED-Street');
        await expect(field).toHaveValue('INVENTED-Street');
        await page.keyboard.press('Escape');
        await expect(field).toHaveValue('');
        await expect(field).toBeFocused();
        await page.keyboard.press('Tab');
        await expect(address).toBeFocused();
        await page.keyboard.press('Enter');
        await expect(numbers).toHaveCount(3);
        const row = await numbers.evaluateAll((inputs) =>
          inputs.map((input) => {
            const { x, y, width, height } = input.getBoundingClientRect();
            return { x, y, width, height };
          }),
        );
        for (const [index, box] of row.entries()) {
          expect(box.width).toBeGreaterThanOrEqual(44);
          expect(box.height).toBeGreaterThanOrEqual(44);
          expect(box.y).toBe(row[0]!.y);
          if (index) expect(box.x > row[index - 1]!.x).toBe(lang === 'en');
          if (index) await page.keyboard.press('Tab');
          await expect(numbers.nth(index)).toBeFocused();
          await page.keyboard.type(['07', '045', '0012'][index]!);
        }
        await page.keyboard.press('Enter');
        await expect(result).toHaveText('07 045 0012');
        await page.keyboard.press('Tab');
        await expect(page.locator('.address-fields button')).toBeFocused();
        await page.keyboard.press('Tab');
        await expect(result).toBeFocused();
        await page.keyboard.press('Enter');
        await page.keyboard.press('Escape');
        await expect(address).toBeFocused();
        await expect(result).toHaveCount(0);
        await page.locator('[data-question="electricity_growth"]').click();
        const answerTitle = page.locator(
          '[data-question="electricity_growth"] [data-part="answer-title"]',
        );
        await expect(answerTitle).toBeInViewport({ ratio: 1 });
        const display = page.locator('.topbar .display-toggle');
        await checkControl(display);
        await display.press('Enter');
        await expect(display).toHaveAttribute('aria-expanded', 'true');
        const toggle = page.locator(
          '.topbar .address-search > button[aria-expanded]',
        );
        await checkControl(toggle);
        await toggle.click();
        const input = page
          .locator('.topbar .address-search input[inputmode="numeric"]')
          .first();
        await expect(input).toBeVisible();
        await expect(input).toBeInViewport({ ratio: 1 });
        await expect(input).toBeFocused();
        await page.keyboard.type('INVENTED-Street');
        await expect(input).toHaveValue('');
        await page.keyboard.type('07');
        await expect(input).toHaveValue('07');
        await page.keyboard.press('Escape');
        await expect(page.locator('.topbar .address-search form')).toBeHidden();
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await expect(toggle).toBeFocused();
        await expect(display).toHaveAttribute('aria-expanded', 'true');
        await page.keyboard.press('Escape');
        await expect(display).toBeFocused();
        await expect(display).toHaveAttribute('aria-expanded', 'false');
        await expect(toggle).toBeHidden();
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

async function openCentreFromKeyboard(page: Page) {
  const field = page.getByRole('combobox');
  await field.fill('INVENTED-Aster');
  await field.press('Enter');
  await field.press('ArrowDown');
  await expect(page.locator('[data-local-hit]')).toHaveAttribute(
    'aria-selected',
    'true',
  );
  await page.locator('[data-mark="health_centres"]').press('Enter');
  await expect(page.locator('[data-mark="health_centres"]')).toHaveCount(1);
  await page
    .locator('.opening-feature [data-action="source-chain"]')
    .press('Enter');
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
      await openCentreFromKeyboard(page);
      await settledDrawer(page);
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

/** The page's answer on the area page, by the guided story. */
async function openAnswer(page: Page, origin: string, lang: string) {
  await page.goto(`${origin}/?lang=${lang}`);
  await waitForOpening(page);
  await page.evaluate(() => document.fonts.ready);
  await page.locator('[data-action="guided-story"]').click();
  return reachAnswer(page, lang);
}

/** The lower edges of the bar and of Reset, and what is hit just inside Reset's. */
async function lowerEdges(page: Page) {
  return page.locator('[data-control="reset"]').evaluate((reset) => {
    const box = reset.getBoundingClientRect();
    return {
      barBottom: reset.closest('[data-part="topbar"]')!.getBoundingClientRect()
        .bottom,
      resetBottom: box.bottom,
      drawerTop: document
        .querySelector('[role="dialog"]')!
        .getBoundingClientRect().top,
      hitAtLowerEdge: reset.contains(
        document.elementFromPoint(box.x + box.width / 2, box.bottom - 1),
      ),
    };
  });
}

/** Two frames: the style, the layout and the size observers have run. */
async function settledLayout(page: Page) {
  await page.evaluate(
    () =>
      new Promise((done) =>
        requestAnimationFrame(() => requestAnimationFrame(done)),
      ),
  );
}

// S3-T10: a bar taller than its least height. The style is the test's own:
// it narrows Reset until its words break into more lines, under the open
// drawer, so the drawer has to follow the bar's new lower edge.
const TALLER_BAR =
  '.topbar [data-control="reset"]{inline-size:2.75rem;white-space:normal}';
for (const scene of ['area', 'opening'] as const)
  for (const lang of ['en', 'ar'] as const) {
    test(`the open drawer follows a bar made taller by a label in more lines ${scene} 1366x768 ${lang}`, async ({
      page,
      mounted,
    }) => {
      await page.setViewportSize({ width: 1366, height: 768 });
      if (scene === 'area') {
        const card = await openAnswer(page, mounted.origin, lang);
        await card.locator('[data-fact-chip="value"]').click();
      } else {
        await page.goto(`${mounted.origin}/?lang=${lang}`);
        await waitForOpening(page);
        await page.evaluate(() => document.fonts.ready);
        await openCentreFromKeyboard(page);
      }
      await settledDrawer(page);
      await expect(
        page.locator(`.mounted-opening[data-opening-scene="${scene}"]`),
      ).toBeVisible();
      await expectDrawerRule(page, 1366);
      const least = await lowerEdges(page);
      await page.addStyleTag({ content: TALLER_BAR });
      await settledLayout(page);
      const taller = await lowerEdges(page);
      const label = `least ${JSON.stringify(least)} taller ${JSON.stringify(taller)}`;
      // The test's own bar: lower by more than the gap under the floating bar.
      expect(taller.barBottom - least.barBottom, label).toBeGreaterThan(16);
      expect(taller.resetBottom, label).toBeGreaterThan(least.resetBottom);
      await expectDrawerRule(page, 1366);
      expect(taller.drawerTop, label).toBeGreaterThanOrEqual(taller.barBottom);
      expect(taller.hitAtLowerEdge, label).toBe(true);
      expect(await besideDrawer(page)).toEqual({
        live: ['reset'],
        hit: ['reset'],
      });
      await page.locator('[data-control="reset"]').click();
      await expectStartedOver(page);
    });
  }

// S3-T10: display scaling and zoom give a window a width between two whole
// numbers. The test browser rounds its own window to whole pixels, so the
// page is shown in a frame that is then zoomed to 1.25: a frame of 1199.2 px
// is 1499 pixels of the window wide and keeps its fraction, as one of
// 1599.2 px does. The pointer needs whole pixels, so the answer is reached
// before the zoom, and the keys and the page's own scripts act after it.
const ZOOM = 1.25;
test.describe('a window between two whole widths', () => {
  /** The mounted page's answer in a frame resized to that width, and the frame. */
  async function framedAnswer(
    page: Page,
    origin: string,
    lang: string,
    [width, height]: readonly [number, number],
  ) {
    await page.setViewportSize({
      width: Math.ceil(width * ZOOM) + 1,
      height: Math.ceil(height * ZOOM),
    });
    await page.route(`${origin}/SYN-frame.html`, (route) =>
      route.fulfill({
        contentType: 'text/html',
        body:
          '<!doctype html><body style="margin:0">' +
          `<iframe src="/?lang=${lang}" style="display:block;border:0;` +
          `width:${Math.ceil(width)}px;height:${height}px"></iframe>`,
      }),
    );
    await page.goto(`${origin}/SYN-frame.html`);
    const holder = page.locator('iframe');
    const frame = await (await holder.elementHandle())!.contentFrame();
    // The helpers use only what a frame has too: locators, roles and scripts.
    const view = frame as unknown as Page;
    await waitForOpening(view);
    await view.evaluate(() => document.fonts.ready);
    await view.locator('[data-action="guided-story"]').click();
    const card = await reachAnswer(view, lang);
    await holder.evaluate(
      (node, [zoom, width]) => {
        (node as HTMLElement).style.setProperty('zoom', String(zoom));
        (node as HTMLElement).style.setProperty('width', `${width}px`);
      },
      [ZOOM, width] as const,
    );
    await settledLayout(view);
    return { view, chip: card.locator('[data-fact-chip="value"]') };
  }

  /** Whether neither the rule up to that width nor the rule from the next holds. */
  const between = (view: Page, below: number) =>
    view.evaluate(
      (below) =>
        !matchMedia(`(max-width: ${below}px)`).matches &&
        !matchMedia(`(min-width: ${below + 1}px)`).matches,
      below,
    );

  for (const lang of ['en', 'ar'] as const) {
    test(`between 1199 and 1200 px the open drawer is the modal sheet ${lang}`, async ({
      page,
      mounted,
    }) => {
      const { view, chip } = await framedAnswer(
        page,
        mounted.origin,
        lang,
        [1199.2, 768],
      );
      expect(await between(view, 1199), 'a width between 1199 and 1200').toBe(
        true,
      );
      await chip.press('Enter');
      await settledDrawer(view);
      await expectDrawerRule(view, 1199);
      expect((await besideDrawer(view)).live).toEqual([]);
    });

    test(`between 1599 and 1600 px the laptop text sizes hold and the open drawer leaves Reset free ${lang}`, async ({
      page,
      mounted,
    }) => {
      const { view, chip } = await framedAnswer(
        page,
        mounted.origin,
        lang,
        [1599.2, 900],
      );
      expect(await between(view, 1599), 'a width between 1599 and 1600').toBe(
        true,
      );
      expect(
        await view
          .locator('[data-control="reset"]')
          .evaluate((node) => getComputedStyle(node).fontSize),
      ).toBe(lang === 'ar' ? '16px' : '14px');
      await chip.press('Enter');
      await settledDrawer(view);
      await expectDrawerRule(view, 1599);
      const edges = await lowerEdges(view);
      expect(edges.hitAtLowerEdge, JSON.stringify(edges)).toBe(true);
      expect(await besideDrawer(view)).toEqual({
        live: ['reset'],
        hit: ['reset'],
      });
    });
  }
});

/** The invented strip fixture as one script, built once for the file. */
let stripFixture: Promise<string> | undefined;
function builtStripFixture(): Promise<string> {
  stripFixture ??= build({
    configFile: false,
    logLevel: 'error',
    plugins: [react()],
    build: {
      write: false,
      rollupOptions: {
        input: path.resolve('tests/audit/credit-strip-entry.tsx'),
        output: { format: 'iife', inlineDynamicImports: true },
      },
    },
  }).then((built) => {
    const chunk = [built]
      .flat()
      .flatMap((part) => ('output' in part ? part.output : []))
      .find((part) => part.type === 'chunk');
    if (!chunk || chunk.type !== 'chunk')
      throw new Error('fixture: no strip script');
    return chunk.code;
  });
  return stripFixture;
}

/** The credit strip against the map area, and each of its lines. */
function stripReport(strip: Element) {
  const map = (
    strip.closest('dialog') ?? strip.closest('.stage')!
  ).getBoundingClientRect();
  const box = strip.getBoundingClientRect();
  const within = (inner: DOMRect) =>
    inner.top >= map.top &&
    inner.bottom <= map.bottom &&
    inner.left >= map.left &&
    inner.right <= map.right;
  const range = document.createRange();
  /** Every run of text of the line is drawn, in the map area and uncovered. */
  const inView = (line: Element) => {
    const walker = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (!node.textContent?.trim()) continue;
      if (
        !node.parentElement!.checkVisibility({
          opacityProperty: true,
          visibilityProperty: true,
        })
      )
        return false;
      range.selectNodeContents(node);
      const runs = [...range.getClientRects()].filter((run) => run.width > 0);
      if (runs.length === 0) return false;
      for (const run of runs)
        if (
          !within(run) ||
          !line.contains(
            document.elementFromPoint(
              (run.left + run.right) / 2,
              run.top + run.height / 2,
            ),
          )
        )
          return false;
    }
    return true;
  };
  const plain = (chip: Element) => {
    const style = getComputedStyle(chip);
    return (
      style.display === 'inline' &&
      style.minBlockSize === '0px' &&
      style.paddingBlockStart === '0px' &&
      style.borderBlockStartWidth === '0px'
    );
  };
  const lines = strip.matches('dialog')
    ? [...strip.querySelectorAll('p')]
    : [...strip.children];
  return {
    strip: box.height,
    map: map.height,
    inside: within(box),
    scrolls:
      strip.scrollHeight > strip.clientHeight + 1 ||
      strip.scrollWidth > strip.clientWidth + 1,
    boxed: [...strip.querySelectorAll('.chip')].filter((chip) => !plain(chip))
      .length,
    blocks: lines.filter((line) => getComputedStyle(line).display !== 'inline')
      .length,
    lines: lines.map((line) => ({
      name:
        line.getAttribute('data-credit') ??
        line.getAttribute('data-height-credit-refused') ??
        'basemap',
      words: (line.textContent ?? '').trim(),
      link: line.querySelector('a')?.getAttribute('href') ?? null,
      inView: inView(line),
    })),
  };
}

// S3-T10: the longest list of credits that the credit components can draw,
// behind the control of the short strip of the area page: the map's own
// credit, every footprint notice and both fallback heights, the second with
// its link. The lines come from the invented fixture
// web/tests/audit/credit-strip-entry.tsx.
const LONGEST_STRIP = [
  'basemap',
  'footprints-ovt',
  'footprints-licence',
  'footprints-osm',
  'footprint:Google Open Buildings',
  'footprint:Instituto Geográfico Nacional (España)',
  'footprint:Microsoft ML Buildings',
  'footprint:USGS Lidar',
  'bldg_3dglobfp',
  'bldg_wsf3d',
];
for (const [width, height] of LAPTOPS)
  for (const lang of ['en', 'ar'] as const)
    for (const theme of ['dark', 'light'] as const) {
      test(`the short credit strip is low and its list holds the longest set ${width}x${height} ${lang} ${theme}`, async ({
        page,
        mounted,
      }) => {
        const script = await builtStripFixture();
        await page.route(`${mounted.origin}/SYN-credit-strip.js`, (route) =>
          route.fulfill({ contentType: 'text/javascript', body: script }),
        );
        const strip = await areaPage(
          page,
          mounted.origin,
          width,
          height,
          lang,
          0,
          `&theme=${theme}`,
        );
        await page.addScriptTag({ url: '/SYN-credit-strip.js' });
        const { trigger } = await creditControls(page, strip, lang);
        const low = await strip.evaluate(stripReport);
        const size = `${width}x${height} ${lang} ${theme}`;
        console.log(
          'short credit strip',
          size,
          JSON.stringify({ strip: low.strip, map: low.map }),
        );
        expect(low.inside, size).toBe(true);
        expect(low.scrolls, size).toBe(false);
        expect(low.strip, size).toBeLessThanOrEqual(low.map / 4);
        await trigger.click();
        const list = page.getByRole('dialog', {
          name: text(lang, 'mapModes.credits'),
        });
        await expect(list).toBeInViewport({ ratio: 1 });
        // The map's own credit stays; the fixture's lines follow it.
        await list.evaluate((node, lang) => {
          for (const line of [...node.querySelectorAll('p')].slice(1))
            line.remove();
          const lines = (
            window as unknown as {
              inventedCreditLines: (language: string) => string;
            }
          ).inventedCreditLines(lang);
          node.insertAdjacentHTML('beforeend', lines);
        }, lang);
        await expect(list, 'with the longest set').toBeInViewport({ ratio: 1 });
        const form = await list.evaluate(stripReport);
        const label = `${size} ${JSON.stringify(form)}`;
        expect(
          form.lines.map((line) => line.name),
          label,
        ).toEqual(LONGEST_STRIP);
        expect(form.lines.at(-1)!.link, label).toBe(
          'https://wsf3d-landing.invalid/',
        );
        expect(form.boxed, label).toBe(0);
        expect(
          await list.evaluate((node) => node.scrollWidth <= node.clientWidth),
          label,
        ).toBe(true);
        for (const [index, line] of (await list.locator('p').all()).entries()) {
          await line.scrollIntoViewIfNeeded();
          const read = (await list.evaluate(stripReport)).lines[index]!;
          expect(read.words, `${read.name} ${size}`).not.toBe('');
          expect(read.inView, `${read.name} ${size}`).toBe(true);
        }
      });
    }

// The mounted fixture carries both fallback credits, including the WSF link.
/** Degrees that the invented buildings of the area page span, and their middle. */
const RAISED_SPAN = 0.004;
const RAISED_MIDDLE = 0.005 + RAISED_SPAN / 2;

async function areaPage(
  page: Page,
  origin: string,
  width: number,
  height: number,
  lang: 'en' | 'ar',
  inView = 0,
  query = '',
) {
  const body = structuredClone(fixture);
  body.buildings[0]!.height_source = '3dglobfp';
  // Invented buildings inside the area view: over the cap the note says so.
  // They stand close enough to be in view together from zoom 14 on, where
  // buildings are raised and the note has its sentences on shadows.
  const side = Math.ceil(Math.sqrt(inView));
  for (let index = 0; index < inView; index++) {
    const x = 0.005 + (RAISED_SPAN * (index % side)) / side;
    const y = 0.005 + (RAISED_SPAN * Math.floor(index / side)) / side;
    const d = 0.00002;
    body.buildings.push({
      building_key: 'SYN-B-' + (1000 + index),
      footprint: [
        [
          [x, y],
          [x + d, y],
          [x + d, y + d],
          [x, y + d],
          [x, y],
        ],
      ],
      height_m: '12.00',
      height_source: 'recorded',
    });
  }
  body.footprint_datasets = [
    'OpenStreetMap',
    'unconfirmed',
    ...LONGEST_STRIP.filter((id) => id.startsWith('footprint:')).map((id) =>
      id.slice('footprint:'.length),
    ),
  ];
  await page.setViewportSize({ width, height });
  await page.route(origin + '/api/building-heights', (route) =>
    route.fulfill({ json: body }),
  );
  await page.goto(origin + '/?lang=' + lang + query);
  await waitForOpening(page);
  await page.locator('[data-action="guided-story"]').click();
  await expect(page.locator('[data-scene="area"]')).toBeVisible();
  await expect(page.locator('.buildings-legend')).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  return page.locator('.stage:has(+ .drawing-disclosure) > .stage-credits');
}

async function areaCredits(
  page: Page,
  origin: string,
  width: number,
  height: number,
  lang: 'en' | 'ar',
) {
  const strip = await areaPage(page, origin, width, height, lang);
  const form = await strip.evaluate(stripReport);
  const size = { width, height, lang, strip: form.strip, map: form.map };
  console.log('area credits', JSON.stringify(size));
  expect(form.inside, JSON.stringify(size)).toBe(true);
  expect(form.strip, JSON.stringify(size)).toBeLessThanOrEqual(form.map / 4);
  return strip;
}

async function centreHit(target: Locator) {
  await expect(target).toBeVisible();
  await expect(target).toBeInViewport({ ratio: 1 });
  const result = await target.evaluate((node) => {
    const { x, y, width, height } = node.getBoundingClientRect();
    const hit = document.elementFromPoint(x + width / 2, y + height / 2);
    return {
      width,
      height,
      hit: node.contains(hit),
      cover: hit?.outerHTML.slice(0, 150),
    };
  });
  expect(result.hit, target + ' ' + JSON.stringify(result)).toBe(true);
  return result;
}

async function creditControls(page: Page, strip: Locator, lang: 'en' | 'ar') {
  const base = strip.locator(':scope > p');
  expect(await base.count()).toBe(1);
  await expect(base.locator('bdi').first()).toHaveText(
    text(lang, 'stage.attribution'),
  );
  await centreHit(base.locator('bdi').first());
  const licence =
    lang === 'en'
      ? 'Map data: Open Database License (ODbL)'
      : 'بيانات الخريطة: رخصة قاعدة البيانات المفتوحة (ODbL)';
  await centreHit(base.getByText(licence, { exact: true }));
  const trigger = strip.getByRole('button', {
    name: text(lang, 'mapModes.credits'),
  });
  const { width, height } = await centreHit(trigger);
  expect(Math.min(width, height)).toBeGreaterThanOrEqual(44);
  const draw = page.locator('.drawing-disclosure > summary');
  await centreHit(draw);
  return { trigger, draw };
}

// The plain strip can share a line. With notices the button also needs room.
async function checkPhoneCredits(
  page: Page,
  lang: 'en' | 'ar',
  notices: boolean,
  scene: string,
) {
  const strip = page.locator('.stage-credits[data-compact]');
  const label = strip.locator(':scope > p > span');
  const size = lang === 'ar' ? '16px' : '14px';
  const current = text(lang, 'stage.mapDataLicence');
  const main =
    lang === 'ar'
      ? 'بيانات الخريطة: رخصة قاعدة البيانات المفتوحة (ODbL)'
      : 'Map data: Open Database License (ODbL)';
  const update =
    lang === 'ar'
      ? 'بيانات الخريطة: ترخيص قاعدة البيانات المفتوحة (ODbL)'
      : 'Map data: the Open Database License (ODbL)';
  const longer = update + (lang === 'ar' ? ' الإلكتروني' : ' acknowledgements');
  await expect(page.locator('.stage-host canvas')).toBeVisible();
  if (['answer', 'comparison', 'evidence'].includes(scene)) {
    const sentence = page.locator('[data-part="context-area"]');
    await expect(sentence).toHaveText(text(lang, 'story.widerArea'));
    expect(await sentence.evaluate(sentenceBoxes)).toMatchObject({
      whole: true,
      onTop: ALL_ON_TOP,
    });
  }
  await expect(strip.locator(':scope > p > bdi')).toHaveCSS(
    'font-size',
    '14px',
  );
  await expect(label).toHaveText(current);
  // Leave the mounted text in place for the next scene.
  const variants = [main, update, longer].filter((words) => words !== current);
  for (const words of [...variants, current]) {
    const overflow = await label.evaluate((node, value) => {
      node.textContent = ' ' + value;
      return getComputedStyle(node).textOverflow;
    }, words);
    const context = scene + ' ' + words;
    expect.soft(await openingProblems(page), context).toEqual([]);
    const form = await strip.evaluate(stripReport);
    expect(form.inside, context).toBe(true);
    expect(form.scrolls, context).toBe(false);
    expect(overflow, context).not.toBe('ellipsis');
    await expect(label).toHaveCSS('font-size', size);
    expect(form.lines[0], context).toMatchObject({
      words: text(lang, 'stage.attribution') + ' ' + words,
      inView: true,
    });
    if (notices) {
      expect(form.lines[1], context).toMatchObject({
        words: text(lang, 'mapModes.credits'),
        inView: true,
      });
      const button = strip.locator(':scope > button');
      await expect(button).toHaveCSS('font-size', size);
      const { width, height } = await centreHit(button);
      expect(Math.min(width, height)).toBeGreaterThanOrEqual(44);
    } else {
      expect.soft(form.strip, context).toBeLessThanOrEqual(form.map / 4);
    }
    await centreHit(page.locator('.sheet-toggle'));
    await centreHit(page.locator('.drawing-disclosure > summary'));
  }
}

for (const [width, height, lang, options] of [
  [360, 640, 'ar', [false, true]],
  [360, 640, 'en', [false, true]],
  [640, 360, 'ar', [true]],
  [640, 360, 'en', [true]],
  [360, 641, 'en', [true]],
  [320, 640, 'ar', [false, true]],
] as const)
  for (const theme of ['dark', 'light'] as const)
    for (const notices of options) {
      const name =
        width === 360 && height === 640
          ? 'phone map credits'
          : `free map middle ${width}x${height}`;
      test(`${name} ${lang} ${theme} notices=${notices}`, async ({
        page,
        mounted,
      }) => {
        const query = `&theme=${theme}`;
        if (notices)
          await areaPage(page, mounted.origin, width, height, lang, 0, query);
        else {
          await page.setViewportSize({ width, height });
          await page.goto(`${mounted.origin}/?lang=${lang}${query}`);
          await waitForOpening(page);
          await page.locator('[data-action="guided-story"]').click();
          await expect(page.locator('[data-scene="area"]')).toBeVisible();
        }
        await checkPhoneCredits(page, lang, notices, 'area');
        const card = await reachAnswer(page, lang);
        await checkPhoneCredits(page, lang, notices, 'answer');
        for (const level of ['comparison', 'evidence']) {
          await card
            .locator(`[data-context-level="${level}"] > button`)
            .click();
          await checkPhoneCredits(page, lang, notices, level);
        }
      });
    }

const TIGHT_MAPS = [
  [360, 640],
  [360, 641],
  [320, 640],
  [640, 360],
  [844, 390],
] as const;

/** Report the first printed line cut by the key, including a hidden next row. */
function cutKeyLine(key: Element) {
  const box = key.getBoundingClientRect();
  const walker = document.createTreeWalker(key, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  while (walker.nextNode()) {
    const run = walker.currentNode;
    if (!run.textContent?.trim()) continue;
    range.selectNodeContents(run);
    for (const line of range.getClientRects()) {
      if (
        line.width &&
        (line.top < box.top ||
          line.bottom > box.bottom ||
          line.left < box.left ||
          line.right > box.right)
      )
        return {
          text: run.textContent,
          line: line.toJSON(),
          key: box.toJSON(),
        };
    }
  }
  return null;
}

async function wholeTools(controls: Locator) {
  const cuts = await controls.evaluateAll((buttons) => {
    const issues = [];
    for (const node of buttons) {
      const b = node.getBoundingClientRect();
      const panel = node.closest('.stage-panels')!.getBoundingClientRect();
      const hit = document.elementFromPoint(
        b.x + b.width / 2,
        b.y + b.height / 2,
      );
      if (
        Math.min(b.width, b.height) < 44 ||
        node.matches(':disabled') ||
        b.top < panel.top ||
        b.bottom > panel.bottom ||
        b.left < panel.left ||
        b.right > panel.right ||
        !node.contains(hit)
      )
        issues.push({
          tool: node.getAttribute('data-camera') ?? node.getAttribute('title'),
          box: b.toJSON(),
          panel: panel.toJSON(),
        });
    }
    return issues;
  });
  expect(cuts, 'whole, reachable map tools').toEqual([]);
}

async function openShortKey(page: Page, key: Locator, lang: 'en' | 'ar') {
  const trigger = page.getByRole('button', {
    name: text(lang, 'opening.legend'),
    exact: true,
  });
  if (!(await trigger.isVisible())) {
    expect(
      await key.evaluate(cutKeyLine),
      'key without a disclosure',
    ).toBeNull();
    return null;
  }
  const target = await centreHit(trigger);
  expect(Math.min(target.width, target.height)).toBeGreaterThanOrEqual(44);
  await trigger.tap();
  await centreHit(key.locator('strong'));
  return trigger;
}

const phoneMarks = [
  'zoning',
  'property_prices',
  'construction_pipeline',
] as const;

async function checkPhoneMark(
  page: Page,
  layer: (typeof phoneMarks)[number],
  lang: 'en' | 'ar',
) {
  const label = text(lang, 'opening.legend');
  const trigger = page.getByRole('button', { name: label, exact: true });
  const key = page.locator(`.mark-legend[data-layer="${layer}"]`);
  const visible = await trigger.isVisible();
  console.log('Key', layer, lang, page.viewportSize(), {
    button: visible,
    inline: await key.isVisible(),
  });
  expect.soft(visible, layer).toBe(true);
  if (!visible) return;
  await checkControl(trigger, 44);
  await trigger.tap();
  const dialog = page.getByRole('dialog', { name: label });
  await expect(dialog).toBeVisible();
  await expect(key.locator('strong')).toHaveText(
    text(lang, `layers.name.${layer}`),
  );
  await centreHit(key.locator('strong'));
  const sample = key.locator('svg rect');
  await centreHit(key.locator('svg'));
  await expect(sample).toHaveAttribute('stroke', 'var(--eii-map-boundary)');
  await expect(key.locator('[data-class], [data-swatch]')).toHaveCount(0);
  if (layer === 'zoning') {
    await expect(sample).toHaveAttribute('fill', 'none');
    const source = key.locator('[data-legend="source"]');
    await expect(source.locator('bdi').first()).not.toBeEmpty();
    await centreHit(source);
  } else {
    await expect(sample).toHaveAttribute('fill', 'var(--eii-map-boundary)');
    const words = key.getByText(text(lang, `layers.key.${layer}`), {
      exact: true,
    });
    await centreHit(words);
  }
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
  await trigger.press('Enter');
  await dialog.getByRole('button', { name: text(lang, 'drawer.close') }).tap();
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
}

for (const [width, height] of [
  [360, 640],
  [390, 844],
] as const)
  for (const lang of ['en', 'ar'] as const)
    test(`phone layer key ${width}x${height} ${lang}`, async ({
      page,
      mounted,
    }) => {
      await page.setViewportSize({ width, height });
      await page.goto(`${mounted.origin}/?lang=${lang}`);
      for (const layer of phoneMarks) {
        await waitForOpening(page);
        await page.locator('[data-action="atlas-layers"]').click();
        await page.locator(`[data-open-layer="${layer}"]`).click();
        await expect(
          page.locator(`[data-credit="${layer}"]`).first(),
        ).toBeAttached();
        await expect(
          page.locator('.stage[data-state="ready"]:not([data-layer-loading])'),
        ).toBeVisible();
        await settledLayout(page);
        await checkPhoneMark(page, layer, lang);
        await page.locator('[data-control="reset"]').click();
      }
      // Zoning has outlines only. Check actual bands on a classed zone map.
      await waitForOpening(page);
      await page.locator('[data-action="guided-story"]').click();
      const scale = page.locator('.active-legend');
      await expect(scale).toBeAttached();
      // A tall map has its own scrolling scale. The short one opens a dialog.
      const inline = await scale.isVisible();
      if (!inline) await openShortKey(page, scale, lang);
      const bands = scale.locator('li[data-class]');
      await expect(bands).toHaveCount(5);
      for (const band of await bands.all()) {
        if (inline) await scrollKeyTo(scale, band);
        const swatch = band.locator('[data-swatch]');
        await expect(swatch).toBeVisible();
        await expect(swatch).not.toHaveCSS(
          'background-color',
          'rgba(0, 0, 0, 0)',
        );
        await expect(swatch).toHaveAttribute('title', /\S/);
        await expect(band.locator('[data-band-label]')).not.toBeEmpty();
        const chip = band.locator('button[data-fact-id]');
        await expect(chip.locator('.chip-unit')).not.toBeEmpty();
        await expect(chip).toBeEnabled();
      }
    });

for (const lang of ['ar', 'en'] as const) {
  test(`short map key shows whole lines or opens in one press ${lang}`, async ({
    page,
    mounted,
  }) => {
    await areaPage(page, mounted.origin, 360, 640, lang);
    const key = page.locator('.active-legend');
    await expect(key).toBeAttached();
    const check = async () => {
      const trigger = await openShortKey(page, key, lang);
      await centreHit(key.locator('[data-legend="direction"]'));
      await centreHit(key.locator('[data-fact-chip="reference"]'));
      if (trigger) {
        await page.keyboard.press('Escape');
        await expect(trigger).toBeFocused();
        await trigger.press('Enter');
        const bands = key.locator('li [data-fact-chip="compact"]');
        await expect(bands).toHaveCount(5);
        await centreHit(bands.first().locator('.chip-unit'));
        await bands.last().focus();
        await centreHit(bands.last());
        await bands.last().press('Enter');
        const drawer = page.locator('.drawer');
        await expect(drawer).toHaveAttribute(
          'data-fact-id',
          (await bands.last().getAttribute('data-fact-id'))!,
        );
        expect(
          await drawer.evaluate((node) =>
            node.contains(document.activeElement),
          ),
          'the source takes focus from the key',
        ).toBe(true);
        await page.keyboard.press('Escape');
        await expect(bands.last()).toBeFocused();
        await page.keyboard.press('Escape');
        await expect(trigger).toBeFocused();
      }
    };
    await check();
    await reachAnswer(page, lang);
    for (const [width, height] of TIGHT_MAPS) {
      await settled(page, width, height);
      await check();
    }
  });

  test(`short map tools stay whole and reachable ${lang}`, async ({
    page,
    mounted,
  }) => {
    await areaPage(page, mounted.origin, 360, 640, lang);
    await reachAnswer(page, lang);
    const panels = page.locator('.stage-panels');
    const camera = panels.locator(':scope > .camera-controls');
    const buttons = camera.locator('[data-camera]');
    const menu = panels.locator('.map-control-panel > summary');
    await expect(buttons).toHaveCount(5);
    for (const [width, height] of TIGHT_MAPS) {
      await settled(page, width, height);
      await wholeTools(panels.locator(':scope > details > summary'));
      const folded = !(await camera.isVisible());
      if (folded) {
        await expect(menu).toHaveAccessibleName(text(lang, 'map.controls'));
        await menu.tap();
      }
      await wholeTools(buttons);
      if (folded) {
        const compass = panels.locator('.map-directions button');
        await expect(compass).toHaveCount(4);
        await wholeTools(compass);
        await menu.press('Enter');
        await expect(camera).toBeHidden();
      }
    }
  });
}

/** Count the whole visible map, including the controls and credit strip. */
function drawingGrid(overlay: Element) {
  const map = overlay.closest('.stage')!.getBoundingClientRect();
  const boxes: Record<string, number> = {};
  const free = [];
  let total = 0;
  // Sample inside the spacing scale as well as on the boxes it separates.
  const step = 8;
  for (let y = map.top + step / 2; y < map.bottom; y += step) {
    for (let x = map.left + step / 2; x < map.right; x += step) {
      const hit = document.elementFromPoint(x, y);
      total++;
      if (hit === overlay) free.push({ x, y });
      else {
        const box =
          hit?.closest('.stage > *, .drawing-disclosure')?.className ?? 'other';
        boxes[box] = (boxes[box] ?? 0) + 1;
      }
    }
  }
  // A touch needs clearance from nearby controls, not just a free pixel.
  const interior = free.filter(
    ({ x, y }) =>
      x >= map.left + 24 &&
      x <= map.right - 24 &&
      y >= map.top + 24 &&
      [-step, step].every(
        (d) =>
          document.elementFromPoint(x + d, y) === overlay &&
          document.elementFromPoint(x, y + d) === overlay,
      ),
  );
  const lower = interior.filter((p) => p.y >= map.top + map.height * 0.65);
  for (const first of lower) {
    const second = interior.find(
      (p) => p.y <= first.y - 100 && Math.abs(p.x - first.x) >= 100,
    );
    if (second)
      return { total, free: free.length, boxes, corners: [first, second] };
  }
  return { total, free: free.length, boxes, corners: [] };
}

function expectMountedLines(lines: { name: string; link: string | null }[]) {
  expect(lines.map((line) => line.name)).toEqual(LONGEST_STRIP);
  expect(lines.at(-1)?.link).toBe('https://settlement.invalid/SYN/edition');
}

async function readDialog(page: Page, trigger: Locator, lang: 'en' | 'ar') {
  await trigger.click();
  const dialog = page.getByRole('dialog', {
    name: text(lang, 'mapModes.credits'),
  });
  await expect(dialog).toBeInViewport({ ratio: 1 });
  expect(await dialog.evaluate((node) => node.matches(':modal'))).toBe(true);
  expect(
    await dialog.evaluate((node) => node.scrollWidth <= node.clientWidth),
  ).toBe(true);
  expectMountedLines((await dialog.evaluate(stripReport)).lines);
  for (const [index, line] of (await dialog.locator('p').all()).entries()) {
    await line.scrollIntoViewIfNeeded();
    const report = await dialog.evaluate(stripReport);
    const current = report.lines[index]!;
    expect(current.words).not.toBe('');
    expect(current.inView, current.name).toBe(true);
  }
  await dialog
    .getByRole('button', { name: text(lang, 'drawer.close') })
    .click();
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
}

for (const lang of ['en', 'ar'] as const) {
  test(`narrow area credits grow with the extra word ${lang}`, async ({
    page,
    mounted,
  }) => {
    // At this width the extra word needs another line beside the button.
    await areaPage(page, mounted.origin, 320, 640, lang);
    await checkPhoneCredits(page, lang, true, 'narrow area');
  });

  test(`area credits 390x844 leave room to draw ${lang}`, async ({
    page,
    mounted,
  }) => {
    const strip = await areaCredits(page, mounted.origin, 390, 844, lang);
    const { trigger, draw } = await creditControls(page, strip, lang);
    await trigger.focus();
    await page.keyboard.press('Shift+Tab');
    await page.keyboard.press('Tab');
    await expect(trigger).toBeFocused();
    expect(
      await trigger.evaluate((node) => getComputedStyle(node).outlineStyle),
    ).not.toBe('none');
    await centreHit(page.locator('[data-words="heights-estimates"]'));
    await centreHit(
      page
        .locator('.active-legend [data-fact-chip="compact"] .chip-num')
        .first(),
    );
    await draw.click();
    await page.locator('.drawing-disclosure [data-tool="polygon"]').click();
    const overlay = page.locator('.area-overlay.is-live');
    const grid = await overlay.evaluate(drawingGrid);
    console.log('drawing grid', lang, JSON.stringify(grid));
    expect(grid.free / grid.total).toBeGreaterThanOrEqual(0.25);
    expect(grid.corners).toHaveLength(2);
    const knobs = overlay.locator('[data-part="knob"]');
    for (const [index, point] of grid.corners.entries()) {
      await page.touchscreen.tap(point.x, point.y);
      await expect(knobs).toHaveCount(index + 1);
      if (index === 0) {
        const position = await knobs.first().getAttribute('style');
        await readDialog(page, trigger, lang);
        await expect(knobs).toHaveCount(1);
        expect(await knobs.first().getAttribute('style')).toBe(position);
      }
    }
    await trigger.click();
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toBeHidden();
    await expect(trigger).toBeFocused();
    await expect(knobs).toHaveCount(2);
  });
}

test('area credits 320x740 fit the narrow dialog', async ({
  page,
  mounted,
}) => {
  const strip = await areaCredits(page, mounted.origin, 320, 740, 'en');
  const { trigger } = await creditControls(page, strip, 'en');
  await readDialog(page, trigger, 'en');
});

test('area credits 844x390 keep both controls reachable', async ({
  page,
  mounted,
}) => {
  const strip = await areaCredits(page, mounted.origin, 844, 390, 'en');
  await creditControls(page, strip, 'en');
});

// The area view keeps the short strip on every window: on this wide one too
// the whole list of credits is read behind its control, line by line.
test('area credits 768x1024 show the short strip and the whole list behind its control', async ({
  page,
  mounted,
}) => {
  const strip = await areaCredits(page, mounted.origin, 768, 1024, 'en');
  expect((await strip.evaluate(stripReport)).scrolls).toBe(false);
  const { trigger } = await creditControls(page, strip, 'en');
  await readDialog(page, trigger, 'en');
});

test('area credits 1440x900 keep Arabic licence and author in reading order', async ({
  page,
  mounted,
}) => {
  const strip = await areaCredits(page, mounted.origin, 1440, 900, 'ar');
  // The credit is a line of the list behind the control on every window.
  await strip
    .getByRole('button', { name: text('ar', 'mapModes.credits') })
    .click();
  const credit = strip.locator('[data-credit="bldg_3dglobfp"]');
  await credit.scrollIntoViewIfNeeded();
  for (const [label, number] of [
    ['CC BY', '4.0'],
    ['Che et al.', '2024'],
  ] as const) {
    const word = await credit.getByText(label, { exact: true }).boundingBox();
    const chip = await credit.getByText(number, { exact: true }).boundingBox();
    expect(word!.x, label).toBeLessThan(chip!.x);
  }
});

// S3-T10: on a small window the note on building heights stands in the key
// (FE-52, FE-143, DES-207). Invented buildings over the shadow cap bring
// every sentence the page has.
const OVER_THE_CAP = 2116;
const NOTE_SENTENCES = [
  ['heights-estimates', 'shadow-estimated', 'shadow-limited'],
  ['heights-estimates', 'shadow-off'],
];

/** The note of the area page, once it has every sentence. */
async function fullNote(page: Page) {
  const note = page.locator('.buildings-legend');
  const sentences = note.locator(':scope > p[data-words]');
  // Decision 0225: below zoom 14 the buildings are flat and the note keeps
  // one sentence; the sentences on shadows come where the buildings are raised.
  await expect(sentences).toHaveCount(1);
  await page.evaluate((middle) => {
    const { eiiMap } = globalThis as unknown as {
      eiiMap: { jumpTo(view: { center: number[]; zoom: number }): void };
    };
    eiiMap.jumpTo({ center: [middle, middle], zoom: 14 });
  }, RAISED_MIDDLE);
  await expect(sentences.nth(1)).toBeVisible();
  const words = await sentences.evaluateAll((nodes) =>
    nodes.map((node) => node.getAttribute('data-words')),
  );
  expect(NOTE_SENTENCES).toContainEqual(words);
  const more = note.locator(':scope > details[data-part="more-evidence"]');
  return { note, sentences, words, more };
}

/** The key and the note of the area page, once the note has every sentence. */
async function keyAndNote(
  page: Page,
  origin: string,
  width: number,
  height: number,
  lang: 'en' | 'ar',
) {
  await areaPage(page, origin, width, height, lang, OVER_THE_CAP);
  const key = page.locator('.stage > .active-legend');
  await expect(key).toBeVisible();
  return { key, ...(await fullNote(page)) };
}

/**
 * The boxes of the map, the key, the note, the drawing tools, each map panel
 * and the credit strip, and every pair that meets. A note inside the key is
 * the key's own content and counts as far as the key shows it; a panel
 * counts as far as its column shows it.
 */
function areaBoxes(stage: Element) {
  type Box = { left: number; top: number; right: number; bottom: number };
  const box = (node: Element): Box => node.getBoundingClientRect();
  const shared = (a: Box, b: Box): Box => ({
    left: Math.max(a.left, b.left),
    top: Math.max(a.top, b.top),
    right: Math.min(a.right, b.right),
    bottom: Math.min(a.bottom, b.bottom),
  });
  const area = (a: Box) =>
    a.right - a.left > 0.5 && a.bottom - a.top > 0.5 ? a : null;
  const key = stage.querySelector(':scope > .active-legend');
  const note = stage.querySelector('.buildings-legend')!;
  const inKey = !!key?.contains(note);
  const parts = [...note.children].map(box).filter(area);
  const boxes: Record<string, Box> = {};
  if (key) boxes.key = box(key);
  boxes.note = inKey
    ? shared(box(key!), {
        left: Math.min(...parts.map((part) => part.left)),
        top: Math.min(...parts.map((part) => part.top)),
        right: Math.max(...parts.map((part) => part.right)),
        bottom: Math.max(...parts.map((part) => part.bottom)),
      })
    : box(note);
  boxes.tools = box(document.querySelector('.drawing-disclosure')!);
  const column = stage.querySelector(':scope > .stage-panels');
  for (const [index, panel] of [...(column?.children ?? [])].entries())
    boxes['panel ' + index] = shared(box(panel), box(column!));
  boxes.strip = box(stage.querySelector(':scope > .stage-credits')!);
  const names = Object.keys(boxes).filter((name) => area(boxes[name]!));
  const meets = [];
  for (const [index, first] of names.entries())
    for (const second of names.slice(index + 1))
      if (
        !(inKey && first === 'key' && second === 'note') &&
        area(shared(boxes[first]!, boxes[second]!))
      )
        meets.push(first + '|' + second);
  boxes.map = box(stage);
  return {
    inKey,
    meets,
    boxes: Object.fromEntries(
      Object.entries(boxes).map(([name, { left, top, right, bottom }]) => [
        name,
        [left, top, right - left, bottom - top].map(Math.round).join(' '),
      ]),
    ),
  };
}

/**
 * Bring a part whole into view by scrolling the key's box alone, from its
 * start and no further than the part needs; the answer is that distance.
 */
async function scrollKeyTo(key: Locator, target: Locator) {
  const found = await key.evaluate(
    (box, part) => {
      box.scrollTop = 0;
      const start = box.getBoundingClientRect().top + box.clientTop;
      const below = part!.getBoundingClientRect().bottom - start;
      box.scrollTop = Math.max(0, Math.ceil(below - box.clientHeight));
      const { top, bottom } = part!.getBoundingClientRect();
      return {
        scrolled: box.scrollTop,
        whole: top >= start && bottom <= start + box.clientHeight,
      };
    },
    await target.elementHandle(),
  );
  expect(found.whole, target + ' ' + JSON.stringify(found)).toBe(true);
  return found.scrolled;
}

/** The part is on top at its centre and at both ends of its first line. */
async function readable(key: Locator, target: Locator) {
  const scrolled = await scrollKeyTo(key, target);
  await centreHit(target);
  const ends = await target.evaluate((node) => {
    const range = document.createRange();
    range.selectNodeContents(node);
    const line = range.getClientRects()[0]!;
    return [line.left + 2, line.right - 2].map((x) => {
      const hit = document.elementFromPoint(x, line.top + line.height / 2);
      return node.contains(hit) ? '' : (hit?.outerHTML.slice(0, 150) ?? '-');
    });
  });
  expect(ends, String(target)).toEqual(['', '']);
  return scrolled;
}

for (const lang of ['en', 'ar'] as const) {
  test(`phone permits key with an unpublished figure and heights ${lang}`, async ({
    page,
    mounted,
  }) => {
    await areaPage(page, mounted.origin, 390, 844, lang);
    await page.route(
      mounted.origin + '/api/layers/construction_pipeline**',
      async (route) => {
        const response = await route.fetch();
        const body = (await response.json()) as { payload: LayerPayload };
        const layer = body.payload.layers[0]!;
        // One neighbouring outline has no count for the fixture's month.
        const id = 'missing-municipality:SYN-east';
        layer.not_ranked = [
          {
            feature_id: id,
            reason_key: 'missing_input',
            name_segments: [plain('Invented East')],
            geometry: {
              type: 'Polygon',
              coordinates: [
                [
                  [3, 0],
                  [4, 0],
                  [4, 1],
                  [3, 1],
                  [3, 0],
                ],
              ],
            },
          },
        ];
        layer.boundaries![id] = {
          ...layer.boundaries![layer.features[0]!.feature_id]!,
          name_ar: [plain('الشرق الافتراضي')],
        };
        await route.fulfill({ response, json: body });
      },
    );
    await page
      .locator('.layer-chooser select')
      .selectOption('construction_pipeline');
    const legend = '.mark-legend[data-layer="construction_pipeline"]';
    const missing = legend + ' [data-excluded="missing_input"]';
    const heights = legend + ' [data-words="heights-estimates"]';
    const key = page.locator(legend);
    const line = page.locator(missing);
    const note = page.locator(heights);
    await expect(line).toHaveText(
      text(lang, 'layers.permits.unpublishedDetail'),
    );
    await expect(note).toBeVisible();
    await readable(key, line);
    const report = await auditReport(page, {
      name: 'permits',
      critical: missing,
      clipped: missing,
      contrast: missing,
      controls: '.drawing-disclosure > summary',
      inside: [[missing, legend]],
      apart: [[missing, heights]],
    });
    expect(report.problems).toEqual([]);
    await readable(key, note);
    await settled(page, 360, 640);
    await openShortKey(page, key, lang);
    await centreHit(line);
    await centreHit(note);
  });
}

/** No two boxes meet, and each class value and sentence can be read. */
async function apartAndReadable(
  page: Page,
  { key, sentences, words }: Awaited<ReturnType<typeof keyAndNote>>,
  label: string,
) {
  const found = await page.locator('.stage').evaluate(areaBoxes);
  console.log('key and note', label, JSON.stringify(found));
  expect(found.meets, label + ' ' + JSON.stringify(found.boxes)).toEqual([]);
  await wheelMovesKey(page, key);
  const values = key.locator('li [data-fact-chip="compact"] .chip-num');
  await expect(key.locator('li')).toHaveCount(5);
  await expect(values).toHaveCount(5);
  for (const value of await values.all()) await readable(key, value);
  await expect(sentences).toHaveCount(words.length);
  const scrolled: Record<string, number> = {};
  for (const [index, sentence] of (await sentences.all()).entries())
    scrolled[words[index]!] = await readable(key, sentence);
  console.log('key scrolled', label, JSON.stringify(scrolled));
}

for (const [width, height, lang] of [
  [390, 844, 'en'],
  [390, 844, 'ar'],
  [320, 740, 'ar'],
  [844, 390, 'en'],
  // Wide and low is a small window too: no width condition reaches it.
  [1280, 480, 'en'],
] as const) {
  test(`area credits ${width}x${height} keep the key with its note apart from every box ${lang}`, async ({
    page,
    mounted,
  }) => {
    const view = await keyAndNote(page, mounted.origin, width, height, lang);
    const label = `${width}x${height} ${lang}`;
    await apartAndReadable(page, view, label + ' closed');
    const summary = view.more.locator(':scope > summary');
    await scrollKeyTo(view.key, summary);
    const target = await centreHit(summary);
    expect(target.height).toBeGreaterThanOrEqual(44);
    await summary.click();
    await expect(view.more).toHaveAttribute('open', '');
    await apartAndReadable(page, view, label + ' open');
    expect(
      await view.key.evaluate((node) => node.scrollWidth <= node.clientWidth),
    ).toBe(true);
    const chips = view.more.locator('[data-fact-chip]');
    await expect(chips).not.toHaveCount(0);
    for (const part of await view.more
      .locator('[data-fact-chip], p[data-reason]')
      .all()) {
      await scrollKeyTo(view.key, part);
      await centreHit(part);
    }
    await scrollKeyTo(view.key, chips.first());
    await chips.first().click();
    await expect(await settledDrawer(page)).toHaveAttribute(
      'data-fact-id',
      (await chips.first().getAttribute('data-fact-id'))!,
    );
  });
}

// Before the answer of the key's layer the page has no key: the note stands
// on its own, covers nothing, and is the key's last part once the key comes.
for (const [width, height, lang] of [
  [390, 844, 'ar'],
  [320, 740, 'ar'],
  [844, 390, 'en'],
] as const) {
  test(`area credits ${width}x${height} keep the note on its own apart from every box until the key comes ${lang}`, async ({
    page,
    mounted,
  }) => {
    const layer = mounted.origin + '/api/layers/zone_electricity_growth**';
    const held: Route[] = [];
    await page.route(layer, (route) => void held.push(route));
    await areaPage(page, mounted.origin, width, height, lang, OVER_THE_CAP);
    const { note, sentences, words } = await fullNote(page);
    const key = page.locator('.stage > .active-legend');
    await expect(key).toHaveCount(0);
    await expect(note).toHaveCount(1);
    const label = `${width}x${height} ${lang}`;
    const alone = await page.locator('.stage').evaluate(areaBoxes);
    console.log('note alone', label, JSON.stringify(alone));
    expect(alone.meets, label + ' ' + JSON.stringify(alone.boxes)).toEqual([]);
    const scrolled: Record<string, number> = {};
    for (const [index, sentence] of (await sentences.all()).entries())
      scrolled[words[index]!] = await readable(note, sentence);
    console.log('note scrolled', label, JSON.stringify(scrolled));
    await page.unroute(layer);
    for (const route of held) await route.continue();
    await expect(key).toBeVisible();
    await expect(note).toHaveCount(1);
    const joined = await page.locator('.stage').evaluate(areaBoxes);
    expect(joined.inKey, label).toBe(true);
    expect(joined.meets, label + ' ' + JSON.stringify(joined.boxes)).toEqual(
      [],
    );
  });
}

for (const lang of ['en', 'ar'] as const) {
  test(`area credits 390x844 leave room to draw beside the full key with the tools open ${lang}`, async ({
    page,
    mounted,
  }) => {
    const { key } = await keyAndNote(page, mounted.origin, 390, 844, lang);
    await expect(key.locator('li')).toHaveCount(5);
    await expect(
      key.locator('li [data-fact-chip="compact"] .chip-num'),
    ).toHaveCount(5);
    const tools = page.locator('.drawing-disclosure');
    const draw = tools.locator(':scope > summary');
    await draw.click();
    await tools.locator('[data-tool="polygon"]').click();
    await draw.click();
    await expect(tools).toHaveAttribute('open', '');
    const overlay = page.locator('.area-overlay.is-live');
    const grid = await overlay.evaluate(drawingGrid);
    const found = await page.locator('.stage').evaluate(areaBoxes);
    console.log('full key grid', lang, JSON.stringify({ grid, found }));
    expect(grid.free / grid.total).toBeGreaterThanOrEqual(0.25);
    expect(grid.corners).toHaveLength(2);
    const map = (await page.locator('.stage').boundingBox())!;
    expect(grid.corners[0]!.y).toBeGreaterThan(map.y + map.height * 0.6);
    expect(
      Math.hypot(
        grid.corners[0]!.x - grid.corners[1]!.x,
        grid.corners[0]!.y - grid.corners[1]!.y,
      ),
    ).toBeGreaterThanOrEqual(100);
    expect(found.meets, JSON.stringify(found.boxes)).toEqual([]);
    const knobs = overlay.locator('[data-part="knob"]');
    for (const [index, point] of grid.corners.entries()) {
      await page.touchscreen.tap(point.x, point.y);
      await expect(knobs).toHaveCount(index + 1);
    }
  });
}

// Invented class limits as long as those of the real night lights layer.
const LONG_LIMITS = [0, 0.8636, 3.2742, 28.3047, 6185.9981];
const LONG_FIGURES = ['0', '0.8636', '3.2742', '28.3047', '6,185.9981'];

/** Each figure of the key that leaves its box, meets another or breaks. */
function keyFaults(key: Element) {
  type Box = { left: number; top: number; right: number; bottom: number };
  const box = (node: Element): Box => node.getBoundingClientRect();
  const drawn = (node: Element) => {
    const range = document.createRange();
    range.selectNodeContents(node);
    return range;
  };
  const inside = (a: Box, b: Box) =>
    a.left >= b.left - 0.5 &&
    a.right <= b.right + 0.5 &&
    a.top >= b.top - 0.5 &&
    a.bottom <= b.bottom + 0.5;
  const rows = (range: Range) =>
    new Set([...range.getClientRects()].map((line) => Math.round(line.top)))
      .size;
  const faults: string[] = [];
  const chips = [...key.querySelectorAll('li')].map((entry, index) => {
    const chip = entry.querySelector('[data-fact-chip="compact"]')!;
    const figure = drawn(chip.querySelector('.chip-num')!);
    const unit = chip.querySelector('.chip-unit')!;
    if (!inside(figure.getBoundingClientRect(), box(chip)))
      faults.push('figure out of box ' + index);
    if (rows(figure) !== 1) faults.push('figure broken ' + index);
    if (!inside(drawn(unit).getBoundingClientRect(), box(chip)))
      faults.push('unit out of box ' + index);
    if (!inside(box(chip), box(entry)))
      faults.push('box out of entry ' + index);
    const walker = document.createTreeWalker(unit, NodeFilter.SHOW_TEXT);
    while (walker.nextNode())
      for (const word of walker.currentNode.textContent!.matchAll(/\S+/g)) {
        const range = document.createRange();
        range.setStart(walker.currentNode, word.index);
        range.setEnd(walker.currentNode, word.index + word[0].length);
        if (rows(range) !== 1)
          faults.push('word broken ' + index + ' ' + word[0]);
      }
    return box(chip);
  });
  for (const [index, first] of chips.entries())
    for (const [step, second] of chips.slice(index + 1).entries()) {
      const pair = index + '|' + (index + 1 + step);
      if (
        first.left < second.right - 0.5 &&
        second.left < first.right - 0.5 &&
        first.top < second.bottom - 0.5 &&
        second.top < first.bottom - 0.5
      )
        faults.push('boxes meet ' + pair);
      // DES-68: low to high from left to right, then the next row.
      if (second.left < first.right - 0.5 && second.top < first.bottom - 0.5)
        faults.push('order ' + pair);
    }
  if (key.scrollWidth > key.clientWidth) faults.push('key wider than its box');
  const own = box(key);
  if (!inside(own, box(key.closest('.stage')!))) faults.push('key off the map');
  return {
    faults,
    key: [own.right - own.left, own.bottom - own.top].map(Math.round).join(' '),
  };
}

for (const lang of ['en', 'ar'] as const) {
  test(`area key keeps each long figure whole inside its own box ${lang}`, async ({
    page,
    mounted,
  }) => {
    await page.route(
      mounted.origin + '/api/layers/zone_electricity_growth**',
      async (route) => {
        const response = await route.fetch();
        const body = (await response.json()) as {
          facts: { fact_id: string; value: number; unit: string }[];
          payload: {
            layers: { class_breaks: { breaks: { fact_id: string }[] }[] }[];
          };
        };
        const breaks = body.payload.layers[0]!.class_breaks[0]!.breaks;
        for (const [index, { fact_id }] of breaks.entries()) {
          const fact = body.facts.find((row) => row.fact_id === fact_id)!;
          fact.value = LONG_LIMITS[index]!;
          fact.unit = 'radiance_nw_cm2_sr';
        }
        await route.fulfill({ response, json: body });
      },
    );
    await areaPage(page, mounted.origin, 1440, 900, lang);
    const key = page.locator('.stage > .active-legend');
    const figures = key.locator('li [data-fact-chip="compact"] .chip-num');
    await expect(figures).toHaveText(LONG_FIGURES);
    const found: Record<string, string[]> = {};
    for (const [width, height] of [
      [1440, 900],
      [1024, 768],
      [768, 1024],
      [390, 844],
      [320, 740],
    ] as const) {
      await page.setViewportSize({ width, height });
      await expect(
        page.locator(
          width < 768 ? '.stage[data-small]' : '.stage:not([data-small])',
        ),
      ).toHaveCount(1);
      const size = `${width}x${height}`;
      const report = await key.evaluate(keyFaults);
      console.log('long key', lang, size, JSON.stringify(report));
      found[size] = report.faults;
    }
    expect(found).toEqual({
      '1440x900': [],
      '1024x768': [],
      '768x1024': [],
      '390x844': [],
      '320x740': [],
    });
    // DES-71: the figure of a legend takes the label size of section 5.1.
    await expect(figures.first()).toHaveCSS('font-size', '14px');
  });
}

for (const [width, height] of [
  [1440, 900],
  [768, 1024],
] as const) {
  test(`area credits ${width}x${height} keep the note in its own corner, apart from the key`, async ({
    page,
    mounted,
  }) => {
    for (const lang of ['en', 'ar'] as const) {
      const { note } = await keyAndNote(
        page,
        mounted.origin,
        width,
        height,
        lang,
      );
      const found = await page.locator('.stage').evaluate(areaBoxes);
      const label = `${width}x${height} ${lang}`;
      console.log('key and note', label, JSON.stringify(found));
      expect(found.meets, label).not.toContain('key|note');
      expect(found.inKey, label).toBe(false);
      // Its own corner: the end edge of the map and the row above the strip.
      const corner = await note.evaluate((node) => {
        const stage = node.parentElement!;
        const own = node.getBoundingClientRect();
        const map = stage.getBoundingClientRect();
        const strip = stage
          .querySelector(':scope > .stage-credits')!
          .getBoundingClientRect();
        return {
          parent: stage.className,
          position: getComputedStyle(node).position,
          end: Math.round(
            getComputedStyle(node).direction === 'rtl'
              ? own.left - map.left
              : map.right - own.right,
          ),
          above: Math.round(strip.top - own.bottom),
        };
      });
      expect(corner, label).toEqual({
        parent: 'stage',
        position: 'absolute',
        end: 16,
        above: 24,
      });
      await page.unroute(mounted.origin + '/api/building-heights');
    }
  });
}

test('overflow, numeral, origin, Arabic clipping and mirrored-map plants fail their own guards', async ({
  page,
  mounted,
}) => {
  await page.goto(mounted.origin + '/?lang=ar');
  await waitForOpening(page);
  expect(await openingProblems(page)).toEqual([]);
  const example = page.locator('button[data-question="electricity_growth"]');
  const shift = await example.evaluate((node) => {
    const previous = node.style.translate;
    node.style.translate = '200vw';
    return previous;
  });
  expect(await openingProblems(page)).toContain('opening-outside-viewport');
  await example.evaluate((node, prior) => {
    node.style.translate = prior;
  }, shift);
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

// S3-T10, four faults of the answer page (decision 0224 for the last): the
// figure of the answer stays whole, the sentence on the dashed line can be
// read, and a map layer never takes the chosen area away. One block.
const ANSWER_SIZES = [
  [1440, 900],
  [1024, 768],
  [390, 844],
  [320, 740],
] as const;
// Invented figures: the length of the one seen cut, and the longest form of
// the card's own column (document 03: radiance decimal(14,4)) with a sign.
const SEEN_LENGTH = '433.8278';
const LONGEST_FORM = '\u22121,234,567,890.1234';

async function settled(page: Page, width: number, height: number) {
  await page.setViewportSize({ width, height });
  await page.evaluate(
    () =>
      new Promise((done) =>
        requestAnimationFrame(() => requestAnimationFrame(done)),
      ),
  );
}

/** Puts an invented text in the figure of the answer. */
function putFigure(card: Element, invented: string) {
  card.querySelector(
    '[data-context-level="answer"] [data-fact-chip="value"] .chip-num',
  )!.firstChild!.textContent = invented;
}

/** The figure of the answer, its chip and its card, as they are drawn. */
function figureBoxes(card: Element) {
  const chip = card.querySelector(
    '[data-context-level="answer"] [data-fact-chip="value"]',
  )!;
  const figure = chip.querySelector('.chip-num')!;
  const digits = figure.firstChild!;
  const range = document.createRange();
  range.selectNodeContents(digits);
  const box = (node: Element | Range) => {
    const { left, top, right, bottom } = node.getBoundingClientRect();
    return [left, top, right, bottom].map((edge) => Math.round(edge * 10) / 10);
  };
  const inside = (inner: number[], outer: number[]) =>
    inner[0]! >= outer[0]! - 0.5 &&
    inner[1]! >= outer[1]! - 0.5 &&
    inner[2]! <= outer[2]! + 0.5 &&
    inner[3]! <= outer[3]! + 0.5;
  const unit = chip.querySelector('.chip-unit');
  const boxes = { digits: box(range), chip: box(chip), card: box(card) };
  const unitBox = unit ? box(unit) : null;
  return {
    text: figure.textContent,
    // One rectangle for each line box that holds a part of the digits.
    lines: range.getClientRects().length,
    ...boxes,
    unit: unitBox,
    unitInChip: !unitBox || inside(unitBox, boxes.chip),
    // The unit shares no area with the digits: beside them or below them.
    unitApart:
      !unitBox ||
      unitBox[2]! <= boxes.digits[0]! + 0.5 ||
      unitBox[0]! >= boxes.digits[2]! - 0.5 ||
      unitBox[1]! >= boxes.digits[3]! - 0.5,
    // Beside: the unit begins above the foot of the line of the digits.
    unitBeside: unitBox !== null && unitBox[1]! < boxes.digits[3]! - 0.5,
    inChip: inside(boxes.digits, boxes.chip),
    inCard: inside(boxes.chip, boxes.card),
    size: parseFloat(getComputedStyle(figure).fontSize),
    classSize: parseFloat(
      getComputedStyle(document.documentElement)
        .getPropertyValue('--eii-num-large')
        .split('px')[0]!
        .split(' ')
        .at(-1)!,
    ),
    // Nothing between the digits and the card clips or scrolls them.
    clips: [figure, figure.parentElement!, chip, card]
      .filter((node) => node.scrollWidth > node.clientWidth + 1)
      .map((node) => node.className),
  };
}

for (const lang of ['en', 'ar'] as const)
  test(`the figure of the answer stays whole on one line inside its chip and card ${lang}`, async ({
    page,
    mounted,
  }) => {
    await page.goto(`${mounted.origin}/?lang=${lang}`);
    await waitForOpening(page);
    await page.evaluate(() => document.fonts.ready);
    await page.locator('[data-action="guided-story"]').click();
    const card = await reachAnswer(page, lang);
    const own = (await card
      .locator('[data-context-level="answer"] [data-fact-chip="value"]')
      .locator('.chip-num')
      .textContent())!;
    for (const [width, height] of ANSWER_SIZES) {
      for (const invented of [own, SEEN_LENGTH, LONGEST_FORM]) {
        await card.evaluate(putFigure, invented);
        // The page lays the new text out before its boxes are read.
        await settled(page, width, height);
        const found = await card.evaluate(figureBoxes);
        const label = `${width}x${height} ${lang} ${JSON.stringify(found)}`;
        console.log('answer figure', label);
        expect.soft(found.lines, `line boxes of the digits ${label}`).toBe(1);
        expect.soft(found.inChip, `digits inside the chip ${label}`).toBe(true);
        expect.soft(found.inCard, `chip inside the card ${label}`).toBe(true);
        expect.soft(found.clips, `cut or scrolled ${label}`).toEqual([]);
        expect
          .soft(found.unitInChip, `unit inside the chip ${label}`)
          .toBe(true);
        expect.soft(found.unitApart, `unit off the digits ${label}`).toBe(true);
        // The card's own short figure leaves its unit a column beside it at
        // every size; a unit goes below only when it has no such column.
        if (invented === own)
          expect
            .soft(found.unitBeside, `unit beside a short figure ${label}`)
            .toBe(true);
        expect
          .soft(found.size, `no larger than its class ${label}`)
          .toBeLessThanOrEqual(found.classSize);
        // A figure of the seen length fits each card at the size of its class.
        if (invented !== LONGEST_FORM)
          expect
            .soft(found.size, `the size of its class ${label}`)
            .toBe(found.classSize);
      }
    }
  });

/** The sentence on the dashed line: its box, its neighbours and what is on top. */
function sentenceBoxes(sentence: Element) {
  const box = (node: Element | Range) => {
    const { left, top, right, bottom } = node.getBoundingClientRect();
    return [left, top, right, bottom].map((edge) => Math.round(edge * 10) / 10);
  };
  const words = [...sentence.childNodes].find(
    (node) => node.nodeType === Node.TEXT_NODE,
  )!;
  const range = document.createRange();
  range.selectNodeContents(words);
  const first = range.getClientRects()[0]!;
  const own = sentence.getBoundingClientRect();
  const middle = first.top + first.height / 2;
  const onTop = Object.fromEntries(
    (
      [
        ['centre', own.left + own.width / 2, own.top + own.height / 2],
        ['lineStart', first.left + 1, middle],
        ['lineEnd', first.right - 1, middle],
      ] as const
    ).map(([name, x, y]) => {
      const hit = document.elementFromPoint(x, y);
      return [
        name,
        hit && sentence.contains(hit)
          ? 'sentence'
          : String(hit?.getAttribute('class') ?? hit?.localName ?? 'nothing'),
      ];
    }),
  );
  const neighbours = Object.fromEntries(
    [
      '.stage-credits',
      '.stage-credits dialog[open]',
      '.active-legend',
      '.buildings-legend',
      '.drawing-disclosure',
      '.stage-panels',
      '.answer-sheet',
      '.brief-column',
      '[data-part="topbar"]',
    ].map((selector) => {
      const node = document.querySelector(selector);
      return [selector, node ? box(node) : null];
    }),
  );
  const sample = sentence.querySelector('.context-sample')!;
  const stage = box(sentence.closest('.stage')!);
  const credits = neighbours['.stage-credits']!;
  const whole = (edges: number[]) =>
    edges[0]! >= 0 &&
    edges[1]! >= 0 &&
    edges[2]! <= innerWidth &&
    edges[3]! <= innerHeight &&
    edges[2]! > edges[0]! &&
    edges[3]! > edges[1]!;
  const mine = box(sentence);
  return {
    sentence: mine,
    sample: box(sample),
    words: sentence.textContent,
    window: [innerWidth, innerHeight],
    whole: whole(mine) && whole(box(sample)),
    onTop,
    neighbours,
    stage,
    // The room at the sentence's own start side of the map, and at its end.
    gaps:
      getComputedStyle(sentence).direction === 'rtl'
        ? { start: stage[2]! - mine[2]!, end: mine[0]! - stage[0]! }
        : { start: mine[0]! - stage[0]!, end: stage[2]! - mine[2]! },
    // The row of the sentence pushes no part of the credits off the map.
    creditsOnMap:
      credits[0]! >= stage[0]! &&
      credits[1]! >= stage[1]! &&
      credits[2]! <= stage[2]! &&
      credits[3]! <= stage[3]!,
    // Boxes that share any area with the sentence, under it or over it.
    meets: Object.entries(neighbours)
      .filter(
        ([, edges]) =>
          edges !== null &&
          edges[0]! < mine[2]! &&
          edges[2]! > mine[0]! &&
          edges[1]! < mine[3]! &&
          edges[3]! > mine[1]!,
      )
      .map(([selector]) => selector),
  };
}

const ALL_ON_TOP = {
  centre: 'sentence',
  lineStart: 'sentence',
  lineEnd: 'sentence',
};

for (const lang of ['en', 'ar'] as const)
  test(`the sentence on the dashed line is whole in the window and on top of every box ${lang}`, async ({
    page,
    mounted,
  }) => {
    // The longest credits and the note on heights, then the story's answer
    // for a distance around the place: that area has a wider ring.
    await areaCredits(page, mounted.origin, 1440, 900, lang);
    await reachAnswer(page, lang, 'distance-a');
    const sentence = page.locator('[data-part="context-area"]');
    await expect(page.locator('[data-part="context-ring"]')).toHaveCount(1);
    await expect(sentence).toHaveText(text(lang, 'story.widerArea'));
    const check = async (state: string, width: number, height: number) => {
      const found = await sentence.evaluate(sentenceBoxes);
      const label = `${state} ${width}x${height} ${lang} ${JSON.stringify(found)}`;
      console.log('dashed-line sentence', label);
      expect.soft(found.whole, `whole in the window ${label}`).toBe(true);
      expect
        .soft(found.onTop, `the element on top ${label}`)
        .toEqual(ALL_ON_TOP);
      expect.soft(found.meets, `shares no area ${label}`).toEqual([]);
      expect.soft(found.creditsOnMap, `credits on the map ${label}`).toBe(true);
      // The map never mirrors; the sentence stands at its own start side.
      expect
        .soft(found.gaps.start, `at its own start side ${label}`)
        .toBeLessThanOrEqual(found.gaps.end);
      return found;
    };
    for (const [width, height] of ANSWER_SIZES) {
      await settled(page, width, height);
      await expect(page.locator('.buildings-legend')).toBeVisible();
      const closed = await check('credits closed', width, height);
      // The tools and both panels open: none of them reaches the sentence.
      const details = page.locator(
        '.drawing-disclosure, .stage-panels > details',
      );
      await details.evaluateAll((nodes) =>
        nodes.forEach((node) => ((node as HTMLDetailsElement).open = true)),
      );
      await check('tools and panels open', width, height);
      await details.evaluateAll((nodes) =>
        nodes.forEach((node) => ((node as HTMLDetailsElement).open = false)),
      );
      const trigger = page.locator('.stage-credits > button');
      if ((await trigger.count()) === 0) continue;
      // Small windows let the credits open over the map, as a modal box of
      // the page. It keeps the sentence where it was, and closing it leaves
      // the sentence on top again.
      await trigger.click();
      const box = page.getByRole('dialog', {
        name: text(lang, 'mapModes.credits'),
      });
      await expect(box).toBeVisible();
      const open = await sentence.evaluate(sentenceBoxes);
      console.log(
        'dashed-line sentence',
        `credits open ${width}x${height} ${lang} ${JSON.stringify(open)}`,
      );
      expect.soft(open.sentence, 'kept its place').toEqual(closed.sentence);
      expect.soft(open.whole, 'whole in the window').toBe(true);
      await page.keyboard.press('Escape');
      await expect(box).toBeHidden();
      await check('credits closed again', width, height);
    }
  });

/**
 * Fills the open map evidence with invented feature buttons. The page lists
 * every feature of a layer as one button, and the widest form of the evidence
 * is all of them in one line. The buttons here are few and wide: in one line
 * they come to 40 million pixels, more than the layout can hold as one length.
 */
function manyFeatures(plate: Element) {
  plate.querySelectorAll('[data-invented]').forEach((node) => node.remove());
  const many = document.createDocumentFragment();
  for (let index = 0; index < 4000; index++) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.invented = 'SYN-F-' + index;
    button.textContent = 'SYN-F';
    button.style.cssText = 'inline-size:10000px;max-inline-size:100%';
    many.append(button);
  }
  plate.append(many);
}

/** The widths of the map, of its two boxes and of what shows of each heading. */
function evidenceWidths(stage: Element) {
  const box = (selector: string) =>
    stage.querySelector(selector)!.getBoundingClientRect();
  // A heading keeps its least width inside a box that is itself a thin line,
  // so the part of the heading inside its own box is what counts.
  const shown = (panel: string) => {
    const outer = box(panel);
    const inner = box(panel + ' > summary');
    return Math.max(
      0,
      Math.min(outer.right, inner.right) - Math.max(outer.left, inner.left),
    );
  };
  return {
    rem: Number.parseFloat(getComputedStyle(document.documentElement).fontSize),
    map: stage.getBoundingClientRect().width,
    panels: box(':scope > .stage-panels').width,
    evidence: box(':scope > .stage-panels > .layer-inspector').width,
    heading: shown(':scope > .stage-panels > .layer-inspector'),
    controls: shown(':scope > .stage-panels > .map-control-panel'),
  };
}

for (const lang of ['en', 'ar'] as const)
  test(`the open map evidence keeps its width with very many features ${lang}`, async ({
    page,
    mounted,
  }) => {
    await areaPage(page, mounted.origin, 1440, 900, lang);
    const inspector = page.locator('.stage-panels > .layer-inspector');
    const heading = inspector.locator(':scope > summary');
    const plate = inspector.locator('[data-part="public-layers"]');
    const controlPanel = page.locator('.stage-panels > .map-control-panel');
    const controls = controlPanel.locator(':scope > summary');
    for (const [width, height] of [
      [1440, 900],
      [1920, 1080],
      [3413, 1440],
      [390, 844],
    ] as const) {
      await settled(page, width, height);
      await heading.click();
      await expect(plate).toBeVisible();
      await plate.evaluate(manyFeatures);
      // The page lays the new buttons out before its boxes are read.
      await settled(page, width, height);
      const found = await page.locator('.stage').evaluate(evidenceWidths);
      const label = `${width}x${height} ${lang} ${JSON.stringify(found)}`;
      console.log('open evidence', label);
      expect(
        found.evidence,
        `wider than two fifths of the map or 25 rem ${label}`,
      ).toBeGreaterThan(Math.min(found.map * 0.4, found.rem * 25));
      expect(
        Math.max(found.evidence, found.panels),
        `no wider than half of the map or 32 rem ${label}`,
      ).toBeLessThanOrEqual(Math.min(found.map * 0.5, found.rem * 32) + 1);
      expect(
        found.heading,
        `the heading of the evidence ${label}`,
      ).toBeGreaterThanOrEqual(44);
      expect(
        found.controls,
        `the heading of the controls ${label}`,
      ).toBeGreaterThanOrEqual(44);
      // Both boxes can still be pressed, and the evidence closes again.
      await controls.click();
      await expect(controlPanel).toHaveJSProperty('open', true);
      await controls.click();
      await expect(controlPanel).toHaveJSProperty('open', false);
      await heading.click();
      await expect(plate).toBeHidden();
    }
  });

/** Holds back every answer of a map layer from `hold` until `arrive`. */
async function layerGate(page: Page, origin: string) {
  let open: Promise<void> = Promise.resolve();
  let free = () => {};
  await page.route(origin + '/api/layers/**', async (route) => {
    await open;
    await route.continue();
  });
  return {
    hold() {
      open = new Promise<void>((done) => {
        free = done;
      });
    },
    arrive() {
      free();
    },
  };
}

/** What a visitor has of the chosen area, read at once and never waited for. */
async function areaState(page: Page) {
  return {
    outline: await page.locator('[data-part="outline"]').count(),
    next: await page.locator('[data-action="story-next"]').isEnabled(),
    answer: await page.locator('[data-context-family="night_lights"]').count(),
  };
}

for (const lang of ['en', 'ar'] as const) {
  test(`a map layer that arrives late keeps the chosen area and its answer ${lang}`, async ({
    page,
    mounted,
  }) => {
    const loading = page.getByText(text(lang, 'stage.layerLoading'), {
      exact: true,
    });
    const card = page.locator('[data-context-family="night_lights"]');
    const gate = await layerGate(page, mounted.origin);
    await page.goto(`${mounted.origin}/?lang=${lang}`);
    await waitForOpening(page);

    // The layer arrives after the area was used, before Next.
    gate.hold();
    await page.locator('[data-action="guided-story"]').click();
    await expect(loading).toBeVisible();
    await placeArea(page, lang);
    expect(await areaState(page)).toEqual({
      outline: 1,
      next: true,
      answer: 0,
    });
    gate.arrive();
    await expect(loading).toBeHidden();
    expect(
      await areaState(page),
      'after the layer arrived, before Next',
    ).toEqual({ outline: 1, next: true, answer: 0 });
    await page.locator('[data-action="story-next"]').click();
    await expect(card).toBeVisible();
    expect((await areaState(page)).outline, 'the area is still drawn').toBe(1);

    // The layer arrives after Next, over the answer.
    await page.goto(`${mounted.origin}/?lang=${lang}`);
    await waitForOpening(page);
    gate.hold();
    await page.locator('[data-action="guided-story"]').click();
    await expect(loading).toBeVisible();
    await placeArea(page, lang);
    await page.locator('[data-action="story-next"]').click();
    await expect(card).toBeVisible();
    gate.arrive();
    await expect(loading).toBeHidden();
    expect(
      await areaState(page),
      'after the layer arrived over the answer',
    ).toEqual({ outline: 1, next: true, answer: 1 });
  });

  test(`another map layer chosen before Next keeps the chosen area and its answer ${lang}`, async ({
    page,
    mounted,
  }) => {
    const loading = page.getByText(text(lang, 'stage.layerLoading'), {
      exact: true,
    });
    await page.goto(`${mounted.origin}/?lang=${lang}`);
    await waitForOpening(page);
    await page.locator('[data-action="guided-story"]').click();
    await expect(loading).toBeHidden();
    await placeArea(page, lang);
    expect(await areaState(page)).toEqual({
      outline: 1,
      next: true,
      answer: 0,
    });
    // The order of the guided story: the map layer comes after the area.
    const gate = await layerGate(page, mounted.origin);
    gate.hold();
    await page.locator('.layer-chooser select').selectOption('public_places');
    await expect(loading).toBeVisible();
    expect(
      await areaState(page),
      'while the layer before is withdrawn',
    ).toEqual({ outline: 1, next: true, answer: 0 });
    gate.arrive();
    await expect(loading).toBeHidden();
    expect(await areaState(page), 'after the other layer arrived').toEqual({
      outline: 1,
      next: true,
      answer: 0,
    });
    await page.locator('[data-action="story-next"]').click();
    await expect(
      page.locator('[data-context-family="night_lights"]'),
    ).toBeVisible();
    expect((await areaState(page)).outline, 'the area is still drawn').toBe(1);
  });
}

// S3-T10: a press on a drawn place of the map opens the evidence with the
// answer of that place in view, on the wide and on the small window, under
// the short credits. The places of the fixture stand at one invented point.
const PRESSED_PLACE = [1, 1] as const;
const PRESS_SIZES = [
  [1440, 900],
  [390, 844],
] as const;

/**
 * Brings a point of the map to the lower middle of the map, clear of the
 * key and the boxes of its upper corners, and says where it is in the window.
 */
function lowerMiddle(position: readonly [number, number]) {
  const { eiiMap } = globalThis as unknown as {
    eiiMap: {
      jumpTo(view: { center: unknown; zoom?: number }): void;
      project(point: readonly number[]): { x: number; y: number };
      unproject(point: readonly number[]): unknown;
      getCanvas(): HTMLCanvasElement;
    };
  };
  const box = eiiMap.getCanvas().getBoundingClientRect();
  eiiMap.jumpTo({ center: position, zoom: 14 });
  eiiMap.jumpTo({ center: eiiMap.unproject([box.width / 2, box.height / 4]) });
  const point = eiiMap.project(position);
  const x = box.left + point.x;
  const y = box.top + point.y;
  return { x, y, under: document.elementFromPoint(x, y)?.localName ?? null };
}

for (const lang of ['en', 'ar'] as const)
  test(`a press on a drawn place opens the evidence with its answer in view under the short credits ${lang}`, async ({
    page,
    mounted,
  }) => {
    const strip = await areaPage(page, mounted.origin, 1440, 900, lang);
    const inspector = page.locator('.stage-panels > .layer-inspector');
    const answer = inspector.locator('[data-part="places-panel"]');
    const name = answer.locator('[data-label="name"]');
    const shortForm = async (label: string) => {
      // One line in the open, every credit behind the control, and the
      // sentence on heights readable without a press.
      await expect(strip.locator(':scope > p'), label).toHaveCount(1);
      await expect(
        strip.getByRole('button', { name: text(lang, 'mapModes.credits') }),
        label,
      ).toBeVisible();
      await expect(
        strip.locator('[data-credit]').filter({ visible: true }),
        label,
      ).toHaveCount(0);
      await expect(
        page.locator('[data-words="heights-estimates"]'),
        label,
      ).toBeVisible();
    };
    await shortForm(`1440x900 ${lang} before the layer`);
    await page.locator('.layer-chooser select').selectOption('public_places');
    await expect(
      page.locator(
        '[data-action="source-chain"][data-scope="layer"][data-layer="public_places"]',
      ),
    ).toBeAttached();
    for (const [width, height] of PRESS_SIZES) {
      await settled(page, width, height);
      const label = `${width}x${height} ${lang}`;
      await shortForm(label);
      // The layer that arrived opened nothing: only a press does.
      await expect(inspector, label).toHaveJSProperty('open', false);
      const at = await page.evaluate(lowerMiddle, PRESSED_PLACE);
      await settledLayout(page);
      console.log('pressed place', label, JSON.stringify(at));
      expect(at.under, `the map lies under the press ${label}`).toBe('canvas');
      await page.mouse.click(at.x, at.y);
      await expect(inspector, label).toHaveJSProperty('open', true);
      await expect(answer, label).toBeVisible();
      // The answer lies in the visible part of the box: whole in the window,
      // on top at its own centre, and inside the edges of the open box.
      await centreHit(name);
      const found = await name.evaluate((node) => {
        const box = node.closest('details')!.getBoundingClientRect();
        const own = node.getBoundingClientRect();
        return {
          inside:
            own.top >= box.top &&
            own.bottom <= box.bottom &&
            own.left >= box.left &&
            own.right <= box.right,
          box: [box.top, box.bottom],
          own: [own.top, own.bottom],
        };
      });
      console.log('pressed answer', label, JSON.stringify(found));
      expect(found.inside, label).toBe(true);
      await shortForm(label + ' with the answer');
      // The evidence closes again before the next window.
      await inspector.locator(':scope > summary').click();
      await expect(inspector, label).toHaveJSProperty('open', false);
    }
  });
