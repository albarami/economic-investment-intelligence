// @vitest-environment jsdom
/** A public grid split renders its source and its year through the Fact chip. */
import { cleanup, fireEvent, render, within } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';

import { fragmentField } from '../../src/brief/catalogue';
import { PublicContextCard } from '../../src/cards/PublicContextCard';
import { formatFactValue } from '../../src/facts/formatters';
import { createRegistry } from '../../src/facts/registry';
import type { Language } from '../../src/i18n';
import { contextInput, contextPayloads } from '../fixtures/public-context';

afterEach(cleanup);

function words(key: string, language: Language): string {
  return (
    fragmentField(key, language === 'ar' ? 'template_ar' : 'template_en') ?? ''
  );
}

function chipText(
  value: string,
  kind: 'calendar_year' | 'calendar_date',
  language: Language,
): string {
  const formatted = formatFactValue(value, kind, language, 'reference');
  expect(formatted.ok).toBe(true);
  if (!formatted.ok) throw new Error('invented calendar value');
  return formatted.text;
}

function openEvidence(root: HTMLElement, language: Language): HTMLElement {
  const control = within(root).getByRole('button', {
    name: words('context_level_evidence', language),
  });
  fireEvent.click(control);
  const region = document.getElementById(
    control.getAttribute('aria-controls') ?? '',
  );
  expect(region).not.toBeNull();
  expect(control.getAttribute('aria-expanded')).toBe('true');
  return region!;
}

for (const language of ['en', 'ar'] as const) {
  it(`shows the grid split source and year in ${language}`, () => {
    const input = contextInput();
    const binding = input.facts[2];
    const payload = contextPayloads[2];
    const source = input.sources[0];
    if (!binding || !source || payload?.family !== 'population_age_sex') {
      throw new Error('grid fixture');
    }
    const view = render(
      <PublicContextCard
        payload={payload}
        registry={createRegistry(input)}
        language={language}
        onOpen={() => undefined}
      />,
    );
    const year = view.container.querySelector('[data-kind="calendar_year"]');
    expect(year?.textContent).toBe(
      chipText(binding.fact.period, 'calendar_year', language),
    );
    expect(year?.getAttribute('data-record')).toBe(payload.factId);
    expect(view.container.textContent).toContain(
      words('context_female', language),
    );
    const evidence = openEvidence(view.container, language);
    const credit = evidence.querySelector('[data-component="source_credit"]');
    expect(credit?.textContent).toContain(source.publisher);
    const retrieved = chipText(source.retrievalDate, 'calendar_date', language);
    const dateChip = [
      ...evidence.querySelectorAll('[data-kind="calendar_date"]'),
    ].find((node) => node.textContent === retrieved);
    expect(dateChip).toBeTruthy();
    const bare = evidence.cloneNode(true) as HTMLElement;
    bare.querySelectorAll('[data-fact-chip]').forEach((node) => node.remove());
    expect(bare.textContent).not.toMatch(/\p{N}/u);
  });
}
