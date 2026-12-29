// @vitest-environment jsdom
import { cleanup, render, fireEvent } from '@testing-library/react';
import { it, expect, vi, afterEach } from 'vitest';
import { GuidePair } from '../../src/atlas/GuidePair';
import { chooseUse, resetUseChoice } from '../../src/stage/layers/land-use';
import { routeRegistry } from '../fixtures/public-route-registry';
import type { Fact } from '../../src/facts/types';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { plain } from '../fixtures/layers';
import { homes, shops } from '../fixtures/guide-ranges';
import land from '../fixtures/land-price-layer.json';

const guide = land as unknown as { facts: Fact[]; payload: LayerPayload };
afterEach(() => {
  cleanup();
  resetUseChoice();
});
function renderPair(lang: 'en' | 'ar' = 'en', payload = guide.payload) {
  const open = vi.fn();
  const { container } = render(
    <GuidePair
      payload={payload}
      language={lang}
      registry={routeRegistry(guide)}
      onOpen={open}
    />,
  );
  const find = (selector: string) =>
    container.querySelector<HTMLElement>(selector);
  return { find, open };
}
it.each(['en', 'ar'] as const)(
  'compares only chosen guide prices under the same use and opens both sources (%s)',
  (lang) => {
    chooseUse('CommercialPrices');
    const { find, open } = renderPair(lang);
    expect(find('[data-guide-unavailable]')).not.toBeNull();
    expect(find('[data-fact-chip="value"]')).toBeNull();
    fireEvent.click(find('[data-guide-use="invented_commercial"]')!);
    expect(find('[data-guide-unavailable]')).toBeNull();
    const [a, b] = guide.payload.layers[0]!.features.filter(
      (f) => f.class_group === 'invented_commercial',
    );
    const select = (slot: string, id: string) =>
      fireEvent.click(
        find(
          '[data-guide-slot="' + slot + '"] [data-district-id="' + id + '"]',
        )!,
      );
    select('first', a!.feature_id);
    expect(
      find(
        '[data-guide-slot=second] [data-district-id="' + a!.feature_id + '"]',
      ),
    ).toBeNull();
    select('second', b!.feature_id);
    for (const [name, feature] of [
      ['first', a!],
      ['second', b!],
    ] as const) {
      const chip = find(
        '[data-guide-slot="' + name + '"] [data-fact-chip="value"]',
      )!;
      fireEvent.click(chip);
      expect(open).toHaveBeenLastCalledWith(feature.fact_id);
    }
    fireEvent.click(find('[data-guide-use="invented_residential"]')!);
    expect(find('[data-guide-slot] [data-fact-chip="value"]')).toBeNull();
  },
);
it.each(['ar', 'en'] as const)(
  'land district names in both lists and selections (%s)',
  (language) => {
    const payload = structuredClone(guide.payload);
    const layer = payload.layers[0]!;
    const single = layer.features.find((row) => row.class_group === homes)!;
    const gap = layer.not_ranked![0]!;
    const names = [
      [single, 'حي مخترع ألف', 'INVENTED-district-a'],
      [gap, 'حي مخترع باء', 'INVENTED-district-b'],
    ] as const;
    for (const [row, arabic] of names) row.name_ar = [plain(arabic)];
    chooseUse(homes);
    const { find } = renderPair(language, payload);
    const mark =
      language === 'ar' ? '[lang="ar"][dir="rtl"]' : '[lang="en"][dir="ltr"]';
    const slots = ['[data-guide-slot=first]', '[data-guide-slot=second]'];
    for (const slot of slots) {
      for (const [row, arabic, english] of names) {
        const button = slot + ' [data-district-id="' + row.feature_id + '"]';
        const shown = language === 'ar' ? arabic : english;
        expect(find(button)?.textContent).toBe(shown);
        expect(find(button + ' ' + mark)?.textContent).toBe(shown);
      }
    }
    names.forEach(([row, arabic, english], index) => {
      const slot = slots[index]!;
      fireEvent.click(
        find(slot + ' [data-district-id="' + row.feature_id + '"]')!,
      );
      expect(find(slot + ' summary ' + mark)?.textContent).toBe(
        language === 'ar' ? arabic : english,
      );
    });
  },
);

it('land districts with the same Arabic name keep separate prices', () => {
  const payload = structuredClone(guide.payload);
  const pair = payload.layers[0]!.features.filter(
    (f) => f.class_group === shops,
  ).slice(0, 2);
  const same = 'حي مخترع مشترك';
  for (const row of pair) row.name_ar = [plain(same)];
  chooseUse(shops);
  const { find, open } = renderPair('ar', payload);
  expect(pair).toHaveLength(2);
  expect(pair[0]!.fact_id).not.toBe(pair[1]!.fact_id);
  pair.forEach((feature, index) => {
    const slot =
      index === 0 ? '[data-guide-slot=first]' : '[data-guide-slot=second]';
    const button = find(
      slot + ' [data-district-id="' + feature.feature_id + '"]',
    );
    expect(button?.textContent).toBe(same);
    fireEvent.click(button!);
    expect(find(slot + ' summary')?.textContent).toBe(same);
    const chip = find(slot + ' [data-fact-chip="value"]');
    expect(chip?.getAttribute('data-fact-id')).toBe(feature.fact_id);
    expect(chip?.querySelector('.chip-figure')?.textContent).toBe(
      ['11', '22'][index] + 'ريال قطري لكل متر مربع',
    );
    fireEvent.click(chip!);
    expect(open).toHaveBeenLastCalledWith(feature.fact_id);
  });
});

it('withholds the comparison on a refused layer', () => {
  const payload = structuredClone(guide.payload);
  payload.layers[0]!.features[0]!.fact_id = 'SYN-missing';
  expect(
    renderPair('en', payload).find('[data-guide-refusal]')?.textContent,
  ).toBe('Guide prices could not be verified.');
});
