/** Built opening page, served by test_building_credits on one disposable origin. */
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const [origin, mount] = process.argv.slice(2);
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
assert.ok(['heights', 'older', 'control'].includes(mount));

// Document 04, attribution table (ODbL and CC BY), and the en/ar credit strings.
const notices = {
  'footprints-ovt': 'Overture Maps Foundation, overturemaps.org.',
  'footprints-licence': 'License for theme: ODbL',
  'footprints-osm':
    '© OpenStreetMap contributors. Available under the Open Database License.',
  'footprint:Google Open Buildings':
    'Google Open Buildings. Available under CC BY 4.0.',
};
const words = {
  en: {
    lead: 'Building footprints: ',
    globfp:
      'Building heights: 3D-GloBFP, Che et al. 2024, CC BY 4.0, retrieved November 1, 2026. Heights are estimates.',
    refusal:
      'Fallback building heights are not drawn: their credit is missing.',
    error: 'Mean absolute error',
    missing: ['The terms are missing', 'The terms-read date is missing'],
  },
  ar: {
    lead: 'بصمات المباني: ',
    globfp:
      'ارتفاعات المباني: 3D-GloBFP، Che et al. 2024، CC BY 4.0، استُرجعت في 1 نوفمبر 2026. الارتفاعات تقديرات.',
    refusal:
      'لا تُرسم ارتفاعات المباني البديلة: بيانات الإسناد إلى المصدر غير متوفرة.',
    error: 'متوسط الخطأ المطلق',
    missing: ['نص الشروط غير متاح', 'تاريخ قراءة الشروط غير متاح'],
  },
};

// test_building_heights_read.py: FETCHED, INVENTORY_LINK and LANDMARK.
const sources = {
  'bldg_3dglobfp/invented-part': [
    'Invented heights publisher',
    'provider_terms',
    'Invented height tile terms',
    { en: 'September 11, 2026', ar: '11 سبتمبر 2026' },
    'https://heights.invalid/globfp/part.zip',
    'CC-BY-4.0',
    { en: 'November 1, 2026', ar: '1 نوفمبر 2026' },
    '1111111111111111111111111111111111111111111111111111111111111111',
  ],
  'bldg_ovt/invented-part-0': [
    'Invented inventory publisher',
    'dataset',
    'Invented inventory terms',
    { en: 'September 12, 2026', ar: '12 سبتمبر 2026' },
    'https://inventory.invalid/part-0.json',
    'ODbL-1.0',
    { en: 'October 30, 2026', ar: '30 أكتوبر 2026' },
    '4444444444444444444444444444444444444444444444444444444444444444',
  ],
  'bldg_wsf3d/invented-cell': [
    'Invented settlement publisher',
    'portal_terms',
    'terms to be read',
    'pending',
    'https://settlement.invalid/wsf/cell.tif',
    'invented-terms',
    { en: 'November 2, 2026', ar: '2 نوفمبر 2026' },
    '2222222222222222222222222222222222222222222222222222222222222222',
  ],
  'landmark_heights/SYN-LM-0001': [
    'Invented landmark publisher',
    'owner_decision',
    'Invented landmark terms',
    { en: 'September 14, 2026', ar: '14 سبتمبر 2026' },
    'https://landmark.invalid/SYN/page',
    'owner_decision',
    { en: 'October 29, 2026', ar: '29 أكتوبر 2026' },
    '5555555555555555555555555555555555555555555555555555555555555555',
  ],
};

// S3-T10: the laptop windows at which the credit strip of the area page is
// measured, and the recorded notices of map-credits.ts that this mount does
// not carry. With them the strip holds the longest set the page can show:
// the WSF 3D credit cannot draw until a release records its year and its
// landing page, so its refusal stands in its place.
const laptops = [
  [1366, 768],
  [1440, 900],
];
const others = {
  'footprint:Instituto Geográfico Nacional (España)':
    'Work derived from BTN 2024 ign.es. Available under CC BY 4.0',
  'footprint:Microsoft ML Buildings':
    'Global ML Building Footprints. Licensed by Microsoft under the Open Database License.',
  'footprint:USGS Lidar':
    'USGS 3D Elevation Program Digital Elevation Program.',
};

// A paragraph can have a visible box even when a nested chip is hidden or
// clipped. Check each text run, including both ends of wrapped and RTL runs.
function readable(root) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const range = document.createRange();
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (!node.textContent.trim()) continue;
    const parent = node.parentElement;
    if (
      parent.closest('[hidden], [inert], [aria-hidden="true"]') ||
      getComputedStyle(parent).webkitTextFillColor.endsWith(', 0)') ||
      !parent.checkVisibility({
        opacityProperty: true,
        visibilityProperty: true,
      })
    )
      return false;
    range.selectNodeContents(node);
    const boxes = [...range.getClientRects()].filter((box) => box.width > 0);
    if (!boxes.length) return false;
    for (const { left, right, top, height } of boxes) {
      for (const x of [left + 1, (left + right) / 2, right - 1]) {
        if (!parent.contains(document.elementFromPoint(x, top + height / 2)))
          return false;
      }
    }
  }
  return true;
}

async function expectLine(line, expected, label) {
  assert.equal(await line.count(), 1, label);
  assert.equal(await line.textContent(), expected, label);
  // Chromium inserts layout breaks around the inline-flex reference chips.
  assert.equal((await line.innerText()).replaceAll('\n', ''), expected, label);
  assert.equal(await line.evaluate(readable), true, `${label} visible`);
}

async function expectMapCredits(block, lang) {
  for (const [id, notice] of Object.entries(notices)) {
    const line = block.locator(`[data-credit="${id}"]`);
    await expectLine(line, words[lang].lead + notice, id);
  }
  const height = block.locator('[data-credit="bldg_3dglobfp"]');
  await expectLine(height, words[lang].globfp, 'bldg_3dglobfp');
  assert.equal(
    await block.locator('[data-credit="bldg_wsf3d"]').count(),
    0,
    'WSF 3D without a production year',
  );
  const refused = block.locator('[data-height-credit-refused]');
  await expectLine(refused, words[lang].refusal, 'WSF 3D refusal');
  assert.equal(
    await refused.getAttribute('data-height-credit-refused'),
    'wsf3d_production_year_invalid',
  );
}

// The strip against the map area, and whether its texts run as plain lines.
function stripForm(strip) {
  const map = strip.closest('.stage').getBoundingClientRect();
  const box = strip.getBoundingClientRect();
  const boxed = (chip) => {
    const style = getComputedStyle(chip);
    return (
      style.display !== 'inline' ||
      style.minBlockSize !== '0px' ||
      style.paddingBlockStart !== '0px' ||
      style.borderBlockStartWidth !== '0px'
    );
  };
  return {
    strip: box.height,
    map: map.height,
    inside:
      box.top >= map.top &&
      box.bottom <= map.bottom &&
      box.left >= map.left &&
      box.right <= map.right,
    scrolls:
      strip.scrollHeight > strip.clientHeight + 1 ||
      strip.scrollWidth > strip.clientWidth + 1,
    boxes: [...strip.querySelectorAll('.chip')].filter(boxed).length,
    blocks: [...strip.querySelectorAll(':scope > p')].filter(
      (line) => getComputedStyle(line).display !== 'inline',
    ).length,
  };
}

// The notices the mount lacks, each as a copy of the page's own last
// footprint line with the other notice in its chip, in the owed order.
function addNotices(strip, notices) {
  let last = strip.querySelector('[data-credit^="footprint:"]');
  for (const [id, notice] of Object.entries(notices)) {
    const line = last.cloneNode(true);
    line.dataset.credit = id;
    line.dataset.probe = '';
    line.querySelector('.chip-num').textContent = notice;
    last.after(line);
    last = line;
  }
}

// Result 6 and 7 of S3-T10 on a laptop: the strip is at most a quarter of
// the map area, inside it, with every credit a plain line in view.
async function expectLowStrip(page, block, lang, theme) {
  for (const [width, height] of laptops) {
    await page.setViewportSize({ width, height });
    for (const set of ['mounted', 'longest']) {
      if (set === 'longest') await block.evaluate(addNotices, others);
      const form = await block.evaluate(stripForm);
      const label = `${set} set ${width}x${height} ${lang} ${JSON.stringify(form)}`;
      console.log(lang, theme, mount, 'strip', label);
      assert.ok(form.strip <= form.map / 4, `strip over a quarter: ${label}`);
      assert.equal(form.inside, true, `strip outside the map: ${label}`);
      assert.equal(form.scrolls, false, `strip scrolls: ${label}`);
      assert.equal(form.boxes, 0, `boxed credit text: ${label}`);
      assert.equal(form.blocks, 0, `credit on a row of its own: ${label}`);
      await expectMapCredits(block, lang);
      const lines = block.locator(':scope > p');
      for (let index = 0; index < (await lines.count()); index++) {
        assert.equal(
          await lines.nth(index).evaluate(readable),
          true,
          `line ${index} visible: ${label}`,
        );
      }
      if (set === 'mounted') continue;
      for (const [id, notice] of Object.entries(others)) {
        const line = block.locator(`[data-credit="${id}"]`);
        await expectLine(line, words[lang].lead + notice, id);
      }
      await block.evaluate((strip) => {
        for (const line of strip.querySelectorAll('[data-probe]'))
          line.remove();
      });
    }
  }
  await page.setViewportSize({ width: 1920, height: 1080 });
}

async function expectSourceChain(page, legend, lang) {
  await legend.locator('[data-part="more-evidence"] > summary').click();
  const error = legend
    .locator('[data-part="fallback-panel"] [data-fallback="floor_count"]')
    .getByText(words[lang].error, { exact: true })
    .locator('..')
    .locator('[data-fact-chip="compact"]');
  const id = await error.getAttribute('data-fact-id');
  assert.ok(id);
  await error.click();
  const drawer = page.getByRole('dialog');
  await drawer.waitFor({ state: 'visible' });
  assert.equal(await drawer.getAttribute('data-fact-id'), id);
  await drawer.evaluate((root) =>
    Promise.all(root.getAnimations().map((animation) => animation.finished)),
  );
  const rows = drawer.locator('[data-part="source"]');
  const ids = await rows.evaluateAll((items) =>
    items.map((row) => row.querySelector('[data-record]')?.dataset.record),
  );
  assert.deepEqual(
    [...ids].sort(),
    Object.keys(sources).sort(),
    'drawer sources',
  );
  for (const [index, source] of ids.entries()) {
    const row = rows.nth(index);
    await row.evaluate((node) => node.scrollIntoView({ block: 'center' }));
    const chips = row.locator('[data-fact-chip="reference"]');
    const expected = sources[source].map((value) => value[lang] ?? value);
    const gap = mount === 'older' && source === 'landmark_heights/SYN-LM-0001';
    if (gap) expected.splice(2, 2);
    assert.deepEqual(await chips.allInnerTexts(), expected, source);
    assert.deepEqual(
      await row.locator('[data-missing]').allInnerTexts(),
      gap ? words[lang].missing : [],
      source,
    );
    if (!gap) {
      assert.equal(
        await chips.nth(3).getAttribute('data-kind'),
        expected[3] === 'pending' ? 'published_text' : 'calendar_date',
        source,
      );
    }
    const records = await chips.evaluateAll((items) =>
      items.map((chip) => chip.dataset.record),
    );
    assert.deepEqual(
      records,
      expected.map(() => source),
      source,
    );
    assert.equal(await row.evaluate(readable), true, `${source} visible`);
  }
}

async function checkView(page, lang, theme) {
  const url = origin + '/api/building-heights';
  const read = page.waitForResponse(url);
  await page.goto(`${origin}/?lang=${lang}&theme=${theme}`);
  await page.locator('[data-question="site"]').click();
  const response = await read;
  const stage = page.locator('.stage[data-state="ready"]');
  await stage.waitFor();
  const shell = page.locator('.shell');
  assert.equal(await shell.getAttribute('lang'), lang);
  assert.equal(await shell.getAttribute('dir'), lang === 'ar' ? 'rtl' : 'ltr');
  assert.equal(await shell.getAttribute('data-theme'), theme);
  const block = stage.locator('[data-part="attribution"]');
  const legend = stage.locator('[data-part="buildings-legend"]');
  if (mount === 'control') {
    assert.equal(response.status(), 404);
    // useHeights discards the 404 body. Check its reason on the same mount.
    const absent = await page.request.get(url, { maxRedirects: 0 });
    assert.deepEqual(await absent.json(), {
      status: 'NO_DATA',
      reason: 'heights_absent',
    });
    await page.waitForLoadState('networkidle');
    assert.equal(await legend.count(), 0);
    assert.equal(await block.isVisible(), true);
    assert.equal(await block.locator('[data-credit]').count(), 0);
    assert.equal(await block.textContent(), '© OpenStreetMap © Protomaps');
    return;
  }
  assert.equal(response.status(), 200);
  // Buildings are raised, with the words on their shadows, from zoom 14 on
  // (decision 0225): go to the first building of the mount.
  const [[first]] = (await response.json()).buildings[0].footprint;
  await page.evaluate(
    ([lng, lat]) => globalThis.eiiMap.jumpTo({ center: [lng, lat], zoom: 15 }),
    first,
  );
  // useBuildings sets a nonempty shadow selection after applying the layers.
  await legend.locator('[data-words="shadow-estimated"]').waitFor();
  await page.evaluate(() => document.fonts.ready);
  assert.equal(await block.isVisible(), true, 'map attribution visible');
  await expectMapCredits(block, lang);
  await expectLowStrip(page, block, lang, theme);
  await expectSourceChain(page, legend, lang);
}

const browser = await chromium.launch({ headless: true });
try {
  for (const lang of ['en', 'ar']) {
    for (const theme of ['dark', 'light']) {
      const context = await browser.newContext({
        serviceWorkers: 'block',
        viewport: { width: 1920, height: 1080 },
      });
      const origins = new Set();
      context.on('request', (request) => {
        const url = new URL(request.url());
        if (!['blob:', 'data:'].includes(url.protocol)) origins.add(url.origin);
      });
      await context.route('**/*', (route) =>
        new URL(route.request().url()).origin === origin
          ? route.continue()
          : route.abort(),
      );
      await checkView(await context.newPage(), lang, theme);
      await context.close();
      assert.deepEqual([...origins], [origin], 'loopback requests only');
      console.log(lang, theme, mount, 'OK');
    }
  }
} finally {
  await browser.close();
}
