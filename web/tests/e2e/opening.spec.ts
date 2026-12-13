import { test, expect } from './opening-fixture';
import type { Page } from '@playwright/test';

async function chooseActivity(page: Page, lang: 'en' | 'ar') {
  await page
    .locator('[data-picker="activity"] input')
    .fill(lang === 'en' ? 'INVENTED-Craft' : 'حرفة مخترعة');
  await page.locator('[data-picker="activity"] button[type="submit"]').click();
  await page.locator('[data-picker="activity"] [data-candidate]').click();
}
async function choosePlace(page: Page, lang: 'en' | 'ar') {
  await page
    .locator('[data-picker="place"] input')
    .fill(lang === 'en' ? 'INVENTED-Garden' : 'حديقة مخترعة');
  await page.locator('[data-picker="place"] button[type="submit"]').click();
  await page.locator('[data-picker="place"] [data-candidate]').click();
  await page.locator('[data-place-preset="walk-a"]').click();
  await expect(page.locator('[data-action="story-next"]')).toBeEnabled();
}
function watch(page: Page, origin: string) {
  const forbidden: string[] = [];
  const chainIds = new Set<string>();
  const facts = new Set<string>();
  const routes = new Set<string>();
  // Glyph responses by path: labels draw only when every range is served.
  const fonts = new Map<string, number>();
  page.on('request', (req) => {
    const url = new URL(req.url());
    if (url.protocol === 'http:' || url.protocol === 'https:') {
      if (url.origin !== origin || url.pathname === '/api/ask')
        forbidden.push(req.url());
      routes.add(url.pathname);
    }
  });
  page.on('response', async (response) => {
    const url = new URL(response.url());
    if (url.pathname.startsWith('/fonts/'))
      fonts.set(url.pathname, response.status());
    if (!response.ok()) return;
    if (/^\/api\/(layers|tools)\//.test(url.pathname)) {
      const body = await response.json();
      for (const fact of body.facts ?? []) {
        expect(fact.provenance).toBe('public');
        expect(fact.input_classes).toEqual(['public']);
        facts.add(fact.fact_id);
      }
    }
    if (url.pathname.startsWith('/api/facts/')) {
      const chain = await response.json();
      expect(chain.lineage.method).toBeTruthy();
      expect(chain.lineage.methodVersion).toBeTruthy();
      for (const source of chain.sources) {
        expect(source.sha256).toMatch(/^[a-f0-9]{64}$/);
        expect(source.publisher).toBeTruthy();
        expect(source.licenceOrTerms).toBeTruthy();
      }
      chainIds.add(chain.fact_id);
    }
  });
  return { forbidden, facts, chainIds, routes, fonts };
}

for (const lang of ['en', 'ar'] as const) {
  test(`Public opening to selected-area evidence and reset (${lang})`, async ({
    page,
    mounted,
  }) => {
    const seen = watch(page, mounted.origin);
    await page.goto(mounted.origin + '/?lang=' + lang);
    await expect(page.locator('[data-scene="opening"] h1')).toBeVisible();
    await expect(page.locator('[data-journey]')).toHaveCount(1);
    await expect(
      page.locator('[data-fragment="opening_electricity_unavailable"]'),
    ).toBeVisible();
    await expect(page.locator('[data-fact-chip="value"]')).toHaveCount(0);
    await page.locator('[data-action="guided-story"]').click();
    await page.locator('.stage[data-state="ready"]').waitFor();
    await chooseActivity(page, lang);
    await choosePlace(page, lang);
    await page.locator('[data-action="story-next"]').click();
    await expect(
      page.locator('[data-context-family="night_lights"]'),
    ).toBeVisible();
    await page.locator('[data-context-tab="population_age_sex"]').click();
    await expect(
      page.locator('[data-context-family="population_age_sex"]').first(),
    ).toBeVisible();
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
    expect(seen.chainIds.has(id!)).toBe(true);
    for (const route of [
      '/api/tools/resolve',
      '/api/tools/make_area',
      '/api/areas/shapes',
      '/api/playbooks/site_check',
      '/api/tools/night_lights',
      '/api/tools/population_age_sex',
      '/tiles/basemap.pmtiles',
    ])
      expect(seen.routes.has(route), route).toBe(true);
    expect([...seen.routes].some((route) => route.startsWith('/fonts/'))).toBe(
      true,
    );
    expect(seen.fonts.size).toBeGreaterThan(0);
    for (const [route, status] of seen.fonts) expect(status, route).toBe(200);
    expect(seen.forbidden).toEqual([]);
    await page.locator('[data-action="story-reset"]').click();
    await expect(page.locator('[data-scene="opening"]')).toBeVisible();
    await expect(page.locator('[data-context-family]')).toHaveCount(0);
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await expect(page.locator('[data-part="outline"]')).toHaveCount(0);
    // Caught same-origin model attempts are still recorded and rejected.
    await page.evaluate(
      "fetch('/api/ask', { method: 'POST' }).catch(() => undefined)",
    );
    expect(seen.forbidden).toHaveLength(1);
  });
}

for (const lang of ['en', 'ar'] as const) {
  test(`Public layers and venue context use mounted chains (${lang})`, async ({
    page,
    mounted,
  }) => {
    const seen = watch(page, mounted.origin);
    await page.goto(mounted.origin + '/?lang=' + lang);
    await page.locator('[data-action="guided-story"]').click();
    await page.locator('.stage[data-state="ready"]').waitFor();
    await chooseActivity(page, lang);
    await choosePlace(page, lang);
    await page.locator('.layer-chooser select').selectOption('public_places');
    await expect(
      page.locator('[data-busyness-place="INVENTED-venue-a"]'),
    ).toBeVisible();
    await page.locator('[data-busyness-place="INVENTED-venue-a"]').click();
    const busyness = page.locator('[data-context-family="venue_busyness"]');
    await expect(busyness).toBeVisible();
    await expect(
      busyness.locator('[data-caveat="relative_busyness_not_people"]'),
    ).toBeVisible();
    await expect(
      busyness.locator('[data-kind="calendar_date"]').first(),
    ).toBeVisible();
    await expect(page.locator('[data-part="estimated-people"]')).toHaveCount(0);
    await page.locator('.layer-inspector > summary').click();
    for (const key of [
      'night_lights',
      'land_prices',
      'parcels',
      'rail_plan',
      'health_centres',
      'zoning',
      'commercial_points',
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
    expect(seen.forbidden).toEqual([]);
  });
}

for (const lang of ['en', 'ar'] as const)
  for (const mode of ['polygon', 'distance', 'walk', 'drive'] as const) {
    test(`single-pointer ${mode} preserves its story request (${lang})`, async ({
      page,
      mounted,
    }) => {
      await page.goto(mounted.origin + '/?lang=' + lang);
      await page.locator('[data-action="guided-story"]').click();
      await page.locator('.stage[data-state="ready"]').waitFor();
      await chooseActivity(page, lang);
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
      const request = page.waitForRequest(
        (req) => new URL(req.url()).pathname === '/api/playbooks/site_check',
      );
      await page.locator('[data-action="story-next"]').click();
      const body = (await request).postDataJSON();
      if (mode === 'polygon') {
        expect(body.shape_id).toBeTruthy();
        expect(body.pin).toBeUndefined();
      } else {
        expect(body.mode).toBe(mode);
        expect(body.cutoff).toBe(mode === 'distance' ? 500 : 15);
      }
      await expect(
        page.locator('[data-context-family="night_lights"]'),
      ).toBeVisible();
      await expect(page.locator('[role="alert"]')).toHaveCount(0);
    });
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
    const load = document.fonts.load.bind(document.fonts);
    document.fonts.load = (...args) => gate.then(() => load(...args));
  });
  await page.goto(mounted.origin + '/?lang=ar');
  await expect(page.locator('#root')).toBeEmpty();
  await page.evaluate(() => Reflect.get(globalThis, 'releaseOpeningFonts')());
  await expect(page.locator('[data-scene="opening"] h1')).toBeVisible();
  expect(
    await page.evaluate(() =>
      document.fonts.check('500 16px "IBM Plex Sans Arabic"', 'المنطقة'),
    ),
  ).toBe(true);
});

test('missing interface faces refuse font readiness and never show a story', async ({
  page,
  mounted,
}) => {
  await page.addInitScript(() => {
    document.fonts.load = async () => [];
  });
  await page.goto(mounted.origin + '/?lang=ar');
  await expect(page.locator('[data-scene="opening"]')).toHaveCount(0);
  await expect(page.getByRole('alert')).toContainText('خطوط الواجهة غير متاحة');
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
    const load = Reflect.get(window, 'fetch').bind(window);
    Object.defineProperty(window, 'fetch', {
      value: (input, init) => {
        const url = typeof input === 'string' ? input : input.url;
        if (url.includes('/fonts/')) return gate.then(() => load(input, init));
        return load(input, init);
      },
    });
  });
  await page.goto(mounted.origin + '/?lang=ar');
  await expect(page.locator('#root')).toBeEmpty();
  await page.evaluate(() => Reflect.get(globalThis, 'releaseOpeningGlyphs')());
  await expect(page.locator('[data-scene="opening"] h1')).toBeVisible();
  expect(
    await page.evaluate(() =>
      performance
        .getEntriesByType('resource')
        .some(({ name }) => name.includes('/fonts/')),
    ),
  ).toBe(true);
});

test('a missing glyph range refuses readiness and never shows a story', async ({
  page,
  mounted,
}) => {
  await page.route('**/fonts/**/1536-1791.pbf', (route) =>
    route.fulfill({ status: 404, contentType: 'application/json', body: '{}' }),
  );
  await page.goto(mounted.origin + '/?lang=ar');
  await expect(page.locator('[data-scene="opening"]')).toHaveCount(0);
  await expect(page.getByRole('alert')).toContainText('خطوط الواجهة غير متاحة');
});

test('a glyph range served with the wrong MIME type refuses readiness', async ({
  page,
  mounted,
}) => {
  await page.route('**/fonts/**/1536-1791.pbf', (route) =>
    route.fulfill({ status: 200, contentType: 'text/plain', body: 'x' }),
  );
  await page.goto(mounted.origin + '/?lang=ar');
  await expect(page.locator('[data-scene="opening"]')).toHaveCount(0);
  await expect(page.getByRole('alert')).toContainText('خطوط الواجهة غير متاحة');
});

for (const lang of ['en', 'ar'] as const) {
  test(`camera buttons pan, zoom, recentre and retain the view on language change (${lang})`, async ({
    page,
    mounted,
  }) => {
    await page.goto(mounted.origin + '/?lang=' + lang);
    await page.locator('.stage[data-state="ready"]').waitFor();
    await page.locator('.map-control-panel > summary').click();
    async function view() {
      return page.evaluate(() => {
        const map = (
          globalThis as unknown as {
            eiiMap: {
              getCenter: () => { lng: number; lat: number };
              getZoom: () => number;
            };
          }
        ).eiiMap;
        const center = map.getCenter();
        return { lon: center.lng, lat: center.lat, zoom: map.getZoom() };
      });
    }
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
    await page.locator('[data-camera="recentre"]').click();
    expect(await view()).toEqual(home);
  });
}
