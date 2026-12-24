// @vitest-environment jsdom
import { cleanup, fireEvent } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { formatFactValue } from '../../src/facts/formatters';
import { hashId, makeSource } from '../fixtures/facts';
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
      // One chip for each different publisher, with its first source's record.
      const asked = new Set<string>();
      for (const id of input.lineages[index]!.sourceIds) {
        const source = input.sources.find((row) => row.sourceId === id)!;
        if (asked.has(source.publisher)) continue;
        asked.add(source.publisher);
        reference(caption, id, 'published_text', source.publisher, language);
      }
      expect(asked.size).toBe(input.lineages[index]!.sourceIds.length);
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

/** The night-lights card with one source for each of three months of one
 * publisher, and one source of another publisher between them. */
function monthlyInput(publishers: readonly string[]) {
  const input = creditedContextInput();
  const first = input.sources.find(
    (row) => row.sourceId === 'ntl_blackmarble/fixture-night',
  )!;
  const months = publishers.map((publisher, index) =>
    makeSource({
      ...first,
      sourceId: `ntl_blackmarble/fixture-month-${index}`,
      publisher,
      datasetOrPage: `Monthly radiance, sheet ${index}`,
      retrievalDate: `2024-0${index + 4}-1${index}`,
      sha256: hashId(index + 5),
    }),
  );
  input.lineages[0]!.sourceIds = months.map((row) => row.sourceId);
  return {
    input: { ...input, sources: [...input.sources, ...months] },
    months,
  };
}

function chipTexts(root: Element) {
  return [...root.querySelectorAll('[data-fact-chip="reference"]')].map(
    (chip) => [chip.getAttribute('data-record'), chip.textContent],
  );
}

it('names each publisher once under the answer and keeps every source at the foot and in the opened chain', () => {
  const { input, months } = monthlyInput([
    'Night Desk 2',
    'Atlas Desk 7',
    'Night Desk 2',
    'Night Desk 2',
  ]);
  for (const language of ['en', 'ar'] as const) {
    const root = card(input, 0, language);
    // The line under the answer: each different name once, in source order,
    // as a published text with the record of the first source that has it.
    const line = root.querySelector('article > .context-caption')!;
    expect(chipTexts(line), language).toEqual([
      [months[0]!.sourceId, 'Night Desk 2'],
      [months[1]!.sourceId, 'Atlas Desk 7'],
    ]);
    expect(
      [...line.querySelectorAll('[data-fact-chip="reference"]')].map((chip) =>
        chip.getAttribute('data-kind'),
      ),
      language,
    ).toEqual(['published_text', 'published_text']);
    // The foot of the card: every source with its dataset and retrieval date.
    const foot = [...root.querySelectorAll('footer > p.context-caption')];
    expect(foot.map(chipTexts), language).toEqual(
      months.map((source) => {
        const date = formatFactValue(
          source.retrievalDate,
          'calendar_date',
          language,
          'reference',
        );
        return [
          [source.sourceId, source.publisher],
          [source.sourceId, source.datasetOrPage],
          [source.sourceId, date.ok ? date.text : null],
        ];
      }),
    );
    // The opened chain: every source again, with the same dataset and date.
    fireEvent.click(
      root.querySelector('[data-context-level="evidence"] > button')!,
    );
    const chain = [
      ...root.querySelectorAll('.context-chain [data-context-source]'),
    ];
    expect(
      chain.map((entry) => entry.getAttribute('data-context-source')),
      language,
    ).toEqual(months.map((source) => source.sourceId));
    for (const [index, source] of months.entries()) {
      reference(
        chain[index]!,
        source.sourceId,
        'published_text',
        source.datasetOrPage,
        language,
      );
      reference(
        chain[index]!,
        source.sourceId,
        'calendar_date',
        source.retrievalDate,
        language,
      );
    }
    cleanup();
  }
});

it('keeps two publisher names that differ in one character as two names', () => {
  const names = [
    'Night Desk 2',
    'Night desk 2',
    'Night Desk 3',
    'Night Desk 2',
  ];
  const { input, months } = monthlyInput(names);
  for (const language of ['en', 'ar'] as const) {
    const line = card(input, 0, language).querySelector(
      'article > .context-caption',
    )!;
    expect(chipTexts(line), language).toEqual(
      months.slice(0, 3).map((source) => [source.sourceId, source.publisher]),
    );
    cleanup();
  }
});

it('still withholds the line when one of several sources has no usable credit', () => {
  const { input, months } = monthlyInput([
    'Night Desk 2',
    'Atlas Desk 7',
    'Night Desk 2',
    'Night Desk 2',
  ]);
  input.sources.find(
    (row) => row.sourceId === months[2]!.sourceId,
  )!.termsWords = '';
  for (const language of ['en', 'ar'] as const) {
    const root = card(input, 0, language);
    expect(root.querySelector('.context-caption'), language).toBeNull();
    expect(root.querySelector('footer'), language).toBeNull();
    expect(root.querySelector('[data-fact-chip="value"]'), language).toBeNull();
    cleanup();
  }
});

// jsdom lays nothing out, so the two widths of the chip are invented here;
// the browser cases of the opening audit measure the drawn figure.
it('marks the card whose figure is wider than its chip, and takes the mark off again', async () => {
  for (const language of ['en', 'ar'] as const) {
    const root = card(creditedContextInput(), 0, language);
    const article = root.querySelector('article.public-context-card')!;
    const chip = article.querySelector(
      '[data-context-level="answer"] [data-fact-chip="value"]',
    )!;
    expect(article.hasAttribute('data-fit'), language).toBe(false);
    let room = 100;
    Object.defineProperty(chip, 'scrollWidth', { get: () => 120 });
    Object.defineProperty(chip, 'clientWidth', { get: () => room });
    // A change of the card's text is measured before the next paint.
    chip.querySelector('.chip-num')!.firstChild!.textContent = 'INVENTED';
    await Promise.resolve();
    expect(article.getAttribute('data-fit'), language).toBe('tight');
    // A change of the window: the same figure now has room.
    room = 120;
    window.dispatchEvent(new Event('resize'));
    expect(article.hasAttribute('data-fit'), language).toBe(false);
    room = 119;
    window.dispatchEvent(new Event('resize'));
    expect(article.getAttribute('data-fit'), language).toBe('tight');
    cleanup();
    // A card that left the page is measured no more.
    room = 120;
    window.dispatchEvent(new Event('resize'));
    expect(article.getAttribute('data-fit'), language).toBe('tight');
  }
});
