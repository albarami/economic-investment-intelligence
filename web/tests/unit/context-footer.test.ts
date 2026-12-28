// @vitest-environment jsdom
import { cleanup, fireEvent } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { createRegistry } from '../../src/facts/registry';
import { text } from '../../src/i18n';
import { creditedContextInput } from '../fixtures/public-context';
import { card, reference } from './context-card';

afterEach(cleanup);

it('F08 dates every closed footer credit and keeps the full chain behind evidence', () => {
  const input = creditedContextInput();
  input.sources[2]!.retrievalDate = '2025-07-18';
  input.sources[2]!.datasetOrPage =
    'Fixture radiance, credit Desk 2, DOI test/7';
  for (const language of ['en', 'ar'] as const) {
    for (const [index, { sourceIds }] of input.lineages.entries()) {
      const root = card(input, index, language);
      const rows = root.querySelectorAll('article > footer > p');
      expect(rows).toHaveLength(sourceIds.length);
      expect(root.querySelector('[data-context-source]')).toBeNull();
      for (const [position, id] of sourceIds.entries()) {
        const source = input.sources.find((row) => row.sourceId === id)!;
        const row = rows[position]!;
        expect(row.closest('[hidden]')).toBeNull();
        reference(row, id, 'published_text', source.publisher, language);
        reference(row, id, 'published_text', source.datasetOrPage, language);
        expect(row.textContent).toContain(text(language, 'drawer.retrieved'));
        reference(row, id, 'calendar_date', source.retrievalDate, language);
        expect(root.textContent).not.toContain(source.sha256);
      }
      fireEvent.click(
        root.querySelector('[data-context-level="evidence"] > button')!,
      );
      for (const id of sourceIds) {
        const source = input.sources.find((row) => row.sourceId === id)!;
        const chain = createRegistry(input).resolve(
          input.facts[index]!.fact.fact_id,
        );
        expect(
          chain.status === 'ready' &&
            chain.sources.find((row) => row.sourceId === id)?.sha256,
        ).toBe(source.sha256);
        const evidence = root.querySelector(`[data-context-source="${id}"]`)!;
        reference(evidence, id, 'published_text', source.publisher, language);
        expect(evidence.textContent).not.toContain(source.sha256);
      }
    }
    const missing = creditedContextInput();
    missing.sources[0]!.termsWords = '';
    expect(card(missing, 0, language).querySelector('footer')).toBeNull();
  }
});
