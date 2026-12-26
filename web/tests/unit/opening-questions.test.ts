import { expect, it } from 'vitest';
import list from '../../src/journeys/map-questions.generated.json';
import { groups } from '../../src/journeys/opening/groups';
import {
  destination,
  examples,
  hasDestination,
  openingWords,
} from '../../src/journeys/opening/routes';
import { matchQuestion } from '../../src/journeys/question-match';

const topics = new Map<string, readonly string[]>(groups);
const rows = new Map(list.questions.map((row) => [row.question_key, row]));

it('offers no question at the opening without an answer today', () => {
  const offered = [
    ...examples,
    ...list.openings.map((row) => row.question_key),
  ];
  expect(list.openings.length).toBeGreaterThan(0);
  for (const key of offered) {
    expect(hasDestination(key), key).toBe(true);
    const end = destination(key);
    if (key === 'hotel_season') {
      expect(end).toEqual({ kind: 'tool', read: 'tool:hotel_sheet' });
      expect(rows.get(key)?.read).toBe('tool:hotel_sheet');
    } else
      expect(end.kind === 'layer' && 'layer:' + end.layer, key).toBe(
        rows.get(key)?.read,
      );
  }
});

it.each(examples)(
  'offers the displayed example again in either language for %s',
  (key) => {
    for (const lang of ['en', 'ar'] as const) {
      const printed = openingWords(key, lang);
      expect(matchQuestion(printed).keys, printed).toEqual([key]);
    }
  },
);

it.each(list.openings)(
  'finds the question of $group again when its words are typed',
  (row) => {
    expect(topics.get('opening.' + row.group)).toContain(row.question_key);
    for (const typed of [row.text_en, row.text_ar])
      expect(matchQuestion(typed).keys, typed).toEqual([row.question_key]);
  },
);

it('finds every question again when its own words are typed', () => {
  for (const row of list.questions)
    for (const typed of [row.text_en, row.text_ar])
      expect(matchQuestion(typed).keys, typed).toEqual([row.question_key]);
});
