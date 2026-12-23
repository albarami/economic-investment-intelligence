/** Built opening: picker and drive-area credits, literals written here. */
import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const origin = process.env.EII_TEST_ORIGIN;
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);

const credits = {
  gis_landmarks: {
    publisher: 'INVENTED gazetteer publisher',
    licenceBasis: 'portal_terms',
    termsWords: 'INVENTED gazetteer terms',
    termsReadOn: {
      dated: '2025-03-11',
      en: 'March 11, 2025',
      ar: '11 مارس 2025',
    },
  },
  'src-activity-spine': {
    publisher: 'INVENTED spine publisher',
    licenceBasis: 'owner_decision',
    termsWords: 'INVENTED spine terms',
    termsReadOn: { dated: 'pending', en: 'pending', ar: 'pending' },
  },
  roads_osm: {
    publisher: 'INVENTED roads publisher',
    licenceBasis: 'dataset',
    termsWords: 'INVENTED roads terms',
    termsReadOn: {
      dated: '2024-08-19',
      en: 'August 19, 2024',
      ar: '19 أغسطس 2024',
    },
  },
};

async function openCredit(root, sourceId, lang) {
  const line = root.locator(
    `[data-part="view-credit"][data-source="${sourceId}"]`,
  );
  assert.equal(await line.count(), 1, `${sourceId}.line`);
  assert.equal(await line.isVisible(), true, `${sourceId}.visible`);
  const expected = credits[sourceId];
  assert.equal(
    await line.locator('[data-credit-publisher]').textContent(),
    expected.publisher,
    `${sourceId}.publisher`,
  );
  const details = line.locator('details');
  await details.locator('summary').click();
  const opened = details.locator('[data-component="source_credit"]');
  assert.equal(await opened.count(), 1, `${sourceId}.opened`);
  const fields = {
    publisher: expected.publisher,
    licenceBasis: expected.licenceBasis,
    termsWords: expected.termsWords,
    termsReadOn:
      expected.termsReadOn.en === 'pending'
        ? 'pending'
        : expected.termsReadOn[lang],
  };
  const chips = opened.locator('[data-fact-chip="reference"]');
  assert.equal(await chips.count(), 4, `${sourceId}.fields`);
  const values = [];
  for (let index = 0; index < 4; index += 1)
    values.push(await chips.nth(index).textContent());
  assert.equal(values[0], fields.publisher, `${sourceId}.publisher.detail`);
  assert.equal(values[1], fields.licenceBasis, `${sourceId}.licenceBasis`);
  assert.equal(values[2], fields.termsWords, `${sourceId}.termsWords`);
  assert.equal(values[3], fields.termsReadOn, `${sourceId}.termsReadOn`);
}

const browser = await chromium.launch({ headless: true });
try {
  for (const lang of ['en', 'ar']) {
    for (const theme of ['dark', 'light']) {
      const page = await browser.newPage();
      await page.goto(`${origin}/?lang=${lang}&theme=${theme}`);
      await page.locator('[data-action="guided-story"]').click();
      const place = page.locator('[data-picker="place"]');
      await place.locator('input').waitFor({ state: 'visible' });
      await place
        .locator('input')
        .fill(lang === 'ar' ? 'حديقة مخترعة' : 'INVENTED-Garden');
      await place.locator('button[type="submit"]').click();
      await place
        .locator('[data-candidate], p[role="status"]')
        .first()
        .waitFor({ state: 'visible' });
      assert.equal(
        await place.locator('[data-candidate]').count(),
        1,
        `${lang}.${theme}.place.results`,
      );
      await openCredit(place, 'gis_landmarks', lang);
      await place.locator('[data-candidate]').click();

      const activity = page.locator('[data-picker="activity"]');
      await activity
        .locator('input')
        .fill(lang === 'ar' ? 'حرفة مخترعة' : 'INVENTED-Craft');
      await activity.locator('button[type="submit"]').click();
      await activity
        .locator('[data-candidate], p[role="status"]')
        .first()
        .waitFor({ state: 'visible' });
      assert.equal(
        await activity.locator('[data-candidate]').count(),
        1,
        `${lang}.${theme}.activity.results`,
      );
      await openCredit(activity, 'src-activity-spine', lang);
      await activity.locator('[data-candidate]').click();

      await page.locator('[data-place-preset="drive-a"]').click();
      const summary = page.locator('[data-part="area-summary"]');
      await summary.waitFor({ state: 'visible' });
      await openCredit(summary, 'roads_osm', lang);
      console.log(`${lang} ${theme} view-credit OK`);
      await page.close();
    }
  }
  console.log('PASS view-credit: en/ar dark/light');
} finally {
  await browser.close();
}
