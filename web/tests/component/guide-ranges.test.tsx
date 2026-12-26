// @vitest-environment jsdom
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { AnswerShell } from '../../src/shell/AnswerShell';
import { chooseUse, resetUseChoice } from '../../src/stage/layers/land-use';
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
  async function show() {
    const view = await mountedStage(language);
    chooseUse(homes);
    const { layerPayload, registry } = rangeScene();
    await view.change({ layerPayload, registry });
    return view;
  }
  it.each(['b', 'e', 'k', 'd'])(
    'T9 ' + language + ' answers for district %s',
    async (letter) => {
      const view = await show();
      const button = view.container.querySelector(
        '[data-not-ranked="' + district(letter) + '"]',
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
      click('[data-not-ranked="' + district('l') + '"]');
      click('[data-part="not-ranked-panel"] [data-use="' + homes + '"]');
      const panel = view.container.querySelector(
        '[data-part="not-ranked-panel"]',
      );
      expect(panel?.getAttribute('data-zone')).toBe(district('l'));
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
