import { expect, test, type Page } from '@playwright/test';

const VIEWPORTS = [
  { width: 3840, height: 2160 },
  { width: 1920, height: 1080 },
  { width: 1440, height: 900 },
  { width: 1024, height: 768 },
] as const;

test('S3-T10 negative context keeps its withheld reason in both languages and themes', async ({
  page,
}) => {
  for (const [width, height] of [
    [390, 844],
    [1440, 900],
  ] as const)
    for (const lang of ['en', 'ar'] as const)
      for (const theme of ['dark', 'light'] as const) {
        await page.setViewportSize({ width, height });
        await page.goto(
          `/tests/visual/index.html?lang=${lang}&theme=${theme}&scene=context&mark=suppressed`,
        );
        await page.evaluate(() => document.fonts.ready);
        const card = page.locator('[data-context-family="night_lights"]');
        await expect(card.locator('[data-mark="withheld"]')).toBeVisible();
        const reason = card.locator('.context-withheld p');
        await expect(reason).toBeVisible();
        expect((await reason.innerText()).trim()).not.toBe('');
        const marker = await card
          .locator('.context-withheld .chip-withheld')
          .evaluate((node) => {
            const word = node.querySelector('.mark-word')!;
            return {
              wordHeight: word.getBoundingClientRect().height,
              lineHeight: parseFloat(getComputedStyle(word).lineHeight),
              markerHeight: node.getBoundingClientRect().height,
            };
          });
        expect(marker.wordHeight).toBeLessThanOrEqual(marker.lineHeight);
        expect(marker.markerHeight).toBeGreaterThanOrEqual(marker.wordHeight);
        await expect(
          card.locator('[data-fact-chip="value"] .chip-num'),
        ).toHaveCount(0);
        await expect(
          card.locator('[data-fact-chip="reference"]').first(),
        ).toBeVisible();
        expect(await card.innerText()).not.toMatch(/987|(?<![0-9])0(?![0-9])/);
        await card.scrollIntoViewIfNeeded();
        await page.screenshot({
          path: `../.overnight/tmp/S3-T10-captures/negative-withheld-${width}x${height}-${lang}-${theme}.png`,
        });
      }
});

test('Enter opens the chain and Escape returns focus', async ({ page }) => {
  await page.goto('/tests/visual/index.html?lang=en&theme=dark');
  const chip = page.locator('.brief [data-fact-chip]');
  await chip.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(chip).toBeFocused();
});

test('a tap opens the chain', async ({ page }) => {
  await page.goto('/tests/visual/index.html?lang=en&theme=dark');
  await page.locator('.brief [data-fact-chip]').tap();
  await expect(page.getByRole('dialog')).toBeVisible();
});

test('Arabic keeps the stage unmirrored', async ({ page }) => {
  await page.goto('/tests/visual/index.html?lang=ar&theme=light');
  await expect(page.locator('.shell')).toHaveAttribute('dir', 'rtl');
  await expect(page.locator('.stage')).toHaveAttribute('dir', 'ltr');
  const chip = page.locator('.brief [data-fact-chip]');
  await chip.focus();
  await page.keyboard.press('Enter');
  await page.keyboard.press('Escape');
  await expect(chip).toBeFocused();
});

test('status words keep shapes without class marks in greyscale', async ({
  page,
}) => {
  await page.goto('/tests/visual/index.html?lang=en&theme=dark');
  await page.locator('.brief [data-fact-chip]').click();
  await page.evaluate(() => {
    document.documentElement.style.filter = 'grayscale(1)';
  });
  await expect(page.locator('.drawer [data-mark="class"]')).toHaveCount(0);
  const shapes = await page
    .locator('.drawer [data-mark="status"]')
    .evaluateAll((nodes) =>
      nodes.map((node) => ({
        shape: node.getAttribute('data-shape'),
        word: node.textContent ?? '',
      })),
    );
  expect(shapes.length).toBeGreaterThan(0);
  for (const mark of shapes) {
    expect(mark.shape).toBeTruthy();
    expect(mark.word.trim().length).toBeGreaterThan(0);
  }
});

test('the ten digits share one width', async ({ page }) => {
  await page.goto('/tests/visual/index.html?lang=en&theme=dark');
  const widths = await page
    .locator('[data-measure="digits"] span')
    .evaluateAll((nodes) =>
      nodes.map((node) => node.getBoundingClientRect().width),
    );
  expect(widths).toHaveLength(10);
  const first = widths[0] ?? 0;
  for (const width of widths) expect(Math.abs(width - first)).toBeLessThan(0.5);
});

test('a numeric run stays isolated inside the chip', async ({ page }) => {
  await page.goto('/tests/visual/index.html?lang=ar&theme=dark');
  const nested = page.locator(
    '.brief [data-fact-chip] bdi.chip-root bdi.chip-num',
  );
  await expect(nested.first()).toBeVisible();
  await expect(nested.first()).toHaveAttribute('dir', 'ltr');
});

const MIXED = ['range', 'negative', 'percent', 'currency', 'place'] as const;

test('five mixed-direction cases keep their isolates', async ({ page }) => {
  await page.goto('/tests/visual/index.html?lang=ar&theme=light');
  for (const name of MIXED) {
    await expect(page.locator(`[data-case="${name}"]`)).toHaveAttribute(
      'dir',
      'rtl',
    );
  }
  for (const name of ['range', 'negative', 'percent', 'currency'] as const) {
    const isolate = page.locator(
      `[data-case="${name}"] bdi.chip-root bdi.chip-num`,
    );
    await expect(isolate.first()).toHaveAttribute('dir', 'ltr');
  }
  await expect(
    page.locator('[data-case="range"] bdi.chip-num').last(),
  ).toContainText('\u2013');
  await expect(page.locator('[data-case="currency"]')).toContainText('ر.ق');
  await expect(page.locator('[data-case="place"] bdi')).toHaveText(
    'Sample Reach',
  );
});

const CLASS_WORD =
  /(?:^|[^\p{L}\p{N}])(?:Public|Private|protected|Suppressed|Synthetic|Simulated|fictional|invented|fixture|Demonstrator|عام|العام|عامة|العامة|علني|العلني|علنية|العلنية|اصطناعي|الاصطناعي|اصطناعية|الاصطناعية|محاكاة|المحاكاة|بالمحاكاة|محجوب|المحجوب|محجوبة|المحجوبة)(?=$|[^\p{L}\p{N}])/iu;

async function faceFaults(page: Page) {
  return page.evaluate((pattern) => {
    const word = new RegExp(pattern, 'iu');
    const faults: string[] = [];
    const root = document.body;
    const seen = root.innerText;
    if (word.test(seen)) faults.push('class-word');
    for (const node of root.querySelectorAll('[aria-label]')) {
      const label = node.getAttribute('aria-label') ?? '';
      if (word.test(label)) faults.push('class-word-name');
    }
    for (const node of root.querySelectorAll('body *')) {
      if (node.closest('[role="dialog"]')) continue;
      const style = getComputedStyle(node);
      const decoration = style.textDecorationLine;
      const form = style.textDecorationStyle;
      if (
        decoration.includes('underline') &&
        (form === 'solid' || form === 'dotted' || form === 'dashed')
      ) {
        faults.push('class-underline');
      }
      const image = style.backgroundImage;
      if (/repeating-linear-gradient|hatch|texture/i.test(image)) {
        faults.push('class-hatch');
      }
    }
    return faults;
  }, CLASS_WORD.source);
}

test('the closed face has no class word or mark', async ({ page }) => {
  for (const lang of ['en', 'ar'] as const) {
    for (const theme of ['dark', 'light'] as const) {
      await page.goto(`/tests/visual/index.html?lang=${lang}&theme=${theme}`);
      expect(await faceFaults(page)).toEqual([]);
    }
  }
});

test('map attribution is visible in both directions', async ({ page }) => {
  const foreign: string[] = [];
  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.origin !== 'http://127.0.0.1:41731') foreign.push(request.url());
  });
  await page.goto('/tests/visual/index.html?lang=en&theme=dark');
  await expect(page.locator('[data-part="attribution"]')).toContainText(
    'OpenStreetMap',
  );
  await expect(page.locator('[data-part="attribution"]')).toContainText(
    'Protomaps',
  );
  await expect(page.locator('.shell')).toHaveAttribute('dir', 'ltr');
  await page.goto('/tests/visual/index.html?lang=ar&theme=dark');
  await expect(page.locator('.shell')).toHaveAttribute('dir', 'rtl');
  await expect(page.locator('[data-part="attribution"]')).toContainText(
    'OpenStreetMap',
  );
  await expect(page.locator('[data-part="attribution"]')).toContainText(
    'Protomaps',
  );
  expect(foreign).toEqual([]);
});

test('the empty page requests no tile', async ({ page }) => {
  const tiles: string[] = [];
  const requests: string[] = [];
  page.on('request', (request) => {
    const url = request.url();
    requests.push(url);
    if (url.includes('pmtiles') || url.includes('/tiles/')) tiles.push(url);
  });
  await page.goto('/');
  await expect(page.getByRole('alert')).toBeVisible();
  expect(tiles).toEqual([]);
  const own = new URL(page.url()).origin;
  for (const url of requests) expect(new URL(url).origin).toBe(own);
});

for (const viewport of VIEWPORTS) {
  test(`drawer placement at ${viewport.width}`, async ({ page }) => {
    await page.setViewportSize({
      width: viewport.width,
      height: viewport.height,
    });
    await page.goto('/tests/visual/index.html?lang=en&theme=dark');
    await page.locator('.brief [data-fact-chip]').click();
    const box = await page.getByRole('dialog').boundingBox();
    expect(box).not.toBeNull();
    if (viewport.width === 1024) expect(box?.width).toBeGreaterThan(900);
    else expect(box?.width).toBeLessThan(viewport.width);
  });
}

test('list items carry no browser marker', async ({ page }) => {
  await page.goto('/tests/visual/index.html?lang=en&theme=dark');
  await page.locator('.brief [data-fact-chip]').click();
  const types = await page
    .locator('li')
    .evaluateAll((nodes) =>
      nodes.map((node) => getComputedStyle(node).listStyleType),
    );
  expect(types.length).toBeGreaterThan(0);
  for (const type of types) expect(type).toBe('none');
});

test('tab stays inside the dialog in both directions', async ({ page }) => {
  for (const lang of ['en', 'ar'] as const) {
    await page.goto(`/tests/visual/index.html?lang=${lang}&theme=dark`);
    const chip = page.locator('.brief [data-fact-chip]');
    await chip.focus();
    await page.keyboard.press('Enter');
    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();
    await expect(page.locator('.brief')).toHaveAttribute('inert', '');
    await expect(page.locator('.stage')).toHaveAttribute('inert', '');
    await expect(dialog.locator('[data-figure="true"]')).toHaveCount(1);
    await expect(dialog.locator('button[data-fact-chip]')).toHaveCount(0);
    await page.keyboard.press('Tab');
    await expect(dialog).toContainText('');
    const inside = await page.evaluate(
      () => document.activeElement?.closest('[role="dialog"]') !== null,
    );
    expect(inside).toBe(true);
    await page.keyboard.press('Shift+Tab');
    const back = await page.evaluate(
      () => document.activeElement?.closest('[role="dialog"]') !== null,
    );
    expect(back).toBe(true);
    const briefFocused = await page.evaluate(
      () => document.activeElement?.closest('.brief') !== null,
    );
    expect(briefFocused).toBe(false);
  }
});

test('the drawer is at the inline end and within the tablet', async ({
  page,
}) => {
  for (const lang of ['en', 'ar'] as const) {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`/tests/visual/index.html?lang=${lang}&theme=dark`);
    await page.locator('.brief [data-fact-chip]').click();
    const wide = await page.getByRole('dialog').boundingBox();
    expect(wide).not.toBeNull();
    if (lang === 'en')
      expect((wide?.x ?? 0) + (wide?.width ?? 0)).toBeGreaterThan(1400);
    else expect(wide?.x ?? 999).toBeLessThan(20);
    await page.setViewportSize({ width: 1024, height: 768 });
    const sheet = await page.getByRole('dialog').boundingBox();
    expect(sheet?.height ?? 0).toBeLessThanOrEqual(768);
    expect(sheet?.y ?? -1).toBeGreaterThanOrEqual(0);
  }
});

test('an Arabic drawer isolates a bracketed version', async ({ page }) => {
  await page.goto('/tests/visual/index.html?lang=ar&theme=dark&marked=1');
  await page.locator('.brief [data-fact-chip]').click();
  const value = page.locator('.drawer [data-part="method"] .chain-value');
  await expect(value).toHaveText(/\(v2\)$/);
});

function onInlineEnd(
  box: { x: number; width: number },
  viewport: number,
  lang: 'en' | 'ar',
): boolean {
  if (lang === 'ar') return box.x < 20;
  return box.x + box.width > viewport - 40;
}

test('focus order is close then receipt then close in both languages', async ({
  page,
}) => {
  for (const lang of ['en', 'ar'] as const) {
    await page.goto(`/tests/visual/index.html?lang=${lang}&theme=dark`);
    await page.locator('.brief [data-fact-chip]').focus();
    await page.keyboard.press('Enter');
    const close = page.locator('.drawer-close');
    const receipt = page.locator('.drawer [data-part="receipt"]');
    await expect(close).toBeFocused();
    await page.keyboard.press('Tab');
    await expect(receipt).toBeFocused();
    await page.keyboard.press('Tab');
    await expect(close).toBeFocused();
    await page.keyboard.press('Shift+Tab');
    await expect(receipt).toBeFocused();
    await page.keyboard.press('Shift+Tab');
    await expect(close).toBeFocused();
  }
});

test('a planted wrong-side style fails the inline-end check', async ({
  page,
}) => {
  for (const lang of ['en', 'ar'] as const) {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`/tests/visual/index.html?lang=${lang}&theme=dark`);
    await page.locator('.brief [data-fact-chip]').click();
    await expect
      .poll(async () => {
        const box = await page.getByRole('dialog').boundingBox();
        return box ? onInlineEnd(box, 1440, lang) : false;
      })
      .toBe(true);
    const planted = await page
      .locator('[data-plant="wrong-side"]')
      .boundingBox();
    if (!planted) throw new Error('plant missing');
    expect(onInlineEnd(planted, 1440, lang)).toBe(false);
  }
});

test('opened scenes omit origin marks and keep status and withholding', async ({
  page,
}) => {
  const classes = {
    en: {
      synthetic: 'Synthetic',
      simulated: 'Simulated',
      suppressed: 'Suppressed',
    },
    ar: {
      synthetic: 'اصطناعي',
      simulated: 'بالمحاكاة',
      suppressed: 'محجوب',
    },
  } as const;
  const statuses = {
    en: {
      observed: 'Observed',
      inferred: 'Inferred',
      still_to_test: 'Still to test',
    },
    ar: {
      observed: 'مرصود',
      inferred: 'مستنتج',
      still_to_test: 'لم يُختبر بعد',
    },
  } as const;
  for (const lang of ['en', 'ar'] as const) {
    await page.goto(`/tests/visual/index.html?lang=${lang}&theme=dark`);
    const closed = await page.locator('body').innerText();
    for (const word of Object.values(classes[lang])) {
      expect(closed).not.toContain(word);
    }
    for (const mark of ['synthetic', 'simulated', 'suppressed'] as const) {
      await page.goto(
        `/tests/visual/index.html?lang=${lang}&theme=dark&scene=open&mark=${mark}`,
      );
      for (const origin of ['synthetic', 'simulated'] as const) {
        await expect(page.getByRole('dialog')).not.toContainText(
          classes[lang][origin],
        );
      }
      await expect(page.locator('.drawer [data-mark="class"]')).toHaveCount(0);
      if (mark === 'suppressed') {
        await expect(
          page.locator('.drawer [data-state="withheld"]'),
        ).toBeVisible();
        await expect(page.getByRole('dialog')).toContainText(
          lang === 'en' ? 'This figure is not shown' : 'هذا الرقم غير معروض',
        );
        await expect(
          page.locator('.drawer [data-part="caveat"]'),
        ).toContainText(
          lang === 'en'
            ? 'Read the limits named with this figure.'
            : 'راجع القيود المذكورة مع هذا الرقم.',
        );
      }
      await expect(
        page.locator('.drawer [data-part="status"] [data-mark="status"]'),
      ).toBeVisible();
    }
    for (const status of ['observed', 'inferred', 'still_to_test'] as const) {
      await page.goto(
        `/tests/visual/index.html?lang=${lang}&theme=dark&scene=open&status=${status}`,
      );
      await expect(page.getByRole('dialog')).toContainText(
        statuses[lang][status],
      );
    }
  }
});

test('a carried percent is one platform percentage in both locales', async ({
  page,
}) => {
  await page.goto('/tests/visual/index.html?lang=en&theme=dark');
  const english = await page
    .locator('[data-case="percent-en"] .chip-num')
    .innerText();
  const arabic = await page
    .locator('[data-case="percent"] .chip-num')
    .innerText();
  console.log(`percent en ${JSON.stringify(english)}`);
  console.log(`percent ar ${JSON.stringify(arabic)}`);
  for (const printed of [english, arabic]) {
    expect(printed).not.toContain('1250');
    expect(printed).toContain('12.5');
    expect(printed).not.toMatch(/[٠-٩۰-۹]/);
    expect(printed).toMatch(/%|٪/);
  }
  await expect(page.locator('[data-case="percent-en"] .chip-unit')).toHaveCount(
    0,
  );
  await expect(page.locator('[data-case="percent"] .chip-unit')).toHaveCount(0);
});

test('an Arabic date is not forced left to right', async ({ page }) => {
  await page.goto('/tests/visual/index.html?lang=ar&theme=dark');
  await page.locator('.brief [data-fact-chip]').click();
  const date = page.locator('.drawer [data-kind="calendar_date"] bdi');
  await expect(date.first()).toHaveAttribute('lang', 'ar');
  await expect(date.first()).not.toHaveAttribute('dir', 'ltr');
});

async function openFigureScene(page: Page, lang: string) {
  await page.goto(
    `/tests/visual/index.html?lang=${lang}&theme=dark&scene=open`,
  );
  await page.evaluate(() => document.fonts.ready);
  await expect(page.locator('html')).toHaveAttribute('lang', lang);
  await expect(page.locator('html')).toHaveAttribute(
    'dir',
    lang === 'ar' ? 'rtl' : 'ltr',
  );
}

async function measureDigits(page: Page, size: string) {
  return page.evaluate(async (size) => {
    const probes = document.createElement('div');
    // Follow FactChip's Western numeral language, keeping the page direction.
    probes.lang = document.querySelector<HTMLElement>('.brief .chip-num')!.lang;
    const digits = Array.from('0123456789', (digit) => {
      const chip = document.createElement('span');
      chip.className = 'chip';
      chip.dataset.size = size;
      const num = document.createElement('span');
      num.className = 'chip-num';
      num.textContent = digit;
      chip.append(num);
      probes.append(chip);
      return num;
    });
    document.body.append(probes);
    try {
      await document.fonts.ready;
      return digits.map((num) => {
        const { fontVariantNumeric, fontFamily } = getComputedStyle(num);
        return {
          width: num.getBoundingClientRect().width,
          fontVariantNumeric,
          fontFamily,
        };
      });
    } finally {
      probes.remove();
    }
  }, size);
}

async function columnFigures(page: Page) {
  return page.evaluate(() => {
    function layout(element: Element) {
      const { textAlign, justifySelf } = getComputedStyle(element);
      return {
        textAlign,
        justifySelf,
        parentDisplay: getComputedStyle(element.parentElement!).display,
      };
    }
    const rows = document.querySelectorAll(
      '.chain-value, .operational-quantities',
    );
    const figures = [];
    for (const [index, row] of rows.entries()) {
      const walker = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
      while (walker.nextNode()) {
        if (!/\p{Nd}/u.test(walker.currentNode.textContent ?? '')) continue;
        const num = walker.currentNode.parentElement!.closest('.chip-num');
        figures.push({
          index,
          column: row.className,
          row: layout(row),
          numeral: num && row.contains(num) ? layout(num) : null,
        });
      }
    }
    return {
      quantities: document.querySelectorAll('.operational-quantities').length,
      values: document.querySelectorAll('.chain-value').length,
      figures,
    };
  });
}

test.describe('S3-T09 box 6 fonts and figures', () => {
  test('G1 interface fonts load from the page origin', async ({
    browser,
    baseURL,
  }) => {
    for (const lang of ['en', 'ar']) {
      // A fresh context per language avoids a conditional 304 on the second visit.
      const page = await browser.newPage({ baseURL });
      try {
        const origins = new Set<string>();
        const fonts: { origin: string; status: number }[] = [];
        page.on('request', (request) =>
          origins.add(new URL(request.url()).origin),
        );
        page.on('response', (response) => {
          const url = new URL(response.url());
          if (
            response.request().resourceType() === 'font' ||
            /\.woff2?$/i.test(url.pathname)
          ) {
            fonts.push({ origin: url.origin, status: response.status() });
          }
        });

        await openFigureScene(page, lang);
        const own = new URL(page.url()).origin;
        expect(own).toBe('http://127.0.0.1:41731');
        expect(fonts.length, lang).toBeGreaterThan(0);
        for (const font of fonts) {
          expect(font.origin, lang).toBe(own);
          expect(font.status, lang).toBe(200);
        }
        const faces = await page.evaluate(() => ({
          latin: document.fonts.check('600 40px "IBM Plex Sans"'),
          arabic: document.fonts.check('400 32px "IBM Plex Sans Arabic"'),
          loaded: [...document.fonts]
            .filter((face) => face.status === 'loaded')
            .map((face) => face.family.replace(/^["']|["']$/g, '')),
        }));
        console.log('G1', lang, fonts.length, faces);
        expect(origins, lang).toEqual(new Set([own]));
        expect(faces.latin, lang).toBe(true);
        expect(faces.arabic, lang).toBe(true);
        expect(faces.loaded, lang).toContain('IBM Plex Sans');
        if (lang === 'ar')
          expect(faces.loaded, 'ar loaded faces').toContain(
            'IBM Plex Sans Arabic',
          );
      } finally {
        await page.close();
      }
    }
  });

  test('G2 equal tabular digits at every size and G3 column figures in chips', async ({
    page,
  }) => {
    for (const lang of ['en', 'ar']) {
      await openFigureScene(page, lang);
      const columns = await columnFigures(page);
      console.log('G3', lang, JSON.stringify(columns));
      expect(
        columns.figures.some((f) => f.column === 'chain-value'),
        lang,
      ).toBe(true);
      for (const figure of columns.figures) {
        expect(figure.numeral, `${lang} column ${figure.index}`).not.toBeNull();
      }

      for (const size of ['standard', 'hero', 'large', 'compact', 'inline']) {
        const digits = await measureDigits(page, size);
        const label = `${lang} ${size}`;
        const widths = digits.map((digit) => digit.width);
        const spread = Math.max(...widths) - Math.min(...widths);
        console.log('G2', label, 'widths (px)', widths, 'spread (px)', spread);
        expect(widths, label).toHaveLength(10);
        expect(Math.min(...widths), label).toBeGreaterThan(0);
        const variants = new Set(
          digits.map((digit) => digit.fontVariantNumeric),
        );
        for (const variant of variants)
          expect
            .soft(variant, `${label} fontVariantNumeric`)
            .toContain('tabular-nums');
        expect
          .soft(spread, `${label} width spread in px`)
          .toBeLessThanOrEqual(0.01);
        for (const digit of digits)
          expect(digit.fontFamily, label).toMatch(/^"IBM Plex Sans"/);
      }
    }
  });
});
