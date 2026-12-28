import { expect, test, type Page } from '@playwright/test';

import { ANSWER_VIEWPORTS, PHONE_VIEWPORTS } from '../fixtures/viewports';

test('context levels open by keyboard and pointer in both languages', async ({
  page,
}) => {
  for (const lang of ['en', 'ar'] as const) {
    await page.goto(
      `/tests/visual/index.html?scene=context&lang=${lang}&theme=dark`,
    );
    const labels =
      lang === 'ar'
        ? ['الإجابة', 'المقارنة', 'الأدلة والمنهج']
        : ['Answer', 'Comparison', 'Evidence and method'];
    for (const card of await page.locator('.public-context-card').all()) {
      for (const label of labels) {
        const control = card.getByRole('button', { name: label, exact: true });
        const initial = await control.getAttribute('aria-expanded');
        await control.focus();
        await expect(control).toBeFocused();
        await page.keyboard.press('Enter');
        await expect(control).toHaveAttribute(
          'aria-expanded',
          initial === 'true' ? 'false' : 'true',
        );
        await page.keyboard.press('Space');
        await expect(control).toHaveAttribute('aria-expanded', initial!);
        if (initial === 'false') await control.tap();
        await expect(control).toHaveAttribute('aria-expanded', 'true');
        const content = page.locator(
          `[id="${await control.getAttribute('aria-controls')}"]`,
        );
        await expect(content).toBeVisible();
        await expect(content).toHaveAccessibleName(label);
        await page.keyboard.press('Tab');
        expect(
          await control.evaluate((node) => node === document.activeElement),
        ).toBe(false);
      }
    }
    await page.setViewportSize({ width: 390, height: 844 });
    for (const card of await page.locator('.public-context-card').all()) {
      expect(
        await card.evaluate((node) => node.scrollWidth <= node.clientWidth),
      ).toBe(true);
      expect(
        await card.evaluate((node) => getComputedStyle(node).direction),
      ).toBe(lang === 'ar' ? 'rtl' : 'ltr');
      if (lang === 'ar') {
        const leading = await card
          .locator('.context-level-body p')
          .evaluateAll((nodes) =>
            nodes.map((node) => {
              const style = getComputedStyle(node);
              return {
                actual: parseFloat(style.lineHeight),
                expected: Math.round(parseFloat(style.fontSize) * 1.6),
              };
            }),
          );
        for (const line of leading) expect(line.actual).toBe(line.expected);
      }
    }
    await page.setViewportSize({ width: 1440, height: 900 });
  }
});

test('Public context cards fit in both languages and themes', async ({
  page,
}) => {
  for (const lang of ['en', 'ar'] as const) {
    for (const theme of ['dark', 'light'] as const) {
      for (const width of [1024, 1440, 1920]) {
        await page.setViewportSize({ width, height: 1080 });
        const plant =
          process.env.EII_VISUAL_PLANT === 'line-height'
            ? '&plant=line-height'
            : '';
        await page.goto(
          `/tests/visual/index.html?scene=context&lang=${lang}&theme=${theme}${plant}`,
        );
        const cards = page.locator('[data-context-scene]');
        await expect(cards.locator('article')).toHaveCount(3);
        await expect(cards.locator('[data-fact-chip="value"]')).toHaveCount(3);
        expect(await cards.getAttribute('dir')).toBe(
          lang === 'ar' ? 'rtl' : 'ltr',
        );
        const fits = await cards
          .locator('article')
          .evaluateAll((nodes) =>
            nodes.every((node) => node.scrollWidth <= node.clientWidth),
          );
        expect(fits).toBe(true);
        if (lang === 'ar') {
          const typography = await cards
            .locator('article p[data-caveat]')
            .evaluateAll((nodes) =>
              nodes.map((node) => {
                const actual = getComputedStyle(node);
                const probe = document.createElement('span');
                probe.style.font = 'var(--eii-type-body)';
                node.append(probe);
                const token = getComputedStyle(probe);
                const result = {
                  fontSize: parseFloat(actual.fontSize),
                  lineHeight: parseFloat(actual.lineHeight),
                  tokenLineHeight: parseFloat(token.lineHeight),
                };
                probe.remove();
                return result;
              }),
            );
          // DES-28: body token and inherited prose use whole-pixel Arabic leading.
          expect(typography).toEqual(
            typography.map(({ fontSize }) => ({
              fontSize,
              lineHeight: Math.round(fontSize * 1.6),
              tokenLineHeight: Math.round(fontSize * 1.6),
            })),
          );
        }
        const prose = await cards.evaluate((node) => {
          const clone = node.cloneNode(true) as HTMLElement;
          clone
            .querySelectorAll('[data-fact-chip]')
            .forEach((chip) => chip.remove());
          return clone.textContent;
        });
        expect(prose).not.toMatch(/\p{N}/u);
        if (width === 1440)
          await cards.screenshot({
            path: `../.overnight/OUT/context-${lang}-${theme}.png`,
          });
      }
    }
  }
});

for (const viewport of [
  { width: 1440, height: 900 },
  { width: 768, height: 1024 },
  { width: 1920, height: 1080 },
]) {
  for (const lang of ['en', 'ar']) {
    for (const [id, family, sources] of [
      ['C36', 'night_lights', 2],
      ['C38', 'population_age_sex', 3],
    ] as const) {
      const name = `${id}-${lang}-${viewport.width}x${viewport.height}`;
      test(`context credits fit the Brief at ${name}`, async ({ page }) => {
        await page.setViewportSize(viewport);
        await page.goto(
          `/tests/visual/index.html?scene=context&width=brief&lang=${lang}&theme=dark`,
        );
        const card = page.locator(
          `[data-context-scene] .brief-column [data-context-family="${family}"]`,
        );
        await expect(card).toHaveAttribute(
          'dir',
          lang === 'ar' ? 'rtl' : 'ltr',
        );
        await card.locator('[data-context-level="evidence"] > button').click();
        await expect(card.locator('[data-context-source]')).toHaveCount(
          sources,
        );
        const layout = await card.evaluate(async (node) => {
          await document.fonts.ready;
          const box = node.getBoundingClientRect();
          const style = getComputedStyle(node);
          const token = (key: string) =>
            parseFloat(style.getPropertyValue(key));
          const column =
            innerWidth === 768 ? innerWidth * 0.45 : token('--eii-brief-width');
          const root = getComputedStyle(document.documentElement);
          const values = [
            ...node.querySelectorAll(
              '.context-chain > div:not([data-context-source]) > dd, .context-chain .chain-value',
            ),
          ];
          const fits = (item: Element) => {
            const rect = item.getBoundingClientRect();
            return (
              rect.left >= box.left &&
              rect.right <= box.right &&
              item.scrollWidth <= item.clientWidth
            );
          };
          return {
            width: box.width,
            expected: column - 2 * token('--eii-space-4'),
            minimum: 12 * parseFloat(root.fontSize),
            widths: values.map((value) => value.getBoundingClientRect().width),
            startGaps: values.map((value) => {
              const cell = value.getBoundingClientRect();
              const chip = value
                .querySelector('.chip, [data-credit-word]')!
                .getBoundingClientRect();
              return style.direction === 'rtl'
                ? cell.right - chip.right
                : chip.left - cell.left;
            }),
            contained: values.every(
              (value) =>
                fits(value.parentElement!) &&
                fits(value.previousElementSibling!) &&
                fits(value),
            ),
          };
        });
        expect(layout.width).toBeCloseTo(layout.expected, 1);
        // Publisher, terms, terms date, dataset, licence and retrieval.
        // Each fixture has one additional attribution (NASA or WorldPop).
        expect(layout.widths).toHaveLength(6 * sources + 1);
        expect(Math.min(...layout.widths)).toBeGreaterThanOrEqual(
          layout.minimum,
        );
        expect(layout.contained).toBe(true);
        // Each value starts at its own start edge, in the card's direction.
        expect(Math.max(...layout.startGaps.map(Math.abs))).toBeLessThanOrEqual(
          1,
        );
        await card.screenshot({ path: `../.overnight/OUT/shots/${name}.png` });
      });
    }
  }
}

test('reduced motion drops the drawer entrance', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/tests/visual/index.html?lang=en&theme=dark');
  await page.locator('.brief [data-fact-chip]').click();
  const name = await page
    .getByRole('dialog')
    .evaluate((node) => getComputedStyle(node).animationName);
  expect(name).toBe('none');
});

test('nothing overflows at the answer viewports', async ({ page }) => {
  for (const viewport of ANSWER_VIEWPORTS) {
    await page.setViewportSize({
      width: viewport.width,
      height: viewport.height,
    });
    for (const lang of ['en', 'ar'] as const) {
      for (const theme of ['dark', 'light'] as const) {
        await page.goto(`/tests/visual/index.html?lang=${lang}&theme=${theme}`);
        for (const drawer of ['closed', 'open'] as const) {
          if (drawer === 'open') {
            await page.locator('.brief [data-fact-chip]').click();
          }
          await visibleAnswer(
            page,
            drawer === 'open'
              ? '.drawer [data-fact-chip="value"]'
              : '.brief [data-fact-chip]',
          );
          const overflow = await page.evaluate(
            () =>
              document.documentElement.scrollWidth >
              document.documentElement.clientWidth,
          );
          expect(overflow, `${viewport.width} ${lang} ${theme} ${drawer}`).toBe(
            false,
          );
          if (drawer === 'open') {
            await page.keyboard.press('Escape');
          }
        }
      }
    }
  }
});

async function visibleAnswer(page: Page, selector = '.brief [data-fact-chip]') {
  const answer = page.locator(selector);
  await expect(answer).toBeVisible();
  await expect(answer).toBeInViewport({ ratio: 1 });
  const shown = await answer.evaluate((node) => {
    const box = node.getBoundingClientRect();
    const hit = document.elementFromPoint(
      box.x + box.width / 2,
      box.y + box.height / 2,
    );
    return (
      box.x >= 0 &&
      box.y >= 0 &&
      box.right <= window.innerWidth &&
      box.bottom <= window.innerHeight &&
      node.contains(hit)
    );
  });
  expect(
    shown,
    'the answer must be inside the viewport and above the map/sheet',
  ).toBe(true);
  const overflow = await page
    .locator('.shell')
    .evaluate(
      (node) =>
        node.scrollWidth > node.clientWidth ||
        node.scrollHeight > node.clientHeight,
    );
  expect(overflow, 'the shell must not overflow either axis').toBe(false);
}

for (const viewport of PHONE_VIEWPORTS) {
  for (const lang of ['en', 'ar'] as const) {
    for (const theme of ['dark', 'light'] as const) {
      test(`phone answer ${viewport.width} ${lang} ${theme}: visible and contained`, async ({
        page,
      }) => {
        await page.setViewportSize(viewport);
        await page.goto(`/tests/visual/index.html?lang=${lang}&theme=${theme}`);
        await visibleAnswer(page);
      });

      test(`phone sheet ${viewport.width} ${lang} ${theme}: answer, map and keyboard`, async ({
        page,
      }) => {
        await page.setViewportSize(viewport);
        await page.goto(`/tests/visual/index.html?lang=${lang}&theme=${theme}`);
        // The absent-asset Stage has no map controls. Supply one to test that
        // the nonmodal sheet can yield keyboard focus back to the map.
        await page.locator('.stage').evaluate((node) => {
          const control = document.createElement('button');
          control.textContent = node.getAttribute('aria-label');
          control.dataset.testStageControl = '';
          control.style.position = 'absolute';
          control.style.insetBlockStart = '80px';
          control.style.insetInlineEnd = '16px';
          node.append(control);
        });
        const toggle = page.locator('.sheet-toggle');
        await expect(toggle).toBeVisible();
        await expect(toggle).toHaveAccessibleName(
          lang === 'ar' ? 'عرض الإجابة' : 'Show the answer',
        );
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await expect(page.locator('.shell')).toHaveAttribute(
          'dir',
          lang === 'ar' ? 'rtl' : 'ltr',
        );
        await expect(page.locator('.stage')).toHaveAttribute('dir', 'ltr');
        let collapsedHeight = 0;
        for (const expanded of [false, true]) {
          if (expanded) {
            await toggle.focus();
            await page.keyboard.press('Enter');
          }
          await expect(toggle).toHaveAttribute(
            'aria-expanded',
            String(expanded),
          );
          await expect(toggle).toHaveAccessibleName(
            lang === 'ar'
              ? expanded
                ? 'طي الموجز'
                : 'عرض الإجابة'
              : expanded
                ? 'Collapse Brief'
                : 'Show the answer',
          );
          await visibleAnswer(page);
          if (viewport.width === 375) {
            await page.screenshot({
              path: test
                .info()
                .outputPath(expanded ? 'expanded.png' : 'collapsed.png'),
            });
          }
          const geometry = await page
            .locator('.answer-sheet')
            .evaluate((node) => {
              const box = node.getBoundingClientRect();
              const exposed = document.elementFromPoint(
                window.innerWidth / 2,
                box.y / 2,
              );
              return {
                bottom: box.bottom,
                top: box.top,
                height: box.height,
                mapVisible: Boolean(exposed?.closest('.stage')),
              };
            });
          expect(geometry.bottom).toBe(viewport.height);
          if (expanded)
            expect(geometry.height).toBeGreaterThan(collapsedHeight);
          else collapsedHeight = geometry.height;
          expect(geometry.top).toBeGreaterThan(viewport.height / 5);
          expect(geometry.mapVisible).toBe(true);
          await expect(
            page.locator('[data-part="attribution"]'),
          ).toBeInViewport();
          const chip = page.locator('.brief [data-fact-chip]');
          await chip.focus();
          await page.keyboard.press('Enter');
          const drawer = page.getByRole('dialog');
          await expect(drawer).toBeVisible();
          await visibleAnswer(page, '.drawer [data-fact-chip="value"]');
          await expect(page.locator('.answer-sheet')).toHaveAttribute(
            'inert',
            '',
          );
          await page.keyboard.press('Shift+Tab');
          expect(
            await page.evaluate(() =>
              Boolean(document.activeElement?.closest('[role="dialog"]')),
            ),
          ).toBe(true);
          await page.keyboard.press('Tab');
          await page.keyboard.press('Escape');
          await expect(chip).toBeFocused();
          await expect(toggle).toHaveAttribute(
            'aria-expanded',
            String(expanded),
          );
          await visibleAnswer(page);
          await toggle.focus();
          await page.keyboard.press('Shift+Tab');
          await expect(page.locator('[data-test-stage-control]')).toBeFocused();
          await page.keyboard.press('Tab');
          await expect(toggle).toBeFocused();
          await page.keyboard.press('Tab');
          await expect(chip).toBeFocused();
        }
        await page.keyboard.press('Escape');
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await expect(toggle).toBeFocused();
        expect(
          (await page.locator('.answer-sheet').boundingBox())?.height,
        ).toBe(collapsedHeight);
        await page.keyboard.press('Tab');
        await expect(page.locator('.brief [data-fact-chip]')).toBeFocused();
        await page.keyboard.press('Shift+Tab');
        await expect(toggle).toBeFocused();
        await page.setViewportSize({ width: 1440, height: 900 });
        await expect(toggle).toBeHidden();
        await expect(page.locator('.brief')).toBeFocused();
        expect(
          await page
            .locator('.answer-sheet')
            .evaluate((node) => getComputedStyle(node).display),
        ).toBe('contents');
      });
    }
  }
}

// Decision 0049 item 2, including both orientations of each named phone.
const ORIGIN_VIEWPORTS = [
  [360, 640],
  [640, 360],
  [390, 844],
  [844, 390],
  [768, 1024],
  [1366, 768],
  [1920, 1080],
  [2560, 1440],
  [3440, 1440],
  [3840, 2160],
] as const;

async function originCapture(page: Page, withheld: boolean) {
  const plant = process.env.EII_ORIGIN_PLANT ?? '';
  const findings = await page.locator('.shell').evaluate(
    async (root, options) => {
      const guards = await import('../fixtures/audience-origin.ts');
      const facts = await import('../fixtures/facts.ts');
      const fixture = facts.completeInput();
      const allowed = guards.sourceText(fixture.sources, fixture.lineages);
      guards.plantInto(root, options.plant, options.language, 7391);
      return [
        ...guards.originLabels(root, allowed),
        ...guards.originStyles(root),
        ...(options.withheld ? guards.exposedCounts(root, 7391) : []),
      ];
    },
    {
      plant,
      withheld,
      language:
        (await page.locator('.shell').getAttribute('dir')) === 'rtl'
          ? 'ar'
          : 'en',
    },
  );
  expect(findings).toEqual([]);
}

for (const [width, height] of ORIGIN_VIEWPORTS) {
  for (const language of ['en', 'ar'] as const) {
    test(`landed origin surfaces preserve controls ${width}x${height} ${language}`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height });
      await page.route('**/api/map-modes', (route) =>
        route.fulfill({
          json: {
            open: { available: true, reason: null },
            satellite: { available: false, reason: 'offline' },
            photoreal: { available: false, reason: 'cap_reached', meter: null },
          },
        }),
      );
      for (const withheld of [false, true]) {
        await page.goto(
          `/tests/visual/index.html?lang=${language}&withheld=${withheld ? '1' : '0'}`,
        );
        await visibleAnswer(page);
        await expect(page.locator('.shell')).toHaveAttribute(
          'dir',
          language === 'ar' ? 'rtl' : 'ltr',
        );
        await expect(page.locator('.stage')).toHaveAttribute('dir', 'ltr');
        if (withheld)
          await expect(page.locator('.brief .chip-withheld')).toHaveText(
            language === 'ar'
              ? 'حجبت هذه القيمة بموجب قواعد الإفصاح'
              : 'Withheld under the disclosure rules',
          );
        await originCapture(page, withheld);
        await page.locator('.brief [data-fact-chip]').focus();
        await page.keyboard.press('Enter');
        await expect(page.getByRole('dialog')).toBeVisible();
        await visibleAnswer(page, '.drawer [data-fact-chip="value"]');
        for (const part of ['label', 'source', 'coverage', 'caveat']) {
          await expect(
            page.locator(`.drawer [data-part="${part}"]`),
          ).toHaveText(/\S/);
        }
        await expect(
          page.locator('.drawer [data-part="method"]'),
        ).toHaveAttribute('data-method', /\S/);
        await expect(
          page.locator('.drawer [data-part="reliability"]'),
        ).toHaveCount(0);
        await originCapture(page, withheld);
        await page.keyboard.press('Escape');
        await expect(page.locator('.brief [data-fact-chip]')).toBeFocused();
      }
      await page.goto(
        `/tests/visual/index.html?scene=origin-comparison&lang=${language}`,
      );
      const controls = page.locator('.comparison-controls button');
      await expect(controls).toHaveCount(3);
      const baseline = page.getByRole('group', {
        name: language === 'ar' ? 'خط الأساس' : 'Baseline',
        exact: true,
      });
      for (const action of ['click', 'keyboard'] as const) {
        for (const index of [1, 0, 2]) {
          const control = controls.nth(index);
          await expect(control).toBeInViewport({ ratio: 1 });
          await expect(control).not.toHaveAccessibleName('');
          if (action === 'click') await control.click();
          else {
            await control.focus();
            await page.keyboard.press('Enter');
          }
          await expect(controls.nth(index === 1 ? 1 : 0)).toHaveAttribute(
            'aria-pressed',
            'true',
          );
          await expect(baseline).toBeVisible();
          await originCapture(page, false);
        }
      }
      expect(
        await page
          .locator('.shell')
          .evaluate((node) => node.scrollWidth <= node.clientWidth),
      ).toBe(true);
      await page.screenshot({
        path: test.info().outputPath('origin-comparison.png'),
      });
    });
  }
}
