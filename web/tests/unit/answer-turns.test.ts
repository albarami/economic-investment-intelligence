import { afterEach, describe, expect, it } from 'vitest';
import {
  inventedAsked,
  inventedSubject,
  loadTurns,
  modelAsk,
  modelBack,
  pick,
  seeded,
  WALK_KINDS,
  WALK_VALUES,
  withoutValue,
  withValue,
  type Model,
} from '../support/answer-page';

afterEach(async () => {
  (await loadTurns()).startOver();
});

describe('the turns of the answer page', () => {
  it('holds one question after the other and gives the former one back', async () => {
    const turns = await loadTurns();
    const first = { key: 'people_by_hour', values: { when: 'evening' } };
    const second = { key: 'land_prices', values: { municipality: 'doha' } };
    turns.ask(first);
    expect(turns.getTurns().present?.asked).toEqual(first);
    turns.ask(second);
    expect(turns.getTurns().present?.asked).toEqual(second);
    expect(turns.getTurns().past.map((turn) => turn.asked)).toEqual([first]);
    turns.back();
    expect(turns.getTurns().present?.asked).toEqual(first);
    expect(turns.getTurns().past).toEqual([]);
    turns.back();
    expect(turns.getTurns().present).toBeNull();
  });

  it('T5 drops a reply of a former turn, whatever the order of arrival', async () => {
    const turns = await loadTurns();
    turns.ask({ key: 'people_by_hour', values: {} });
    const former = turns.getTurns().present?.id ?? -1;
    turns.ask({ key: 'land_prices', values: {} });
    const present = turns.getTurns().present?.id ?? -2;
    expect(present).not.toBe(former);
    // The reply of the present turn arrives first, the former one after it.
    turns.setSubject(present, inventedSubject(['now']));
    turns.setSubject(former, inventedSubject(['late']));
    turns.setPicked(former, 'late');
    turns.askFrom(former, { key: 'sale_prices', values: {} });
    const shown = turns.getTurns().present;
    expect(shown?.asked.key).toBe('land_prices');
    expect(shown?.subject?.listed.map((point) => point.id)).toEqual(['now']);
    expect(shown?.picked).toBeNull();
  });

  it('gives a new turn no subject and no chosen row of the former one', async () => {
    const turns = await loadTurns();
    turns.ask({ key: 'people_by_hour', values: {} });
    const former = turns.getTurns().present?.id ?? -1;
    turns.setSubject(former, inventedSubject(['a', 'b']));
    turns.setPicked(former, 'a');
    expect(turns.getTurns().present?.picked).toBe('a');
    turns.setPicked(former, 'a');
    expect(turns.getTurns().present?.presses).toBe(2);
    turns.ask({ key: 'land_prices', values: {} });
    expect(turns.getTurns().present?.subject).toBeNull();
    expect(turns.getTurns().present?.picked).toBeNull();
    turns.back();
    expect(
      turns.getTurns().present?.subject?.listed.map((point) => point.id),
    ).toEqual(['a', 'b']);
    expect(turns.getTurns().present?.picked).toBe('a');
  });

  it.each([11, 2026, 12261])(
    'T11 equals a simple model of the history on a walk with seed %i',
    async (seed) => {
      const turns = await loadTurns();
      const random = seeded(seed);
      let model: Model = { past: [], present: null };
      let asked = 0;
      for (let step = 0; step < 400; step += 1) {
        const roll = random();
        const present = model.present;
        if (roll < 0.3 || !present) {
          const next = inventedAsked(random);
          turns.ask(next);
          model = modelAsk(model, next);
          asked += 1;
        } else if (roll < 0.5) {
          const kind = pick(random, WALK_KINDS);
          const next = withValue(
            present,
            kind,
            pick(random, WALK_VALUES[kind]),
          );
          turns.askFrom(turns.getTurns().present?.id ?? -1, next);
          model = modelAsk(model, next);
        } else if (roll < 0.65) {
          const kind = pick(random, WALK_KINDS);
          const next = withoutValue(present, kind);
          turns.askFrom(turns.getTurns().present?.id ?? -1, next);
          model = modelAsk(model, next);
        } else if (roll < 0.95) {
          turns.back();
          model = modelBack(model);
        } else {
          turns.startOver();
          model = { past: [], present: null };
        }
        const held = turns.getTurns();
        expect(held.present?.asked ?? null).toEqual(model.present);
        expect(held.past.map((turn) => turn.asked)).toEqual(model.past);
      }
      expect(asked).toBeGreaterThan(20);
    },
  );
});
