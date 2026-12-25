import { expect, test, type Page } from '@playwright/test';

async function openFigureScene(page: Page, lang: string, theme = 'dark') {
  await page.goto(
    `/tests/visual/index.html?lang=${lang}&theme=${theme}&scene=open`,
  );
  await page.evaluate(() => document.fonts.ready);
  await expect(page.locator('html')).toHaveAttribute('lang', lang);
  await expect(page.locator('html')).toHaveAttribute('data-theme', theme);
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
        expect(baseURL, 'baseURL').toBeTruthy();
        const own = new URL(page.url()).origin;
        expect(own).toBe(new URL(baseURL!).origin);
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

  for (const theme of ['dark', 'light'])
    test(`G2 equal tabular digits at every size and G3 column figures in chips${theme === 'light' ? ' (light)' : ''}`, async ({
      page,
    }) => {
      for (const lang of ['en', 'ar']) {
        await openFigureScene(page, lang, theme);
        const columns = await columnFigures(page);
        console.log('G3', lang, JSON.stringify(columns));
        expect(
          columns.figures.some((f) => f.column === 'chain-value'),
          lang,
        ).toBe(true);
        for (const figure of columns.figures) {
          expect(
            figure.numeral,
            `${lang} column ${figure.index}`,
          ).not.toBeNull();
        }

        for (const size of ['standard', 'hero', 'large', 'compact', 'inline']) {
          const digits = await measureDigits(page, size);
          const label = `${lang} ${theme} ${size}`;
          const widths = digits.map((digit) => digit.width);
          const spread = Math.max(...widths) - Math.min(...widths);
          console.log(
            'G2',
            label,
            'widths (px)',
            widths,
            'spread (px)',
            spread,
          );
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
