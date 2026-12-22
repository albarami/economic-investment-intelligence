// @vitest-environment jsdom
import { cleanup } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { creditedContextInput } from '../fixtures/public-context';
import { card, reference } from './context-card';

afterEach(cleanup);

it('F08 binds publishers, geography and population year just below the title', () => {
  const input = creditedContextInput();
  input.facts[2]!.fact.period = '2021';
  for (const language of ['en', 'ar'] as const) {
    for (const [index, { fact }] of input.facts.entries()) {
      const root = card(input, index, language);
      const caption = root.querySelector('h2 + .context-caption');
      expect(caption, fact.label_en).not.toBeNull();
      for (const id of input.lineages[index]!.sourceIds) {
        const source = input.sources.find((row) => row.sourceId === id)!;
        reference(caption!, id, 'published_text', source.publisher, language);
      }
      const place = language === 'ar' ? 'المكان المحدد' : 'Selected venue';
      const area = language === 'ar' ? 'المنطقة المحددة' : 'Selected area';
      reference(
        caption!,
        fact.fact_id,
        'published_text',
        index === 1 ? place : area,
        language,
      );
      if (index === 2)
        reference(
          caption!,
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
