import assert from 'node:assert/strict';
import type { Map as MapLibreMap } from 'maplibre-gl';
import { formatFactValue } from '../../src/facts/formatters';
import type { Fact, LineageRow, SourceRow } from '../../src/facts/types';
import { FDI_WORD_FIELDS } from '../../src/stage/layers/fdi';
import type { LayerPayload, TextSegment } from '../../src/stage/layers/payload';
import { test, expect } from './opening-fixture';
import type { Locator, Page, Response } from '@playwright/test';
import { readStoryFrames } from '../../src/api/public-opening';
import { fragmentField } from '../../src/brief/catalogue';
import { text, unitWord, type Language } from '../../src/i18n';
import { auditReport, openingProblems, mapView } from '../audit/opening-audit';
import { ARABIC_LINE_HEIGHT_FLOOR } from '../audit/floors';
import { makeSource } from '../fixtures/facts';

/**
 * The invented rows of the opening fixture. A centre and a planned station
 * publish an Arabic name beside the English one; the second centre's row
 * publishes none.
 */
const NAMED = {
  centre: { english: 'INVENTED-Aster', arabic: 'مركز مخترع' },
  station: { english: 'INVENTED-Orbit', arabic: 'محطة مخترعة' },
  alone: { english: 'INVENTED-Birch' },
} as const;
/** The name each page shows for a row that publishes both, and its marks. */
const SHOWN = {
  en: {
    centre: NAMED.centre.english,
    station: NAMED.station.english,
    lang: 'en',
    dir: 'ltr',
  },
  ar: {
    centre: NAMED.centre.arabic,
    station: NAMED.station.arabic,
    lang: 'ar',
    dir: 'rtl',
  },
} as const;
/**
 * The smallest text the opening may set, in pixels: the size floor that
 * `tests/audit/opening.spec.ts` holds the resting page to.
 */
const OPENING_SIZE_FLOOR = 14;

async function findOpeningPlace(page: Page, query: string, press = 'Enter') {
  const input = page.getByRole('combobox');
  await input.fill(query);
  await input.press('Enter');
  const hit = page.locator('[data-local-hit]');
  await expect(hit).toHaveCount(1);
  const mark = page.locator('[data-mark]');
  if (press === 'pointer') {
    await hit.hover();
    if (page.viewportSize()?.width === 390) await mark.tap();
    else await mark.click();
  } else {
    await input.press('ArrowDown');
    await expect(input).toBeFocused();
    await expect(hit).toHaveAttribute('aria-selected', 'true');
    await mark.press(press);
  }
  await expect(page.locator('.opening-feature [data-close]')).toBeFocused();
  await expect(page.locator('[data-mark]')).toHaveCount(1);
  // Longitudes of the three invented points in the mounted release fixture.
  const longitude =
    query === NAMED.station.english || query === NAMED.station.arabic
      ? 0.036
      : query === NAMED.alone.english
        ? -0.003
        : 0.015;
  await expect
    .poll(async () => (await mapView(page)).lon)
    .toBeCloseTo(longitude, 6);
  // The longitude arrives a little before the flight ends. The map is measured
  // when it stands still, as a visitor sees it.
  await expect
    .poll(() =>
      page.evaluate(() =>
        (
          globalThis as unknown as { eiiMap: import('maplibre-gl').Map }
        ).eiiMap.isMoving(),
      ),
    )
    .toBe(false);
}

function openingControls(page: Page) {
  return page
    .locator(
      '.topbar button:visible,.opening-camera button,.public-opening input,.public-opening button[type="submit"]',
    )
    .evaluateAll((nodes) =>
      nodes.map((node) => {
        const { x, y } = node.getBoundingClientRect();
        return { x, y };
      }),
    );
}

async function checkCentre(
  page: Page,
  language: Language,
  width: number,
  controls: Awaited<ReturnType<typeof openingControls>>,
  clear: () => Promise<void>,
) {
  const input = page.getByRole('combobox');
  const mark = page.locator('[data-mark="health_centres"]');
  const card = page.locator('.opening-feature');
  for (const press of ['pointer', 'Enter', 'Space']) {
    await findOpeningPlace(page, NAMED.centre.english, press);
    expect(await openingControls(page)).toEqual(controls);
    expect(await openingProblems(page)).toEqual([]);
    await expect(mark).toBeVisible();
    expect(
      await mark.evaluate((node) => {
        const box = node.getBoundingClientRect();
        return node.contains(
          document.elementFromPoint(
            box.left + box.width / 2,
            box.top + box.height / 2,
          ),
        );
      }),
    ).toBe(true);
    const name = mark.locator('.mark-name');
    expect(await name.evaluate((node) => getComputedStyle(node).opacity)).toBe(
      '1',
    );
    expect(await name.getAttribute('lang')).toBe(SHOWN[language].lang);
    expect(await name.getAttribute('dir')).toBe(SHOWN[language].dir);
    expect(await name.innerText()).toBe(SHOWN[language].centre);
    if (press === 'pointer') {
      if (width === 390) await mark.tap();
      else await mark.click();
    } else {
      await mark.focus();
      expect(
        await mark.evaluate((node) => node === document.activeElement),
      ).toBe(true);
      await page.keyboard.press(press);
    }
    await expect(card.locator('[data-close]')).toBeFocused();
    expect(await card.isVisible(), press).toBe(true);
    expect(await card.locator('h2').innerText()).toBe(SHOWN[language].centre);
    expect(await card.locator('[data-publisher]').innerText()).toBe(
      'INVENTED-publisher',
    );
    expect(await card.locator('[data-kind="published_text"]').innerText()).toBe(
      'INVENTED-dataset',
    );
    expect(await card.locator('[data-kind="calendar_date"]').innerText()).toBe(
      language === 'en' ? 'January 2, 2026' : '2 يناير 2026',
    );
    const chain = card.locator('[data-action="source-chain"]');
    expect(await chain.count()).toBe(1);
    if (press === 'pointer') {
      await page.screenshot({
        path: `../.overnight/OUT/shots/centre-${width}-${language}.png`,
      });
      await chain.click();
      await expect(page.getByRole('dialog')).toContainText(
        'INVENTED-publisher',
      );
      await page.keyboard.press('Escape');
      await expect(chain).toBeFocused();
      await card.locator('[data-close]').click();
    } else await page.keyboard.press('Escape');
    await clear();
    await expect(input).toBeFocused();
  }
}

const searchSizes = [
  [390, 844],
  [1440, 900],
  [1920, 1080],
  [3413, 1440],
] as const;

for (const language of ['en', 'ar'] as const)
  for (const [width, height] of searchSizes)
    test(`clear map then one found place ${width} ${language}`, async ({
      page,
      mounted,
    }) => {
      await page.setViewportSize({ width, height });
      let sentLocalQuery = false;
      page.on('request', (request) => {
        sentLocalQuery ||= (
          request.url() + (request.postData() ?? '')
        ).includes('VeNtEd-OrB');
      });
      await openOpening(page, mounted.origin, `lang=${language}`);
      const input = page.getByRole('combobox');
      const controls = await openingControls(page);
      const clear = async () => {
        await expect(
          page.locator(
            '[data-mark],.opening-feature,.opening-legend,.stage-credits [data-source],[data-action="sources"],[data-missing-layer]',
          ),
        ).toHaveCount(0);
        await expect(input).toHaveValue('');
        await expect(page.locator('.stage-credits > p')).toBeVisible();
        expect(await openingControls(page)).toEqual(controls);
      };
      await clear();
      const mark = page.locator('[data-mark="health_centres"]');
      const card = page.locator('.opening-feature');
      await checkCentre(page, language, width, controls, clear);
      await findOpeningPlace(page, NAMED.station.english);
      const station = page.locator('[data-mark="rail_plan"]');
      await station.press('Enter');
      expect(await card.locator('h2').innerText()).toBe(
        SHOWN[language].station,
      );
      expect(await card.locator('strong').innerText()).toContain(
        language === 'en' ? 'Planned' : 'مخطط',
      );
      expect(await openingControls(page)).toEqual(controls);
      expect(await openingProblems(page)).toEqual([]);
      const strip = page.locator('.stage-credits');
      await strip.locator('[data-action="sources"]').click();
      const terms = strip.locator('dialog');
      expect(await terms.innerText()).toContain(
        'INVENTED terms of this receipt',
      );
      expect(
        await terms.locator('[data-kind="calendar_date"]').innerText(),
      ).toBe(language === 'en' ? 'April 5, 2026' : '5 أبريل 2026');
      await page.keyboard.press('Escape');
      if (width === 390) {
        const legend = page.locator('.opening-legend button');
        await legend.tap();
        expect(await page.locator('.opening-legend').innerText()).toContain(
          language === 'en' ? 'Planned' : 'مخطط',
        );
        await legend.tap();
      }
      await station.press('Enter');
      await page.keyboard.press('Escape');
      await clear();
      await expect(input).toBeFocused();
      await findOpeningPlace(page, NAMED.centre.english);
      await findOpeningPlace(page, NAMED.station.english);
      await expect(mark).toHaveCount(0);
      await expect(station).toHaveCount(1);
      await expect(card.locator('h2')).toHaveText(SHOWN[language].station);
      await page.locator('[data-control="reset"]').click();
      expect(await card.count(), 'start over closes the mark').toBe(0);
      await clear();
      const before = await mapView(page);
      await input.fill('VeNtEd-OrB');
      await input.press('Enter');
      const hit = page.locator('[data-local-hit]');
      expect(await hit.allTextContents()).toEqual([SHOWN[language].station]);
      await hit.hover();
      await station.click();
      expect(await card.locator('h2').innerText()).toBe(
        SHOWN[language].station,
      );
      expect(await card.innerText()).toContain(
        language === 'en' ? 'Planned' : 'مخطط',
      );
      await expect.poll(() => mapView(page)).not.toEqual(before);
      expect(sentLocalQuery).toBe(false);
    });

for (const language of ['en', 'ar'] as const)
  for (const [width, height] of [
    [390, 844],
    [1440, 900],
  ] as const)
    test(`search keeps its field after a miss ${width} ${language}`, async ({
      page,
      mounted,
    }) => {
      await page.setViewportSize({ width, height });
      // Every request that holds a typed text, in its address or in its body.
      const sentTyped: { method: string; url: string; body: string | null }[] =
        [];
      page.on('request', (request) => {
        const body = request.postData();
        if (/NoT-dRaWn|VeNtEd-OrB/.test(request.url() + (body ?? '')))
          sentTyped.push({
            method: request.method(),
            url: request.url(),
            body,
          });
      });
      await page.goto(`${mounted.origin}/?lang=${language}`);
      await page.locator('.stage[data-state="ready"]').waitFor();
      await page
        .locator('[data-opening-scene="opening"]:not([data-loading])')
        .waitFor();
      const card = page.locator('.answer-sheet');
      const input = page.getByRole('combobox');
      const sentence = card.getByText(text(language, 'draw.noMatch'), {
        exact: true,
      });
      const list = card.getByRole('button', {
        name: text(language, 'atlas.list'),
        exact: true,
      });
      await input.fill('NoT-dRaWn');
      await input.press('Enter');
      await sentence.waitFor();
      expect(await input.count(), 'the field stays').toBe(1);
      expect(await input.inputValue()).toBe('NoT-dRaWn');
      expect(await sentence.getAttribute('role')).toBe('status');
      expect(await list.count()).toBe(1);
      await expect(input).toBeFocused();
      const frame = (await card.boundingBox())!;
      expect(frame.y + frame.height, 'card in view').toBeLessThanOrEqual(
        height,
      );
      let above = frame.y;
      for (const part of [input, sentence, list]) {
        const box = (await part.boundingBox())!;
        expect(box.y, 'reading order').toBeGreaterThanOrEqual(above);
        above = box.y + box.height;
        expect(box.x).toBeGreaterThanOrEqual(frame.x);
        expect(box.x + box.width).toBeLessThanOrEqual(frame.x + frame.width);
        expect(above).toBeLessThanOrEqual(frame.y + frame.height);
      }
      await page.screenshot({
        path: `../.overnight/OUT/shots/miss-${width}-${language}.png`,
      });
      // The next try touches nothing but the keys.
      await page.keyboard.press('ControlOrMeta+A');
      await page.keyboard.type('VeNtEd-OrB');
      await expect(sentence).toHaveCount(0);
      await expect(list).toHaveCount(0);
      await page.keyboard.press('Enter');
      expect(await page.locator('[data-local-hit]').allTextContents()).toEqual([
        SHOWN[language].station,
      ]);
      await page.keyboard.press('ControlOrMeta+A');
      await page.keyboard.type('NoT-dRaWn');
      const find = card.getByRole('button', {
        name: text(language, 'draw.find'),
        exact: true,
      });
      if (width === 390) await find.tap();
      else await find.click();
      await sentence.waitFor();
      await expect(input).toBeFocused();
      expect(await input.inputValue()).toBe('NoT-dRaWn');
      // Each miss sent its text once, in the body of a POST to the page's own
      // place list. The text that found a drawn mark was sent nowhere, and no
      // address and no other request holds a typed text.
      const asked = {
        method: 'POST',
        url: `${mounted.origin}/api/tools/resolve`,
        body: JSON.stringify({
          text: 'NoT-dRaWn',
          lang: language,
          kind: 'place',
        }),
      };
      expect(sentTyped).toEqual([asked, asked]);
    });

// OI-560: a text that finds no drawn mark is asked of the page's own named
// place list, and a place found there gives an area.
for (const language of ['en', 'ar'] as const)
  test(`search finds a listed place and gives its area 1920 ${language}`, async ({
    page,
    mounted,
  }) => {
    await page.setViewportSize({ width: 1920, height: 1080 });
    // The invented place of the fixture's place list. No mark of it is drawn.
    const name = language === 'en' ? 'INVENTED-Garden' : 'حديقة مخترعة';
    const sentTyped: { method: string; url: string; body: string | null }[] =
      [];
    const areas: string[] = [];
    page.on('request', (request) => {
      const body = request.postData();
      const held = request.url() + (body ?? '');
      if (held.includes(name) || held.includes(encodeURIComponent(name)))
        sentTyped.push({ method: request.method(), url: request.url(), body });
      if (new URL(request.url()).pathname === '/api/tools/make_area')
        areas.push(body ?? '');
    });
    await page.goto(`${mounted.origin}/?lang=${language}`);
    await page.locator('.stage[data-state="ready"]').waitFor();
    await page
      .locator('[data-opening-scene="opening"]:not([data-loading])')
      .waitFor();
    const input = page.getByRole('combobox');
    await input.fill(name);
    const find = input.locator('..').locator('button[type="submit"]');
    const firstWidths = await Promise.all(
      [input, find].map((item) => item.evaluate((el) => el.clientWidth)),
    );
    await input.press('Enter');
    // The place stands under the field by its name, with the credit of its source.
    const entry = page.locator('.public-opening [data-candidate]');
    await expect(entry).toHaveCount(1);
    await expect(entry.locator('bdi')).toHaveText(name);
    await expect(entry).toHaveAccessibleName(name);
    await expect(entry.locator('[data-part="place-line"]')).toHaveCount(0);
    const credit = page
      .locator('.public-opening [data-part="view-credit"]')
      .first();
    await expect(credit).toBeVisible();
    await expect(credit).toHaveCSS('grid-column-start', '1');
    await expect(credit).toHaveCSS('grid-column-end', '-1');
    expect(
      await Promise.all(
        [input, find].map((item) => item.evaluate((el) => el.clientWidth)),
      ),
    ).toEqual(firstWidths);
    if (language === 'ar') {
      const publisher = credit.locator('[data-credit-publisher]');
      await expect(publisher).toHaveAttribute('lang', 'en');
      await expect(publisher).toHaveAttribute('dir', 'ltr');
    }
    await expect(
      page.getByText(text(language, 'draw.noMatch'), { exact: true }),
    ).toHaveCount(0);
    expect(await input.inputValue()).toBe(name);
    await page.screenshot({
      path: `../.overnight/OUT/shots/listed-${language}.png`,
    });
    expect(areas, 'no area before a choice').toEqual([]);
    const made = page.waitForResponse(
      (res) => new URL(res.url()).pathname === '/api/tools/make_area',
    );
    await entry.click();
    const card = page.locator('[data-part="place-card"]');
    await expect(page.locator('[data-opening-scene="opening"]')).toHaveCount(1);
    await expect(card.locator('h1 bdi').first()).toHaveText(name);
    await expect(card.locator('h1')).toBeFocused();
    await expect(card.locator('h1')).toBeInViewport();
    await expect(input).toHaveValue('');
    await expect(card.locator('.place-reach [data-reach]')).toHaveCount(9);
    await expect(card.locator('[data-reach="distance-b"]')).toHaveAttribute(
      'aria-pressed',
      'true',
    );
    expect((await made).status()).toBe(200);
    // The outline of the area, and no refusal.
    await expect(page.locator('[data-part="outline"]')).toBeVisible();
    await expect(page.locator('[data-part="summary-reason"]')).toHaveCount(0);
    expect(areas).toHaveLength(1);
    await page.screenshot({
      path: `../.overnight/OUT/shots/listed-area-${language}.png`,
    });
    // The typed name stood in the body of one POST to the page's own place
    // list, and in no other request and no address.
    expect(sentTyped).toEqual([
      {
        method: 'POST',
        url: `${mounted.origin}/api/tools/resolve`,
        body: JSON.stringify({ text: name, lang: language, kind: 'place' }),
      },
    ]);
    expect(decodeURIComponent(page.url())).not.toContain(name);
  });

for (const lang of ['en', 'ar'] as const)
  for (const theme of ['light', 'dark']) {
    test(`listed namesakes and both credits ${lang} ${theme}`, async ({
      page,
      mounted,
    }) => {
      const source = makeSource();
      const district = makeSource({
        sourceId: 'src-district',
        publisher: 'INVENTED Centre for the Publication of District Borders',
      });
      const places = [
        { label_en: 'SYN-West', label_ar: 'غرب مبتكر' },
        { label_en: 'SYN-East', label_ar: 'شرق مبتكر' },
      ];
      const candidates = places.map((area, index) => ({
        kind: 'place',
        key: `lm-SYN-arch-${index}`,
        label_en: 'SYN-Arch',
        label_ar: 'قوس مبتكر',
        source: 'gazetteer',
        match: 'exact',
        source_id: source.sourceId,
        place_kind: 'landmark',
        within: { ...area, source_id: district.sourceId },
      }));
      await page.route('**/api/tools/resolve', (route) =>
        route.fulfill({
          json: {
            tool: 'resolve',
            status: 'OK',
            call_id: 'SYN-call',
            engine: 'embedded',
            release_id: 'SYN-release',
            facts: [],
            blocks: [],
            caveat_keys: [],
            payload: { candidates, sources: [source, district] },
          },
        }),
      );
      await openOpening(page, mounted.origin, `lang=${lang}&theme=${theme}`);
      const name = lang === 'ar' ? 'قوس مبتكر' : 'SYN-Arch';
      const input = page.getByRole('combobox');
      await input.fill(name);
      await input.press('Enter');
      const form = page.locator('.public-opening .address-search form');
      const credits = form.locator('[data-part="view-credit"]');
      await expect(credits).toHaveCount(2);
      for (const [width, height] of searchSizes) {
        await page.setViewportSize({ width, height });
        for (const area of places) {
          const line = lang === 'ar' ? area.label_ar : area.label_en;
          const button = form.getByRole('option', {
            name: name + ' ' + line,
            exact: true,
          });
          await expect(button.locator('[data-part="place-line"]')).toHaveCSS(
            'display',
            'block',
          );
        }
        for (const credit of await credits.all()) {
          await expect(credit).toHaveCSS('grid-column-start', '1');
          await expect(credit).toHaveCSS('grid-column-end', '-1');
          expect(
            await credit.evaluate((el) => el.scrollWidth <= el.clientWidth),
          ).toBe(true);
        }
        await page.screenshot({
          path: `../.overnight/OUT/shots/namesakes-${lang}-${theme}-${width}.png`,
        });
      }
    });
  }

async function openOpening(page: Page, origin: string, query: string) {
  await page.goto(`${origin}/?${query}`);
  await page.locator('.stage[data-state="ready"]').waitFor();
  await page
    .locator('[data-opening-scene="opening"]:not([data-loading])')
    .waitFor();
  await page.evaluate(() => document.fonts.ready);
}

/** The language mark and the direction a name carries, and the type it is set in. */
function nameMarks(name: Locator) {
  return name.evaluate((node) => {
    const style = getComputedStyle(node);
    return {
      lang: node.getAttribute('lang'),
      dir: node.getAttribute('dir'),
      direction: style.direction,
      family: style.fontFamily.split(',')[0]!.replace(/["']/g, ''),
    };
  });
}
const ARABIC_NAME = {
  lang: 'ar',
  dir: 'rtl',
  direction: 'rtl',
  family: 'IBM Plex Sans Arabic',
};
const ENGLISH_NAME = {
  lang: 'en',
  dir: 'ltr',
  direction: 'ltr',
  family: 'IBM Plex Sans',
};

/** A mark's label: shown or left out, and whether all of it is in sight. */
function labelState(label: Locator) {
  return label.evaluate((node) => {
    const box = node.getBoundingClientRect();
    const frame = node.closest('.opening-marks')!.getBoundingClientRect();
    const run = document.createRange();
    run.selectNodeContents(node);
    const written = run.getBoundingClientRect();
    return {
      opacity: getComputedStyle(node).opacity,
      whole:
        written.width > 0 &&
        written.left >= box.left &&
        written.right <= box.right &&
        node.scrollWidth <= node.clientWidth &&
        node.scrollHeight <= node.clientHeight + 1 &&
        box.left >= Math.max(frame.left, 0) &&
        box.right <= Math.min(frame.right, innerWidth) &&
        box.top >= frame.top &&
        box.bottom <= frame.bottom,
    };
  });
}

/** Every shown label that lies over another one, a sign or a control surface. */
function labelsOverSomething(page: Page) {
  return page.evaluate(() => {
    const over = (a: DOMRect, b: DOMRect) =>
      a.left < b.right &&
      a.right > b.left &&
      a.top < b.bottom &&
      a.bottom > b.top;
    const boxes = (selector: string) =>
      [...document.querySelectorAll(selector)].map((node) =>
        node.getBoundingClientRect(),
      );
    const taken = [
      ...boxes('.answer-sheet,.opening-legend,.opening-camera,.topbar'),
      ...boxes('[data-mark] > :first-child'),
    ];
    const shown = [...document.querySelectorAll<HTMLElement>('.mark-name')]
      .filter((node) => getComputedStyle(node).opacity === '1')
      .map((node) => ({
        name: node.textContent,
        box: node.getBoundingClientRect(),
      }));
    return shown
      .filter(
        ({ box }, index) =>
          taken.some((other) => over(box, other)) ||
          shown.some((other, at) => at !== index && over(box, other.box)),
      )
      .map(({ name }) => name);
  });
}

/** A line of the card: none of it cut by its own box, the card or the page. */
function lineWhole(line: Locator) {
  return line.evaluate((node) => {
    const box = node.getBoundingClientRect();
    const card = node.closest('.opening-feature')!.getBoundingClientRect();
    return (
      box.width > 0 &&
      node.scrollWidth <= node.clientWidth + 1 &&
      node.scrollHeight <= node.clientHeight + 1 &&
      box.left >= Math.max(card.left, 0) &&
      box.right <= Math.min(card.right, innerWidth) &&
      box.top >= Math.max(card.top, 0) &&
      box.bottom <= Math.min(card.bottom, innerHeight)
    );
  });
}

for (const [width, height] of [
  [390, 844],
  [1440, 900],
] as const)
  for (const theme of ['light', 'dark'] as const)
    test(`arabic names of a centre and a planned station ${width} ${theme}`, async ({
      page,
      mounted,
    }) => {
      await page.setViewportSize({ width, height });
      await openOpening(page, mounted.origin, `lang=ar&theme=${theme}`);
      const centres = page.locator('[data-mark="health_centres"]');
      const stations = page.locator('[data-mark="rail_plan"]');
      await expect(centres).toHaveCount(0);
      await expect(stations).toHaveCount(0);
      const card = page.locator('.opening-feature');
      const title = card.locator('h2');
      const english = card.locator('[data-label="name-english"]');
      const press = (mark: Locator) =>
        width === 390 ? mark.tap() : mark.click();
      const shot = (name: string) =>
        page.screenshot({
          path: `../.overnight/OUT/shots/arabic-${name}-${width}-${theme}.png`,
        });
      const leading = (line: Locator) =>
        line.evaluate((node) => {
          const style = getComputedStyle(node);
          return parseFloat(style.lineHeight) / parseFloat(style.fontSize);
        });

      // The centre's label is the Arabic name of its own row, whole and shown.
      await shot('opening');
      const named = (name: string) =>
        page
          .getByRole('button', { name })
          .evaluateAll((nodes) =>
            nodes.map((node) => node.getAttribute('data-mark')),
          );
      await findOpeningPlace(page, NAMED.centre.arabic);
      const centre = centres;
      const label = centre.locator('.mark-name');
      expect(await label.innerText()).toBe(NAMED.centre.arabic);
      expect(await nameMarks(label)).toEqual(ARABIC_NAME);
      expect(await leading(label)).toBeGreaterThanOrEqual(
        ARABIC_LINE_HEIGHT_FLOOR,
      );
      expect(await labelState(label)).toEqual({ opacity: '1', whole: true });
      expect(await labelsOverSomething(page)).toEqual([]);
      expect(await named(NAMED.centre.arabic)).toEqual(['health_centres']);
      expect(await named(NAMED.centre.english)).toEqual([]);

      // A single name stays whole when zooming out and back in.
      const start = await mapView(page);
      await page.locator('[data-camera="zoomOut"]').click();
      await expect
        .poll(async () => (await mapView(page)).zoom)
        .toBeCloseTo(start.zoom - 1, 6);
      expect(await labelsOverSomething(page)).toEqual([]);
      await shot('farther');
      await page.locator('[data-camera="zoomIn"]').click();
      await expect
        .poll(async () => (await mapView(page)).zoom)
        .toBeCloseTo(start.zoom, 6);
      expect(await labelState(label)).toEqual({ opacity: '1', whole: true });
      expect(await labelsOverSomething(page)).toEqual([]);

      // The centre's card: the Arabic name, then the English one, once.
      await press(centre);
      expect(await title.innerText()).toBe(NAMED.centre.arabic);
      expect(await nameMarks(title)).toEqual(ARABIC_NAME);
      expect(await leading(title)).toBeGreaterThanOrEqual(
        ARABIC_LINE_HEIGHT_FLOOR,
      );
      await expect(english).toHaveCount(1);
      expect(await english.innerText()).toBe(NAMED.centre.english);
      await expect(english.locator(':scope > *')).toHaveCount(1);
      expect(await nameMarks(english.locator(':scope > bdi'))).toEqual(
        ENGLISH_NAME,
      );
      expect(
        await english.evaluate(
          (node, heading) =>
            node.previousElementSibling === heading &&
            node.getBoundingClientRect().top >=
              heading!.getBoundingClientRect().bottom - 1,
          await title.elementHandle(),
        ),
        'the English name follows the Arabic one',
      ).toBe(true);
      expect((await card.innerText()).split(NAMED.centre.english)).toHaveLength(
        2,
      );
      expect((await card.innerText()).split(NAMED.centre.arabic)).toHaveLength(
        2,
      );
      expect(await lineWhole(title)).toBe(true);
      expect(await lineWhole(english)).toBe(true);
      expect(await card.locator('strong').innerText()).toBe(
        text('ar', 'opening.health'),
      );
      // Both names and the labels meet the floors of the opening's own audit.
      const names =
        '.opening-feature h2,.opening-feature [data-label="name-english"]';
      const report = await auditReport(page, {
        name: 'named-card',
        westernChips: true,
        critical: names,
        clipped: names,
        contrast: `${names},.mark-name`,
        controls: '.opening-feature button',
        inside: names.split(',').map((name) => [name, '.opening-feature']),
      });
      const written = report.contrast.filter(
        ({ role }) => role !== 'required-graphic',
      );
      expect(report.problems).toEqual([]);
      // One label now. The other centre's label is audited after its own search.
      expect(
        written.map(({ selector, role }) => `${selector} ${role}`),
      ).toEqual(['bdi text', 'h2 text', 'p text-2']);
      // Keep the same floor on each run.
      const sizes = await page
        .locator(`${names},.mark-name`)
        .evaluateAll((lines) =>
          lines.flatMap((line) => {
            const found: number[] = [];
            const runs = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
            while (runs.nextNode())
              found.push(
                parseFloat(
                  getComputedStyle(runs.currentNode.parentElement!).fontSize,
                ),
              );
            return found;
          }),
        );
      expect(sizes).toHaveLength(3);
      expect(Math.min(...sizes)).toBeGreaterThanOrEqual(OPENING_SIZE_FLOOR);
      await shot('centre');
      await page.keyboard.press('Escape');
      await expect(page.getByRole('combobox')).toBeFocused();

      // The planned station's own sign, name and card.
      await findOpeningPlace(page, NAMED.station.arabic);
      expect(await named(NAMED.station.arabic)).toEqual(['rail_plan']);
      expect(await named(NAMED.station.english)).toEqual([]);
      const stationName = stations.locator('.mark-name');
      expect(await nameMarks(stationName)).toEqual(ARABIC_NAME);
      expect(await labelState(stationName)).toEqual({
        opacity: '1',
        whole: true,
      });
      expect(await labelsOverSomething(page)).toEqual([]);
      await press(stations);
      expect(await title.innerText()).toBe(NAMED.station.arabic);
      expect(await nameMarks(title)).toEqual(ARABIC_NAME);
      await expect(english).toHaveCount(1);
      expect(await english.innerText()).toBe(NAMED.station.english);
      expect(await nameMarks(english.locator(':scope > bdi'))).toEqual(
        ENGLISH_NAME,
      );
      expect(await lineWhole(title)).toBe(true);
      expect(await lineWhole(english)).toBe(true);
      expect(await card.locator('strong').innerText()).toBe(
        text('ar', 'opening.station'),
      );
      await shot('station');
      await page.keyboard.press('Escape');
      await expect(page.getByRole('combobox')).toBeFocused();

      // The gap is shown as it is: an English name, marked as English.
      await findOpeningPlace(page, NAMED.alone.english);
      const aloneLabel = centres.locator('.mark-name');
      expect(await aloneLabel.innerText()).toBe(NAMED.alone.english);
      expect(await nameMarks(aloneLabel)).toEqual(ENGLISH_NAME);
      expect(await labelState(aloneLabel)).toEqual({
        opacity: '1',
        whole: true,
      });
      expect(await labelsOverSomething(page)).toEqual([]);
      expect(await named(NAMED.alone.english)).toEqual(['health_centres']);
      const gap = await auditReport(page, {
        name: 'fallback-name',
        westernChips: true,
        critical: '.mark-name',
        // labelState checks the English run itself. Only Arabic copy takes
        // the page's Arabic line-height floor.
        clipped: '.mark-name:lang(ar)',
        contrast: '.mark-name',
        controls: '.opening-feature button',
      });
      expect(gap.problems).toEqual([]);
      expect(
        gap.contrast
          .filter(({ role }) => role !== 'required-graphic')
          .map(({ selector, role }) => `${selector} ${role}`),
      ).toEqual(['bdi text']);
      expect(
        await aloneLabel.evaluate((node) =>
          parseFloat(getComputedStyle(node).fontSize),
        ),
      ).toBeGreaterThanOrEqual(OPENING_SIZE_FLOOR);
      await press(centres);
      expect(await title.innerText()).toBe(NAMED.alone.english);
      expect(await nameMarks(title)).toEqual(ENGLISH_NAME);
      await expect(english).toHaveCount(0);
      expect((await card.innerText()).split(NAMED.alone.english)).toHaveLength(
        2,
      );
      expect(await lineWhole(title)).toBe(true);
      await shot('gap');
    });

/** An invented English name that holds a digit, so that it arrives as a chip. */
const DIGIT_NAME = 'INVENTED-Aster 7';

/** How the English line is set when its name is a chip of published text. */
function englishLineStyle(line: Locator) {
  return line.evaluate((node) => {
    const chip = node.querySelector('[data-fact-chip="reference"]')!;
    const box = getComputedStyle(chip);
    const run = getComputedStyle(chip.querySelector('.chip-num')!);
    return {
      text: node.textContent,
      kind: chip.getAttribute('data-kind'),
      display: box.display,
      edge: box.borderTopWidth,
      ground: box.backgroundColor,
      ownColour: run.color === getComputedStyle(node).color,
      size: run.fontSize,
      weight: run.fontWeight,
    };
  });
}
/** The small second line of the card and the panel, whatever the name holds. */
const QUIET_ENGLISH_LINE = {
  text: DIGIT_NAME,
  kind: 'published_text',
  display: 'inline',
  edge: '0px',
  ground: 'rgba(0, 0, 0, 0)',
  ownColour: true,
  size: `${OPENING_SIZE_FLOOR}px`,
  weight: '400',
};

for (const [width, height] of [
  [390, 844],
  [1440, 900],
] as const)
  test(`english line of a name that holds a digit ${width}`, async ({
    page,
    mounted,
  }) => {
    await page.setViewportSize({ width, height });
    // The centre's English name as the server sends one that holds a digit:
    // one published text of the same record.
    await page.route(
      (url) => url.pathname === '/api/layers/health_centres',
      async (route) => {
        const response = await route.fetch();
        const body: { payload: LayerPayload } = await response.json();
        const feature = body.payload.layers[0]!.features.find(
          (row) => row.name_ar,
        )!;
        feature.name_segments = [
          {
            kind: 'reference',
            referenceKind: 'published_text',
            value: DIGIT_NAME,
            recordId: feature.feature_id.split(':')[1]!,
          },
        ];
        await route.fulfill({ response, json: body });
      },
    );
    await openOpening(page, mounted.origin, 'lang=ar&theme=light');
    await findOpeningPlace(page, NAMED.centre.arabic);
    const centre = page.locator('[data-mark="health_centres"]');
    await (width === 390 ? centre.tap() : centre.click());
    const card = page.locator('.opening-feature');
    expect(await card.locator('h2').innerText()).toBe(NAMED.centre.arabic);
    const inCard = await englishLineStyle(
      card.locator('[data-label="name-english"]'),
    );

    // The same line in the panel of the area scene.
    await page.goto(mounted.origin + '/?lang=ar&theme=light');
    await page.locator('[data-action="guided-story"]').click();
    await page.locator('.stage[data-state="ready"]').waitFor();
    await page.locator('.layer-chooser select').selectOption('health_centres');
    await showInspector(page);
    const plate = page.locator('[data-part="public-layers"]');
    await plate
      .getByRole('button', { name: NAMED.centre.arabic, exact: true })
      .click();
    const panel = plate.locator('[data-part="feature-panel"]');
    expect(await panel.locator('[data-label="name"]').innerText()).toBe(
      NAMED.centre.arabic,
    );
    const inPanel = await englishLineStyle(
      panel.locator('[data-label="name-english"]'),
    );
    expect({ card: inCard, panel: inPanel }).toEqual({
      card: QUIET_ENGLISH_LINE,
      panel: QUIET_ENGLISH_LINE,
    });
  });

for (const language of ['en', 'ar'] as const)
  for (const [width, height] of [
    [390, 844],
    [1440, 900],
  ] as const)
    test(`search by an Arabic name ${width} ${language}`, async ({
      page,
      mounted,
    }) => {
      await page.setViewportSize({ width, height });
      // A whole Arabic name, and the first word of the other one.
      const typed = [NAMED.centre.arabic, 'محطة'] as const;
      const seen: string[] = [];
      page.on('request', (request) => {
        seen.push(request.url() + (request.postData() ?? ''));
      });
      page.on('console', (message) => {
        seen.push(message.text());
      });
      await openOpening(page, mounted.origin, `lang=${language}`);
      const input = page.getByRole('combobox');
      const hit = page.locator('[data-local-hit]');
      const card = page.locator('.opening-feature');
      for (const [query, row] of [
        [typed[0], 'centre'],
        [typed[1], 'station'],
      ] as const) {
        await input.fill(query);
        await input.press('Enter');
        expect(await hit.allTextContents()).toEqual([SHOWN[language][row]]);
        const marks = await nameMarks(hit.locator(':scope > bdi'));
        expect({ lang: marks.lang, dir: marks.dir }).toEqual({
          lang: SHOWN[language].lang,
          dir: SHOWN[language].dir,
        });
        await hit.hover();
        await page.locator('[data-mark]').click();
        expect(await card.locator('h2').innerText()).toBe(SHOWN[language][row]);
        await expect(card.locator('[data-label="name-english"]')).toHaveCount(
          language === 'ar' ? 1 : 0,
        );
        await page.keyboard.press('Escape');
        await expect(card).toHaveCount(0);
        await expect(input).toBeFocused();
        expect(await input.inputValue()).toBe('');
      }
      expect(seen.length).toBeGreaterThan(0);
      for (const query of typed)
        for (const line of seen) {
          expect(line).not.toContain(query);
          expect(line).not.toContain(encodeURIComponent(query));
        }
    });

/** The place and its area, without waiting for the answer action. */
async function pickPlace(page: Page, lang: 'en' | 'ar') {
  await page
    .locator('[data-picker="place"] input')
    .fill(lang === 'en' ? 'INVENTED-Garden' : 'حديقة مخترعة');
  await page.locator('[data-picker="place"] button[type="submit"]').click();
  await page.locator('[data-picker="place"] [data-candidate]').click();
  await page.locator('[data-place-preset="walk-a"]').click();
}
/** What the story of that place sends, as a click on its point does: the
 * stored point of the invented place and the walk preset pressed above. */
const PLACE_STORY = {
  pin: { lat: 1, lon: 1 },
  mode: 'walk',
  cutoff: 5,
} as const;
async function choosePlace(page: Page, lang: 'en' | 'ar') {
  await pickPlace(page, lang);
  await expect(page.locator('[data-action="story-next"]')).toBeEnabled();
}
async function expectNoBusyness(page: Page, lang: 'en' | 'ar') {
  // Count hidden decks and empty cards too. Ordinary layers have their own dates.
  const deck = '[data-context-deck="venue_busyness"]';
  for (const selector of [
    '[data-busyness-place]',
    '.busyness-place',
    '[data-context-tab="venue_busyness"]',
    deck,
    '[data-context-family="venue_busyness"]',
    `${deck} [data-observation]`,
    `${deck} [data-fact-chip]`,
    `${deck} [data-state="NO_DATA"]`,
    `${deck} [data-state="withheld"]`,
    '.context-meta [data-kind="calendar_date"]',
    '[data-caveat="relative_busyness_not_people"]',
    '[data-context-source="busy_besttime"]',
    '[data-record="busy_besttime"]',
    '[data-source="busy_besttime"]',
    '[data-claim="venue_busyness"]',
    '[data-fragment="venue_busyness"]',
    '[data-component="venue_busyness"]',
  ])
    expect.soft(await page.locator(selector).count(), selector).toBe(0);
  for (const label of [
    text(lang, 'story.busyness'),
    'BestTime',
    fragmentField('relative_busyness_not_people', `template_${lang}`),
    fragmentField('context_no_forecast', `template_${lang}`),
    fragmentField('context_compare_venue_busyness', `template_${lang}`),
  ])
    if (label) expect.soft(await page.getByText(label).count(), label).toBe(0);
}

async function selectPublicPlaces(page: Page, lang: 'en' | 'ar') {
  await page.locator('.layer-chooser select').selectOption('public_places');
  // The same listed place and its chain must mount before testing absence.
  // A place named by its record code alone has no button, so the listed
  // place is the one of the fixture that has a published name.
  await expect(
    page.locator(
      '[data-feature="public_places:INVENTED-pub_place_fsq-fsq_place_id"]',
    ),
  ).toBeAttached();
  await expect(
    page.locator(
      '[data-action="source-chain"][data-scope="layer"][data-layer="public_places"]',
    ),
  ).toBeAttached();
  await expectNoBusyness(page, lang);
}

type Mode = 'polygon' | 'distance' | 'walk' | 'drive';
/** Opening to a chosen area of the given mode, ready for the story. */
async function selectArea(
  page: Page,
  origin: string,
  lang: 'en' | 'ar',
  mode: Mode,
  theme: 'dark' | 'light' = 'dark',
  withPlaces = false,
) {
  await page.goto(origin + '/?lang=' + lang + '&theme=' + theme);
  await drawArea(page, lang, mode, withPlaces);
}

async function drawArea(
  page: Page,
  lang: Language,
  mode: Mode,
  withPlaces = false,
) {
  await page.locator('[data-action="guided-story"]').click();
  await page.locator('.stage[data-state="ready"]').waitFor();
  // The places layer is loaded before the drawing, as a visitor would.
  if (withPlaces) await selectPublicPlaces(page, lang);
  await page.evaluate(() => {
    const map = (
      globalThis as unknown as {
        eiiMap: { jumpTo: (options: unknown) => void };
      }
    ).eiiMap;
    map.jumpTo({ center: [1, 1], zoom: 14 });
  });
  await page.locator('.drawing-disclosure > summary').click();
  await page
    .locator(
      `[data-tool="${mode === 'polygon' ? 'polygon' : mode === 'distance' ? 'radius' : 'travel'}"]`,
    )
    .click();
  if (mode !== 'polygon') {
    await page.locator('.drawing-disclosure > summary').click();
    await page
      .locator(
        `[data-preset="${mode === 'distance' ? 'distance-b' : mode === 'walk' ? 'walk-c' : 'drive-c'}"]`,
      )
      .click();
  }
  const overlay = page.locator('[data-part="area-overlay"]');
  const box = await overlay.boundingBox();
  if (!box) throw new Error('map overlay missing');
  const x = box.width / 2,
    y = box.height / 2;
  if (mode === 'polygon') {
    for (const [dx, dy] of [
      [-100, 80],
      [100, 80],
      [0, -100],
    ])
      await overlay.click({ position: { x: x + dx!, y: y + dy! } });
    await page.locator('[data-part="knob"]').first().click();
    await expect(overlay).toHaveAttribute('data-closed', 'yes');
    const knob = page.locator('[data-part="knob"]').nth(1);
    const before = await knob.getAttribute('style');
    await knob.click();
    await overlay.click({ position: { x: x + 140, y: y + 100 } });
    expect(await knob.getAttribute('style')).not.toBe(before);
  } else await overlay.click({ position: { x, y } });
  await page.locator('.drawing-disclosure > summary').click();
  await page.locator('[data-part="use-area"]').click();
  await expect(page.locator('[data-action="story-next"]')).toBeEnabled();
}
const WIDER_EN = 'The dashed line marks the wider context area.';
const WIDER_AR = 'الخط المتقطّع يحدّد منطقة السياق الأوسع.';
type Outline = { type: string; coordinates: number[][][] };
/** Ring and legend together; the ring is dashed and lies on exactly `outline`. */
async function expectRing(page: Page, lang: 'en' | 'ar', outline: Outline) {
  await expect(page.locator('.stage')).toHaveAttribute(
    'data-directive',
    'rings',
  );
  const ring = page.locator('[data-part="context-ring"]');
  await expect(ring).toHaveCount(1);
  await expect(page.locator('[data-part="context-area"]')).toHaveText(
    lang === 'en' ? WIDER_EN : WIDER_AR,
  );
  await expect(page.locator('[data-part="context-area"]')).toHaveAttribute(
    'dir',
    lang === 'en' ? 'ltr' : 'rtl',
  );
  const line = ring.locator('.context-ring-line');
  expect(
    await line.evaluate((node) => getComputedStyle(node).strokeDasharray),
  ).toBe('6px, 4px');
  expect(outline.type).toBe('Polygon');
  const gap = () =>
    line.evaluate((node, ringCoordinates) => {
      const map = (
        globalThis as unknown as {
          eiiMap: { project: (p: number[]) => { x: number; y: number } };
        }
      ).eiiMap;
      const drawn = (node.getAttribute('points') ?? '')
        .split(' ')
        .map((pair) => pair.split(',').map(Number));
      if (drawn.length !== ringCoordinates.length) return Infinity;
      return Math.max(
        ...ringCoordinates.map((point, index) => {
          const screen = map.project(point);
          const [x, y] = drawn[index]!;
          return Math.max(Math.abs(screen.x - x!), Math.abs(screen.y - y!));
        }),
      );
    }, outline.coordinates[0]!);
  // The camera may still settle; the drawn ring follows each view revision.
  await expect.poll(gap).toBeLessThan(1);
  // The wider ring is framed on the stage, not left off screen.
  const inside = async () => {
    const stage = (await page.locator('.stage').boundingBox())!;
    const drawn = (await ring.boundingBox())!;
    return (
      drawn.x >= stage.x &&
      drawn.y >= stage.y &&
      drawn.x + drawn.width <= stage.x + stage.width &&
      drawn.y + drawn.height <= stage.y + stage.height
    );
  };
  await expect.poll(inside).toBe(true);
}
async function expectNoRing(page: Page) {
  await expect(page.locator('.stage')).toHaveAttribute(
    'data-directive',
    'none',
  );
  await expect(page.locator('[data-part="context-ring"]')).toHaveCount(0);
  await expect(page.locator('[data-part="context-area"]')).toHaveCount(0);
}
const CHOSEN_EN = 'This card is for the area you chose.';
const CHOSEN_AR = 'هذه البطاقة تخص المنطقة التي اخترتها.';
// Chromium may drop the body of an answer the page has let go before the test
// reads it. The same address is then read once more and checked in full.
async function readBody(page: Pick<Page, 'request'>, response: Response) {
  try {
    return await response.json();
  } catch (error) {
    if (
      !String(error).includes('No data found for resource') ||
      response.request().method() !== 'GET'
    )
      throw error;
    const again = await page.request.get(response.url());
    expect(again.status(), response.url()).toBe(response.status());
    return again.json();
  }
}

function watch(page: Page, origin: string, opening = false) {
  const forbidden: string[] = [];
  const chainIds = new Set<string>();
  const facts = new Set<string>();
  const routes = new Set<string>();
  // Keep both the last status by path and every raw response in event order.
  const fonts = new Map<string, number>();
  const fontEvents: Array<{ path: string; status: number }> = [];
  page.on('request', (req) => {
    const url = new URL(req.url());
    if (url.protocol === 'http:' || url.protocol === 'https:') {
      if (url.origin !== origin || url.pathname === '/api/ask')
        forbidden.push(req.url());
      routes.add(url.pathname);
    }
  });
  function checkFacts(value: unknown) {
    if (!value || typeof value !== 'object') return;
    if ('facts' in value) {
      expect(Array.isArray(value.facts)).toBe(true);
      for (const fact of value.facts as Fact[]) checkFact(fact);
    }
    if (
      'fact_id' in value &&
      ('input_classes' in value ||
        'lineage_ref' in value ||
        'provenance' in value)
    ) {
      // Layer features reference a fact but carry no input_classes of their own.
      if ('feature_id' in value) expect(value.provenance).toBe('public');
      else checkFact(value as Fact);
    }
    for (const [key, child] of Object.entries(value))
      if (key !== 'facts') checkFacts(child);
  }
  function checkFact(fact: Fact) {
    expect(fact.provenance, 'opening fact provenance').toBe('public');
    expect(fact.input_classes, 'opening fact input_classes').toEqual([
      'public',
    ]);
    facts.add(fact.fact_id);
  }
  async function checkResponse(response: Response) {
    const url = new URL(response.url());
    if (url.pathname.startsWith('/fonts/')) {
      fontEvents.push({ path: url.pathname, status: response.status() });
      fonts.set(url.pathname, response.status());
    }
    if (!response.ok()) return;
    if (
      /^\/api\/(layers|tools)\//.test(url.pathname) ||
      (opening &&
        url.pathname.startsWith('/api/') &&
        response.headers()['content-type']?.includes('json'))
    ) {
      const body = await readBody(page, response);
      if (opening) checkFacts(body);
      else for (const fact of body.facts ?? []) checkFact(fact);
    }
    if (url.pathname.startsWith('/api/facts/')) {
      const chain = await readBody(page, response);
      expect(chain.lineage.method).toBeTruthy();
      expect(chain.lineage.methodVersion).toBeTruthy();
      for (const source of chain.sources) {
        expect(source.sha256).toMatch(/^[a-f0-9]{64}$/);
        expect(source.publisher).toBeTruthy();
        expect(source.licenceOrTerms).toBeTruthy();
      }
      chainIds.add(chain.fact_id);
    }
  }
  // Observe rejections immediately, even if the test is still driving the page.
  const pending: Promise<[PromiseSettledResult<void>]>[] = [];
  function onResponse(response: Response) {
    pending.push(Promise.allSettled([checkResponse(response)]));
  }
  page.on('response', onResponse);
  async function drain(final = true) {
    const results = [];
    // Array iteration includes checks appended while an earlier read awaits.
    for (const check of pending) results.push(...(await check));
    pending.length = 0;
    if (final) page.off('response', onResponse);
    for (const result of results)
      if (result.status === 'rejected') throw result.reason;
  }
  return { forbidden, facts, chainIds, routes, fonts, fontEvents, drain };
}

test('a dropped answer is read again and never skipped', async () => {
  const lost = new Error('Protocol error: No data found for resource');
  const answer = (method: string, error: Error) =>
    ({
      json: () => Promise.reject(error),
      request: () => ({ method: () => method }),
      status: () => 200,
      url: () => 'http://127.0.0.1/api/facts/INVENTED',
    }) as unknown as Response;
  const server = (status: number) =>
    ({
      request: {
        get: async () => ({ status: () => status, json: async () => 'again' }),
      },
    }) as unknown as Page;
  expect(await readBody(server(200), answer('GET', lost))).toBe('again');
  await expect(readBody(server(404), answer('GET', lost))).rejects.toThrow();
  await expect(readBody(server(200), answer('POST', lost))).rejects.toThrow(
    lost.message,
  );
  const other = new Error('not JSON');
  await expect(readBody(server(200), answer('GET', other))).rejects.toThrow(
    other.message,
  );
});

test('opening checks fact and input provenance on other JSON routes', async ({
  page,
}) => {
  const origin = 'http://127.0.0.1';
  const url = origin + '/api/INVENTED';
  for (const field of ['provenance', 'input_classes']) {
    const fact = {
      fact_id: 'INVENTED',
      provenance: 'public',
      input_classes: ['public'],
      [field]: field === 'provenance' ? 'synthetic' : ['synthetic'],
    };
    await page.route(url, (route) =>
      route.fulfill({ json: { nested: { facts: [fact] } } }),
    );
    const seen = watch(page, origin, true);
    await page.goto(url);
    await expect(seen.drain()).rejects.toThrow(`opening fact ${field}`);
    await page.unroute(url);
  }
});
function fontResponseFailures(
  events: Array<{ path: string; status: number }>,
): string[] {
  return events
    .filter((event) => event.status !== 200)
    .map((event) => `${event.path} ${event.status}`);
}

function cloneFontEvents(
  events: Array<{ path: string; status: number }>,
): Array<{ path: string; status: number }> {
  return events.map((event) => ({ path: event.path, status: event.status }));
}

function mimeToken(header: string | undefined): string {
  return (header ?? '').split(';')[0]?.trim() ?? '';
}

async function waitForSettledOpeningOrAlert(page: Page): Promise<void> {
  await expect
    .poll(async () => {
      const scenes = await page.locator('[data-scene="opening"]').count();
      const alerts = await page.getByRole('alert').count();
      return scenes + alerts;
    })
    .toBeGreaterThan(0);
}

test.describe(() => {
  // Observe a late body error in this test's teardown, even if watch
  // abandoned its listener. This cannot keep the context open.
  let read: Promise<unknown> | undefined;
  test.afterEach(async () => {
    await read;
  });

  test('late listener read is awaited before the test ends', async ({
    page,
  }) => {
    const origin = 'http://127.0.0.1';
    const id = 'INVENTED-late';
    const tool = origin + '/api/tools/' + id;
    const chain = origin + '/api/facts/' + id;
    await page.route(tool, (route) =>
      route.fulfill({
        json: {
          facts: [
            { fact_id: id, provenance: 'public', input_classes: ['public'] },
          ],
        },
      }),
    );
    await page.route(chain, (route) =>
      route.fulfill({
        json: {
          fact_id: id,
          lineage: { method: 'INVENTED', methodVersion: 'v1' },
          sources: [],
        },
      }),
    );

    // Hold the real body read until the last turn of the test. Without a
    // drain, teardown starts in that turn and the read follows context close.
    const gate = Promise.withResolvers<void>();
    let closing = Promise.resolve();
    read = undefined;
    page.once('response', (response) => {
      const json = response.json.bind(response);
      async function heldBody() {
        await gate.promise;
        await closing;
        const body = await json();
        // A second response arrives while the first check is still pending.
        await page.goto(chain);
        return body;
      }
      response.json = () => (read = heldBody());
    });
    const seen = watch(page, origin);
    await page.goto(tool);
    expect(read).toBeDefined();
    expect(seen.facts.size).toBe(0);
    gate.resolve();
    await seen.drain().then(() => {
      expect(seen.facts.has(id)).toBe(true);
      expect(seen.chainIds.has(id)).toBe(true);
      expect(seen.routes.has(new URL(chain).pathname)).toBe(true);
      expect(seen.forbidden).toEqual([]);
    });
    closing = page.context().close();
    await closing;
  });
});

for (const lang of ['en', 'ar'] as const) {
  test(`Public opening to selected-area evidence and reset (${lang})`, async ({
    page,
    mounted,
  }) => {
    const seen = watch(page, mounted.origin);
    await page.goto(mounted.origin + '/?lang=' + lang);
    await expect(page.locator('[data-scene="opening"] h1')).toBeVisible();
    await expect(page.locator('[data-journey]')).toHaveCount(0);
    await expect(page.locator('[data-question]')).toHaveCount(3);
    const topics = page.locator('[data-topics]');
    await topics.press('Enter');
    for (const key of [
      'electricity_growth',
      'health_centres',
      'planned_rail',
      'land_prices',
      'sale_prices',
      'building_permits',
      'foreign_projects',
    ])
      await expect(page.locator(`[data-topic="${key}"]`).first()).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(topics).toBeFocused();
    await expect(
      page.locator('[data-fragment="opening_electricity_unavailable"]'),
    ).toHaveCount(0);
    await expect(page.locator('[data-fact-chip="value"]')).toHaveCount(0);
    await page.locator('[data-action="guided-story"]').click();
    await page.locator('.stage[data-state="ready"]').waitFor();
    await choosePlace(page, lang);
    const populationPath = '/api/tools/population_age_sex';
    const nextPopulation = () =>
      page.waitForRequest(
        (req) =>
          req.method() === 'POST' &&
          new URL(req.url()).pathname === populationPath,
      );
    const chains = new Map<string, Response>();
    const populationPosts: unknown[] = [];
    page.on('request', (req) => {
      if (new URL(req.url()).pathname === populationPath)
        populationPosts.push(req.postDataJSON());
    });
    page.on('response', (res) => {
      const path = new URL(res.url()).pathname;
      if (path.startsWith('/api/facts/')) chains.set(path, res);
    });
    const events = page.waitForResponse('**/api/answers/*/events');
    const initial = nextPopulation();
    await page.locator('[data-action="story-next"]').click();
    const frames = readStoryFrames(await (await events).text());
    const fly = frames.find(
      (frame) => frame.kind === 'stage' && frame.data.directive === 'fly',
    );
    const { area_id } = fly!.data.target as { area_id: string };
    expect(area_id).toBeTruthy();
    const original = await initial;
    expect(original.postDataJSON()).toEqual({ area_id, split: 'none' });
    await expect(
      page.locator('[data-context-family="night_lights"]'),
    ).toBeVisible();
    await page.locator('[data-context-tab="population_age_sex"]').click();
    await expect(
      page.locator('[data-context-family="population_age_sex"]').first(),
    ).toBeVisible();
    type Sex = 'none' | 'female' | 'male';
    type Population = {
      facts: Fact[];
      payload: { entries: { fact_id: string; age_band: string; sex: Sex }[] };
    };
    const totals: Population = await (await original.response())!.json();
    const [first, second] = totals.payload.entries;
    assert(first && second && first.age_band !== second.age_band);
    const deck = page.locator('[data-context-deck="population_age_sex"]');
    const population = deck.locator('article');
    const label = (sex: Sex) =>
      fragmentField('context_' + sex, 'template_' + lang)!;
    const choice = (sex: Sex) =>
      deck.getByRole('button', { name: label(sex), exact: true });
    const band = (age: string) =>
      deck
        .locator('.context-options')
        .getByRole('button', { name: age, exact: true });

    async function checkPopulation(body: Population, sex: Sex, age: string) {
      const entry = body.payload.entries.find(
        (row) => row.sex === sex && row.age_band === age,
      );
      assert(entry);
      const fact = body.facts.find((row) => row.fact_id === entry.fact_id);
      assert(fact);
      expect(fact.geography.area_id).toBe(area_id);
      const value = population.locator('[data-fact-chip="value"]');
      await expect(value).toHaveAttribute('data-fact-id', fact.fact_id);
      await expect(value.locator('.chip-num')).toHaveText(
        formatted(fact.value, fact.unit, lang),
      );
      await expect(choice(sex)).toHaveAttribute('aria-pressed', 'true');
      await expect(band(age)).toHaveAttribute('aria-pressed', 'true');
      const meta = population.locator('.context-meta');
      await expect(meta.getByText(label(sex), { exact: true })).toBeVisible();
      await expect(meta.locator('[data-kind="published_text"]')).toHaveText(
        age,
      );
      const year = population.locator('[data-kind="calendar_year"]');
      await expect(year).toHaveAttribute('data-record', fact.fact_id);
      await expect(year).toHaveText(
        formatted(fact.period, 'calendar_year', lang),
      );
      const chain = chains.get(`/api/facts/${fact.fact_id}/lineage`);
      assert(chain);
      expect(await chain.json()).toMatchObject({
        fact_id: fact.fact_id,
        binding: { qualifiers: { age_band: age, sex } },
        lineage: {
          lineageId: fact.lineage_ref,
          tableName: 'pub_pop_agesex_grid',
        },
      });
      await value.click();
      await expect(page.getByRole('dialog')).toHaveAttribute(
        'data-fact-id',
        fact.fact_id,
      );
      await page.keyboard.press('Escape');
      await expect(value).toBeFocused();
      return fact.fact_id;
    }

    await deck.locator('.context-options summary').press('Enter');
    await expect(band(first.age_band)).toHaveAttribute('aria-pressed', 'true');
    await band(second.age_band).press('Space');
    await expect(choice('female')).toBeVisible();
    const total = await checkPopulation(totals, 'none', second.age_band);
    expect(populationPosts).toEqual([{ area_id, split: 'none' }]);
    const followUp = nextPopulation();
    await choice('female').click();
    const request = await followUp;
    expect(request.postDataJSON()).toEqual({ area_id, split: 'sex' });
    const split: Population = await (await request.response())!.json();
    const female = await checkPopulation(split, 'female', second.age_band);
    await choice('male').press('Enter');
    const male = await checkPopulation(split, 'male', second.age_band);
    expect(male).not.toBe(female);
    await band(first.age_band).press('Enter');
    await checkPopulation(split, 'male', first.age_band);
    await choice('female').press('Space');
    await checkPopulation(split, 'female', first.age_band);
    await band(second.age_band).press('Enter');
    await choice('none').press('Enter');
    expect(await checkPopulation(totals, 'none', second.age_band)).toBe(total);
    await expectNoBusyness(page, lang);
    await page.locator('[data-context-tab="night_lights"]').click();
    await expect(page.locator('[role="alert"]')).toHaveCount(0);
    const chip = page.locator(
      '[data-context-family="night_lights"] [data-fact-chip="value"]',
    );
    const id = await chip.getAttribute('data-fact-id');
    const digits = await chip.locator('.chip-num').innerText();
    const card = page.locator('[data-context-family="night_lights"]');
    await card.locator('[data-context-level="comparison"] > button').click();
    await card.locator('[data-context-level="evidence"] > button').click();
    await expect(
      card.locator('[data-context-level="comparison"] [data-fact-chip]'),
    ).toHaveCount(0);
    await expect(
      card.locator('[data-context-level="comparison"] > div'),
    ).toHaveAttribute('data-fact-id', id!);
    await chip.click();
    await expect(page.getByRole('dialog')).toHaveAttribute('data-fact-id', id!);
    await page.keyboard.press('Escape');
    await expect(chip).toBeFocused();
    await page.locator('[data-action="language"]').click();
    await expect(page.locator('html')).toHaveAttribute(
      'lang',
      lang === 'en' ? 'ar' : 'en',
    );
    await expect(chip).toHaveAttribute('data-fact-id', id!);
    await expect(chip.locator('.chip-num')).toHaveText(digits);
    await expect(page.locator('.stage')).toHaveAttribute('dir', 'ltr');
    await seen.drain(false); // Keep watching through reset and the egress plant.
    expect(seen.chainIds.has(id!)).toBe(true);
    for (const route of [
      '/api/tools/resolve',
      '/api/tools/make_area',
      '/api/playbooks/site_check',
      '/api/tools/night_lights',
      '/api/tools/population_age_sex',
      '/tiles/basemap.pmtiles',
    ])
      expect(seen.routes.has(route), route).toBe(true);
    // The story of a named place starts from its stored point: no outline of
    // the place is registered as a drawn shape.
    expect(seen.routes.has('/api/areas/shapes'), 'namedPlaceNoShapeProof').toBe(
      false,
    );
    expect(
      [...seen.routes].some((route) => route.startsWith('/fonts/')),
      'storyGlyphPathProof',
    ).toBe(true);
    expect(seen.fonts.size, 'storyGlyphStatusPresenceProof').toBeGreaterThan(0);
    for (const [route, status] of seen.fonts) expect(status, route).toBe(200);
    const orderedEvents = cloneFontEvents(seen.fontEvents);
    expect(
      fontResponseFailures(orderedEvents),
      'orderedFontResponseProof',
    ).toEqual([]);
    expect(
      fontResponseFailures([
        { path: '/fonts/INVENTED-order.pbf', status: 404 },
        { path: '/fonts/INVENTED-order.pbf', status: 200 },
      ]),
      'orderedFontFirstFailureProof',
    ).toEqual(['/fonts/INVENTED-order.pbf 404']);
    expect(seen.forbidden, 'storyEmptyBeforeResetProof').toEqual([]);
    await page.locator('[data-action="story-reset"]').click();
    await expect(page.locator('[data-scene="opening"]')).toBeVisible();
    await expect(page.locator('[data-context-family]')).toHaveCount(0);
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await expect(page.locator('[data-part="outline"]')).toHaveCount(0);
    await expect(deck).toHaveCount(0);
    await expect(
      page.locator(`[data-fact-id="${female}"], [data-fact-id="${male}"]`),
    ).toHaveCount(0);
    // Caught same-origin model attempts are still recorded and rejected.
    await page.evaluate(
      "fetch('/api/ask', { method: 'POST' }).catch(() => undefined)",
    );
    await seen.drain();
    expect(seen.forbidden, 'caughtSameOriginAskCountProof').toHaveLength(1);
    expect(seen.forbidden, 'caughtSameOriginAskUrlProof').toEqual([
      `${mounted.origin}/api/ask`,
    ]);
    expect(mounted.work, 'providerAttemptTeardownProof').toBeTruthy();
  });
}

// Observe the mounted page's own lineage reads before the layer appears.
async function openPublicLayer(
  page: Page,
  origin: string,
  lang: Language,
  key: 'fdi_projects' | 'public_places',
) {
  const seen = watch(page, origin);
  await page.goto(origin + '/?lang=' + lang);
  await page.locator('[data-action="guided-story"]').click();
  await page.locator('.stage[data-state="ready"]').waitFor();
  const chains = new Map<string, Response>();
  const remember = (res: Response) => {
    const path = new URL(res.url()).pathname;
    if (path.startsWith('/api/facts/')) chains.set(path, res);
  };
  page.on('response', remember);
  const pending = page.waitForResponse(
    (res) => new URL(res.url()).pathname === '/api/layers/' + key,
  );
  if (key === 'public_places') await selectPublicPlaces(page, lang);
  else await page.locator('.layer-chooser select').selectOption(key);
  const response = await pending;
  expect(response.status()).toBe(200);
  const { payload, facts }: { payload: LayerPayload; facts: Fact[] } =
    await response.json();
  expect(payload.layers.map((row) => row.key)).toEqual([key]);
  const layer = payload.layers[0]!;
  const action = page.locator(
    `[data-action="source-chain"][data-scope="layer"][data-layer="${key}"]`,
  );
  await expect(action).toBeAttached();
  page.off('response', remember);
  await seen.drain();
  expect(seen.forbidden).toEqual([]);
  const chainId = layer.source_chain_fact_id;
  expect(seen.chainIds.has(chainId)).toBe(true);
  const chain = chains.get(`/api/facts/${chainId}/lineage`)!;
  const plate = page.locator('[data-part="public-layers"]');
  await expect(plate).toHaveAttribute('lang', lang);
  await expect(plate).toHaveAttribute('dir', lang === 'ar' ? 'rtl' : 'ltr');
  return { page, lang, plate, layer, payload, facts, action, chain };
}

type MountedLayer = Awaited<ReturnType<typeof openPublicLayer>>;

async function pickPoint(page: Page, point: readonly [number, number]) {
  // Leave the inspector closed until the real canvas click has landed.
  const position = await page.evaluate(async ([lng, lat]) => {
    const map = Reflect.get(globalThis, 'eiiMap') as MapLibreMap;
    map.jumpTo({ center: [lng, lat], zoom: 19 });
    await map.once('render');
    const { x, y } = map.project([lng, lat]);
    return { x, y };
  }, point);
  await page.locator('.stage-host .maplibregl-canvas').click({ position });
}

async function showInspector(page: Page) {
  await page.locator('.layer-inspector > summary').click();
  await expect(page.locator('[data-part="public-layers"]')).toBeVisible();
}

function segmentText(parts: readonly TextSegment[]) {
  return parts
    .map((part) => (part.kind === 'plain' ? part.text : part.value))
    .join('');
}

function formatted(value: Fact['value'], unit: string, lang: Language) {
  const result = formatFactValue(value, unit, lang);
  assert(result.ok);
  return result.text;
}

async function expectChipNumeralsOnly(scope: Locator) {
  const remaining = await scope.evaluate((root) => {
    const copy = root.cloneNode(true) as Element;
    copy.querySelectorAll('[data-fact-chip]').forEach((chip) => chip.remove());
    return copy.textContent;
  });
  expect(remaining).not.toMatch(/\p{N}/u);
}

async function expectDate(
  scope: Locator,
  record: string,
  date: string,
  lang: Language,
) {
  const chip = scope.locator(
    `[data-fact-chip="reference"][data-state="ready"][data-kind="calendar_date"][data-record="${record}"]`,
  );
  expect(await chip.allTextContents(), record).toEqual([
    formatted(date, 'calendar_date', lang),
  ]);
  await expect(chip).toBeVisible();
}

async function expectLayerChain(
  { page, action, layer, facts, chain, lang }: MountedLayer,
  table: 'fdi_projects' | 'pub_place',
) {
  const id = layer.source_chain_fact_id;
  const {
    fact_id,
    lineage,
    sources,
  }: {
    fact_id: string;
    lineage: LineageRow;
    sources: SourceRow[];
  } = await chain.json();
  expect(fact_id).toBe(id);
  expect(lineage).toMatchObject({
    lineageId: facts.find((fact) => fact.fact_id === id)!.lineage_ref,
    tableName: table,
    sourceIds: [layer.source_id],
  });
  expect(sources.map((source) => source.sourceId)).toEqual(lineage.sourceIds);
  const source = sources[0]!;
  expect(source.retrievalDate).toBe('2026-01-02');
  expect(source.termsReadOn).toBe('2026-04-05');

  let opener = action;
  await action.click();
  if (table === 'pub_place') {
    // Places rest on two tables, so the layer action lists their chains first.
    await expect(action).toHaveAttribute('aria-expanded', 'true');
    opener = page.locator('[data-scope="lineage"]').filter({
      has: page.locator(`[data-record="${lineage.lineageId}"]`),
    });
    await expect(opener).toHaveCount(1);
    await opener.click();
  }
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await expect(dialog).toHaveAttribute('data-fact-id', id);
  expect(lineage.method).toMatch(/\S/);
  expect(lineage.methodVersion).toMatch(/\S/);
  await expect(dialog.locator('[data-part="table"]')).toHaveCount(0);
  const method = dialog.locator('[data-part="method"]');
  await expect(method).toHaveAttribute('data-method', lineage.method);
  await expect(method.locator('[data-fact-chip="reference"]')).toHaveCount(0);
  const row = dialog.locator('[data-part="source"]');
  await expect(row).toHaveCount(1);
  for (const [key, value] of [
    ['drawer.retrieved', source.retrievalDate],
    ['drawer.termsReadOn', source.termsReadOn],
  ] as const) {
    const label = row.getByText(text(lang, key), { exact: true });
    await expect(label).toBeVisible();
    await expectDate(label.locator('..'), source.sourceId, value, lang);
  }
  await expectChipNumeralsOnly(dialog);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(opener).toBeFocused();
}

async function openFdi(page: Page, origin: string, lang: Language) {
  const mounted = await openPublicLayer(page, origin, lang, 'fdi_projects');
  const { layer, facts, plate } = mounted;
  expect(layer.features).toHaveLength(1);
  const project = layer.features[0]!;
  const row = plate.locator(
    `[data-part="fdi-list"] [data-project="${project.feature_id}"]`,
  );
  const card = plate.locator(`[data-project-card="${project.feature_id}"]`);
  const byId = new Map(facts.map((fact) => [fact.fact_id, fact]));
  const slots = {
    capex_value: byId.get(project.capex_fact_id!)!,
    jobs: byId.get(project.jobs_fact_id!)!,
    lon: byId.get(project.lon_fact_id!)!,
    lat: byId.get(project.lat_fact_id!)!,
    announced: byId.get(project.announced!.recordId)!,
  };
  return { ...mounted, project, row, card, slots };
}

async function expectSlot(
  scope: Locator,
  field: string,
  fact: Fact,
  lang: Language,
) {
  const chip = scope.locator(
    `[data-field="${field}"] [data-fact-chip="value"]`,
  );
  await expect(chip).toBeVisible();
  await expect(chip).toHaveAttribute('data-state', 'ready');
  await expect(chip).toHaveAttribute('data-fact-id', fact.fact_id);
  await expect(chip.locator('.chip-num')).toHaveText(
    formatted(fact.value, fact.unit, lang),
  );
  const unit = unitWord(lang, fact.unit);
  await expect(chip.locator('.chip-unit')).toHaveText(unit ? [unit] : []);
}

for (const lang of ['en', 'ar'] as const) {
  test(`P1 ${lang}: FDI map pick and list show every published field without firm lookup`, async ({
    page,
    mounted,
  }) => {
    const { plate, payload, row, card, project, slots } = await openFdi(
      page,
      mounted.origin,
      lang,
    );
    expect(payload.company_search).toBeUndefined();
    expect(await row.getAttribute('data-mark')).toBe('yes');
    expect(project.position).toEqual([1, 1]);
    expect(project.position).toEqual([slots.lon.value, slots.lat.value]);
    for (const fact of [slots.lon, slots.lat])
      expect(fact).toMatchObject({
        provenance: 'public',
        unit: 'decimal_degree',
      });
    expect(slots.announced).toMatchObject({
      unit: 'calendar_date',
      value: project.announced!.value,
    });
    // A default card already exists. Only the map pick creates this panel.
    const selected = plate.locator(
      '[data-part="feature-panel"][data-layer="fdi_projects"]',
    );
    await expect(selected).toHaveCount(0);
    await pickPoint(page, project.position!);
    // The press itself opens the evidence: no second press on its heading.
    await expect(plate).toBeVisible();
    await expect(selected.locator('[data-fact-chip="value"]')).toHaveAttribute(
      'data-fact-id',
      project.fact_id!,
    );
    await expect(
      plate.locator(
        'input, textarea, [role="searchbox"], [role="textbox"], [contenteditable="true"]',
      ),
    ).toHaveCount(0);
    for (const scope of [row, card]) {
      await expect(scope).toBeVisible();
      for (const field of FDI_WORD_FIELDS) {
        const parts = project.field_segments![field]!;
        const slot = scope.locator(`[data-field="${field}"]`);
        await expect(slot).toBeVisible();
        expect(await slot.textContent(), field).toBe(segmentText(parts));
        for (const part of parts)
          if (part.kind === 'reference')
            await expect(
              slot.locator('[data-fact-chip="value"][data-state="ready"]'),
            ).toHaveAttribute('data-fact-id', part.recordId);
      }
      for (const [field, fact] of Object.entries(slots)) {
        await expectSlot(scope, field, fact, lang);
        if (field !== 'announced')
          await expect(
            scope.locator(
              `[data-field="${field}"] [data-fact-chip="reference"][data-kind="calendar_year"][data-state="ready"]`,
            ),
          ).toHaveText(formatted(project.year!, 'calendar_year', lang));
      }
    }
    await expectChipNumeralsOnly(plate);
  });

  test(`P2 ${lang}: FDI credits are collapsed on card, list and legend`, async ({
    page,
    mounted,
  }) => {
    const { plate, payload, project } = await openFdi(
      page,
      mounted.origin,
      lang,
    );
    await showInspector(page);
    const credits = payload.credits!;
    const source = payload.sources[0]!;
    expect(credits.publisher).toEqual(source.publisher);
    expect(credits.gatherer).toEqual(source.attribution);
    expect(credits.read_on).toBe(source.retrievalDate);
    expect(credits.read_on.slice(0, 4)).not.toBe(project.year);
    const details = plate.locator('details[data-part="fdi-credits"]');
    expect(
      await details.evaluateAll((nodes: HTMLDetailsElement[]) =>
        nodes.map(({ dataset, open }) => [dataset.surface, open]),
      ),
    ).toEqual([
      ['card', false],
      ['list', false],
      ['legend', false],
    ]);
    for (const surface of ['card', 'list', 'legend']) {
      const credit = plate.locator(
        `details[data-part="fdi-credits"][data-surface="${surface}"]`,
      );
      await credit.locator('summary').click();
      await expect(credit).toHaveJSProperty('open', true);
      for (const field of ['publisher', 'gatherer'] as const) {
        const value = credit.locator(`[data-credit-field="${field}"]`);
        await expect(value).toBeVisible();
        await expect(value).toHaveText(segmentText(credits[field]));
      }
      const link = credit.getByRole('link');
      await expect(link).toHaveText(text(lang, 'layers.fdi.dashboard'));
      await expect(link).toHaveAttribute('href', credits.dashboard_url);
      await expectDate(credit, `fdi-read-on-${surface}`, credits.read_on, lang);
      for (const key of ['estimates', 'coverage'] as const) {
        const sentence = credit.locator(`[data-caveat="fdi_${key}_sentence"]`);
        await expect(sentence).toBeVisible();
        await expect(sentence).toHaveText(
          text(lang, `layers.fdi.caveat.${key}`),
        );
      }
      await expectChipNumeralsOnly(credit);
    }
  });

  test(`P3 ${lang}: capital and jobs stay separate announced estimates`, async ({
    page,
    mounted,
  }) => {
    const { plate, project, row, card, slots } = await openFdi(
      page,
      mounted.origin,
      lang,
    );
    await showInspector(page);
    expect(slots.capex_value.unit).toBe('usd_million');
    expect(slots.jobs.unit).toBe('announced_jobs');
    for (const scope of [card, row]) {
      for (const field of ['capex_value', 'jobs'] as const)
        await expectSlot(scope, field, slots[field], lang);
      const label = scope.locator('[data-label="announced"]');
      expect(await label.allTextContents()).toEqual([
        text(lang, 'layers.fdi.announced'),
      ]);
      await expect(label).toBeVisible();
    }
    await expect(
      page.locator(
        '[data-part="visitor-counts"], [data-part="estimated-people"]',
      ),
    ).toHaveCount(0);
    // Account for every figure, including a total added as a separate chip.
    const wordIds = FDI_WORD_FIELDS.flatMap((field) =>
      project.field_segments![field]!.flatMap((part) =>
        part.kind === 'reference' ? [part.recordId] : [],
      ),
    );
    const ids = [
      ...wordIds,
      ...Object.values(slots).map((fact) => fact.fact_id),
    ];
    const figures = plate.locator(
      '[data-fact-chip]:not([data-fact-chip="reference"])',
    );
    expect(
      await figures.evaluateAll((chips) =>
        chips.map((chip) => chip.getAttribute('data-fact-id')),
      ),
    ).toEqual([...ids, ...ids]);
    await expectChipNumeralsOnly(plate);
  });

  test(`P4 ${lang}: FDI chain distinguishes retrieval, terms and announcement dates`, async ({
    page,
    mounted,
  }) => {
    const fdi = await openFdi(page, mounted.origin, lang);
    await showInspector(page);
    expect(fdi.slots.announced.value).toBe('2025-01-02');
    await expectSlot(fdi.card, 'announced', fdi.slots.announced, lang);
    await expectLayerChain(fdi, 'fdi_projects');
  });

  test(`P5 ${lang}: place map pick, source chain and dated FSQ credit`, async ({
    page,
    mounted,
  }) => {
    const places = await openPublicLayer(
      page,
      mounted.origin,
      lang,
      'public_places',
    );
    const { plate, layer, payload } = places;
    // These three points coincide. The last drawn point is on top.
    expect(layer.features.map((item) => item.position)).toEqual([
      [1, 1],
      [1, 1],
      [1, 1],
    ]);
    const point = layer.features.at(-1)!;
    const panel = plate.locator(
      '[data-part="places-panel"][data-layer="public_places"]',
    );
    await expect(panel).toHaveCount(0);
    await pickPoint(page, point.position!);
    // The press itself opens the evidence: no second press on its heading.
    await expect(plate).toBeVisible();
    await expect(panel).toBeVisible();
    await expect(panel.locator('[data-label="name"]')).toHaveText(
      segmentText(point.name_segments!),
    );
    await expect(panel.locator('[data-fact-chip="value"]')).toHaveAttribute(
      'data-fact-id',
      point.fact_id!,
    );
    const source = payload.sources.find(
      (item) => item.sourceId === point.source_id,
    )!;
    const release = source.sourceRelease!;
    expect(release).toMatchObject({
      referenceKind: 'calendar_date',
      value: '2025-01-10',
    });
    expect(source.retrievalDate).toBe('2026-01-02');
    const credit = plate.locator(
      `[data-credit="public_places"][data-source="${source.sourceId}"]`,
    );
    await expect(credit).toBeVisible();
    expect(await credit.getAttribute('data-retrieved')).toBe(
      source.retrievalDate,
    );
    await expectDate(credit, source.sourceId, source.retrievalDate, lang);
    await expectDate(credit, release.recordId, release.value, lang);
    await expect(credit.locator('[data-fact-chip]')).toHaveCount(2);
    await expectChipNumeralsOnly(plate);
    await expectLayerChain(places, 'pub_place');
  });
}

for (const lang of ['en', 'ar'] as const) {
  test(`Public layers use mounted chains without C37 (${lang})`, async ({
    page,
    mounted,
  }) => {
    const seen = watch(page, mounted.origin);
    await page.goto(mounted.origin + '/?lang=' + lang);
    await page.locator('[data-action="guided-story"]').click();
    await page.locator('.stage[data-state="ready"]').waitFor();
    await choosePlace(page, lang);
    await selectPublicPlaces(page, lang);
    await expect(page.locator('[data-part="estimated-people"]')).toHaveCount(0);
    await expect(page.locator('[data-part="chosen-area"]')).toHaveCount(0);
    await page.locator('.layer-inspector > summary').click();
    for (const key of [
      'night_lights',
      'land_prices',
      'parcels',
      'rail_plan',
      'health_centres',
      'zoning',
      'commercial_points',
      'company_points',
      'address_points',
      'landmarks',
      'fdi_projects',
      'property_prices',
      'zone_electricity_growth',
    ]) {
      const response = page.waitForResponse(
        (response) => new URL(response.url()).pathname === '/api/layers/' + key,
      );
      await page.locator('.layer-chooser select').selectOption(key);
      expect((await response).ok()).toBe(true);
      await expect(page.locator('[data-part="layer-refusal"]')).toHaveCount(0);
      const source = page
        .locator(
          `[data-action="source-chain"][data-scope="layer"][data-layer="${key}"]`,
        )
        .first();
      await expect(source).toBeAttached();
      const inspector = page.locator('.layer-inspector');
      if (
        !(await inspector.evaluate((node) => (node as HTMLDetailsElement).open))
      )
        await inspector.locator(':scope > summary').click();
      await expect(source).toBeVisible();
    }
    const refused = page.waitForResponse(
      (response) =>
        new URL(response.url()).pathname === '/api/layers/fc_firms_per_tower',
    );
    await page
      .locator('.layer-chooser select')
      .selectOption('fc_firms_per_tower');
    expect(await (await refused).json()).toEqual({
      status: 'NO_DATA',
      reason: 'missing_input',
      facts: [],
    });
    // The fixture's thin response is outside the mounted layer projection.
    // Its transport refusal uses the same unavailable alert as a refused chain.
    await expect(page.getByRole('alert')).toHaveText(
      lang === 'en'
        ? 'This map layer is unavailable.'
        : 'طبقة الخريطة هذه غير متاحة.',
    );
    await expect(
      page.getByText(
        lang === 'en' ? 'No data for this layer' : 'لا توجد بيانات لهذه الطبقة',
        { exact: true },
      ),
    ).toHaveCount(0);
    await seen.drain();
    expect(seen.forbidden).toEqual([]);
    expect(seen.routes.has('/api/tools/venue_busyness')).toBe(false);
  });
}

for (const lang of ['en', 'ar'] as const)
  for (const mode of ['polygon', 'distance', 'walk', 'drive'] as const) {
    test(`single-pointer ${mode} preserves its story request (${lang})`, async ({
      page,
      mounted,
    }) => {
      const seen = watch(page, mounted.origin);
      await selectArea(page, mounted.origin, lang, mode, 'dark', true);
      const request = page.waitForRequest(
        (req) => new URL(req.url()).pathname === '/api/playbooks/site_check',
      );
      const started = page.waitForResponse(
        (res) => new URL(res.url()).pathname === '/api/playbooks/site_check',
      );
      const stream = page.waitForResponse((res) =>
        /^\/api\/answers\/[a-f0-9-]+\/events$/.test(
          new URL(res.url()).pathname,
        ),
      );
      const firstCard = page.waitForRequest(
        (req) => new URL(req.url()).pathname === '/api/tools/night_lights',
      );
      const cardAreas: string[] = [];
      page.on('request', (req) => {
        const path = new URL(req.url()).pathname;
        if (
          path === '/api/tools/night_lights' ||
          path === '/api/tools/population_age_sex'
        )
          cardAreas.push(req.postDataJSON().area_id);
      });
      const decodes = ['walk', 'distance'].includes(mode)
        ? page.waitForResponse(
            (res) =>
              new URL(res.url()).pathname === '/api/tools/make_area' &&
              'area_id' in (res.request().postDataJSON() ?? {}),
            { timeout: 20_000 },
          )
        : null;
      const decoded: unknown[] = [];
      page.on('request', (req) => {
        if (
          new URL(req.url()).pathname === '/api/tools/make_area' &&
          'area_id' in (req.postDataJSON() ?? {})
        )
          decoded.push(req.postDataJSON());
      });
      await page.locator('[data-action="story-next"]').click();
      const body = (await request).postDataJSON();
      expect(body).not.toHaveProperty('activity');
      expect((await started).status()).toBe(202);
      if (mode === 'polygon') {
        expect(body.shape_id).toBeTruthy();
        expect(body.pin).toBeUndefined();
      } else {
        expect(body.mode).toBe(mode);
        expect(body.cutoff).toBe(mode === 'distance' ? 500 : 15);
      }
      // S3-T26 A5: the stage directives and both card requests use the chosen area.
      const events = await (await stream).text();
      expect(events).not.toMatch(
        /venue_busyness|busy_besttime|relative_busyness_not_people/,
      );
      const frames = readStoryFrames(events);
      const fly = frames.find(
        (f) => f.kind === 'stage' && f.data.directive === 'fly',
      );
      const rings = frames.find(
        (f) => f.kind === 'stage' && f.data.directive === 'rings',
      );
      const chosen = (fly?.data.target as { area_id?: unknown } | undefined)
        ?.area_id;
      expect(typeof chosen).toBe('string');
      const ringIds = rings?.data.area_ids as string[];
      expect(ringIds).toContain(chosen);
      expect((await firstCard).postDataJSON().area_id).toBe(chosen);
      await expect(
        page.locator('[data-context-family="night_lights"]'),
      ).toBeVisible();
      await expect(page.locator('[role="alert"]')).toHaveCount(0);
      for (const evidence of frames.filter(
        (f) =>
          f.kind === 'evidence' &&
          ['night_lights', 'population_age_sex'].includes(
            f.data.kind as string,
          ),
      ))
        expect(evidence.data.area_id).toBe(chosen);
      expect(cardAreas).toHaveLength(2);
      for (const area of cardAreas) expect(area).toBe(chosen);
      if (mode !== 'polygon') {
        const walk = await page.request.post(
          mounted.origin + '/api/tools/make_area',
          {
            data: {
              latitude: body.pin.lat,
              longitude: body.pin.lon,
              mode: 'walk',
              cutoff: 5,
            },
          },
        );
        const defaultWalk = (await walk.json()).payload.area_id;
        expect(typeof defaultWalk).toBe('string');
        for (const area of cardAreas) expect(area).not.toBe(defaultWalk);
      }
      // S3-T26 A5: the wider area by its documented role (document 08 section 7,
      // site_check: near, then wider). Walk and distance stories draw the wider
      // member as a dashed ring with its legend; a drive story is itself the wider
      // area and a shape has none, so neither draws or requests a wider ring.
      let ring: Outline | null = null;
      if (mode === 'walk' || mode === 'distance') {
        expect(ringIds).toHaveLength(2);
        expect(ringIds[0]).toBe(chosen);
        const wider = ringIds[1]!;
        expect(decoded).toEqual([{ area_id: wider }]);
        const answer = (await decodes)!;
        expect(answer.request().postDataJSON()).toEqual({ area_id: wider });
        const payload = (await answer.json()).payload;
        expect(payload.area_id).toBe(wider);
        ring = payload.outline;
        await expectRing(page, lang, payload.outline);
        expect(decoded).toEqual([{ area_id: wider }]);
      } else {
        if (mode === 'drive') expect(ringIds.at(-1)).toBe(chosen);
        await expectNoRing(page);
        expect(decoded).toEqual([]);
      }
      // The chosen-area caption sits on the area card itself (F4).
      await expect(
        page.locator(
          '[data-context-deck="night_lights"] [data-part="chosen-area"]',
        ),
      ).toHaveText(lang === 'en' ? CHOSEN_EN : CHOSEN_AR);
      // Switch area tabs with the places layer still selected.
      await page.locator('[data-context-tab="population_age_sex"]').click();
      await expect(
        page.locator('[data-context-family="population_age_sex"]').first(),
      ).toBeVisible();
      await expectNoBusyness(page, lang);
      await expect(
        page.locator(
          '[data-context-deck="venue_busyness"] [data-part="chosen-area"]',
        ),
      ).toHaveCount(0);
      await expect(
        page.locator(
          '[data-context-deck="night_lights"] [data-part="chosen-area"]',
        ),
      ).toHaveCount(1);
      const outline = page.locator('[data-part="outline"]');
      const drawn = await outline.count();
      await page
        .locator('.layer-chooser select')
        .selectOption('zone_electricity_growth');
      // Decision 0224 turns the clearing of S3-T13 F2: once the other layer
      // has arrived, the chosen area, its cards and its wider ring are kept.
      await expect(
        page
          .locator(
            '[data-action="source-chain"][data-scope="layer"][data-layer="zone_electricity_growth"]',
          )
          .first(),
      ).toBeAttached();
      await expect(page.locator('[data-part="chosen-area"]')).toHaveCount(2);
      await expect(outline).toHaveCount(drawn);
      if (ring) await expectRing(page, lang, ring);
      else await expectNoRing(page);
      await seen.drain();
      expect(seen.routes.has('/api/tools/venue_busyness')).toBe(false);
    });
  }

type DirectStorySelection =
  | { shape_id: string }
  | {
      pin: { lat: number; lon: number };
      mode?: 'distance' | 'walk' | 'drive';
      cutoff?: number;
    };
type DirectStoryObservation = {
  chosen: string;
  ringIds: string[];
  cardAreaIds: string[];
};

async function requestDirectStory(
  page: Page,
  origin: string,
  lang: Language,
  selection: DirectStorySelection,
): Promise<
  DirectStoryObservation & {
    cardAreaIdsByKind: Record<'night_lights' | 'population_age_sex', string>;
  }
> {
  const started = await page.request.post(
    origin + '/api/playbooks/site_check',
    { data: { activity: 'INVENTED-activity', lang, ...selection } },
  );
  expect(started.status()).toBe(202);
  const startedBody = await started.json();
  expect(typeof startedBody.events_url).toBe('string');
  const stream = await page.request.get(origin + startedBody.events_url);
  expect(stream.ok()).toBe(true);
  const frames = readStoryFrames(await stream.text());
  const fly = frames.find(
    (frame) => frame.kind === 'stage' && frame.data.directive === 'fly',
  );
  const rings = frames.find(
    (frame) => frame.kind === 'stage' && frame.data.directive === 'rings',
  );
  const chosen = (fly?.data.target as { area_id?: unknown } | undefined)
    ?.area_id;
  expect(typeof chosen).toBe('string');
  const ringIds = rings?.data.area_ids as string[];
  expect(ringIds).toContain(chosen);
  const cardAreaIds: string[] = [];
  const cardAreaIdsByKind = new Map<string, string>();
  const cardRequestCounts = new Map<string, number>();
  for (const evidence of frames.filter(
    (frame) =>
      frame.kind === 'evidence' &&
      ['night_lights', 'population_age_sex'].includes(
        frame.data.kind as string,
      ),
  )) {
    const areaId = evidence.data.area_id;
    expect(typeof areaId).toBe('string');
    const facts = evidence.data.facts as Array<{ period?: unknown }>;
    const kind = evidence.data.kind as 'night_lights' | 'population_age_sex';
    const data =
      kind === 'night_lights'
        ? { area_id: areaId, month_key: facts[0]?.period }
        : { area_id: areaId, split: 'none' };
    const card = await page.request.post(origin + '/api/tools/' + kind, {
      data,
    });
    expect(card.ok()).toBe(true);
    cardAreaIds.push(data.area_id as string);
    cardAreaIdsByKind.set(kind, data.area_id as string);
    cardRequestCounts.set(kind, (cardRequestCounts.get(kind) ?? 0) + 1);
  }
  expect(cardAreaIds).toHaveLength(2);
  expect([...cardAreaIdsByKind.keys()].sort()).toEqual([
    'night_lights',
    'population_age_sex',
  ]);
  for (const kind of ['night_lights', 'population_age_sex'] as const)
    expect(cardRequestCounts.get(kind)).toBe(1);
  return {
    chosen: chosen as string,
    ringIds,
    cardAreaIds,
    cardAreaIdsByKind: {
      night_lights: cardAreaIdsByKind.get('night_lights') as string,
      population_age_sex: cardAreaIdsByKind.get('population_age_sex') as string,
    },
  };
}

async function independentWalkArea(
  page: Page,
  origin: string,
  cutoff: number,
): Promise<string> {
  const answer = await page.request.post(origin + '/api/tools/make_area', {
    data: { latitude: 1, longitude: 1, mode: 'walk', cutoff },
  });
  expect(answer.ok()).toBe(true);
  const areaId = (await answer.json()).payload.area_id;
  expect(typeof areaId).toBe('string');
  return areaId;
}

for (const lang of ['en', 'ar'] as const) {
  test(`A1 single-pointer pin requests carry mode and cutoff (${lang})`, async ({
    page,
    mounted,
  }) => {
    for (const mode of ['distance', 'walk', 'drive'] as const) {
      await selectArea(page, mounted.origin, lang, mode);
      const request = page.waitForRequest(
        (req) => new URL(req.url()).pathname === '/api/playbooks/site_check',
      );
      await page.locator('[data-action="story-next"]').click();
      const body = (await request).postDataJSON();
      const checkedBody = body;
      expect(checkedBody.pin).toBeTruthy();
      expect(checkedBody.mode).toBe(mode);
      expect(checkedBody.cutoff).toBe(mode === 'distance' ? 500 : 15);
    }
  });

  test(`A2 default pin uses the independent walk-5 area (${lang})`, async ({
    page,
    mounted,
  }) => {
    await page.goto(mounted.origin + '/?lang=' + lang);
    const observed = await requestDirectStory(page, mounted.origin, lang, {
      pin: { lat: 1, lon: 1 },
    });
    const expected = await independentWalkArea(page, mounted.origin, 5);
    expect(observed.chosen).toBe(expected);
    expect(observed.cardAreaIds).toEqual([expected, expected]);
  });
}

test('B selected area identifiers match across English and Arabic', async ({
  page,
  mounted,
}) => {
  await page.goto(mounted.origin + '/?lang=en');
  const shape = await page.request.post(mounted.origin + '/api/areas/shapes', {
    data: {
      geometry: {
        type: 'Polygon',
        coordinates: [
          [
            [0.99, 0.99],
            [0.99, 1.01],
            [1.01, 1.01],
            [1.01, 0.99],
            [0.99, 0.99],
          ],
        ],
      },
    },
  });
  expect(shape.status()).toBe(201);
  const shapeId = (await shape.json()).shape_id;
  expect(typeof shapeId).toBe('string');
  const cases = {
    polygon: { shape_id: shapeId },
    distance: { pin: { lat: 1, lon: 1 }, mode: 'distance', cutoff: 500 },
    walk: { pin: { lat: 1, lon: 1 }, mode: 'walk', cutoff: 15 },
    drive: { pin: { lat: 1, lon: 1 }, mode: 'drive', cutoff: 15 },
    default: { pin: { lat: 1, lon: 1 } },
  } satisfies Record<string, DirectStorySelection>;
  const observed = {
    en: {},
    ar: {},
  } as Record<Language, Record<keyof typeof cases, DirectStoryObservation>>;
  for (const lang of ['en', 'ar'] as const)
    for (const [name, selection] of Object.entries(cases))
      observed[lang][name as keyof typeof cases] = await requestDirectStory(
        page,
        mounted.origin,
        lang,
        selection,
      );
  for (const name of Object.keys(cases) as (keyof typeof cases)[]) {
    const actual = observed.ar[name];
    expect(actual).toEqual(observed.en[name]);
  }
});

// S3-T26 A5 (findings 2 and 3): a planted outline answer or a malformed rings
// frame leaves no ring, no legend and no bound directive.
// Test-only JSON of the real answer or frame, changed in one field.
type Json = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
type Plant = { kind: 'answer' | 'frame'; change: (body: Json) => unknown };
const PLANTS: Record<string, Plant> = {
  'OK for another area': {
    kind: 'answer',
    change: (body) => ({
      ...body,
      payload: { ...body.payload, area_id: body.payload.area_id + '0' },
    }),
  },
  'malformed envelope': {
    kind: 'answer',
    change: () => ({ tool: 'make_area' }),
  },
  NO_DATA: {
    kind: 'answer',
    change: (b) => ({ ...b, status: 'NO_DATA', payload: null }),
  },
  OUT_OF_SCOPE: {
    kind: 'answer',
    change: (b) => ({ ...b, status: 'OUT_OF_SCOPE', payload: null }),
  },
  SUPPRESSED: {
    kind: 'answer',
    change: (b) => ({ ...b, status: 'SUPPRESSED', payload: null }),
  },
  INVALID_ARGUMENT: {
    kind: 'answer',
    change: () => ({
      error: {
        code: 'INVALID_ARGUMENT',
        message_key: 'errors.invalid_argument',
        error_id: 'INVENTED-error',
      },
    }),
  },
  'three ring ids': {
    kind: 'frame',
    change: (d) => ({ ...d, area_ids: [...d.area_ids, d.area_ids[0] + '0'] }),
  },
  'extra rings field': {
    kind: 'frame',
    change: (d) => ({ ...d, extra: 'INVENTED' }),
  },
};
for (const lang of ['en', 'ar'] as const)
  for (const [name, plant] of Object.entries(PLANTS))
    test(`a planted ${name} draws no wider ring (${lang})`, async ({
      page,
      mounted,
    }) => {
      await selectArea(page, mounted.origin, lang, 'walk');
      const decoded: unknown[] = [];
      await page.route('**/api/tools/make_area', async (route) => {
        const body = route.request().postDataJSON() ?? {};
        if (!('area_id' in body)) return route.continue();
        decoded.push(body);
        const response = await route.fetch();
        if (plant.kind !== 'answer') return route.fulfill({ response });
        const changed = plant.change(await response.json());
        const refused = 'error' in (changed as object);
        await route.fulfill({
          status: refused ? 422 : 200,
          contentType: 'application/json',
          body: JSON.stringify(changed),
        });
      });
      await page.route('**/api/answers/*/events', async (route) => {
        const response = await route.fetch();
        const text = await response.text();
        if (plant.kind !== 'frame')
          return route.fulfill({ response, body: text });
        const blocks = text.replace(/\r\n/g, '\n').split('\n\n');
        const changed = blocks.map((block) => {
          const data = block.split('\n').find((l) => l.startsWith('data: '));
          if (!block.includes('event: stage') || !data) return block;
          const frame = JSON.parse(data.slice(6));
          if (frame.directive !== 'rings') return block;
          return 'event: stage\ndata: ' + JSON.stringify(plant.change(frame));
        });
        await route.fulfill({ response, body: changed.join('\n\n') });
      });
      await page.locator('[data-action="story-next"]').click();
      if (plant.kind === 'frame') {
        await expect(page.locator('[role="alert"]')).toBeVisible();
        expect(decoded).toEqual([]);
      } else {
        await expect(
          page.locator('[data-context-family="night_lights"]'),
        ).toBeVisible();
        await expect.poll(() => decoded.length).toBe(1);
      }
      await expectNoRing(page);
    });

// S3-T26 A5 design audit: the legend is readable and unobscured, and the dashed
// ring is distinct from the map, on phone and desktop, EN/AR, dark/light.
for (const [width, height] of [
  [390, 844],
  [1366, 768],
] as const)
  for (const lang of ['en', 'ar'] as const)
    for (const theme of ['dark', 'light'] as const)
      test(`wider ring audit ${width}x${height} ${lang} ${theme}`, async ({
        page,
        mounted,
      }) => {
        await page.setViewportSize({ width, height });
        await selectArea(page, mounted.origin, lang, 'walk', theme);
        await page.locator('[data-action="story-next"]').click();
        const legend = page.locator('[data-part="context-area"]');
        await expect(legend).toBeVisible();
        expect(await openingProblems(page)).toEqual([]);
        const seen = await legend.evaluate((node) => {
          const box = node.getBoundingClientRect();
          const top = document.elementFromPoint(
            box.left + box.width / 2,
            box.top + box.height / 2,
          );
          const line = document.querySelector(
            '[data-part="context-ring"] .context-ring-line',
          )!;
          const land = getComputedStyle(document.documentElement)
            .getPropertyValue('--eii-map-land')
            .trim();
          // DES-15 against the chosen outline (fix round 2, F4).
          const casing = document.querySelector(
            '[data-part="context-ring"] .context-ring-casing',
          )!;
          const chosen = document.querySelector(
            '[data-part="outline"] .area-line-accent',
          )!;
          // Each line's stacking layer is its nearest overlay container.
          const ringSvg = line.closest('.area-overlay')!;
          const chosenSvg = chosen.closest('.area-overlay')!;
          const width = (item: Element) =>
            parseFloat(getComputedStyle(item).strokeWidth);
          return {
            unobscured: Boolean(top && node.contains(top)),
            inside: box.top >= 0 && box.bottom <= innerHeight,
            stroke: getComputedStyle(line).stroke,
            land,
            casing: getComputedStyle(casing).stroke,
            chosen: getComputedStyle(chosen).stroke,
            halo: (width(casing) - width(line)) / 2,
            ringDash: getComputedStyle(line).strokeDasharray,
            chosenDash: getComputedStyle(chosen).strokeDasharray,
            sameLayer:
              ringSvg.parentElement === chosenSvg.parentElement &&
              getComputedStyle(ringSvg).zIndex ===
                getComputedStyle(chosenSvg).zIndex,
            ringAbove: Boolean(
              chosenSvg.compareDocumentPosition(ringSvg) &
              Node.DOCUMENT_POSITION_FOLLOWING,
            ),
          };
        });
        expect(seen.unobscured).toBe(true);
        expect(seen.inside).toBe(true);
        expect(contrast(seen.stroke, seen.land)).toBeGreaterThanOrEqual(3);
        // Wherever the ring meets the chosen outline it is painted above it on
        // a casing at least one pixel wider on each side: ring against casing
        // and casing against the chosen accent each keep 3:1, with a distinct
        // dash on the ring and none on the chosen outline.
        expect([seen.sameLayer, seen.ringAbove]).toEqual([true, true]);
        expect(seen.halo).toBeGreaterThanOrEqual(1);
        expect(contrast(seen.stroke, seen.casing)).toBeGreaterThanOrEqual(3);
        expect(contrast(seen.casing, seen.chosen)).toBeGreaterThanOrEqual(3);
        expect(seen.ringDash).not.toBe('none');
        expect(seen.chosenDash).toBe('none');
      });

function contrast(a: string, b: string): number {
  const lum = (value: string) => {
    const hex = value.startsWith('#')
      ? [1, 3, 5].map((i) => parseInt(value.slice(i, i + 2), 16))
      : (value.match(/[0-9.]+/g) ?? []).slice(0, 3).map(Number);
    const [r, g, b2] = hex.map((c) => {
      const s = c / 255;
      return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r! + 0.7152 * g! + 0.0722 * b2!;
  };
  const [x, y] = [lum(a), lum(b)];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

test('the first opening frame waits for the bundled bilingual interface fonts', async ({
  page,
  mounted,
}) => {
  await page.addInitScript(() => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    Object.defineProperty(globalThis, 'releaseOpeningFonts', {
      value: () => release(),
    });
    Reflect.set(globalThis, 'openingFontHoldStarted', false);
    Reflect.set(globalThis, 'openingRootInsertions', 0);
    Reflect.set(globalThis, 'openingFinalGlyphBodyRead', false);
    const nativeFetch = Reflect.get(window, 'fetch').bind(window);
    Object.defineProperty(window, 'fetch', {
      configurable: true,
      enumerable: true,
      writable: true,
      value: async (input: RequestInfo | URL, init?: RequestInit) => {
        const response = await nativeFetch(input, init);
        const url =
          typeof input === 'string'
            ? input
            : input instanceof Request
              ? input.url
              : String(input);
        if (url.includes('/fonts/') && url.includes('65280-65535.pbf')) {
          const nativeBuffer = response.arrayBuffer.bind(response);
          Object.defineProperty(response, 'arrayBuffer', {
            configurable: true,
            value: async () => {
              const body = await nativeBuffer();
              Reflect.set(globalThis, 'openingFinalGlyphBodyRead', true);
              return body;
            },
          });
        }
        return response;
      },
    });
    const load = document.fonts.load.bind(document.fonts);
    document.fonts.load = (...args) => {
      Reflect.set(globalThis, 'openingFontHoldStarted', true);
      return gate.then(() => load(...args));
    };
    new MutationObserver((records) => {
      const root = document.getElementById('root');
      if (!root) return;
      for (const record of records) {
        if (record.addedNodes.length === 0) continue;
        const target = record.target;
        const addedRoot = [...record.addedNodes].some(
          (node) => node !== root && root.contains(node),
        );
        if (target === root || root.contains(target) || addedRoot) {
          const count = Reflect.get(
            globalThis,
            'openingRootInsertions',
          ) as number;
          Reflect.set(
            globalThis,
            'openingRootInsertions',
            count + record.addedNodes.length,
          );
        }
      }
    }).observe(document, { childList: true, subtree: true });
  });
  const glyphsDone = page.waitForResponse((response) =>
    response.url().includes('/fonts/Noto%20Sans%20Medium/65280-65535.pbf'),
  );
  try {
    await page.goto(mounted.origin + '/?lang=ar');
    await expect
      .poll(() =>
        page.evaluate(() => Reflect.get(globalThis, 'openingFontHoldStarted')),
      )
      .toBe(true);
    await glyphsDone;
    await expect
      .poll(() =>
        page.evaluate(() =>
          Reflect.get(globalThis, 'openingFinalGlyphBodyRead'),
        ),
      )
      .toBe(true);
    await page.evaluate(
      () =>
        new Promise<void>((resolve) => requestAnimationFrame(() => resolve())),
    );
    await expect(page.locator('#root')).toBeEmpty();
    expect(
      await page.evaluate(() =>
        Reflect.get(globalThis, 'openingRootInsertions'),
      ),
      'heldInterfaceNoEarlierInsertionProof',
    ).toBe(0);
  } finally {
    await page.evaluate(() => Reflect.get(globalThis, 'releaseOpeningFonts')());
  }
  await expect(page.locator('[data-scene="opening"] h1')).toBeVisible();
  const arabicFaceReady = await page.evaluate(() =>
    document.fonts.check('500 16px "IBM Plex Sans Arabic"', 'المنطقة'),
  );
  const arabicFaceCopy = arabicFaceReady;
  expect(arabicFaceCopy, 'releasedArabicFaceProof').toBe(true);
});

test('missing interface faces refuse font readiness and never show a story', async ({
  page,
  mounted,
}) => {
  await page.addInitScript(() => {
    document.fonts.load = async () => [];
  });
  await page.goto(mounted.origin + '/?lang=ar');
  await waitForSettledOpeningOrAlert(page);
  await expect(page.locator('[data-scene="opening"]')).toHaveCount(0);
  await expect(
    page.getByRole('alert'),
    'allInterfaceFacesRefusalProof',
  ).toContainText('خطوط الواجهة غير متاحة');
});

test('missing one interface face refuses font readiness and never shows a story', async ({
  page,
  mounted,
}) => {
  await page.addInitScript(() => {
    const load = document.fonts.load.bind(document.fonts);
    document.fonts.load = (font, sample) =>
      font === '500 16px "IBM Plex Sans Arabic"'
        ? Promise.resolve([])
        : load(font, sample);
  });
  await page.goto(mounted.origin + '/?lang=ar');
  await waitForSettledOpeningOrAlert(page);
  await expect(page.locator('[data-scene="opening"]')).toHaveCount(0);
  await expect(
    page.getByRole('alert'),
    'singleInterfaceFaceRefusalProof',
  ).toContainText('خطوط الواجهة غير متاحة');
});

test('the first opening frame waits for the served Arabic glyph ranges', async ({
  page,
  mounted,
}) => {
  await page.addInitScript(() => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    Object.defineProperty(globalThis, 'releaseOpeningGlyphs', {
      value: () => release(),
    });
    Reflect.set(globalThis, 'openingGlyphHoldStarted', false);
    Reflect.set(globalThis, 'openingInterfaceLoads', 0);
    Reflect.set(globalThis, 'openingRootInsertions', 0);
    const fontLoad = document.fonts.load.bind(document.fonts);
    document.fonts.load = async (...args) => {
      const loaded = await fontLoad(...args);
      const count = Reflect.get(globalThis, 'openingInterfaceLoads') as number;
      Reflect.set(globalThis, 'openingInterfaceLoads', count + 1);
      return loaded;
    };
    const load = Reflect.get(window, 'fetch').bind(window);
    Object.defineProperty(window, 'fetch', {
      value: (input, init) => {
        const url = typeof input === 'string' ? input : input.url;
        if (url.includes('/fonts/')) {
          Reflect.set(globalThis, 'openingGlyphHoldStarted', true);
          return gate.then(() => load(input, init));
        }
        return load(input, init);
      },
    });
    new MutationObserver((records) => {
      const root = document.getElementById('root');
      if (!root) return;
      for (const record of records) {
        if (record.addedNodes.length === 0) continue;
        const target = record.target;
        const addedRoot = [...record.addedNodes].some(
          (node) => node !== root && root.contains(node),
        );
        if (target === root || root.contains(target) || addedRoot) {
          const count = Reflect.get(
            globalThis,
            'openingRootInsertions',
          ) as number;
          Reflect.set(
            globalThis,
            'openingRootInsertions',
            count + record.addedNodes.length,
          );
        }
      }
    }).observe(document, { childList: true, subtree: true });
  });
  try {
    await page.goto(mounted.origin + '/?lang=ar');
    await expect
      .poll(() =>
        page.evaluate(() => Reflect.get(globalThis, 'openingGlyphHoldStarted')),
      )
      .toBe(true);
    await expect
      .poll(() =>
        page.evaluate(() => Reflect.get(globalThis, 'openingInterfaceLoads')),
      )
      .toBe(6);
    await page.evaluate(
      () =>
        new Promise<void>((resolve) => requestAnimationFrame(() => resolve())),
    );
    await expect(page.locator('#root')).toBeEmpty();
    expect(
      await page.evaluate(() =>
        Reflect.get(globalThis, 'openingRootInsertions'),
      ),
      'heldGlyphNoEarlierInsertionProof',
    ).toBe(0);
  } finally {
    await page.evaluate(() =>
      Reflect.get(globalThis, 'releaseOpeningGlyphs')(),
    );
  }
  await expect(page.locator('[data-scene="opening"] h1')).toBeVisible();
  const fontResources = await page.evaluate(() =>
    performance
      .getEntriesByType('resource')
      .map(({ name }) => name)
      .filter((name) => name.includes('/fonts/')),
  );
  const fontResourceCopy = [...fontResources];
  expect(fontResourceCopy.length > 0, 'releasedGlyphResourceProof').toBe(true);
});

test('a missing glyph range refuses readiness and never shows a story', async ({
  page,
  mounted,
}) => {
  await page.addInitScript(() => {
    Reflect.set(globalThis, 'glyphReadBranch', '');
    Reflect.set(globalThis, 'glyphBodyReads', 0);
    const nativeFetch = Reflect.get(window, 'fetch').bind(window);
    Object.defineProperty(window, 'fetch', {
      configurable: true,
      enumerable: true,
      writable: true,
      value: async (input: RequestInfo | URL, init?: RequestInit) => {
        const response = await nativeFetch(input, init);
        const url =
          typeof input === 'string'
            ? input
            : input instanceof Request
              ? input.url
              : String(input);
        if (url.includes('/fonts/') && url.includes('1536-1791.pbf')) {
          if (!response.ok)
            Reflect.set(globalThis, 'glyphReadBranch', 'glyph_status');
          const nativeBuffer = response.arrayBuffer.bind(response);
          Object.defineProperty(response, 'arrayBuffer', {
            configurable: true,
            value: async () => {
              const count = Reflect.get(globalThis, 'glyphBodyReads') as number;
              Reflect.set(globalThis, 'glyphBodyReads', count + 1);
              return nativeBuffer();
            },
          });
        }
        return response;
      },
    });
  });
  await page.route('**/fonts/**/1536-1791.pbf', (route) =>
    route.fulfill({ status: 404, contentType: 'application/json', body: '{}' }),
  );
  const refused = page.waitForResponse((response) =>
    response.url().includes('/fonts/Noto%20Sans%20Medium/1536-1791.pbf'),
  );
  await page.goto(mounted.origin + '/?lang=ar');
  const response = await refused;
  expect(response.url(), 'missingGlyphExactUrlProof').toBe(
    `${mounted.origin}/fonts/Noto%20Sans%20Medium/1536-1791.pbf`,
  );
  expect(response.status(), 'missingGlyphStatusProof').toBe(404);
  expect(
    mimeToken(response.headers()['content-type']),
    'missingGlyphResponseTypeProof',
  ).toBe('application/json');
  await waitForSettledOpeningOrAlert(page);
  expect(
    await page.evaluate(() => Reflect.get(globalThis, 'glyphReadBranch')),
    'missingGlyphBranchProof',
  ).toBe('glyph_status');
  expect(
    await page.evaluate(() => Reflect.get(globalThis, 'glyphBodyReads')),
    'missingGlyphBodyUnreadProof',
  ).toBe(0);
  await expect(page.locator('[data-scene="opening"]')).toHaveCount(0);
  await expect(
    page.getByRole('alert'),
    'missingGlyphRefusalProof',
  ).toContainText('خطوط الواجهة غير متاحة');
});

test('a glyph range served with the wrong MIME type refuses readiness', async ({
  page,
  mounted,
}) => {
  await page.addInitScript(() => {
    Reflect.set(globalThis, 'glyphReadBranch', '');
    Reflect.set(globalThis, 'glyphBodyReads', 0);
    const nativeFetch = Reflect.get(window, 'fetch').bind(window);
    Object.defineProperty(window, 'fetch', {
      configurable: true,
      enumerable: true,
      writable: true,
      value: async (input: RequestInfo | URL, init?: RequestInit) => {
        const response = await nativeFetch(input, init);
        const url =
          typeof input === 'string'
            ? input
            : input instanceof Request
              ? input.url
              : String(input);
        if (url.includes('/fonts/') && url.includes('1536-1791.pbf')) {
          const type = response.headers.get('content-type');
          const token = type === null ? '' : (type.split(';')[0]?.trim() ?? '');
          if (response.ok && token !== 'application/x-protobuf')
            Reflect.set(globalThis, 'glyphReadBranch', 'glyph_wrong_type');
          const nativeBuffer = response.arrayBuffer.bind(response);
          Object.defineProperty(response, 'arrayBuffer', {
            configurable: true,
            value: async () => {
              const count = Reflect.get(globalThis, 'glyphBodyReads') as number;
              Reflect.set(globalThis, 'glyphBodyReads', count + 1);
              return nativeBuffer();
            },
          });
        }
        return response;
      },
    });
  });
  await page.route('**/fonts/**/1536-1791.pbf', (route) =>
    route.fulfill({ status: 200, contentType: 'text/plain', body: 'x' }),
  );
  const refused = page.waitForResponse((response) =>
    response.url().includes('/fonts/Noto%20Sans%20Medium/1536-1791.pbf'),
  );
  await page.goto(mounted.origin + '/?lang=ar');
  const response = await refused;
  expect(response.url(), 'wrongMimeExactUrlProof').toBe(
    `${mounted.origin}/fonts/Noto%20Sans%20Medium/1536-1791.pbf`,
  );
  expect(response.status(), 'wrongMimeStatusProof').toBe(200);
  expect(
    mimeToken(response.headers()['content-type']),
    'wrongMimeResponseTypeProof',
  ).toBe('text/plain');
  await waitForSettledOpeningOrAlert(page);
  expect(
    await page.evaluate(() => Reflect.get(globalThis, 'glyphReadBranch')),
    'wrongMimeBranchProof',
  ).toBe('glyph_wrong_type');
  expect(
    await page.evaluate(() => Reflect.get(globalThis, 'glyphBodyReads')),
    'wrongMimeBodyUnreadProof',
  ).toBe(0);
  await expect(page.locator('[data-scene="opening"]')).toHaveCount(0);
  await expect(page.getByRole('alert'), 'wrongMimeRefusalProof').toContainText(
    'خطوط الواجهة غير متاحة',
  );
});

async function observeFirstBar(page: Page) {
  await page.addInitScript(() => {
    const observer = new MutationObserver((records) => {
      const bar = document.querySelector('.topbar');
      if (!bar) return;
      const root = document.documentElement;
      const insertion = records.findIndex((record) =>
        [...record.addedNodes].some((node) => node === bar),
      );
      if (insertion < 0) return;
      // Later writes in the same batch must not mask a wrong insertion.
      function atInsertion(name: string) {
        const write = records
          .slice(insertion + 1)
          .find(
            (record) => record.target === root && record.attributeName === name,
          );
        return write ? write.oldValue : root.getAttribute(name);
      }
      Reflect.set(window, 'firstBar', {
        lang: atInsertion('lang'),
        dir: atInsertion('dir'),
        theme: atInsertion('data-theme'),
      });
      observer.disconnect();
    });
    observer.observe(document, {
      subtree: true,
      childList: true,
      attributes: true,
      attributeOldValue: true,
      attributeFilter: ['lang', 'dir', 'data-theme'],
    });
  });
}

async function geometry(page: Page, lang: string) {
  const brief = (await page.locator('.brief-column').boundingBox())!;
  const stage = (await page.locator('.stage').boundingBox())!;
  expect(
    lang === 'en'
      ? stage.x - brief.x - brief.width
      : brief.x - stage.x - stage.width,
    'Atlas reading column at inline start',
  ).toBeGreaterThanOrEqual(0);
  const orderOf = (selector: string) =>
    page
      .locator(selector)
      .evaluateAll((nodes) =>
        nodes
          .sort(
            (a, b) => a.getBoundingClientRect().x - b.getBoundingClientRect().x,
          )
          .map(
            (node) =>
              node.getAttribute('data-control') ??
              (node.matches('.display-toggle')
                ? 'display'
                : node.matches('.address-toggle')
                  ? 'address'
                  : 'unknown'),
          ),
      );
  const display = page.locator('.topbar .display-toggle');
  const expected = ['display', 'language', 'reset'];
  expect(await orderOf('.topbar button:visible')).toEqual(
    lang === 'ar' ? expected.reverse() : expected,
  );
  await display.click();
  // The two searches share one column, in the same vertical order in both languages.
  const searches = ['gazetteer', 'address'];
  const options = ['theme-dark', 'theme-light', 'motion'];
  expect(await orderOf('.topbar .display-options button:visible')).toEqual(
    lang === 'ar'
      ? [...options.reverse(), ...searches]
      : [...searches, ...options],
  );
  await display.press('Escape');
  await expect(display).toBeFocused();
  await expect(page.locator('.display-options')).toBeHidden();
}

for (const lang of ['en', 'ar'] as const)
  for (const theme of ['dark', 'light'])
    for (const [width, height] of [
      [1440, 900],
      [2560, 1440],
    ] as const) {
      test(`camera buttons pan, zoom, recentre and retain the view on language change (${lang}) ${width} ${theme}`, async ({
        page,
        mounted,
      }) => {
        await page.setViewportSize({ width, height });
        await observeFirstBar(page);
        await page.goto(`${mounted.origin}/?lang=${lang}&theme=${theme}`);
        await page.locator('.stage[data-state="ready"]').waitFor();
        const first = await page.evaluate(() =>
          Reflect.get(window, 'firstBar'),
        );
        console.log('first bar', first);
        expect(first, 'first frame').toEqual({
          lang,
          dir: lang === 'ar' ? 'rtl' : 'ltr',
          theme,
        });
        expect((await page.locator('.stage').boundingBox())!.width).toBe(width);
        await page.locator('[data-question="electricity_growth"]').click();
        await geometry(page, lang);
        await page.locator('.map-control-panel > summary').click();
        const view = () => mapView(page);
        const home = await view();
        await page.locator('[data-camera="east"]').click();
        expect((await view()).lon).toBeGreaterThan(home.lon);
        await page.locator('[data-camera="north"]').click();
        expect((await view()).lat).toBeGreaterThan(home.lat);
        await page.locator('[data-camera="zoomIn"]').click();
        expect((await view()).zoom).toBeGreaterThan(home.zoom);
        const beforeFlip = await view();
        await page.locator('[data-action="language"]').click();
        await page.locator('.stage[data-state="ready"]').waitFor();
        expect(await view()).toEqual(beforeFlip);
        await geometry(page, lang === 'ar' ? 'en' : 'ar');
        await page.locator('[data-camera="recentre"]').click();
        expect(await view()).toEqual(home);
      });
    }

// Exercise the actual scroll port, including the mounted (non-draft) answer.
const phones = [
  [640, 360],
  [360, 640],
  [390, 844],
  [844, 390],
] as const;

async function namedAnswer(
  page: Page,
  origin: string,
  lang: 'en' | 'ar',
  width: number,
  height: number,
) {
  await page.setViewportSize({ width, height });
  await page.goto(origin + '/?lang=' + lang + '&theme=light');
  await page.locator('[data-action="guided-story"]').click();
  await page.locator('.stage[data-state="ready"]').waitFor();
  await choosePlace(page, lang);
  await page.locator('[data-action="story-next"]').click();
  const card = page.locator('[data-context-family="night_lights"]');
  await card.waitFor();
  return card;
}

async function checkAnswer(page: Page, heading: boolean) {
  const card = '[data-context-family="night_lights"]';
  const answer = card + ' [data-context-level="answer"]';
  const label = answer + ' > button';
  const value = answer + ' [data-fact-chip="value"]';
  const period = answer + ' [data-kind="calendar_month"]';
  const parts = [label, value, period];
  if (heading) parts.push(card + ' h2');
  for (const selector of parts)
    expect(await page.locator(selector).count()).toBe(1);
  const report = await auditReport(page, {
    name: 'answer-group',
    critical: parts.join(','),
    clipped: [label, period, value + ' .chip-unit'].join(','),
    contrast: label,
    controls: [label, value, '.sheet-toggle'].join(','),
    inside: parts.map((part) => [part, '.brief-column']),
    apart: parts.map((part) => [part, '.sheet-toggle']),
  });
  expect(report.problems).toEqual([]);
}

for (const lang of ['en', 'ar'] as const) {
  for (const theme of ['light', 'dark'] as const)
    test(`Mounted layout header and drawn reset (${lang}) ${theme}`, async ({
      page,
      mounted,
    }) => {
      const seen = watch(page, mounted.origin, true);
      const layers = Promise.all(
        ['health_centres', 'rail_plan'].map((key) =>
          page.waitForResponse('**/api/layers/' + key),
        ),
      );
      await page.goto(`${mounted.origin}/?lang=${lang}&theme=${theme}`);
      await page.locator('.stage[data-state="ready"]').waitFor();
      for (const layer of await layers) expect(layer.ok()).toBe(true);
      await page.locator('.mounted-opening:not([data-loading])').waitFor();
      await expect(page.locator('.opening-legend,[data-mark]')).toHaveCount(0);
      expect(seen.routes.has('/api/layers/zone_electricity_growth')).toBe(
        false,
      );
      await seen.drain();
      console.log('opening Public facts', lang, theme, seen.facts.size);
      await drawArea(page, lang, 'polygon');
      await page.locator('[data-action="story-next"]').click();
      await page.locator('[data-context-family="night_lights"]').waitFor();
      const reset = page.locator('[data-control="reset"]');
      const brief = page.locator('.brief-column');
      for (const width of [1440, 1366]) {
        await page.setViewportSize({
          width,
          height: width === 1440 ? 900 : 768,
        });
        const offset = await brief.evaluate((node) => {
          node.scrollTop = node.scrollHeight;
          return node.scrollTop;
        });
        expect(offset).toBeGreaterThan(0);
        const box = (await reset.boundingBox())!;
        const header = (await page.locator('.topbar').boundingBox())!;
        expect(box.y).toBeGreaterThanOrEqual(0);
        expect(header.height).toBe(56);
        expect(lang === 'ar' ? box.x : width - box.x - box.width).toBe(32);
        for (const panel of [brief, page.locator('.stage')])
          expect((await panel.boundingBox())!.y).toBeGreaterThanOrEqual(
            header.height,
          );
      }
      await expect(page.locator('[data-part="outline"]')).toBeVisible();
      // No seat picker on this fixture. Check that Reset preserves host state.
      await page.evaluate(() => history.replaceState({ seat: 'INVENTED' }, ''));
      await page.locator('.map-control-panel > summary').click();
      // A shallow window keeps even the short opening scrollable. Otherwise the
      // browser clamps scrollTop to zero when it removes the story.
      await page.setViewportSize({ width: 1366, height: 160 });
      const before = await brief.evaluate((node) => node.scrollTop);
      expect(before).toBeGreaterThan(0);
      await reset.click();
      await expect(page.locator('[data-scene="opening"]')).toBeVisible();
      const overflow = await brief.evaluate(
        (node) => node.scrollHeight - node.clientHeight,
      );
      const after = await brief.evaluate((node) => node.scrollTop);
      console.log('reset scroll', lang, theme, { before, after, overflow });
      expect(overflow).toBeGreaterThan(0);
      expect(after, 'scroll after Reset').toBe(0);
      await expect(
        page.locator(
          '[data-part="outline"],[data-context-family],details[open]',
        ),
      ).toHaveCount(0);
      await expect(page.locator('html')).toHaveAttribute('lang', lang);
      await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
      expect(await page.evaluate(() => history.state.seat)).toBe('INVENTED');
    });

  test(`Mounted layout sheet spans tablet and phone (${lang})`, async ({
    page,
    mounted,
  }) => {
    await page.goto(mounted.origin + '/?lang=' + lang);
    await page.locator('.stage[data-state="ready"]').waitFor();
    await expect(page.locator('.sheet-toggle')).toHaveCount(0);
    await page.locator('[data-question="electricity_growth"]').click();
    const toggle = page.locator('.sheet-toggle');
    const sheet = page.locator('.answer-sheet');
    for (const [width, height] of [
      [768, 1024],
      [1024, 768],
      ...phones,
    ] as const) {
      await page.setViewportSize({ width, height });
      const box = await sheet.boundingBox();
      expect(box?.width).toBe(width);
      expect(box!.y + box!.height).toBe(height);
      const header = (await page.locator('.topbar').boundingBox())!;
      expect(box!.y - header.height).toBeGreaterThan(height / 3);
      await expect(toggle).toBeInViewport({ ratio: 1 });
      const target = (await toggle.boundingBox())!;
      expect(Math.min(target.width, target.height)).toBeGreaterThanOrEqual(44);
      await toggle.click();
      expect((await sheet.boundingBox())!.height).toBeGreaterThan(box!.height);
      await toggle.press('Escape');
      expect(await toggle.getAttribute('aria-expanded')).toBe('false');
      await expect(toggle).toBeFocused();
    }
    const display = page.locator('.display-toggle');
    await display.click();
    await expect(page.locator('[data-control="motion"]')).toBeInViewport();
    await display.press('Escape');
    await expect(display).toBeFocused();
    await expect(page.locator('[data-control="motion"]')).toBeHidden();
    await page.locator('[data-control="reset"]').click();
    await page.locator('[data-action="guided-story"]').click();
    await toggle.click();
    await page.locator('[data-control="reset"]').click();
    await expect(page.locator('[data-scene="opening"]')).toBeVisible();
    await expect(toggle).toHaveCount(0);
    await page.locator('[data-question="electricity_growth"]').click();
    expect(await toggle.getAttribute('aria-expanded')).toBe('false');
  });

  test(`Mounted bar words and targets (${lang})`, async ({ page, mounted }) => {
    await namedAnswer(page, mounted.origin, lang, 360, 640);
    const bar = page.locator('.topbar');
    const language = bar.locator('[data-control="language"]');
    await expect(language).toHaveText(text(lang, 'language.switch'));
    for (const [width, height] of [
      [320, 640],
      [320, 740],
      ...phones,
      [360, 641],
      [768, 1024],
      [1024, 768],
      [1366, 768],
      [1440, 900],
      [1920, 1080],
      [2560, 1440],
      [3413, 1440],
      [3440, 1440],
      [3840, 2160],
    ] as const) {
      await page.setViewportSize({ width, height });
      const faults = await bar.evaluate((node) => {
        const box = node.getBoundingClientRect();
        const issues = [];
        if (innerWidth < 768 && box.height > 56)
          issues.push(['bar height', box.height]);
        for (const button of node.querySelectorAll('button')) {
          if (!button.checkVisibility()) continue;
          const b = button.getBoundingClientRect();
          const name = button.dataset.control ?? button.className;
          if (
            Math.min(b.width, b.height) < 44 ||
            b.left < 0 ||
            b.right > innerWidth ||
            b.top < box.top ||
            b.bottom > box.bottom
          )
            issues.push([name, 'target', b.toJSON()]);
          const walker = document.createTreeWalker(
            button,
            NodeFilter.SHOW_TEXT,
          );
          const range = document.createRange();
          while (walker.nextNode()) {
            const run = walker.currentNode;
            if (getComputedStyle(run.parentElement!).clipPath !== 'none')
              continue;
            for (const word of run.textContent!.matchAll(/\S+/g)) {
              range.setStart(run, word.index);
              range.setEnd(run, word.index + word[0].length);
              const rects = [...range.getClientRects()];
              if (
                rects.length !== 1 ||
                rects.some(
                  (r) =>
                    r.left < b.left ||
                    r.right > b.right ||
                    r.top < b.top ||
                    r.bottom > b.bottom,
                )
              )
                issues.push([name, word[0], rects.map((r) => r.toJSON())]);
            }
          }
        }
        return issues;
      });
      expect.soft(faults, `whole words at ${width}x${height}`).toEqual([]);
    }
  });

  test(`Mounted layout answer label, value and period (${lang})`, async ({
    page,
    mounted,
  }) => {
    for (const [width, height] of phones) {
      const card = await namedAnswer(page, mounted.origin, lang, width, height);
      const chip = card.locator('[data-fact-chip="value"]');
      await chip.scrollIntoViewIfNeeded();
      await checkAnswer(page, true);
      await chip.evaluate((node) => node.scrollIntoView({ block: 'start' }));
      await chip.focus();
      await expect(chip).toBeFocused();
      await checkAnswer(page, false);
    }
  });

  test(`Mounted first view with a longer map licence (${lang})`, async ({
    page,
    mounted,
  }) => {
    await namedAnswer(page, mounted.origin, lang, 360, 640);
    const strip = page.locator('.stage-credits[data-compact]');
    const licence = strip.locator(':scope > p > span');
    const update =
      lang === 'ar'
        ? 'بيانات الخريطة: ترخيص قاعدة البيانات المفتوحة (ODbL)'
        : 'Map data: the Open Database License (ODbL)';
    const main =
      lang === 'ar'
        ? 'بيانات الخريطة: رخصة قاعدة البيانات المفتوحة (ODbL)'
        : text(lang, 'stage.mapDataLicence');
    const longer =
      update + (lang === 'ar' ? ' الإلكتروني' : ' acknowledgements');
    for (const words of [main, update, longer]) {
      await licence.evaluate((node, value) => {
        node.textContent = ' ' + value;
      }, words);
      await checkAnswer(page, true);
      await expect(licence).toHaveText(words);
    }
  });

  test(`Mounted layout outline above the phone sheet (${lang})`, async ({
    page,
    mounted,
  }) => {
    for (const [width, height] of phones) {
      const card = await namedAnswer(page, mounted.origin, lang, width, height);
      await card.locator('[data-fact-chip="value"]').scrollIntoViewIfNeeded();
      const line = page.locator('[data-part="outline"] .area-line-accent');
      const box = (await line.boundingBox())!;
      const stage = (await page.locator('.stage').boundingBox())!;
      const sheet = (await page.locator('.answer-sheet').boundingBox())!;
      const credits = (await page.locator('.stage-credits').boundingBox())!;
      expect(Math.min(box.width, box.height)).toBeGreaterThan(0);
      expect(box.y).toBeGreaterThan(stage.y);
      expect(box.y + box.height).toBeLessThan(sheet.y);
      expect(box.y + box.height).toBeLessThan(credits.y);
    }
  });
}

test('Standalone opening roots keep their tablet grid without a header', async ({
  page,
  mounted,
}) => {
  const width = 768;
  const height = 1024;
  await page.setViewportSize({ width, height });
  await page.goto(mounted.origin);
  const layout = await page.locator('.shell').evaluate((shell) => {
    // The drawing page shares the area scene but has no header row.
    const root = document.createElement('div');
    root.className = 'opening-app';
    root.dataset.openingScene = 'area';
    root.append(shell.cloneNode(true));
    root.querySelector('.topbar')?.remove();
    document.body.append(root);
    const rows = getComputedStyle(root).gridTemplateRows;
    const stage = root.querySelector('.stage')!.getBoundingClientRect();

    // The isolated credits scene puts the Brief directly in the second cell.
    delete root.dataset.openingScene;
    const brief = root.querySelector('.brief-column')!;
    root.querySelector('.answer-sheet')!.replaceWith(brief);
    const column = brief.getBoundingClientRect().width;
    root.remove();
    return { rows, stageHeight: stage.height, column };
  });
  expect(layout.rows, JSON.stringify(layout)).toBe('none');
  expect(layout.stageHeight).toBe(height);
  expect(layout.column).toBeCloseTo(width * 0.45, 1);
});

// The area story runs without an activity. The resolver still accepts one.
/** The invented activity that has an Arabic name, no English one and no class. */
const ARABIC_ONLY = {
  name: 'نشاط مخترع',
  code: 'INVENTED-arabic-code',
} as const;

function nextStoryPost(page: Page) {
  return page.waitForRequest(
    (req) =>
      req.method() === 'POST' &&
      new URL(req.url()).pathname === '/api/playbooks/site_check',
  );
}

/** The area is on the map: the answer action no longer waits for anything. */
async function expectAnswerReady(page: Page) {
  await expect(page.locator('[data-part="outline"]')).toBeAttached();
  expect(await page.locator('[data-action="story-next"]').isDisabled()).toBe(
    false,
  );
}

/** Both cards of the answer, each with its figure. */
async function expectTwoCards(page: Page) {
  const night = page.locator('[data-context-family="night_lights"]');
  await expect(night).toBeVisible();
  await expect(night.locator('[data-fact-chip="value"]').first()).toBeVisible();
  await page.locator('[data-context-tab="population_age_sex"]').click();
  const population = page
    .locator('[data-context-family="population_age_sex"]')
    .first();
  await expect(population).toBeVisible();
  await expect(
    population.locator('[data-fact-chip="value"]').first(),
  ).toBeVisible();
}

for (const lang of ['en', 'ar'] as const) {
  test(`Guided story from its first step to the two cards without an activity (${lang})`, async ({
    page,
    mounted,
  }) => {
    const seen = watch(page, mounted.origin);
    await page.goto(mounted.origin + '/?lang=' + lang);
    await page.locator('[data-action="guided-story"]').click();
    await page.locator('.stage[data-state="ready"]').waitFor();
    const guided = page.locator('[data-part="guided"]');
    const answer = page.locator('[data-action="story-next"]');
    await expect(guided).toHaveAttribute('data-guided-step', 'place');
    await expect(page.locator('[data-picker="place"] input')).toBeFocused();
    // Without an area the answer action is off, as it was.
    expect(await answer.isDisabled()).toBe(true);
    await pickPlace(page, lang);
    await expectAnswerReady(page);
    const next = guided.getByRole('button', {
      name: text(lang, 'guided.next'),
      exact: true,
    });
    await expect(page.locator('[data-picker="activity"]')).toHaveCount(0);
    await expect(page.locator('.story-selection > summary')).toHaveText(
      lang === 'ar' ? 'المنطقة' : 'Area',
    );
    for (const key of ['area', 'layers', 'answer'] as const) {
      await next.click();
      await expect(guided).toHaveAttribute('data-guided-step', key);
    }
    await expect(answer).toBeFocused();
    await expect(page.locator('[data-part="activity-selected"]')).toHaveCount(
      0,
    );
    const posted = nextStoryPost(page);
    await answer.click();
    const body = (await posted).postData() ?? '';
    expect(body).not.toContain('activity');
    expect(JSON.parse(body)).toEqual({ lang, ...PLACE_STORY });
    await expectTwoCards(page);
    await expect(page.locator('[data-picker="activity"]')).toHaveCount(0);
    await expect(page.locator('[data-part="activity-selected"]')).toHaveCount(
      0,
    );
    await expect(page.locator('[role="alert"]')).toHaveCount(0);
    await seen.drain();
    expect(seen.forbidden).toEqual([]);
  });
}

test('The Arabic-only activity still resolves but the English page runs on the area alone', async ({
  page,
  mounted,
}) => {
  const seen = watch(page, mounted.origin);
  await page.goto(mounted.origin + '/?lang=en');
  await page.locator('[data-action="guided-story"]').click();
  await page.locator('.stage[data-state="ready"]').waitFor();
  const answered = await page.request.post(
    mounted.origin + '/api/tools/resolve',
    {
      maxRedirects: 0,
      data: { text: ARABIC_ONLY.name, lang: 'en', kind: 'activity' },
    },
  );
  expect(answered.status()).toBe(200);
  const found = (await answered.json()) as {
    status: string;
    payload: { candidates: Record<string, unknown>[] } | null;
  };
  expect(found.status).toBe('OK');
  expect(found.payload?.candidates).toHaveLength(1);
  expect(found.payload?.candidates).toMatchObject([
    {
      kind: 'activity',
      commerce_code: ARABIC_ONLY.code,
      label_en: '',
      label_ar: ARABIC_ONLY.name,
      isic_class: '',
      not_mappable: true,
    },
  ]);
  await expect(page.locator('[data-picker="activity"]')).toHaveCount(0);
  await expect(page.locator('[data-part="activity-selected"]')).toHaveCount(0);
  await pickPlace(page, 'en');
  await expectAnswerReady(page);
  const posted = nextStoryPost(page);
  await page.locator('[data-action="story-next"]').click();
  expect((await posted).postDataJSON()).toEqual({
    lang: 'en',
    ...PLACE_STORY,
  });
  await expectTwoCards(page);
  await expect(page.locator('[role="alert"]')).toHaveCount(0);
  await seen.drain();
  expect(seen.forbidden).toEqual([]);
});
