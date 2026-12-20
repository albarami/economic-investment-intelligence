/** Executed by test_mounted_browser.py against create_app, never Vite. */
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

function expectCreditText(actual, expected, sourceId, field) {
  assert.equal(actual, expected, `${sourceId}.${field}`);
}

function expectClosedCredit(sourceRow, wire) {
  const label = `${wire.sourceId}.extraCredit`;
  assert.deepEqual({ ...sourceRow(wire) }, wire, `${label} valid source`);
  assert.throws(
    () => sourceRow({ ...wire, extraCredit: 'INVENTED' }),
    { name: 'Error', message: 'chain_refused' },
    `${label} chain_refused`,
  );
}

async function expectMissingCredit(row, sourceId) {
  const missing = row.locator(':scope > [data-missing="credit"]');
  const label = `${sourceId}.extraCredit data-missing="credit"`;
  assert.equal(await missing.count(), 1, label);
  assert.ok(await missing.isVisible(), `${label} visible`);
  const credit = row.locator(':scope > [data-component="source_credit"]');
  assert.equal(await credit.count(), 0, `${label} withheld`);
}

const origin = process.env.EII_TEST_ORIGIN;
assert.match(origin ?? '', /^http:\/\/127\.0\.0\.1:\d+$/);
const creditChip =
  '[data-component="source_credit"] [data-fact-chip="reference"]';
const fields = ['publisher', 'licenceBasis', 'termsWords', 'termsReadOn'];
const dates = {
  '2026-04-05': { en: 'April 5, 2026', ar: '5 أبريل 2026' },
  '2025-04-13': { en: 'April 13, 2025', ar: '13 أبريل 2025' },
};

const BODY_WAIT_MS = 10000;
const POLL_MS = 20;
const FIRMS_LAYER = 'fc_firms_per_tower';
const ACCIDENTS_GAP = ['accidents'];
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

async function untilMapped(selection, key) {
  const { layers: layerBodies } = selection;
  const deadline = Date.now() + BODY_WAIT_MS;
  while (!layerBodies.has(key)) {
    if (Date.now() > deadline) assert.fail(key);
    await poll(selection, deadline);
  }
  return layerBodies.get(key);
}

async function showLayer(page, key, selection) {
  const select = page.locator('.layer-chooser select');
  if ((await select.inputValue()) !== key) {
    // Revisited layers must supply their own GETs, even for identical fact IDs.
    selection = newSelection(selection.responses);
    const waiting = page.waitForResponse(
      (response) => new URL(response.url()).pathname === '/api/layers/' + key,
    );
    await select.selectOption(key);
    const response = await waiting;
    assert.equal(response.ok(), true, key);
  }
  const body = await untilMapped(selection, key);
  return { selection, body };
}

async function openInspector(page) {
  const inspector = page.locator('.layer-inspector');
  await inspector.waitFor({ state: 'attached' });
  if (!(await inspector.evaluate((node) => node.open)))
    await inspector.locator(':scope > summary').click();
}

async function chainFor(selection, factId) {
  const { chains } = selection;
  const deadline = Date.now() + BODY_WAIT_MS;
  while (!chains.has(factId)) {
    if (Date.now() > deadline) assert.fail(factId);
    await poll(selection, deadline);
  }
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
  assert.equal(await pairs.count(), fields.length, source.sourceId);
  for (const [index, field] of fields.entries()) {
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

async function assertLayerChain(page, key, body, selection, lang) {
  const layer = body.payload.layers[0];
  assert.equal(layer.key, key);
  assert.equal(body.status, 'ok', key);
  const own = new Set(body.facts.map((fact) => fact.fact_id));
  assert.ok(own.has(layer.source_chain_fact_id), key);
  await chainFor(selection, layer.source_chain_fact_id);
  // The inspector mounts only after the app has read every fact's chain.
  await openInspector(page);
  await finishSelection(selection);
  const chain = selectedChain(key, selection);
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
      'gis_address',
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

async function assertFirmsLayer(page, body) {
  assert.deepEqual(body.facts, []);
  assert.equal(body.status, 'NO_DATA');
  await page.getByRole('alert').waitFor({ state: 'visible' });
}

async function assertReleasedLayers(page, lang, previous) {
  const browserKeys = await page
    .locator('.layer-chooser select option')
    .evaluateAll((nodes) => nodes.map((node) => node.value));
  const opened = [];
  for (const key of browserKeys) {
    const { selection, body } = await showLayer(page, key, previous);
    previous = selection;
    if (key === FIRMS_LAYER) {
      await assertFirmsLayer(page, body);
    } else {
      await assertLayerChain(page, key, body, selection, lang);
    }
    opened.push(key);
  }
  assert.deepEqual([...opened].sort(), [...browserKeys].sort());
  const pending = API_LAYER_KEYS.filter(
    (key) => !browserKeys.includes(key),
  ).sort();
  assert.deepEqual(pending, ACCIDENTS_GAP);
}

function newSelection(responses) {
  return {
    responses,
    layers: new Map(),
    chains: new Map(),
    emitted: new Set(),
  };
}

// A response event can precede its body. Keep the body read inside the
// caller's deadline so a stalled GET cannot suspend the polling loop.
async function readBody(response, deadline) {
  let timer;
  try {
    return await Promise.race([
      response.json(),
      new Promise((_, reject) => {
        timer = setTimeout(
          () => reject(new Error('response body timeout')),
          deadline - Date.now(),
        );
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

async function drainResponses(selection, deadline = Date.now() + BODY_WAIT_MS) {
  const { responses, layers, chains, emitted } = selection;
  for (const response of responses.splice(0)) {
    const path = new URL(response.url()).pathname;
    if (path === '/api/release')
      selection.summary = await readBody(response, deadline);
    if (path.startsWith('/api/layers/')) {
      const body = await readBody(response, deadline);
      layers.set(path.slice('/api/layers/'.length), body);
      for (const fact of body.facts) emitted.add(fact.fact_id);
    }
    const match = path.match(/^\/api\/facts\/([^/]+)\/lineage$/);
    if (match) {
      const chain = await readBody(response, deadline);
      assert.equal(chain.fact_id, match[1]);
      chains.set(match[1], chain);
    }
  }
}

async function poll(selection, deadline) {
  if (selection.responses.length) await drainResponses(selection, deadline);
  else await new Promise((resolve) => setTimeout(resolve, POLL_MS));
}

async function finishSelection(selection) {
  await drainResponses(selection);
  const { chains, emitted } = selection;
  assert.ok(emitted.size > 0);
  assert.deepEqual([...chains.keys()].sort(), [...emitted].sort());
}

// The control mounts after the app has consumed this selection's GETs. Read
// their bodies here so no async listener can outlive the selection or page.
async function readSelection(responses) {
  const selection = newSelection(responses);
  await finishSelection(selection);
  return selection;
}

function selectedChain(key, { summary, layers, chains }) {
  const body = layers.get(key);
  assert.ok(body);
  const layer = body.payload.layers.find((row) => row.key === key);
  const id = layer?.source_chain_fact_id;
  assert.ok(typeof id === 'string' && id.length > 0);
  const fact = body.facts.find((row) => row.fact_id === id);
  assert.equal(fact?.fact_id, id);
  const chain = chains.get(id);
  assert.equal(chain?.fact_id, id);
  assert.ok(summary?.release_id);
  assert.equal(fact.release_id, summary.release_id);
  assert.equal(chain.release_id, summary.release_id);
  assert.equal(chain.lineage.releaseId, summary.release_id);
  assert.ok(
    summary.tables.some(
      (table) =>
        table.tableName === chain.lineage.tableName &&
        table.releaseId === summary.release_id,
    ),
  );
  return chain;
}

async function expectVisibleCredits(drawer, lang, key, chain) {
  assert.equal(await drawer.getAttribute('data-fact-id'), chain.fact_id);
  const ids = chain.sources.map((source) => source.sourceId).sort();
  assert.deepEqual(ids, [...chain.lineage.sourceIds].sort());
  if (key === 'parcels') {
    assert.deepEqual(ids, ['gis_address', 'src-invented']);
    for (const field of fields)
      assert.notEqual(chain.sources[0][field], chain.sources[1][field], field);
    assert.deepEqual(
      chain.sources.map((source) => source.termsReadOn).sort(),
      Object.keys(dates).sort(),
    );
  } else {
    assert.deepEqual(ids, ['ntl_blackmarble']);
    assert.equal(chain.sources[0].termsWords, 'terms to be read');
    assert.equal(chain.sources[0].termsReadOn, 'pending');
  }

  const rows = drawer.locator('[data-part="source"]');
  assert.equal(await rows.count(), ids.length);
  const byId = new Map();
  for (const row of await rows.all()) {
    assert.ok(await row.isVisible());
    const chips = row.locator(creditChip);
    assert.equal(await chips.count(), fields.length);
    byId.set(await chips.first().getAttribute('data-record'), row);
  }
  assert.deepEqual([...byId.keys()].sort(), ids);
  assert.deepEqual([...byId.keys()], ids);

  let checked = 0;
  for (const source of chain.sources) {
    const { sourceId } = source;
    const row = byId.get(sourceId);
    const chips = row.locator(creditChip);
    for (const [index, field] of fields.entries()) {
      const chip = chips.nth(index);
      const name = `${sourceId}.${field}`;
      const dated = field === 'termsReadOn' && source[field] !== 'pending';
      const expected = dated ? dates[source[field]][lang] : source[field];
      assert.ok(await chip.isVisible(), name);
      assert.equal(await chip.getAttribute('data-record'), sourceId, name);
      expectCreditText(
        await chip.textContent(),
        expected,
        source.sourceId,
        field,
      );
      assert.equal(
        await chip.getAttribute('data-kind'),
        dated ? 'calendar_date' : 'published_text',
        name,
      );
      checked++;
    }
    if (key === 'night_lights') {
      const date = row.locator('[data-kind="calendar_date"]');
      assert.equal(await date.count(), 1);
      assert.ok(await date.isVisible());
      assert.equal(await date.getAttribute('data-record'), sourceId);
      const label = row.locator(
        ':scope > .chain-pair:has([data-kind="calendar_date"]) > .chain-label',
      );
      assert.equal(
        await label.textContent(),
        lang === 'ar' ? 'تاريخ الاطلاع' : 'Retrieval date',
      );
    }
  }
  return checked;
}

const browser = await chromium.launch({ headless: true });
try {
  for (const lang of ['en', 'ar']) {
    let checked = 0;
    for (const theme of ['dark', 'light']) {
      const context = await browser.newContext({ serviceWorkers: 'block' });
      const forbidden = [];
      const responses = [];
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
      page.on('response', (response) => {
        const url = new URL(response.url());
        if (
          url.origin === origin &&
          url.pathname.startsWith('/api/') &&
          response.request().method() === 'GET' &&
          response.ok()
        )
          responses.push(response);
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
      let selection = await readSelection(responses);
      const { emitted, chains } = selection;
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
      const first = chain.sources[0];
      const publisher = drawer.locator(
        `${creditChip}[data-record="${first.sourceId}"]`,
      );
      assert.equal(
        await publisher.first().textContent(),
        first.publisher,
        `${first.sourceId}.publisher`,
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
      for (const key of ['parcels', 'night_lights']) {
        await page.locator('.layer-chooser select').selectOption(key);
        const button = page.locator(
          `[data-action="source-chain"][data-scope="layer"][data-layer="${key}"]`,
        );
        await button.waitFor({ state: 'attached' });
        selection = await readSelection(responses);
        await openInspector(page);
        await button.click();
        await drawer.waitFor({ state: 'visible' });
        const chain = selectedChain(key, selection);
        checked += await expectVisibleCredits(drawer, lang, key, chain);
        await page.keyboard.press('Escape');
        await drawer.waitFor({ state: 'hidden' });
        assert.ok(
          await button.evaluate((node) => node === document.activeElement),
        );
        if (key === 'night_lights') await expectExtraCredit(page, chain);
      }
      await assertReleasedLayers(page, lang, selection);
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
    console.log(`${lang}: ${checked} layer credit value assertions`);
  }
  console.log(
    'PASS mounted-browser: en/ar dark/light; caught-egress plant rejected',
  );
} finally {
  await browser.close();
}

async function checkProjection(wire) {
  const { loadModule } =
    await import('../../spikes/performance/tests/module-harness.mjs');
  const load = (file, deps) =>
    loadModule(new URL('../../src/' + file, import.meta.url), deps, []);
  const least = await load('facts/least-real.ts', {});
  const registry = await load('facts/registry.ts', { './least-real': least });
  const { sourceRow } = await load('api/release.ts', {
    '../facts/registry': registry,
  });
  expectClosedCredit(sourceRow, wire);
}

function armExtraCredit(page, wire) {
  return page.evaluateHandle((source) => {
    const map = Array.prototype.map;
    let hits = 0;
    Array.prototype.map = function (...args) {
      const out = Reflect.apply(map, this, args);
      if (
        Array.isArray(this) &&
        this.length === 1 &&
        this[0]?.sourceId === source.sourceId &&
        this[0].termsReadOn === source.termsReadOn &&
        this[0].sha256 === source.sha256 &&
        out[0]?.sourceId === source.sourceId &&
        out[0].retrievalDate === source.retrievalDate &&
        out[0].credit?.publisher === source.publisher &&
        out[0].credit.licenceBasis === source.licenceBasis &&
        out[0].credit.termsWords === source.termsWords &&
        out[0].credit.termsReadOn === source.termsReadOn &&
        Object.keys(out[0].credit).length === 4
      ) {
        Object.assign(out[0].credit, { extraCredit: 'INVENTED' });
        hits += 1;
      }
      return out;
    };
    return () => {
      Array.prototype.map = map;
      return hits;
    };
  }, wire);
}

async function expectExtraCredit(page, chain) {
  const [wire] = chain.sources;
  assert.deepEqual(chain.lineage.sourceIds, ['ntl_blackmarble']);
  assert.equal(chain.sources.length, 1);
  assert.equal(wire.sourceId, 'ntl_blackmarble');
  await checkProjection(wire);
  const drawer = page.getByRole('dialog');
  await drawer.waitFor({ state: 'hidden' });
  const opener = page.locator(
    '[data-action="source-chain"][data-scope="layer"][data-layer="night_lights"]',
  );
  await opener.focus();
  const stop = await armExtraCredit(page, wire);
  let hits;
  try {
    await page.keyboard.press('Enter');
    await drawer.waitFor({ state: 'visible' });
  } finally {
    hits = await stop.evaluate((restore) => restore());
    await stop.dispose();
  }
  assert.ok(hits > 0, `${wire.sourceId}.extraCredit injection`);
  assert.equal(await drawer.getAttribute('data-fact-id'), chain.fact_id);
  const row = drawer.locator('[data-part="source"]');
  assert.equal(await row.count(), 1);
  const records = await row
    .locator(
      ':scope > .chain-pair:not([data-component]) [data-kind="calendar_date"]',
    )
    .evaluateAll((chips) => chips.map((chip) => chip.dataset.record));
  assert.deepEqual(records, [wire.sourceId]);
  await expectMissingCredit(row, wire.sourceId);
  await page.keyboard.press('Escape');
  await drawer.waitFor({ state: 'hidden' });
  assert.ok(await opener.evaluate((node) => node === document.activeElement));
}
