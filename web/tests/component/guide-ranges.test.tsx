// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, onTestFinished, vi } from 'vitest';
import { GuidePair } from '../../src/atlas/GuidePair';
import { createRegistry } from '../../src/facts/registry';
import { AnswerShell } from '../../src/shell/AnswerShell';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { fakeMap, serve } from '../fixtures/building-stage';
import { guideMap, splitDistrict } from '../fixtures/guide-districts';
import { plain } from '../fixtures/layers';
import { middleOf } from '../fixtures/middle-of-map';
import {
  chooseUse,
  forUse,
  resetUseChoice,
} from '../../src/stage/layers/land-use';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { releaseAreaClient, resetArea } from '../../src/state/area-actions';
import {
  boundIds,
  boundSource,
  district,
  homes,
  rangeScene,
  shops,
} from '../fixtures/guide-ranges';
import { numeralsOutsideChips } from '../fixtures/numerals';
import { mountedStage } from '../unit/drawn-stage';
import { text } from '../../src/i18n';

function outlineId(letter: string) {
  return district(letter) + ':' + (['k', 'l'].includes(letter) ? shops : homes);
}

it('T5 forUse keeps just the matching outline and bounds', () => {
  const { layerPayload, registry, first, second } = splitDistrict();
  const layer = layerPayload.layers[0]!;
  const notRanked = layer.not_ranked!;
  delete layer.not_ranked;
  const result = acceptPayload(layerPayload, registry);
  expect(result.ok).toBe(true);
  if (!result.ok) return;
  const all = { ...result.draw.layers[0]!, notRanked };
  for (const entry of [first, second]) {
    const selected = forUse([all], entry.use_states[0]!.use_category)[0]!;
    expect(selected.notRanked).toEqual([entry]);
  }
});

it.each(['en', 'ar'] as const)(
  'T5 switches outline, key, list and comparison in %s',
  async (language) => {
    const scene = splitDistrict();
    const view = await guideMap(language, scene);
    const pair = render(
      <GuidePair
        payload={scene.layerPayload}
        language={language}
        registry={scene.registry}
        onOpen={vi.fn()}
      />,
    ).container;
    const click = (root: Element, selector: string) => {
      const button = root.querySelector(selector);
      expect(button, selector).not.toBeNull();
      fireEvent.click(button!);
    };
    for (const entry of [scene.first, scene.second]) {
      const state = entry.use_states[0]!;
      const use = state.use_category;
      click(pair, '[data-guide-use="' + use + '"]');
      const outline = view.clock
        .getPayloadLayers()
        .find((part) => part.id === 'land_prices:not_ranked');
      expect(outline?.props.data).toMatchObject({
        features: [
          {
            properties: { featureId: entry.feature_id },
            geometry: { coordinates: [entry.ring] },
          },
        ],
      });
      expect(view.container.querySelectorAll('[data-not-ranked]')).toHaveLength(
        1,
      );
      expect(
        view.container
          .querySelector('[data-not-ranked]')
          ?.getAttribute('data-not-ranked'),
      ).toBe(entry.feature_id);
      const plate = view.plate()!;
      expect(
        [...plate.querySelectorAll('[data-excluded]')].map(
          (node) => node.textContent,
        ),
      ).toEqual([keyNames[language][0]]);
      if (!plate.querySelector('table'))
        click(plate, '[data-action="show-as-table"]');
      const table = plate.querySelector('table')!;
      expect(table.querySelectorAll('tr')).toHaveLength(2);
      const first = pair.querySelector('[data-guide-slot="first"]')!;
      const second = pair.querySelector('[data-guide-slot="second"]')!;
      expect(first.querySelectorAll('[data-district-id]')).toHaveLength(2);
      click(first, '[data-district-id="land:' + use + ':a"]');
      click(second, '[data-district-id="' + entry.feature_id + '"]');
      for (const root of [table, second]) {
        expect(root.querySelectorAll('.guide-range')).toHaveLength(1);
        expect(
          [...root.querySelectorAll('.guide-range [data-fact-id]')].map(
            (node) => node.getAttribute('data-fact-id'),
          ),
        ).toEqual(
          entry === scene.first
            ? [boundIds[0], boundIds[2], boundIds[1], boundIds[3]]
            : [scene.metre.low_fact_id, scene.metre.high_fact_id],
        );
      }
    }
  },
);

it.each(['ResidentialCityCenter', 'ResidentialPrices'])(
  'T6 follows the other outline for %s',
  async (use) => {
    const scene = splitDistrict();
    chooseUse('ResidentialPriceFlats');
    const { container, press } = await guideMap('en', scene);
    press();
    const panel = () =>
      container.querySelector('[data-part="not-ranked-panel"]');
    expect(panel()?.getAttribute('data-zone')).toBe(scene.first.feature_id);
    expect(
      [...panel()!.querySelectorAll('button[data-use]')].map((node) =>
        node.getAttribute('data-use'),
      ),
    ).toEqual([
      ...scene.first.available_uses!,
      'CommercialPrices',
      'ResidentialCityCenter',
    ]);
    const plate = container.querySelector('[data-action="show-as-table"]')!;
    fireEvent.click(plate);
    expect(
      container.querySelector('table .guide-case ul')?.textContent,
    ).toContain('Homes in the city centre');
    fireEvent.click(panel()!.querySelector('[data-use="' + use + '"]')!);
    if (use === 'ResidentialCityCenter') {
      expect(panel()?.getAttribute('data-zone')).toBe(scene.second.feature_id);
      expect(
        panel()
          ?.querySelector('.guide-range [data-fact-id]')
          ?.getAttribute('data-fact-id'),
      ).toBe(scene.metre.low_fact_id);
    } else {
      const price = scene.layerPayload.layers[0]!.features.find(
        (row) => row.feature_id === 'land:ResidentialPrices:b',
      )!;
      expect(
        container
          .querySelector('[data-part="feature-panel"] [data-fact-chip="value"]')
          ?.getAttribute('data-fact-id'),
      ).toBe(price.fact_id);
    }
  },
);

afterEach(() => {
  cleanup();
  resetUseChoice();
  resetArea();
  releaseAreaClient();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it('T6 shows the range source only for the selected use', () => {
  const { layerPayload, registry } = rangeScene();
  chooseUse(homes);
  const { container } = render(
    <PublicLayers
      payload={layerPayload}
      registry={registry}
      language="en"
      onOpenChain={() => {}}
    />,
  );
  const credit = () =>
    container.querySelector('[data-part="layer-chain"]')?.textContent ?? '';
  expect(credit()).toContain(boundSource);
  expect(
    container.querySelector('[data-source="invented-guide-bounds"]')
      ?.textContent,
  ).toContain(boundSource);
  fireEvent.click(container.querySelector('[data-use="' + shops + '"]')!);
  expect(credit()).not.toContain(boundSource);
});

it.each(boundIds)(
  'T6 opens the correct published limit and conversion for %s',
  (id) => {
    const { layerPayload, registry } = rangeScene();
    const { container } = render(
      <AnswerShell
        language="en"
        theme="light"
        extractUrl={null}
        registry={registry}
        sourceLayers={layerPayload}
        renderBrief={(open) => (
          <button data-open={id} onClick={() => open(id)}>
            Open
          </button>
        )}
      />,
    );
    fireEvent.click(container.querySelector('[data-open]')!);
    const drawer = container.querySelector('.drawer-body')!;
    expect(
      drawer.querySelector('[data-part="guide-method"]')?.textContent ?? '',
    ).toContain('0.09290304');
    expect(drawer.textContent).toContain(text('en', 'layers.guide.method'));
    expect(drawer.textContent!.indexOf(text('en', 'pick.method'))).toBeLessThan(
      drawer.textContent!.indexOf(text('en', 'layers.guide.divisor')),
    );
    expect(drawer.textContent).toContain(boundSource);
    const original = boundIds[(boundIds.indexOf(id) % 2) + 2];
    expect(
      drawer
        .querySelector('[data-part="chip"] [data-fact-id]')
        ?.getAttribute('data-fact-id'),
    ).toBe(id);
    expect(
      drawer.querySelector('[data-fact-id="' + original + '"]'),
    ).not.toBeNull();
  },
);

const messages = {
  en: [
    'The guide gives a low and a high price for this use.',
    'The map has a guide price for another use in this district. It has none for the selected use.',
    'For this edition, the map has no guide price for this district under any use.',
    'This guide price cannot be shown.',
  ],
  ar: [
    'يحدّد الدليل سعرًا أدنى وسعرًا أعلى لهذا الاستخدام.',
    'يتوفّر على الخريطة سعر استرشادي لهذا الحيّ لاستخدام آخر، ولا يتوفّر سعر للاستخدام المختار.',
    'لا يتوفّر على الخريطة سعر استرشادي لهذا الحيّ لأيّ استخدام في هذه النسخة.',
    'يتعذّر عرض هذا السعر الاسترشادي.',
  ],
};
const keyNames = {
  en: [
    'Published range',
    'Guide price for another use only',
    'No entry on this map',
    'The guide entry could not be verified.',
  ],
  ar: [
    'نطاق سعري منشور',
    'سعر استرشادي لاستخدام آخر فقط',
    'لا يوجد سجلّ على هذه الخريطة',
    'تعذّر التحقّق من سجلّ الدليل.',
  ],
};

for (const language of ['en', 'ar'] as const) {
  const arabic = language === 'ar';
  const metre = arabic ? 'ريال قطري لكل متر مربع' : 'QAR per square metre';
  const foot = arabic ? 'ريال قطري لكل قدم مربع' : 'QAR per square foot';
  function checkPair(parent: Element) {
    const pair = parent.querySelector('.guide-range');
    expect(pair?.getAttribute('dir')).toBe('ltr');
    expect(pair?.textContent).toContain('–');
    expect(
      [...pair!.querySelectorAll('[data-fact-id]')].map((c) =>
        c.getAttribute('data-fact-id'),
      ),
    ).toEqual([boundIds[0], boundIds[2], boundIds[1], boundIds[3]]);
    const prices = [...pair!.querySelectorAll('.chip-figure')].map(
      (c) => c.textContent,
    );
    expect(prices).toEqual([
      '3,229' + metre,
      '300' + foot,
      '4,306' + metre,
      '400' + foot,
    ]);
    expect(parent.textContent).toContain(
      arabic ? 'الحدّ الأدنى للسعر الاسترشادي' : 'Lower guide price',
    );
    expect(parent.textContent).toContain(
      arabic ? 'الحدّ الأعلى للسعر الاسترشادي' : 'Upper guide price',
    );
    expect(numeralsOutsideChips(parent)).toEqual([]);
  }
  async function show(scene = rangeScene()) {
    const view = await mountedStage(language);
    chooseUse(homes);
    const { layerPayload, registry } = scene;
    await view.change({ layerPayload, registry });
    return view;
  }
  it(
    'land district names in the list, both cards and the table in ' + language,
    async () => {
      const scene = rangeScene();
      const single = scene.layer.features.find(
        (row) => row.class_group === homes,
      )!;
      const range = scene.layer.not_ranked![0]!;
      single.name_ar = [plain('حي مخترع ألف')];
      range.name_ar = [plain('حي مخترع باء')];
      const view = await show(scene);
      const find = (selector: string) => view.container.querySelector(selector);
      const mark = arabic
        ? 'bdi[lang="ar"][dir="rtl"]'
        : 'bdi[lang="en"][dir="ltr"]';
      for (const [button, panel, ar, en] of [
        [
          'data-feature="' + single.feature_id + '"',
          'feature-panel',
          'حي مخترع ألف',
          'INVENTED-district-a',
        ],
        [
          'data-not-ranked="' + range.feature_id + '"',
          'not-ranked-panel',
          'حي مخترع باء',
          'INVENTED-district-b',
        ],
      ] as const) {
        const shown = arabic ? ar : en;
        const choice = find('[' + button + ']');
        expect(choice?.textContent).toBe(shown);
        expect(choice?.querySelector(mark)?.textContent).toBe(shown);
        fireEvent.click(choice!);
        const card = find('[data-part="' + panel + '"]')!;
        expect(card.querySelector(mark)?.textContent).toBe(shown);
        const second = card.querySelectorAll('[data-label="name-english"]');
        expect(second).toHaveLength(arabic ? 1 : 0);
        if (arabic)
          expect(
            second[0]!.querySelector('bdi[lang="en"][dir="ltr"]')?.textContent,
          ).toBe(en);
        else expect(card.textContent).not.toContain(ar);
      }
      const fallback = find('[data-not-ranked="' + outlineId('c') + '"]');
      expect(fallback?.textContent).toBe('INVENTED-district-c');
      fireEvent.click(fallback!);
      const card = find('[data-part="not-ranked-panel"]')!;
      expect(card.querySelector('bdi[lang="en"][dir="ltr"]')?.textContent).toBe(
        'INVENTED-district-c',
      );
      expect(card.querySelector('[data-label="name-english"]')).toBeNull();
      fireEvent.click(
        view.plate()!.querySelector('[data-action="show-as-table"]')!,
      );
      const headings = [...view.plate()!.querySelectorAll('tbody th')];
      expect(headings[0]?.querySelector(mark)?.textContent).toBe(
        arabic ? 'حي مخترع ألف' : 'INVENTED-district-a',
      );
      expect(headings[2]?.querySelector(mark)?.textContent).toBe(
        arabic ? 'حي مخترع باء' : 'INVENTED-district-b',
      );
      expect(headings[1]?.textContent).toBe('INVENTED-district-j');
    },
  );
  function checkRangeSource(
    panel: Element,
    input: ReturnType<typeof splitDistrict>['input'],
    withName: boolean,
  ) {
    expect(panel.querySelector('[data-part="label"]')?.textContent).toBe(
      arabic ? 'الحدّ الأدنى للسعر الاسترشادي' : 'Lower guide price',
    );
    expect(panel.querySelector('[data-part="chip"]')?.textContent).toContain(
      '3,229',
    );
    const caption = panel.querySelector('.context-caption')!;
    expect(caption.textContent).toContain(
      arabic && withName ? 'حي مخترع باء' : 'INVENTED-district-b',
    );
    expect(caption.textContent).toContain(
      arabic ? 'محلات ومكاتب' : 'Shops and offices',
    );
    expect(
      caption.querySelector('[data-kind="calendar_year"]')?.textContent,
    ).toBe('2025');
    expect(panel.querySelector('[data-part="source"]')?.textContent).toContain(
      boundSource,
    );
    expect(panel.textContent).toContain(text(language, 'layers.guide.method'));
    for (const hidden of [
      ...input.lineages.flatMap((row) => [row.tableName, row.methodVersion]),
      ...input.sources.map((row) => row.sha256),
    ])
      expect(panel.textContent).not.toContain(hidden);
    expect(numeralsOutsideChips(panel)).toEqual([]);
  }
  async function openRangeSource(withName: boolean) {
    serve(null);
    const { handle } = fakeMap();
    const { target } = middleOf(4, 1);
    const { first, input, layerPayload } = splitDistrict();
    if (withName) first.name_ar = [plain('حي مخترع باء')];
    const limit = input.facts.find(({ fact }) => fact.fact_id === boundIds[0])!;
    limit.fact.label_en = 'Lower guide price';
    limit.fact.label_ar = 'الحدّ الأدنى للسعر الاسترشادي';
    const registry = createRegistry(input);
    chooseUse('ResidentialPriceFlats');
    const { container } = render(
      <AnswerShell
        language={language}
        theme="light"
        extractUrl="/SYN-map.pmtiles"
        mapStarter={() => handle}
        renderBrief={() => <></>}
        registry={registry}
        sourceLayers={layerPayload}
      />,
    );
    await act(async () => vi.dynamicImportSettled());
    const overlay = vi.mocked(handle.mountOverlay).mock.lastCall?.[0];
    expect(overlay).toBeDefined();
    onTestFinished(() => overlay!.onRemove(target));
    const card = () =>
      container.querySelector('[data-part="not-ranked-panel"]')!;
    fireEvent.click(
      container.querySelector('[data-not-ranked="' + first.feature_id + '"]')!,
    );
    expect(card().textContent).toContain(messages[language][1]);
    expect(card().querySelector('.chip-figure')).toBeNull();
    fireEvent.click(card().querySelector('[data-use="CommercialPrices"]')!);
    const parts = overlay!.getPayloadLayers!();
    const part = (id: string) =>
      parts.find((p) => p.id === 'land_prices:' + id);
    expect(part('GeoJsonLayer')?.props.data).toMatchObject({
      features: [{ properties: { featureId: 'land:CommercialPrices:a' } }],
    });
    for (const id of ['range-low', 'range-high', 'not_ranked'])
      expect(part(id)?.props.data, id).toMatchObject({
        features: [
          {
            properties: { featureId: first.feature_id },
            geometry: { coordinates: [first.ring] },
          },
        ],
      });
    for (const id of ['GeoJsonLayer', 'range-low', 'range-high'])
      expect(part(id)?.props.filled, id).toBe(true);
    expect(part('range-high')?.props.extensions).toHaveLength(1);
    expect(part('not_ranked')?.props.filled).toBe(false);
    const key = container.querySelector('.active-legend')!;
    expect(key.textContent).toContain(arabic ? 'سعر واحد' : 'Single price');
    expect(
      key.querySelector('[data-case="range_published"]')?.textContent,
    ).toBe(keyNames[language][0]);
    expect(card().getAttribute('data-zone')).toBe(first.feature_id);
    checkPair(card());
    expect(card().querySelectorAll('.chip-figure')).toHaveLength(4);
    fireEvent.click(
      card().querySelector('[data-fact-id="' + boundIds[0] + '"]')!,
    );
    checkRangeSource(
      container.querySelector('[role="dialog"]')!,
      input,
      withName,
    );
  }
  it.each([false, true])(
    'T10 follows the striped range to its own source in ' +
      language +
      ' with Arabic name %s',
    openRangeSource,
  );
  it.each(['b', 'e', 'k', 'd'])(
    'T9 ' + language + ' answers for district %s',
    async (letter) => {
      const view = await show();
      const button = view.container.querySelector(
        '[data-not-ranked="' + outlineId(letter) + '"]',
      );
      expect(button).not.toBeNull();
      fireEvent.click(button!);
      const panel = view.container.querySelector(
        '[data-part="not-ranked-panel"]',
      )!;
      const index = ['b', 'e', 'k', 'd'].indexOf(letter);
      expect(panel.textContent).toContain(messages[language][index]);
      expect(panel.textContent).toContain(keyNames[language][index]);
      expect(panel.textContent).not.toContain(
        text(language, 'layers.not_ranked.no_single_price_here'),
      );
      expect(panel.textContent).toContain(homes);
      expect(
        panel.querySelector('[data-kind="calendar_year"]')?.textContent,
      ).toContain('2025');
      if (letter === 'b') {
        checkPair(panel);
        expect(panel.querySelectorAll('[data-size="large"]')).toHaveLength(2);
        for (const chip of panel.querySelectorAll('[data-fact-id]')) {
          fireEvent.click(chip);
          expect(view.chain).toHaveBeenLastCalledWith(
            chip.getAttribute('data-fact-id'),
          );
        }
      } else {
        expect(panel.querySelector('.chip-figure')).toBeNull();
        expect(panel.querySelectorAll('button[data-use]')).toHaveLength(
          letter === 'e' ? 1 : 0,
        );
      }
    },
  );
  it(
    'T9 ' + language + ' lists a range as an alternative and opens it',
    async () => {
      const view = await show();
      const click = (s: string) => {
        const el = view.container.querySelector(s);
        expect(el).not.toBeNull();
        fireEvent.click(el!);
      };
      click('[data-use="' + shops + '"]');
      click('[data-not-ranked="' + outlineId('l') + '"]');
      click('[data-part="not-ranked-panel"] [data-use="' + homes + '"]');
      const panel = view.container.querySelector(
        '[data-part="not-ranked-panel"]',
      );
      expect(panel?.getAttribute('data-zone')).toBe(outlineId('l'));
      expect(panel?.textContent).toContain(messages[language][0]);
    },
  );
  it(
    'T9 ' +
      language +
      ' keeps each case outside the scale and gives both pairs in the table',
    async () => {
      const view = await show();
      const plate = view.plate();
      expect(plate).not.toBeNull();
      const labels = [...plate!.querySelectorAll('[data-excluded]')];
      expect(labels.map((c) => c.textContent)).toEqual(keyNames[language]);
      expect(plate!.querySelector('[data-class] [data-excluded]')).toBeNull();
      fireEvent.click(plate!.querySelector('[data-action="show-as-table"]')!);
      const table = plate!.querySelector('table')!;
      const row = (key: string) =>
        [...table.querySelectorAll('tr')].find((r) =>
          r.textContent.includes('INVENTED-district-' + key),
        )!;
      checkPair(row('b'));
      expect(
        [...row('c').querySelectorAll('.chip-figure')].map(
          (c) => c.textContent,
        ),
      ).toEqual(['812.75' + metre, '990' + metre]);
      for (const [i, letter] of ['b', 'e', 'k', 'd'].entries())
        expect(row(letter).textContent).toContain(keyNames[language][i]);
      expect(row('e').textContent).toContain(shops);
    },
  );
}

it('T9 reports an omitted classless use once', () => {
  const { layerPayload, registry } = rangeScene();
  const { container } = render(
    <PublicLayers
      payload={layerPayload}
      registry={registry}
      language="en"
      onOpenChain={() => {}}
    />,
  );
  expect(
    container.textContent?.split(
      'This use has ranges only. There is no colour scale.',
    ),
  ).toHaveLength(2);
});
