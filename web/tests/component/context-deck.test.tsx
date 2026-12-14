// @vitest-environment jsdom
import { cleanup, fireEvent, render, within } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { ContextCards } from '../../src/journeys/ContextCards';
import { createRegistry } from '../../src/facts/registry';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import { factId } from '../fixtures/facts';

afterEach(cleanup);
for (const language of ['en', 'ar'] as const) {
  it(`a withheld selected observation keeps its reason and lock, never its hidden value (${language})`, () => {
    const input = contextInput();
    input.facts[0]!.fact.provenance = 'suppressed';
    input.facts[0]!.fact.value = 987;
    const view = render(
      <ContextCards
        cards={contextPayloads}
        registry={createRegistry(input)}
        language={language}
        onOpen={() => undefined}
      />,
    );
    const card = view.container.querySelector(
      '[data-context-family="night_lights"]',
    )!;
    expect(card.querySelector('[data-mark="withheld"]')).not.toBeNull();
    expect(card.querySelector('.context-withheld p')?.textContent).toBeTruthy();
    expect(card.textContent).not.toMatch(/987|(?<![0-9])0(?![0-9])/);
    expect(card.querySelector('[data-fact-chip="value"] .chip-num')).toBeNull();
    expect(card.querySelector('[data-fact-chip="value"]')).toBeNull();
    expect(
      card.querySelector(
        '.context-withheld .chip-withheld [data-shape="lock"]',
      ),
    ).not.toBeNull();
  });
}

it('selection and a language flip preserve the same returned observation identity', () => {
  const input = contextInput();
  const original = input.facts[2]!;
  input.facts.push({
    ...original,
    fact: { ...original.fact, fact_id: factId(3), value: 35 },
  });
  const registry = createRegistry(input);
  const existing = contextPayloads[2]!;
  if (existing.state !== 'ready' || existing.family !== 'population_age_sex')
    throw new Error('ready fixture');
  const cards = [existing, { ...existing, factId: factId(3) }];
  const view = render(
    <ContextCards
      cards={cards}
      registry={registry}
      language="en"
      onOpen={() => undefined}
    />,
  );
  const details = view.container.querySelector('details')!;
  fireEvent.click(within(details).getByText('Population by age and sex'));
  details.open = true;
  fireEvent.click(
    view.container.querySelector(`[data-observation="${factId(3)}"]`)!,
  );
  expect(
    view.container
      .querySelector('article [data-fact-chip="value"]')
      ?.getAttribute('data-fact-id'),
  ).toBe(factId(3));
  view.rerender(
    <ContextCards
      cards={cards}
      registry={registry}
      language="ar"
      onOpen={() => undefined}
    />,
  );
  expect(
    view.container
      .querySelector('article [data-fact-chip="value"]')
      ?.getAttribute('data-fact-id'),
  ).toBe(factId(3));
  const selected = registry.resolve(factId(3));
  if (selected.status !== 'ready') throw new Error('chain fixture');
  expect(selected.binding).toBe(input.facts[3]);
});
