/** Executed by test_mounted_browser.py against create_app, never Vite. */
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const BODY_WAIT_MS = 10000;
const POLL_MS = 20;
const FIRMS_LAYER = 'fc_firms_per_tower';
const ACCIDENTS_GAP = ['accidents'];
const CREDIT_FIELDS = [
  'publisher',
  'licenceBasis',
  'termsWords',
  'termsReadOn',
];
const BIDI = /[\u200e\u200f\u202a-\u202e\u2066-\u2069]/g;
const API_LAYER_KEYS = (process.env.EII_TEST_API_LAYER_KEYS ?? '')
  .split(',')
  .filter((key) => key !== '');
assert.ok(API_LAYER_KEYS.includes('accidents'));

const dateText = new Map();

async function formattedDate(page, value, lang) {
  const cacheKey = lang + '\0' + value;
  const held = dateText.get(cacheKey);
  if (held !== undefined) return held;
  const text = await page.evaluate(
    ({ value: date, language }) => {
      const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
      if (!match) return '';
      return new Intl.DateTimeFormat(
        language === 'ar' ? 'ar-QA-u-nu-latn' : 'en-QA',
        {
          calendar: 'gregory',
          numberingSystem: 'latn',
          timeZone: 'UTC',
          year: 'numeric',
          month: 'long',
          day: 'numeric',
        },
      ).format(
        Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])),
      );
    },
    { value, language: lang },
  );
  const stripped = text.replace(BIDI, '');
  dateText.set(cacheKey, stripped);
  return stripped;
}

async function untilMapped(layerBodies, key) {
  const deadline = Date.now() + BODY_WAIT_MS;
  while (!layerBodies.has(key)) {
    if (Date.now() > deadline) assert.fail(key);
    await new Promise((resolve) => setTimeout(resolve, POLL_MS));
  }
  return layerBodies.get(key);
}

async function showLayer(page, key, layerBodies) {
  const select = page.locator('.layer-chooser select');
  if ((await select.inputValue()) !== key) {
    const waiting = page.waitForResponse(
      (response) => new URL(response.url()).pathname === '/api/layers/' + key,
    );
    await select.selectOption(key);
    const response = await waiting;
    assert.equal(response.ok(), true, key);
  }
  return untilMapped(layerBodies, key);
}

async function openInspector(page) {
  const inspector = page.locator('.layer-inspector');
  await inspector.waitFor({ state: 'attached' });
  if (!(await inspector.evaluate((node) => node.open)))
    await inspector.locator(':scope > summary').click();
}

async function chainFor(chains, factId) {
  const deadline = Date.now() + BODY_WAIT_MS;
  while (!chains.has(factId)) {
    if (Date.now() > deadline) assert.fail(factId);
    await new Promise((resolve) => setTimeout(resolve, POLL_MS));
  }
  return chains.get(factId);
}

function creditKind(field, source) {
  if (field === 'termsReadOn' && source.termsReadOn !== 'pending')
    return 'calendar_date';
  return 'published_text';
}

async function assertCreditFields(page, row, source, lang, retrievalText) {
  const pairs = row.locator(
    ':scope > [data-component="source_credit"] > .chain-pair',
  );
  assert.equal(await pairs.count(), CREDIT_FIELDS.length, source.sourceId);
  for (const [index, field] of CREDIT_FIELDS.entries()) {
    const chip = pairs.nth(index).locator('[data-fact-chip="reference"]');
    await chip.waitFor({ state: 'visible' });
    const kind = creditKind(field, source);
    assert.equal(await chip.getAttribute('data-kind'), kind, field);
    assert.equal(
      await chip.getAttribute('data-record'),
      source.sourceId,
      field,
    );
    const expected =
      kind === 'calendar_date'
        ? await formattedDate(page, source[field], lang)
        : source[field];
    assert.equal(await chip.textContent(), expected, field);
    if (field === 'termsReadOn')
      assert.notEqual(await chip.textContent(), retrievalText, field);
  }
}

async function assertSourceRow(page, drawer, source, lang) {
  const rows = drawer.locator('[data-part="source"]');
  let row = null;
  for (let index = 0; index < (await rows.count()); index += 1) {
    const candidate = rows.nth(index);
    if (
      (await candidate.locator(`[data-record="${source.sourceId}"]`).count()) >
      0
    )
      row = candidate;
  }
  assert.ok(row, source.sourceId);
  const retrievalText = await formattedDate(page, source.retrievalDate, lang);
  await assertCreditFields(page, row, source, lang, retrievalText);
  const pairs = row.locator(':scope > .chain-pair');
  assert.equal(await pairs.count(), 5, source.sourceId);
  const retrieval = pairs.nth(3).locator('[data-fact-chip="reference"]');
  assert.equal(await retrieval.count(), 1, source.sourceId);
  assert.equal(await retrieval.getAttribute('data-kind'), 'calendar_date');
  assert.equal(await retrieval.textContent(), retrievalText);
  const hash = pairs.nth(4).locator('[data-fact-chip="reference"]');
  await hash.waitFor({ state: 'visible' });
  assert.equal(await hash.textContent(), source.sha256);
}

async function assertPlateCredits(page, key, sources, factId, lang) {
  const plates = page.locator(`[data-credit="${key}"][data-source]`);
  assert.ok((await plates.count()) > 0, key);
  for (let index = 0; index < (await plates.count()); index += 1) {
    const plate = plates.nth(index);
    await plate.waitFor({ state: 'visible' });
    const sourceId = await plate.getAttribute('data-source');
    const source = sources.find((item) => item.sourceId === sourceId);
    assert.ok(source, sourceId);
    assert.equal(
      await plate
        .locator('[data-credit-field="source-publisher"]')
        .textContent(),
      source.publisher,
    );
    const dateChip = plate.locator(
      `[data-kind="calendar_date"][data-record="${factId}"]`,
    );
    assert.equal(await dateChip.count(), 1, sourceId);
    await dateChip.waitFor({ state: 'visible' });
    assert.equal(
      await dateChip.textContent(),
      await formattedDate(page, source.retrievalDate, lang),
      key + ':' + sourceId,
    );
  }
}

async function assertLayerChain(page, key, body, chains, lang) {
  const layer = body.payload.layers[0];
  assert.equal(layer.key, key);
  assert.equal(body.status, 'ok', key);
  const own = new Set(body.facts.map((fact) => fact.fact_id));
  assert.ok(own.has(layer.source_chain_fact_id), key);
  const chain = await chainFor(chains, layer.source_chain_fact_id);
  await openInspector(page);
  await assertPlateCredits(
    page,
    key,
    chain.sources,
    layer.source_chain_fact_id,
    lang,
  );
  const opener = page.locator(
    `[data-action="source-chain"][data-scope="layer"][data-layer="${key}"]`,
  );
  await opener.waitFor({ state: 'visible' });
  await opener.click();
  const drawer = page.getByRole('dialog');
  await drawer.waitFor({ state: 'visible' });
  const factId = await drawer.getAttribute('data-fact-id');
  assert.equal(factId, layer.source_chain_fact_id);
  assert.ok(own.has(factId), factId);
  if (key === 'parcels')
    assert.deepEqual(chain.sources.map((source) => source.sourceId).sort(), [
      'ntl_blackmarble',
      'src-invented',
    ]);
  const method = drawer.locator('[data-part="method"]');
  assert.ok((await method.textContent()).includes(chain.lineage.method), key);
  assert.ok(
    (await method.textContent()).includes(chain.lineage.methodVersion),
    key,
  );
  assert.equal(
    await drawer.locator('[data-part="source"]').count(),
    chain.sources.length,
    key,
  );
  for (const source of chain.sources)
    await assertSourceRow(page, drawer, source, lang);
  await page.keyboard.press('Escape');
  await drawer.waitFor({ state: 'hidden' });
}

async function assertFirmsLayer(page, layerBodies) {
  const body = await showLayer(page, FIRMS_LAYER, layerBodies);
  assert.deepEqual(body.facts, []);
  assert.equal(body.status, 'NO_DATA');
  await page.getByRole('alert').waitFor({ state: 'visible' });
}

async function assertReleasedLayers(page, lang, chains, layerBodies) {
  const browserKeys = await page
    .locator('.layer-chooser select option')
    .evaluateAll((nodes) => nodes.map((node) => node.value));
  const opened = [];
  for (const key of browserKeys) {
    if (key === FIRMS_LAYER) {
      await assertFirmsLayer(page, layerBodies);
      opened.push(key);
      continue;
    }
    const body = await showLayer(page, key, layerBodies);
    await assertLayerChain(page, key, body, chains, lang);
    opened.push(key);
  }
  assert.deepEqual([...opened].sort(), [...browserKeys].sort());
  const pending = API_LAYER_KEYS.filter(
    (key) => !browserKeys.includes(key),
  ).sort();
  assert.deepEqual(pending, ACCIDENTS_GAP);
}

const origin = process.env.EII_TEST_ORIGIN;
assert.match(origin ?? '', /^http:\/\/127\.0\.0\.1:\d+$/);
const browser = await chromium.launch({ headless: true });
try {
  for (const lang of ['en', 'ar']) {
    for (const theme of ['dark', 'light']) {
      const context = await browser.newContext({ serviceWorkers: 'block' });
      const forbidden = [];
      const chains = new Map();
      const emitted = new Set();
      const layerBodies = new Map();
      const page = await context.newPage();
      context.on('request', (request) => {
        const url = new URL(request.url());
        if (!['blob:', 'data:'].includes(url.protocol) && url.origin !== origin)
          forbidden.push(request.url());
      });
      // Deny egress; same-origin API responses are never intercepted or supplied.
      await context.route('**/*', (route) =>
        new URL(route.request().url()).origin === origin
          ? route.continue()
          : route.abort(),
      );
      page.on('response', async (response) => {
        const path = new URL(response.url()).pathname;
        if (path.startsWith('/api/layers/') && response.ok()) {
          const body = await response.json();
          layerBodies.set(path.slice('/api/layers/'.length), body);
          for (const fact of body.facts) emitted.add(fact.fact_id);
        }
        if (path.startsWith('/api/facts/') && response.ok()) {
          const chain = await response.json();
          chains.set(chain.fact_id, chain);
        }
      });
      await page.goto(origin + '/?lang=' + lang + '&theme=' + theme);
      await page.locator('[data-action="guided-story"]').click();
      await page.locator('.layer-inspector > summary').click();
      const chip = page.locator('[data-fact-chip="compact"]').first();
      await chip.waitFor({ state: 'visible' });
      assert.equal(
        await page.locator('.shell').getAttribute('dir'),
        lang === 'ar' ? 'rtl' : 'ltr',
      );
      assert.equal(
        await page.locator('.shell').getAttribute('data-theme'),
        theme,
      );
      assert.equal(await page.locator('.stage').getAttribute('dir'), 'ltr');
      assert.ok(emitted.size > 0);
      assert.deepEqual([...chains.keys()].sort(), [...emitted].sort());
      await chip.focus();
      await page.keyboard.press('Enter');
      const drawer = page.getByRole('dialog');
      await drawer.waitFor({ state: 'visible' });
      const factId = await drawer.getAttribute('data-fact-id');
      assert.ok(emitted.has(factId));
      const chain = chains.get(factId);
      assert.ok(chain);
      assert.ok((await drawer.textContent()).includes(chain.lineage.method));
      assert.ok(
        (await drawer.textContent()).includes(chain.sources[0].publisher),
      );
      assert.ok((await drawer.textContent()).includes(chain.sources[0].sha256));
      const outside = await drawer.evaluate((root) => {
        const clone = root.cloneNode(true);
        clone
          .querySelectorAll('[data-fact-chip]')
          .forEach((chip) => chip.remove());
        return /\p{Nd}/u.test(clone.textContent);
      });
      assert.equal(outside, false);
      await page.keyboard.press('Escape');
      assert.equal(
        await chip.evaluate((node) => node === document.activeElement),
        true,
      );
      await assertReleasedLayers(page, lang, chains, layerBodies);
      function noEgress() {
        assert.deepEqual(forbidden, []);
      }
      noEgress();
      await page.evaluate(
        "fetch('https://invented.invalid/model').catch(() => undefined)",
      );
      assert.throws(noEgress); // Caught external/model requests still fail the guard.
      await context.close();
    }
  }
  console.log(
    'PASS mounted-browser: en/ar dark/light; caught-egress plant rejected',
  );
} finally {
  await browser.close();
}
