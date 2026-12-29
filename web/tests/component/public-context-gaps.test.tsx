/** Native browser component tests: real Enter, Space and non-drag tap defaults. */
import { resolve } from 'node:path';
import react from '@vitejs/plugin-react';
import type { Browser, BrowserContext, Locator, Page } from '@playwright/test';
import { createServer, type ViteDevServer } from 'vite';
import {
  afterAll,
  afterEach,
  beforeAll,
  beforeEach,
  expect,
  it,
  vi,
} from 'vitest';
import { fragmentField } from '../../src/brief/catalogue';
import { contextPayloads } from '../fixtures/public-context';
import { factId, makeSource } from '../fixtures/facts';
import { formatFactValue } from '../../src/facts/formatters';
import { text } from '../../src/i18n';

process.env.PLAYWRIGHT_BROWSERS_PATH = resolve('../data/tools/playwright');
const { chromium, expect: browserExpect } = await import('@playwright/test');

// Reuse the existing invented bindings; add observations, never a live release.
const entry = `
import React from 'react';
import { createRoot } from 'react-dom/client';
import { ContextCards } from '/src/journeys/ContextCards.tsx';
import { createRegistry } from '/src/facts/registry.ts';
import { contextInput, contextPayloads } from '/tests/fixtures/public-context.ts';
import { factId } from '/tests/fixtures/facts.ts';
const params = new URLSearchParams(location.search);
const language = params.get('lang');
document.documentElement.lang = language;
document.documentElement.dir = language === 'ar' ? 'rtl' : 'ltr';
const input = contextInput();
const cards = contextPayloads.flatMap((payload, family) => {
  const original = input.facts[family];
  return [0, 1, 2].map((observation) => {
    if (!observation) return payload;
    const id = factId(family * 2 + observation + 2);
    const qualifiers = payload.family === 'population_age_sex'
      ? { age_band: ['20', '30', '40'][observation], sex: 'female' }
      : payload.family === 'venue_busyness'
        ? { day_of_week: 'monday', hour: ['9', '10', '11'][observation] }
        : undefined;
    input.facts.push({ ...original, qualifiers,
      fact: { ...original.fact, fact_id: id } });
    return { ...payload, factId: id,
      ...(payload.family === 'population_age_sex' ? { ageBand: qualifiers.age_band } : {}),
      ...(payload.family === 'venue_busyness' ? { hour: qualifiers.hour } : {}) };
  });
});
const source = { ...input.sources[0], sourceId: 'src_population_fixture',
  publisher: 'Invented population publisher', datasetOrPage: 'Invented population grid',
  termsReadOn: '2026-01-01', retrievalDate: '2026-01-02' };
input.sources.push(source);
input.lineages[2].sourceIds = [source.sourceId];
const registry = createRegistry(input);
const mode = params.get('mode');
const selected = mode === 'year' ? [contextPayloads[2]]
  : mode === 'headlines' ? contextPayloads.filter(p => p.family !== 'venue_busyness')
  : cards;
createRoot(document.getElementById('root')).render(
  React.createElement(ContextCards, { cards: selected, registry, language,
    onOpen: id => window.recordOpen(id, registry.resolve(id)) })
);
`;

let server: ViteDevServer;
let browser: Browser;
let context: BrowserContext;
let page: Page;
let origin: string;
const onOpen = vi.fn();
const externalRequests: string[] = [];

beforeAll(async () => {
  server = await createServer({
    configFile: false,
    plugins: [
      react(),
      {
        name: 'invented-context-component',
        resolveId: (id) =>
          id === '/context-component.tsx' ? '\0context-component.tsx' : null,
        load: (id) => (id === '\0context-component.tsx' ? entry : null),
        configureServer(vite) {
          vite.middlewares.use('/context-component.html', async (_req, res) => {
            res.setHeader('Content-Type', 'text/html');
            res.end(
              await vite.transformIndexHtml(
                '/context-component.html',
                '<div id="root"></div><script type="module" src="/context-component.tsx"></script>',
              ),
            );
          });
        },
      },
    ],
    server: { host: '127.0.0.1', port: 0 },
  });
  await server.listen();
  origin = server.resolvedUrls!.local[0]!;
  browser = await chromium.launch({
    headless: true,
  });
}, 30_000);

beforeEach(async () => {
  onOpen.mockClear();
  context = await browser.newContext({ hasTouch: true });
  await context.route('**/*', (route) => {
    if (new URL(route.request().url()).origin === new URL(origin).origin)
      return route.continue();
    externalRequests.push(route.request().url());
    return route.abort();
  });
  await context.exposeFunction('recordOpen', onOpen);
  page = await context.newPage();
});

afterEach(async () => {
  await context?.close();
  expect(externalRequests.splice(0)).toEqual([]);
});

afterAll(async () => {
  await browser?.close();
  await server?.close();
});

async function mount(language: string, mode: string) {
  await page.goto(
    `${origin}context-component.html?lang=${language}&mode=${mode}`,
  );
  await browserExpect(page.locator('article').first()).toBeVisible();
}

async function activate(control: Locator, action: 'Enter' | 'Space' | 'tap') {
  await browserExpect(control).toBeVisible();
  if (action === 'tap') await control.tap();
  else {
    await control.focus();
    await browserExpect(control).toBeFocused();
    await page.keyboard.press(action);
  }
}

async function opens(
  control: Locator,
  action: 'Enter' | 'Space' | 'tap',
  id: string,
) {
  onOpen.mockClear();
  await activate(control, action);
  await expect.poll(() => onOpen.mock.calls.length).toBe(1);
  const [opened, resolved] = onOpen.mock.calls[0]!;
  expect(opened).toBe(id);
  expect(resolved.status).toBe('ready');
  expect(resolved.binding.fact.fact_id).toBe(id);
  expect(resolved.binding.fact.provenance).toBe('public');
  expect(resolved.binding.fact.evidence_status).toBe('observed');
}

for (const language of ['en', 'ar'] as const) {
  it(`test_population_source_year_reaches_card_unchanged (${language})`, async () => {
    await mount(language, 'year');
    const card = page.locator('article');
    const year = card.locator('[data-kind="calendar_year"]');
    expect(await year.count()).toBe(1);
    expect(await year.textContent()).toBe('2025');
    await browserExpect(year).toHaveAttribute('data-record', factId(2));
    await card.locator('[data-context-level="evidence"] > button').click();
    const ownSource = card.locator(
      '[data-context-source="src_population_fixture"]',
    );
    await expect.poll(() => ownSource.count()).toBe(1);
    const credit = ownSource.locator('[data-component="source_credit"]');
    expect(await credit.count()).toBe(1);
    const metadata = ownSource.locator(
      '> dd > .chain-pair:not([data-component="source_credit"])',
    );
    expect(await metadata.count()).toBe(3);
    const date = formatFactValue(
      '2026-01-02',
      'calendar_date',
      language,
      'reference',
    );
    expect(date.ok).toBe(true);
    if (!date.ok) throw new Error('valid invented retrieval date');
    const { licenceOrTerms, sha256 } = makeSource();
    for (const [pairs, label, value] of [
      [
        credit.locator('.chain-pair'),
        'drawer.publisher',
        'Invented population publisher',
      ],
      [metadata, 'drawer.dataset', 'Invented population grid'],
      [metadata, 'drawer.licence', licenceOrTerms],
      [metadata, 'drawer.retrieved', date.text],
    ] as const) {
      const chip = pairs
        .filter({ has: page.getByText(text(language, label), { exact: true }) })
        .locator(
          '[data-fact-chip="reference"][data-record="src_population_fixture"]',
        );
      expect(await chip.count(), label).toBe(1);
      await browserExpect(chip).toBeVisible();
      await browserExpect(chip).toHaveAttribute(
        'data-kind',
        label === 'drawer.retrieved' ? 'calendar_date' : 'published_text',
      );
      await browserExpect(chip).toHaveText(value);
    }
    await opens(card.locator('[data-fact-chip="value"]'), 'tap', factId(2));
    const resolved = onOpen.mock.calls[0]![1];
    expect(resolved.binding.fact.period).toBe('2025');
    expect(resolved.sources[0].sha256).toBe(sha256);
    expect(await card.textContent()).not.toContain(sha256);
    expect(
      resolved.sources.map((source: { sourceId: string }) => source.sourceId),
    ).toEqual(['src_population_fixture']);
  });

  it(`test_context_family_headlines_visible_en_ar (${language})`, async () => {
    await mount(language, 'headlines');
    const headings =
      language === 'en'
        ? ['Night-time radiance', 'Population by age and sex']
        : ['الإشعاع الضوئي الليلي', 'السكان حسب العمر والجنس'];
    for (const [index, family] of [
      'night_lights',
      'population_age_sex',
    ].entries()) {
      expect(
        fragmentField(
          family,
          language === 'en' ? 'template_en' : 'template_ar',
        ),
      ).toBe(headings[index]);
      await page.locator(`[data-context-tab="${family}"]`).click();
      expect(await page.locator('article:visible h2').textContent()).toBe(
        headings[index],
      );
      await browserExpect(page.locator('article:visible h2')).toBeVisible();
    }
    expect(
      fragmentField(
        'venue_busyness',
        language === 'en' ? 'template_en' : 'template_ar',
      ),
    ).toBeNull();
    await browserExpect(
      page.locator(
        '[data-context-family="venue_busyness"], [data-context-tab="venue_busyness"]',
      ),
    ).toHaveCount(0);
  });

  for (const action of ['Enter', 'Space', 'tap'] as const) {
    it(`test_all_context_controls_open_same_fact_by_keyboard_and_tap_en_ar (${language}, ${action})`, async () => {
      await mount(language, 'controls');
      for (const [familyIndex, payload] of contextPayloads.entries()) {
        await activate(
          page.locator(`[data-context-tab="${payload.family}"]`),
          action,
        );
        const deck = page.locator(`[data-context-deck="${payload.family}"]`);
        await browserExpect(deck).toBeVisible();
        await browserExpect(
          page.locator(`[data-context-tab="${payload.family}"]`),
        ).toHaveAttribute('aria-pressed', 'true');
        const summary = deck.locator('summary');
        await activate(summary, action);
        await browserExpect(deck.locator('details')).toHaveAttribute(
          'open',
          '',
        );
        for (const id of [
          factId(familyIndex),
          factId(familyIndex * 2 + 3),
          factId(familyIndex * 2 + 4),
        ]) {
          const option = deck.locator(`[data-observation="${id}"]`);
          await activate(option, action);
          await browserExpect(option).toHaveAttribute('aria-pressed', 'true');
          const card = deck.locator('article');
          const value = card.locator('[data-fact-chip="value"]');
          await browserExpect(value).toHaveAttribute('data-fact-id', id);
          await opens(value, action, id);
          await opens(
            card
              .locator(
                '[data-context-level="answer"] .context-level-body > button',
              )
              .last(),
            action,
            id,
          );
          const evidence = card.locator('[data-context-level="evidence"]');
          if (
            (await evidence
              .locator('> button')
              .getAttribute('aria-expanded')) === 'false'
          )
            await activate(evidence.locator('> button'), action);
          await browserExpect(
            evidence.locator('[role="region"]'),
          ).toHaveAttribute('data-fact-id', id);
          await browserExpect(
            evidence.locator('[data-context-source]').first(),
          ).toBeVisible();
        }
        await activate(summary, action);
        await browserExpect(deck.locator('details')).not.toHaveAttribute(
          'open',
        );
      }
    }, 30_000);
  }
}
