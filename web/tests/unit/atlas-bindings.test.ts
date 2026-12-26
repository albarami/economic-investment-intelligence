import { expect, it } from 'vitest';
import list from '../../src/journeys/map-questions.generated.json';
import { groups } from '../../src/journeys/opening/groups';
import { destination } from '../../src/journeys/opening/routes';

type Binding = { state: 'filled' | 'later'; read: string; next: string | null };
const parts = import.meta.glob<{ bindings: Record<string, Binding> }>(
  '../../src/atlas/bindings.ts',
  { eager: true },
);
const table = parts['../../src/atlas/bindings.ts']?.bindings;

it('gives every topic a real destination for each question', () => {
  for (const [topic, questions] of groups)
    for (const key of questions) {
      const part = table?.[key];
      expect(part, topic + ' ' + key).toBeDefined();
      const row = list.questions.find((q) => q.question_key === key)!;
      const end = destination(key);
      if (end.kind === 'layer') {
        expect(part).toEqual({ state: 'filled', read: row.read, next: null });
        expect(row.read).toBe('layer:' + end.layer);
      } else if (part?.state === 'later') {
        expect(part.next).toBe(end.next);
        expect(table?.[end.next]?.state).toBe('filled');
        expect(end.words.sentence_en.trim()).not.toEqual('');
        expect(end.words.sentence_ar.trim()).not.toEqual('');
      } else {
        expect(part?.read).toBeTruthy();
      }
    }
});
it('binds point and second-place evidence to the point reader, separately from comparing districts', () => {
  for (const key of ['point', 'second_site'])
    expect(table?.[key]).toEqual({
      state: 'filled',
      read: 'point_context',
      next: null,
    });
});
