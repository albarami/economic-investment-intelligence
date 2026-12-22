// @vitest-environment jsdom
import { cleanup } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { creditedContextInput } from '../fixtures/public-context';
import { card, reference } from './context-card';

afterEach(cleanup);

it('F08 binds publishers, geography and population year after the titled answer', () => {
  const input = creditedContextInput();
  input.facts[2]!.fact.period = '2021';
  for (const language of ['en', 'ar'] as const) {
    for (const [index, { fact }] of input.facts.entries()) {
      const root = card(input, index, language);
      const header = root.querySelector('article > header')!;
      expect(header.querySelector('h2')).not.toBeNull();
      const answer = header.nextElementSibling!;
      expect(answer.getAttribute('data-context-level')).toBe('answer');
      const caption = answer.nextElementSibling!;
      expect(caption.className, fact.label_en).toBe('context-caption');
      for (const id of input.lineages[index]!.sourceIds) {
        const source = input.sources.find((row) => row.sourceId === id)!;
        reference(caption, id, 'published_text', source.publisher, language);
      }
      const place = language === 'ar' ? 'المكان المحدد' : 'Selected venue';
      const area = language === 'ar' ? 'المنطقة المحددة' : 'Selected area';
      const geography = caption.querySelector('bdi[data-geography]')!;
      expect(geography.getAttribute('data-record')).toBe(fact.fact_id);
      expect(geography.getAttribute('data-geography')).toBe(
        fact.geography.kind,
      );
      expect(geography.textContent).toBe(index === 1 ? place : area);
      if (index === 2)
        reference(
          caption,
          fact.fact_id,
          'calendar_year',
          fact.period,
          language,
        );
      expect(root.querySelectorAll('[data-kind="calendar_year"]')).toHaveLength(
        index === 2 ? 1 : 0,
      );
      if (index === 0)
        reference(
          root.querySelector('[data-context-level="answer"]')!,
          fact.fact_id,
          'calendar_month',
          fact.period,
          language,
        );
    }
    const missing = creditedContextInput();
    missing.sources[0]!.termsWords = '';
    expect(
      card(missing, 0, language).querySelector('.context-caption'),
    ).toBeNull();
  }
});
