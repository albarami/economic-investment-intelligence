// @vitest-environment jsdom
import { cleanup, render, fireEvent } from '@testing-library/react';
import { it, expect, vi, afterEach } from 'vitest';
import { GuidePair } from '../../src/atlas/GuidePair';
import { chooseUse, resetUseChoice } from '../../src/stage/layers/land-use';
import { routeRegistry } from '../fixtures/public-route-registry';
import type { Fact } from '../../src/facts/types';
import type { LayerPayload } from '../../src/stage/layers/payload';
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
it('withholds the comparison on a refused layer', () => {
  const payload = structuredClone(guide.payload);
  payload.layers[0]!.features[0]!.fact_id = 'SYN-missing';
  expect(
    renderPair('en', payload).find('[data-guide-refusal]')?.textContent,
  ).toBe('Guide prices could not be verified.');
});
