/** Executed by test_mounted_browser.py against create_app, never Vite. */
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

function expectCreditText(actual, expected, sourceId, field) {
  assert.equal(actual, expected, `${sourceId}.${field}`);
}

function expectClosedCredit(readSource, wire) {
  const label = `${wire.sourceId}.extraCredit`;
  assert.deepEqual({ ...readSource(wire) }, wire, `${label} valid source`);
  assert.throws(
    () => readSource({ ...wire, extraCredit: 'INVENTED' }),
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

const guideView = JSON.parse(process.env.EII_TEST_GUIDE_VIEW ?? 'null');
const datedOrigin = process.env.EII_TEST_ORIGIN;
expectLoopbackOrigin(datedOrigin);
const childIds = JSON.parse(process.env.EII_TEST_CHILD_IDS);
const childCredits = JSON.parse(process.env.EII_TEST_CHILD_CREDITS);
const childViews = Object.keys(childIds);
const views = childViews.length ? childViews : ['parcels', 'night_lights'];
const creditChip =
  '[data-component="source_credit"] :is([data-fact-chip="reference"],[data-credit-word])';
const fields = ['publisher', 'licenceBasis', 'termsWords', 'termsReadOn'];
const dates = {
  '2026-04-05': { en: 'April 5, 2026', ar: '5 أبريل 2026' },
  '2025-04-13': { en: 'April 13, 2025', ar: '13 أبريل 2025' },
};

const creditDates = {
  ...dates,
  ...Object.fromEntries(
    Array.from({ length: 13 }, (_, index) => {
      const day = index + 3;
      return [
        `2025-02-${String(day).padStart(2, '0')}`,
        { en: `February ${day}, 2025`, ar: `${day} فبراير 2025` },
      ];
    }),
  ),
  '2025-02-01': { en: 'February 1, 2025', ar: '1 فبراير 2025' },
  '2025-02-02': { en: 'February 2, 2025', ar: '2 فبراير 2025' },
};

// The control mounts after the app has consumed this selection's GETs. Read
// their bodies here so no async listener can outlive the selection or page.
async function readSelection(responses) {
  const chains = new Map();
  const layers = new Map();
  const emitted = new Map();
  let summary;
  for (const response of responses.splice(0)) {
    const path = new URL(response.url()).pathname;
    if (path === '/api/release') summary = await response.json();
    if (path.startsWith('/api/layers/')) {
      const body = await response.json();
      layers.set(path.slice('/api/layers/'.length), body);
      for (const fact of body.facts)
        emitted.set(fact.fact_id, { fact, response });
    }
    const match = path.match(/^\/api\/facts\/([^/]+)\/lineage$/);
    if (match) {
      const chain = await response.json();
      assert.equal(chain.fact_id, match[1]);
      chains.set(match[1], chain);
    }
  }
  assert.ok(emitted.size > 0);
  // The page asks once for a chain that several facts share. Every request is
  // for an emitted fact, and every fact it skips has, on the server, exactly
  // the lineage and the sources of a chain that the page did load.
  const loaded = [...chains.values()];
  assert.ok(loaded.length > 0);
  for (const id of chains.keys()) assert.ok(emitted.has(id), id);
  for (const [id, { fact, response }] of emitted) {
    if (!chains.has(id)) {
      const { origin } = new URL(response.url());
      const own = await response
        .frame()
        .page()
        .request.get(`${origin}/api/facts/${id}/lineage`);
      assert.equal(own.status(), 200);
      const chain = await own.json();
      assert.equal(chain.fact_id, id);
      const shared = loaded.find(
        (row) => row.lineage.lineageId === fact.lineage_ref,
      );
      assert.ok(shared, id);
      assert.deepEqual(chain.lineage, shared.lineage);
      assert.deepEqual(chain.sources, shared.sources);
      chains.set(id, chain);
    }
    assert.equal(chains.get(id).lineage.lineageId, fact.lineage_ref);
  }
  return { summary, layers, chains, emitted };
}

const bulletin = 'prop_resi_units/weekly-residential-units-sales-bulletin';
const sales = new Map([
  [
    'prop_sales',
    {
      series: 'property_sales',
      table: 'pub_property_sale',
      en: 'Property sales',
      ar: 'مبيعات العقارات',
    },
  ],
  [
    bulletin,
    {
      series: 'residential_unit_sales',
      table: 'pub_property_resi',
      en: 'Residential unit sales',
      ar: 'مبيعات الوحدات السكنية',
    },
  ],
]);

function expectedSale(sourceId) {
  assert.ok(sales.has(sourceId), `unknown sales source: ${sourceId}`);
  return sales.get(sourceId);
}

async function selectSale(inspector, lang, sourceId, initial = false) {
  const sale = expectedSale(sourceId);
  const series = inspector
    .locator('[data-part="property-sales"]')
    .getByRole('button', { name: sale[lang], exact: true });
  if (!initial || sourceId !== 'prop_sales') await series.click();
  assert.equal(await series.getAttribute('aria-pressed'), 'true');
  if (initial && sourceId === 'prop_sales') {
    const other = inspector
      .locator('[data-part="property-sales"]')
      .getByRole('button', { name: expectedSale(bulletin)[lang], exact: true });
    assert.equal(await other.getAttribute('aria-pressed'), 'false');
  }
  const first = inspector.locator('button[data-feature]').first();
  assert.ok(await first.isVisible());
  return first.getAttribute('data-feature');
}

function selectedChain(key, { summary, layers, chains }, featureId) {
  const body = layers.get(key);
  assert.ok(body);
  const layer = body.payload.layers.find((row) => row.key === key);
  let id = layer?.source_chain_fact_id;
  if (key === 'property_prices') {
    // The layer button follows the first sale shown in the chosen series.
    const sale = layer.features.find((row) => row.feature_id === featureId);
    assert.equal(sale?.series, expectedSale(singleSourceId(key)).series);
    assert.equal(sale.source_id, singleSourceId(key));
    id = sale.fact_id;
  }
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

async function checkGuideLines(lang, ...groups) {
  for (const figures of groups) {
    for (const figure of await figures.all()) {
      const together = await figure.evaluate((node, rtl) => {
        const number = node.querySelector('.chip-num').getBoundingClientRect();
        const unit = node.querySelector('.chip-unit');
        const range = document.createRange();
        range.selectNodeContents(unit);
        const words = [...range.getClientRects()];
        return (
          words.length > 0 &&
          words.every(
            (word) =>
              Math.abs(word.top - words[0].top) < 1 &&
              word.top < number.bottom &&
              word.bottom > number.top &&
              (rtl ? word.right <= number.left : number.right <= word.left),
          )
        );
      }, lang === 'ar');
      assert.ok(together, await figure.textContent());
    }
  }
}

async function checkGuidePrices(page, lang, theme, body) {
  const inspector = page.locator('.layer-inspector');
  await inspector
    .locator('[data-feature="land:invented_commercial:a"]')
    .click();
  const card = inspector.locator(
    '[data-part="feature-panel"][data-layer="land_prices"]',
  );
  const key = page.locator(
    '.active-legend[data-layer="land_prices"] [data-part="class-legend"]',
  );
  await card.waitFor();
  await key.waitFor();
  await page.evaluate(() => document.fonts.ready);
  await card.scrollIntoViewIfNeeded();
  const prices = card.locator('.chip-figure');
  const breaks = key.locator('.chip-figure');
  const metre =
    lang === 'ar' ? 'ريال قطري لكل متر مربع' : 'QAR per square metre';
  const foot = lang === 'ar' ? 'ريال قطري لكل قدم مربع' : 'QAR per square foot';
  assert.deepEqual(await prices.allTextContents(), ['11' + metre, '1' + foot]);
  assert.deepEqual(
    await breaks.allTextContents(),
    [22, 32, 54, 86, 226].map((v) => v + metre),
  );
  const sizes = await prices
    .locator('.chip-num')
    .evaluateAll((nodes) =>
      nodes.map((node) => parseFloat(getComputedStyle(node).fontSize)),
    );
  assert.ok(sizes[0] > sizes[1]);
  await checkGuideLines(lang, prices, breaks);
  const { width, height } = page.viewportSize();
  await page.screenshot({
    path: `${process.env.EII_TEST_SHOTS}/guide-${width}x${height}-${lang}-${theme}.png`,
  });
  await inspector.locator('[data-use="invented_residential"]').first().click();
  // K has no published row. Decision 0286 keeps it off both the layer and map.
  const layer = body.payload.layers.find((row) => row.key === 'land_prices');
  const absent = 'district:INVENTED-district-k';
  assert.ok(layer.not_ranked.every((row) => row.district_code !== absent));
  assert.equal(
    await inspector.locator('[data-not-ranked^="' + absent + '"]').count(),
    0,
  );
  for (const letter of ['b', 'c']) {
    const district = 'district:INVENTED-district-' + letter;
    const entries = layer.not_ranked.filter(
      (row) =>
        row.district_code === district &&
        row.use_states.some((s) => s.use_category === 'invented_residential'),
    );
    assert.equal(entries.length, 1);
    const id = entries[0].feature_id;
    assert.equal(id, district + ':invented_residential');
    await inspector.locator('[data-not-ranked="' + id + '"]').click();
    const gap = inspector.locator(
      '[data-part="not-ranked-panel"][data-zone="' + id + '"]',
    );
    await gap.waitFor();
    await gap.scrollIntoViewIfNeeded();
    if (letter === 'b') {
      const pair = gap.locator('.guide-range .chip-figure');
      assert.deepEqual(await pair.allTextContents(), [
        '3,229' + metre,
        '300' + foot,
        '4,306' + metre,
        '400' + foot,
      ]);
      await checkGuideLines(lang, pair);
      const [low, , high] = await pair.evaluateAll((nodes) =>
        nodes.map((node) => node.getBoundingClientRect().x),
      );
      assert.ok(low < high);
    } else {
      const message = await gap.innerText();
      assert.ok(
        message.includes(
          lang === 'ar'
            ? 'يتوفّر على الخريطة سعر استرشادي لهذا الحيّ لاستخدام آخر، ولا يتوفّر سعر للاستخدام المختار.'
            : 'The map has a guide price for another use in this district. It has none for the selected use.',
        ),
      );
      assert.ok(
        !message.includes(
          lang === 'ar'
            ? 'لا يتوفّر على الخريطة سعر استرشادي لهذا الحيّ لأيّ استخدام في هذه النسخة.'
            : 'For this edition, the map has no guide price for this district under any use.',
        ),
      );
      assert.equal(await gap.locator('.chip-figure').count(), 0);
    }
    assert.ok(
      await gap.evaluate((node) => node.scrollWidth <= node.clientWidth),
    );
    await page.screenshot({
      path: `${process.env.EII_TEST_SHOTS}/guide-${letter}-${width}x${height}-${lang}-${theme}.png`,
    });
  }
}

const shownFields = fields.filter((field) => field !== 'licenceBasis');
function creditWords(source, field, lang) {
  if (field === 'termsReadOn' && source[field] === 'pending')
    return lang === 'ar' ? 'لم تُقرأ بعد' : 'Not yet read';
  if (field === 'termsWords' && source[field] === 'terms to be read')
    return lang === 'ar'
      ? 'لم نقرأ شروط الناشر بعد، لذلك لا نستطيع أن نبيّن ما تسمح به من إعادة استخدام.'
      : 'We have not read the publisher’s terms, so we cannot say what reuse they allow.';
  return source[field];
}

async function expectBasis(credit, source) {
  assert.ok(source.licenceBasis);
  assert.equal(
    await credit.getAttribute('data-licence-basis'),
    source.licenceBasis,
  );
  assert.ok(!(await credit.textContent()).includes(source.licenceBasis));
}

async function expectCreditFields(row, lang, source) {
  const { sourceId } = source;
  await expectBasis(row.locator('[data-component="source_credit"]'), source);
  let checked = 1;
  const chips = row.locator(creditChip);
  for (const [index, field] of shownFields.entries()) {
    const chip = chips.nth(index);
    const name = `${sourceId}.${field}`;
    const dated = field === 'termsReadOn' && source[field] !== 'pending';
    const expected = dated
      ? creditDates[source[field]][lang]
      : creditWords(source, field, lang);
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
      dated
        ? 'calendar_date'
        : source[field] !== expected
          ? 'catalogue'
          : 'published_text',
      name,
    );
    checked++;
  }
  return checked;
}

async function layerRows(button, key, expected) {
  const chain = button.locator('..');
  assert.equal(await chain.getAttribute('data-part'), 'layer-chain');
  const rows = chain.locator('[data-part="source"]');
  assert.equal(await rows.first().count(), 1, `${key} first source row`);
  const ids = await rows.evaluateAll(
    (items, selector) =>
      items.map((row) => row.querySelector(selector)?.dataset.record),
    creditChip,
  );
  assert.deepEqual(ids.slice().sort(), expected, `${key} layer source keys`);
  assert.equal(await rows.count(), expected.length, `${key} source rows`);
  return { rows, ids };
}

async function expectLayerCredits(button, key, lang, theme) {
  const { rows, ids } = await layerRows(button, key, childIds[key]);
  let checked = 0;
  for (const [index, sourceId] of ids.entries()) {
    const row = rows.nth(index);
    assert.ok(await row.isVisible(), sourceId);
    assert.equal(await row.locator(creditChip).count(), shownFields.length);
    checked += await expectCreditFields(row, lang, {
      sourceId,
      ...childCredits[sourceId],
    });
  }
  if (ids.length > 1 && theme === 'dark') {
    const page = button.page();
    const viewport = page.viewportSize();
    await page.setViewportSize({ width: 1280, height: 2000 });
    await button.locator('..').scrollIntoViewIfNeeded();
    await page.locator('.layer-inspector').screenshot({
      path: `${process.env.EII_TEST_SHOTS}/${lang}.png`,
    });
    await page.setViewportSize(viewport);
  }
  return checked;
}

async function expectVisibleCredits(drawer, lang, key, chain, own) {
  assert.equal(await drawer.getAttribute('data-fact-id'), chain.fact_id);
  const ids = chain.sources.map((source) => source.sourceId).sort();
  assert.deepEqual(ids, [...chain.lineage.sourceIds].sort());
  if (key === 'parcels' && !childIds[key]) {
    assert.deepEqual(ids, ['gis_address', 'src-invented']);
    // Without this the order below could pass on sorted ids alone.
    assert.equal(own, 'src-invented');
    for (const field of fields)
      assert.notEqual(chain.sources[0][field], chain.sources[1][field], field);
    assert.deepEqual(
      chain.sources.map((source) => source.termsReadOn).sort(),
      Object.keys(dates).sort(),
    );
  } else if (!childIds[key]) {
    assert.deepEqual(ids, [singleSourceId(key)]);
    assert.equal(chain.sources[0].termsWords, 'terms to be read');
    assert.equal(chain.sources[0].termsReadOn, 'pending');
  }

  const byId = await drawerRows(drawer, ids);
  // The opened row's own source stands first, the others keep wire order.
  const shown = ids.includes(own)
    ? [own, ...ids.filter((id) => id !== own)]
    : ids;
  assert.deepEqual([...byId.keys()], shown);
  if (childIds[key]) {
    // The two wire lists can agree on the wrong parent. Check the drawer
    // against the fixture's literal ids and each child's own registry row.
    assert.deepEqual([...byId.keys()].sort(), childIds[key]);
    for (const source of chain.sources) {
      const credit = childCredits[source.sourceId];
      for (const field of fields)
        expectCreditText(source[field], credit[field], source.sourceId, field);
    }
  }

  let checked = 0;
  for (const source of chain.sources) {
    const { sourceId } = source;
    const row = byId.get(sourceId);
    checked += await expectCreditFields(row, lang, source);
    if (
      (key === 'night_lights' || key === 'address_points') &&
      !childIds[key]
    ) {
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

async function drawerRows(drawer, ids) {
  const rows = drawer.locator('[data-part="source"]');
  assert.equal(await rows.count(), ids.length, `${ids.join()} drawer rows`);
  const byId = new Map();
  for (const row of await rows.all()) {
    assert.ok(await row.isVisible());
    const chips = row.locator(creditChip);
    assert.equal(await chips.count(), shownFields.length);
    byId.set(await chips.first().getAttribute('data-record'), row);
  }
  assert.deepEqual([...byId.keys()].sort(), ids);
  return byId;
}

async function expectPermitCredits(container, lang, place) {
  const [count, outline] = childIds.construction_pipeline;
  const check = (row, sourceId) =>
    expectCreditFields(row, lang, { sourceId, ...childCredits[sourceId] });
  if (place === 'outline') {
    assert.equal(
      await container.locator(creditChip).count(),
      shownFields.length,
      'permit-boundary credit',
    );
    await check(container, outline);
    return;
  }
  const ids = place === 'estimate' ? [count, outline].sort() : [count];
  const rows = await drawerRows(container, ids);
  for (const id of ids) await check(rows.get(id), id);
}

async function expectGridCredit(page, lang, drawer, responses) {
  await selectStoryPlace(page, lang);
  await page.locator('[data-place-preset="walk-a"]').click();
  await page.locator('[data-action="story-next"]').click();
  await page.locator('[data-context-tab="population_age_sex"]').click();
  const chip = page.locator(
    '[data-context-family="population_age_sex"] [data-fact-chip="value"]',
  );
  const id = await chip.getAttribute('data-fact-id');
  const response = responses.find(
    (item) => new URL(item.url()).pathname === `/api/facts/${id}/lineage`,
  );
  assert.ok(response);
  const chain = await response.json();
  assert.equal(chain.fact_id, id);
  assert.equal(chain.lineage.tableName, 'pub_pop_agesex_grid');
  await chip.click();
  await drawer.waitFor({ state: 'visible' });
  const checked = await expectVisibleCredits(
    drawer,
    lang,
    'population_age_sex',
    chain,
  );
  await page.keyboard.press('Escape');
  await drawer.waitFor({ state: 'hidden' });
  return checked;
}

async function selectStoryPlace(page, lang) {
  const picker = page.locator('[data-picker="place"]');
  await picker
    .locator('input')
    .fill(lang === 'ar' ? 'حديقة مخترعة' : 'INVENTED-Garden');
  const resolved = page.waitForResponse(datedOrigin + '/api/tools/resolve');
  await picker.locator('button[type="submit"]').click();
  const response = await resolved;
  assert.equal(response.status(), 200);
  const result = await response.json();
  assert.equal(result.status, 'OK', 'story place');
  const [candidate] = result.payload.candidates;
  assert.equal(candidate.kind, 'place');
  await picker.locator(`[data-candidate="${candidate.key}"]`).click();
}

async function expectCardSources(page, responses, family, parentId) {
  await page.locator(`[data-context-tab="${family}"]`).click();
  const card = page.locator(`[data-context-family="${family}"]`);
  assert.ok(await card.isVisible());
  const level = card.locator('[data-context-level="evidence"]');
  await level.getByRole('button').click();
  const evidence = level.getByRole('region');
  assert.ok(await evidence.isVisible());
  const id = await evidence.getAttribute('data-fact-id');
  assert.ok(id);
  const tool = responses.find(
    (item) => item.url() === `${datedOrigin}/api/tools/${family}`,
  );
  assert.ok(tool?.ok());
  const body = await tool.json();
  assert.equal(body.tool, family);
  assert.equal(body.status, 'OK');
  const facts = body.facts.filter((fact) => fact.fact_id === id);
  assert.equal(facts.length, 1);
  const lineage = responses.find(
    (item) => item.url() === `${datedOrigin}/api/facts/${id}/lineage`,
  );
  assert.ok(lineage);
  const chain = await lineage.json();
  assert.equal(chain.fact_id, id);
  assert.equal(chain.release_id, facts[0].release_id);
  assert.equal(chain.lineage.releaseId, chain.release_id);
  assert.equal(chain.lineage.lineageId, facts[0].lineage_ref);

  const expectedLineageSourceIds = chain.lineage.sourceIds;
  assert.deepEqual(expectedLineageSourceIds, [parentId]);
  assert.deepEqual(
    chain.sources.map((source) => source.sourceId),
    expectedLineageSourceIds,
  );
  const actualCardSourceIds = await evidence
    .locator('[data-context-source]')
    .evaluateAll((rows) => rows.map((row) => row.dataset.contextSource));
  assert.deepEqual(actualCardSourceIds, expectedLineageSourceIds);

  // Count credits across the whole card, including any outside the evidence.
  const credits = card.locator('[data-component="source_credit"]');
  const creditIds = await credits.evaluateAll((nodes) =>
    nodes.map(
      (node) => node.closest('[data-context-source]')?.dataset.contextSource,
    ),
  );
  assert.deepEqual(creditIds, expectedLineageSourceIds);
  for (const [index, sourceId] of expectedLineageSourceIds.entries()) {
    const credit = credits.nth(index);
    assert.ok(await credit.isVisible(), sourceId);
    const records = await credit
      .locator('[data-fact-chip]')
      .evaluateAll((chips) => chips.map((chip) => chip.dataset.record));
    assert.deepEqual([...new Set(records)], [sourceId]);
  }
  return { card, credits, sources: chain.sources };
}

async function expectFullCredits({ card, credits, sources }, lang, basis) {
  assert.equal(sources[0].licenceBasis, basis);
  assert.equal(await card.locator('[data-missing]').count(), 0);
  for (const [index, source] of sources.entries()) {
    const { sourceId } = source;
    const credit = credits.nth(index);
    const visibleCreditFields = await credit
      .locator(':is([data-fact-chip="reference"],[data-credit-word]):visible')
      .all();
    assert.equal(
      visibleCreditFields.length,
      shownFields.length,
      `${sourceId}.fullCredit`,
    );
    await expectBasis(credit, source);
    assert.equal(
      await credit.locator('[data-fact-chip], [data-credit-word]').count(),
      shownFields.length,
    );
    for (const [position, field] of shownFields.entries()) {
      const chip = visibleCreditFields[position];
      const name = `${sourceId}.${field}`;
      const dated = field === 'termsReadOn' && source[field] !== 'pending';
      const expected = dated
        ? new Date(source[field]).toLocaleDateString(
            lang === 'ar' ? 'ar-QA-u-nu-latn' : 'en-QA',
            { dateStyle: 'long', timeZone: 'UTC' },
          )
        : creditWords(source, field, lang);
      assert.equal(await chip.getAttribute('data-record'), sourceId, name);
      assert.equal(
        await chip.getAttribute('data-kind'),
        dated
          ? 'calendar_date'
          : source[field] !== expected
            ? 'catalogue'
            : 'published_text',
        name,
      );
      expectCreditText(await chip.textContent(), expected, sourceId, field);
      assert.equal(await chip.innerText(), expected, name);
      assert.ok(await chip.evaluate(readableCredit), name);
    }
  }
}

function readableCredit(chip) {
  const hidden = '[aria-hidden="true"], [inert], [hidden]';
  const clips = ['hidden', 'clip'];
  const nodes = [chip, ...chip.querySelectorAll('*')];
  for (let node = chip.parentElement; node; node = node.parentElement)
    nodes.push(node);
  return (
    !chip.closest(hidden) &&
    !chip.querySelector(hidden) &&
    chip.checkVisibility({ opacityProperty: true, visibilityProperty: true }) &&
    nodes.every((node) => {
      const style = getComputedStyle(node);
      return (
        (!clips.includes(style.overflowX) ||
          node.scrollWidth <= node.clientWidth) &&
        (!clips.includes(style.overflowY) ||
          node.scrollHeight <= node.clientHeight)
      );
    })
  );
}

async function expectParentStory(page, lang, theme, responses) {
  await page.locator('.stage[data-state="ready"]').waitFor();
  assert.equal(await page.locator('[data-picker="activity"]').count(), 0);
  await selectStoryPlace(page, lang);
  console.log(lang, theme, 'place OK');
  await page.locator('[data-place-preset="walk-a"]').click();

  // Only this story's tool POSTs and the GETs the application makes for them.
  responses.length = 0;
  page.on('response', (response) => {
    if (
      response.request().method() === 'POST' &&
      response.url().startsWith(datedOrigin + '/api/tools/')
    )
      responses.push(response);
  });
  await page.locator('[data-action="story-next"]').click();
  const night = await expectCardSources(
    page,
    responses,
    'night_lights',
    'ntl_blackmarble',
  );
  assert.equal(night.sources[0].termsWords, 'terms to be read');
  assert.equal(night.sources[0].termsReadOn, 'pending');
  await expectFullCredits(night, lang, 'portal_terms');
  const grid = await expectCardSources(
    page,
    responses,
    'population_age_sex',
    'worldpop_qat_agesex',
  );
  assert.notEqual(grid.sources[0].termsReadOn, 'pending');
  await expectFullCredits(grid, lang, 'owner_decision');
}

const parentStory = JSON.parse(process.env.EII_TEST_PARENT_STORY);
const storyFailures = [];
// Only the plain layer run mounts the pending release and sends its origin
// on stdin; the child and story runs read no stdin.
const mounts = [[datedOrigin, views]];
if (!childViews.length && !parentStory) {
  const { readFileSync } = await import('node:fs');
  const pendingOrigin = readFileSync(0, 'utf8').trim();
  expectLoopbackOrigin(pendingOrigin);
  assert.notEqual(pendingOrigin, datedOrigin);
  mounts.unshift([pendingOrigin, ['address_points']]);
}
const browser = await chromium.launch({ headless: true });
try {
  for (const [origin, keys] of mounts) {
    for (const lang of ['en', 'ar']) {
      let checked = 0;
      for (const theme of ['dark', 'light']) {
        const context = await browser.newContext({
          serviceWorkers: 'block',
          ...guideView,
        });
        const forbidden = [];
        const responses = [];
        const page = await context.newPage();
        context.on('request', (request) => {
          const url = new URL(request.url());
          if (
            !['blob:', 'data:'].includes(url.protocol) &&
            url.origin !== origin
          )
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
        if (keys.includes('construction_pipeline')) {
          const { checkPermits } = await import('./permit-layer.mjs');
          await checkPermits(page, lang, theme, expectPermitCredits);
          noEgress();
          console.log(`${lang} ${theme} construction_pipeline OK`);
          await context.close();
          continue;
        }
        if (parentStory) {
          try {
            await expectParentStory(page, lang, theme, responses);
          } catch (error) {
            // Keep the original assertion and its stack for every language.
            console.error(lang, theme, error);
            storyFailures.push(error);
          }
          noEgress();
          await context.close();
          continue;
        }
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
        const { emitted, chains } = await readSelection(responses);
        await chip.focus();
        await page.keyboard.press('Enter');
        const drawer = page.getByRole('dialog');
        await drawer.waitFor({ state: 'visible' });
        const factId = await drawer.getAttribute('data-fact-id');
        assert.ok(emitted.has(factId));
        const chain = chains.get(factId);
        assert.ok(chain);
        const shown = await drawer.textContent();
        const { method, methodVersion, tableName } = chain.lineage;
        for (const part of [method, methodVersion, tableName]) {
          assert.ok(typeof part === 'string' && part.trim());
        }
        assert.equal(await drawer.locator('[data-part="table"]').count(), 0);
        assert.equal(
          await drawer
            .locator('[data-part="method"] [data-fact-chip="reference"]')
            .count(),
          0,
        );
        assert.equal(
          await drawer
            .locator('[data-part="method"]')
            .getAttribute('data-method'),
          method,
        );
        assert.ok(
          (await drawer.locator('[data-part="label"]').innerText()).trim(),
        );
        assert.ok(
          (
            await drawer.locator('[data-part="method-words"]').innerText()
          ).trim(),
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
        for (const source of chain.sources) {
          assert.match(source.sha256, /^[a-f0-9]{64}$/);
          assert.ok(!shown.includes(source.sha256));
        }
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
        for (const key of keys) {
          if (key === 'population_age_sex') {
            checked += await expectGridCredit(page, lang, drawer, responses);
            continue;
          }
          await page.locator('.layer-chooser select').selectOption(key);
          const button = page.locator(
            `[data-action="source-chain"][data-scope="layer"][data-layer="${key}"]`,
          );
          await button.waitFor({ state: 'attached' });
          const selection = await readSelection(responses);
          const inspector = page.locator('.layer-inspector');
          if (!(await inspector.evaluate((node) => node.open)))
            await inspector.locator(':scope > summary').click();
          const featureId =
            key === 'property_prices'
              ? await selectSale(inspector, lang, singleSourceId(key), true)
              : undefined;
          if (childIds[key])
            checked += await expectLayerCredits(button, key, lang, theme);
          await button.click();
          await drawer.waitFor({ state: 'visible' });
          const chain = selectedChain(key, selection, featureId);
          if (key === 'address_points')
            assert.equal(chain.lineage.tableName, 'pub_address_point');
          if (key === 'property_prices')
            assert.equal(
              chain.lineage.tableName,
              expectedSale(singleSourceId(key)).table,
            );
          const own = selection.layers
            .get(key)
            .payload.layers.find((row) => row.key === key)
            .features.find((row) => row.fact_id === chain.fact_id)?.source_id;
          checked += await expectVisibleCredits(drawer, lang, key, chain, own);
          await page.keyboard.press('Escape');
          await drawer.waitFor({ state: 'hidden' });
          assert.ok(
            await button.evaluate((node) => node === document.activeElement),
          );
          if (
            key === 'property_prices' ||
            ((key === 'night_lights' || key === 'address_points') &&
              !childIds[key])
          )
            await expectExtraCredit(page, key, chain, button);
          if (
            key === 'property_prices' &&
            singleSourceId(key) === 'prop_sales'
          ) {
            await selectSale(inspector, lang, bulletin);
            const { rows } = await layerRows(button, key, [bulletin]);
            assert.ok(await rows.first().isVisible());
            await selectSale(inspector, lang, 'prop_sales');
            checked += await expectLayerCredits(button, key, lang, theme);
          }
          if (guideView && key === 'land_prices')
            await checkGuidePrices(
              page,
              lang,
              theme,
              selection.layers.get(key),
            );
          console.log(`${lang} ${theme} ${key} OK`);
        }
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
      if (!parentStory)
        console.log(`${lang}: ${checked} layer credit value assertions`);
    }
  }
  if (storyFailures.length) throw storyFailures[0];
  if (parentStory) console.log('PASS mounted-browser: en/ar dark/light cards');
  else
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
  const edition = await load('api/edition.ts', {});
  // Only its check of a publisher's page is used here; that needs no import.
  const mapCredits = await load('stage/map-credits.ts', {
    '../facts/formatters': {},
    '../i18n': {},
    './layers/checks': {},
  });
  const { lineageSource } = await load('api/release.ts', {
    '../facts/registry': registry,
    '../stage/map-credits': mapCredits,
    './edition': edition,
  });
  expectClosedCredit(lineageSource, wire);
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

async function expectExtraCredit(page, key, chain, opener) {
  const [wire] = chain.sources;
  assert.deepEqual(chain.lineage.sourceIds, [singleSourceId(key)]);
  assert.equal(chain.sources.length, 1);
  assert.equal(wire.sourceId, singleSourceId(key));
  await checkProjection(wire);
  const drawer = page.getByRole('dialog');
  await drawer.waitFor({ state: 'hidden' });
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

function expectLoopbackOrigin(origin) {
  assert.match(origin ?? '', /^http:\/\/127\.0\.0\.1:\d+$/);
}

function singleSourceId(key) {
  if (key === 'property_prices') return childIds[key][0];
  if (key === 'address_points') return 'gis_address';
  if (key === 'night_lights') return 'ntl_blackmarble';
  assert.fail(key);
}
