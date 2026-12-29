import assert from 'node:assert/strict';
import { join } from 'node:path';

const words = {
  en: {
    layer: 'Building permits',
    west: 'Invented West',
    type: 'Permits for new buildings',
    month: 'December 2023',
    old: 'January 2016',
    missing:
      'Municipality with no published figure for the selected month and permit type.',
    mark: 'Inferred',
    method: 'How we estimated the figure',
    geography: 'Source geography',
    crossing:
      'The area crosses municipal boundaries. No estimate is available.',
  },
  ar: {
    layer: 'رخص البناء',
    west: 'الغرب الافتراضي',
    type: 'رخص المباني الجديدة',
    month: 'ديسمبر 2023',
    old: 'يناير 2016',
    missing: 'بلدية لم يُنشر لها رقم لهذا النوع من الرخص في الشهر المختار.',
    mark: 'مستنتج',
    method: 'كيف قدّرنا الرقم',
    geography: 'جغرافيا المصدر',
    crossing: 'تمتدّ المنطقة عبر أكثر من بلدية. لا يتوفر تقدير.',
  },
};

async function inspect(page) {
  const inspector = page.locator('.layer-inspector');
  await inspector.waitFor({ state: 'attached' });
  if (!(await inspector.evaluate((node) => node.open)))
    await inspector.locator(':scope > summary').click();
  return inspector;
}

async function draw(page, right) {
  const disclosure = page.locator('.drawing-disclosure > summary');
  await disclosure.click();
  await page.locator('[data-tool="polygon"]').click();
  const points = await page.evaluate((east) => {
    const map = globalThis.eiiMap;
    map.jumpTo({ center: [1.25, 1.5], zoom: 7, pitch: 0, bearing: 0 });
    return [
      [0.5, 1],
      [east, 1],
      [east, 2],
      [0.5, 2],
    ].map(([x, y]) => {
      const point = map.project([x, y]);
      return { x: point.x, y: point.y };
    });
  }, right);
  const surface = page.locator('.area-overlay');
  for (const position of points) await surface.click({ position });
  await surface.locator('.draw-knob').first().press('Enter');
  assert.equal(await surface.getAttribute('data-closed'), 'yes');
  await disclosure.click();
  await page.locator('[data-part="use-area"]').click();
  await page.locator('[data-part="outline"][data-line="accent"]').waitFor();
}

async function clean(page) {
  assert.deepEqual(
    await page.evaluate(() => {
      const clone = document.querySelector('.shell').cloneNode(true);
      clone
        .querySelectorAll('[data-fact-chip]')
        .forEach((chip) => chip.remove());
      return [...clone.textContent.matchAll(/\p{Nd}+/gu)].map(
        (match) => match[0],
      );
    }),
    [],
  );
  for (const selector of ['html', '.layer-inspector', '.layer-plate']) {
    assert.ok(
      await page
        .locator(selector)
        .evaluate((node) => node.scrollWidth <= node.clientWidth),
      selector,
    );
  }
}

async function chain(page, panel, drawn, lang, expectCredits) {
  await panel.locator('[data-action="source-chain"]').click();
  const drawer = page.getByRole('dialog');
  await drawer.waitFor();
  await expectCredits(drawer, lang, drawn ? 'estimate' : 'official');
  const copy = await drawer.innerText();
  assert.ok(copy.includes('INVENTED-publisher'), copy);
  assert.equal(copy.includes('Invented cartographer'), drawn, copy);
  await clean(page);
  await page.keyboard.press('Escape');
  await drawer.waitFor({ state: 'hidden' });
}

export async function checkPermits(page, lang, theme, expectCredits) {
  const expected = words[lang];
  const chooser = page.locator('.layer-chooser select');
  assert.ok(
    (await chooser.locator('option').allTextContents()).includes(
      expected.layer,
    ),
    expected.layer,
  );
  await chooser.selectOption('construction_pipeline');
  const panel = page.locator(
    '[data-part="feature-panel"][data-layer="construction_pipeline"]',
  );
  await page
    .locator('[data-layer="construction_pipeline"]')
    .first()
    .waitFor({ state: 'attached' });
  const inspector = await inspect(page);
  await inspector
    .getByRole('button', { name: expected.west, exact: true })
    .click();
  const official = await panel.innerText();
  for (const part of ['180', expected.month, expected.type])
    assert.ok(official.includes(part), official);
  const boundary = panel.locator('[data-part="permit-boundary"]');
  await boundary.locator('summary').click();
  await expectCredits(boundary, lang, 'outline');
  const credit = await boundary.innerText();
  for (const [field, value] of [
    ['data-method', 'invented.module.hold@v1'],
    ['data-hash', 'cd'.repeat(32)],
  ]) {
    assert.equal(await boundary.getAttribute(field), value);
    assert.ok(!credit.includes(value), field);
  }
  for (const bit of ['Invented cartographer', 'Invented municipal outlines'])
    assert.ok(credit.includes(bit), credit);
  await clean(page);
  await boundary.locator('summary').click();
  await chain(page, panel, false, lang, expectCredits);
  await page.getByRole('button', { name: expected.old, exact: true }).click();
  await page.locator('[data-not-ranked]').waitFor({ state: 'attached' });
  await inspect(page);
  await inspector.locator('[data-not-ranked]').click();
  assert.ok(
    (
      await inspector.locator('[data-part="not-ranked-panel"]').innerText()
    ).includes(expected.missing),
  );
  await page.getByRole('button', { name: expected.month, exact: true }).click();
  await inspector
    .locator('[data-feature]')
    .nth(1)
    .waitFor({ state: 'attached' });
  if (await inspector.evaluate((node) => node.open))
    await inspector.locator(':scope > summary').click();
  await draw(page, 1.75);
  await page
    .getByText(expected.crossing, { exact: true })
    .waitFor({ state: 'attached' });
  assert.equal(await page.locator('[data-part="apportion"]').count(), 0);
  await draw(page, 1.25);
  const detail = panel.locator('[data-part="apportion"]');
  await detail.waitFor({ state: 'attached' });
  assert.ok(await detail.isVisible());
  assert.equal(
    await detail
      .locator('[data-mark="status"] .mark-word')
      .allTextContents()
      .then((items) => items.join('')),
    expected.mark,
  );
  const estimate = await panel.innerText();
  for (const [field, value] of [
    ['data-method', 'area@C18-v1'],
    ['data-geography', 'municipality:west'],
  ]) {
    assert.equal(await detail.getAttribute(field), value);
    assert.ok(!estimate.includes(value), field);
  }
  for (const item of [
    '30',
    expected.type,
    expected.month,
    expected.method,
    expected.geography,
    lang === 'ar' ? 'حدود البلديات' : 'Municipal boundaries',
  ])
    assert.ok(estimate.includes(item), estimate);
  await chain(page, panel, true, lang, expectCredits);
  await capturePermits(page, lang, theme);
  await page.locator('[data-action="story-reset"]').click();
  assert.equal(await detail.count(), 0);
}

async function capturePermits(page, lang, theme) {
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 820 });
    await page.evaluate((rtl) => {
      const map = globalThis.eiiMap;
      map.resize();
      map.jumpTo({ center: [rtl ? -0.6 : 3.1, 1.5], zoom: 6.3 });
      document
        .querySelector('[data-part="permit-type"]')
        .scrollIntoView({ block: 'start' });
    }, lang === 'ar');
    await clean(page);
    assert.equal(
      await page.locator('.shell').getAttribute('dir'),
      lang === 'ar' ? 'rtl' : 'ltr',
    );
    assert.equal(
      await page.locator('.shell').getAttribute('data-theme'),
      theme,
    );
    await page.screenshot({
      path: join(
        process.env.EII_TEST_SHOTS,
        `permits-${lang}-${theme}-${width}.png`,
      ),
    });
  }
  await page.setViewportSize({ width: 1280, height: 820 });
}
