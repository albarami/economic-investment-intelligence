/**
 * The reader's judgement of a feature's Arabic name. Every name is invented.
 * The recorded responses carry no `name_ar`: they are an older server's payload.
 */
import { describe, expect, it } from 'vitest';

import responses from '../fixtures/public-layer-responses.json';
import { plain } from '../fixtures/layers';
import { acceptPayload } from '../../src/stage/layers/refuse';
import type { LayerPayload } from '../../src/stage/layers/payload';

const KEYS = ['health_centres', 'rail_plan'] as const;
type Key = (typeof KEYS)[number];
const ARABIC: Record<Key, string> = {
  health_centres: 'مركز مخترع',
  rail_plan: 'محطة مخترعة',
};

function recorded(key: Key): LayerPayload {
  return structuredClone(responses[key].payload) as unknown as LayerPayload;
}

/** One input changes: the Arabic name of the first feature. */
function named(key: Key, name: unknown): LayerPayload {
  const payload = recorded(key);
  const feature = payload.layers[0]!.features[0] as unknown as Record<
    string,
    unknown
  >;
  feature.name_ar = name;
  return payload;
}

/** A wrong shape must be refused, never thrown. */
function judged(payload: LayerPayload) {
  let result: ReturnType<typeof acceptPayload> | undefined;
  expect(() => {
    result = acceptPayload(payload);
  }).not.toThrow();
  return result!;
}

function reference(value: string, extra: Record<string, unknown> = {}) {
  return {
    kind: 'reference',
    referenceKind: 'published_text',
    value,
    recordId: 'fea-invented',
    ...extra,
  };
}

const DIGITS = {
  western: 'مركز مخترع 7',
  'arabic-indic': 'مركز مخترع ٧',
  persian: 'مركز مخترع ۷',
};

const NOT_A_LIST: Record<string, unknown> = {
  null: null,
  'a string': 'مركز مخترع',
  'a number': 7,
  'a boolean': true,
  'one segment without its list': { kind: 'plain', text: 'مركز مخترع' },
};

const BROKEN_SEGMENT: Record<string, unknown> = {
  null: null,
  'a bare string': 'مركز مخترع',
  'no kind': { text: 'مركز مخترع' },
  'an unknown kind': { kind: 'label', text: 'مركز مخترع' },
  'a plain segment without text': { kind: 'plain' },
  'a plain segment whose text is not a string': { kind: 'plain', text: 7 },
  'a plain segment with one more key': {
    kind: 'plain',
    text: 'مركز مخترع',
    lang: 'ar',
  },
  'a reference without a record': {
    kind: 'reference',
    referenceKind: 'published_text',
    value: DIGITS.western,
  },
  'a reference without a value': {
    kind: 'reference',
    referenceKind: 'published_text',
    recordId: 'fea-invented',
  },
  'a reference of an unknown kind': reference(DIGITS.western, {
    referenceKind: 'name',
  }),
  'a reference with one more key': reference(DIGITS.western, { text: 'x' }),
};

for (const key of KEYS) {
  describe(`the Arabic name of a ${key} feature`, () => {
    it('is accepted as a plain segment and reaches the drawn feature', () => {
      const name = [plain(ARABIC[key])];
      const result = judged(named(key, name));
      expect(result).toMatchObject({ ok: true });
      if (!result.ok) return;
      expect(result.draw.layers[0]!.features[0]).toMatchObject({
        name_ar: name,
      });
    });

    it('is accepted as a reference when the published name holds a digit', () => {
      const name = [reference(DIGITS.western)];
      const result = judged(named(key, name));
      expect(result).toMatchObject({ ok: true });
      if (!result.ok) return;
      expect(result.draw.layers[0]!.features[0]).toMatchObject({
        name_ar: name,
      });
    });

    it('is not required: an older server sends none', () => {
      const payload = recorded(key);
      expect(payload.layers[0]!.features.length).toBeGreaterThan(0);
      for (const feature of payload.layers[0]!.features)
        expect('name_ar' in feature).toBe(false);
      expect(judged(payload)).toMatchObject({ ok: true });
    });

    for (const [script, value] of Object.entries(DIGITS))
      it(`is refused for a ${script} digit in a plain segment`, () => {
        expect(judged(named(key, [plain(value)]))).toEqual({
          ok: false,
          code: 'numeral_in_plain_segment',
        });
      });

    it('is refused for a digit in a later plain segment', () => {
      expect(judged(named(key, [plain(ARABIC[key]), plain(' ٧')]))).toEqual({
        ok: false,
        code: 'numeral_in_plain_segment',
      });
    });

    for (const [shape, value] of Object.entries(NOT_A_LIST))
      it(`is refused when it is ${shape}, not a list`, () => {
        expect(judged(named(key, value))).toEqual({
          ok: false,
          code: 'not_ranked_invalid',
        });
      });

    it('is refused as an empty list', () => {
      expect(judged(named(key, []))).toEqual({
        ok: false,
        code: 'not_ranked_invalid',
      });
    });

    for (const [shape, segment] of Object.entries(BROKEN_SEGMENT))
      it(`is refused for ${shape} in the list`, () => {
        expect(judged(named(key, [plain(ARABIC[key]), segment]))).toEqual({
          ok: false,
          code: 'not_ranked_invalid',
        });
      });

    for (const text of ['', ' ', '\u00a0\t'])
      it(`is refused for a blank plain segment ${JSON.stringify(text)}`, () => {
        expect(judged(named(key, [plain(text)]))).toEqual({
          ok: false,
          code: 'not_ranked_invalid',
        });
      });

    it('is refused for a reference that is not published text', () => {
      expect(
        judged(
          named(key, [reference('2026', { referenceKind: 'calendar_year' })]),
        ),
      ).toEqual({ ok: false, code: 'not_ranked_invalid' });
    });

    it('is refused for a reference whose value is blank', () => {
      for (const value of ['', ' '])
        expect(judged(named(key, [reference(value)])), value).toEqual({
          ok: false,
          code: 'not_ranked_invalid',
        });
    });

    it('leaves the English name of the same feature to its own rule', () => {
      const payload = named(key, [plain(ARABIC[key])]);
      payload.layers[0]!.features[0]!.name_segments = [plain('INVENTED 7')];
      expect(judged(payload)).toEqual({
        ok: false,
        code: 'numeral_in_plain_segment',
      });
    });
  });
}

describe('any list sent as an Arabic name', () => {
  // A seeded generator, as the other unit tests draw theirs: no package is added.
  const PIECES = {
    whole: [
      plain(ARABIC.health_centres),
      plain(ARABIC.rail_plan),
      plain('INVENTED-Aster'),
      reference(DIGITS.western),
    ],
    digit: Object.values(DIGITS).map((value) => plain(value)),
    broken: [
      ...Object.values(BROKEN_SEGMENT),
      plain(''),
      plain(' \u00a0'),
      reference(' '),
      reference('2026', { referenceKind: 'calendar_year' }),
      // Two faults in one segment: the shape is judged before the digit.
      { kind: 'plain', text: DIGITS.western, lang: 'ar' },
    ],
  } as const;
  const DRAWN = ['whole', 'whole', 'digit', 'broken'] as const;

  it('is refused for its shape first, then for a digit outside a chip, and never thrown', () => {
    let seed = 1223;
    const next = () => {
      seed = (seed * 1103515245 + 12345) % 2147483648;
      return seed / 2147483648;
    };
    const pick = <T>(from: readonly T[]) =>
      from[Math.floor(next() * from.length)]!;
    const seen = { accepted: 0, digit: 0, shape: 0 };
    for (let round = 0; round < 600; round += 1) {
      const kinds = Array.from({ length: 1 + Math.floor(next() * 4) }, () =>
        pick(DRAWN),
      );
      const list = kinds.map((kind) => pick<unknown>(PIECES[kind]));
      const result = judged(named(pick(KEYS), list));
      const told = JSON.stringify(list);
      if (kinds.includes('broken')) {
        expect(result, told).toEqual({ ok: false, code: 'not_ranked_invalid' });
        seen.shape += 1;
      } else if (kinds.includes('digit')) {
        expect(result, told).toEqual({
          ok: false,
          code: 'numeral_in_plain_segment',
        });
        seen.digit += 1;
      } else {
        expect(result, told).toMatchObject({ ok: true });
        seen.accepted += 1;
      }
    }
    // Each outcome was drawn: the loop did not prove one branch alone.
    for (const count of Object.values(seen)) expect(count).toBeGreaterThan(20);
  });
});
