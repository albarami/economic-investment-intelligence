import { describe, expect, it } from 'vitest';
import ar from '../../src/i18n/ar.json';
import en from '../../src/i18n/en.json';
import answerAr from '../../src/i18n/parts/answer.ar.json';
import answerEn from '../../src/i18n/parts/answer.en.json';
import guideAr from '../../src/i18n/parts/guide.ar.json';
import guideEn from '../../src/i18n/parts/guide.en.json';
import marketAr from '../../src/i18n/parts/market.ar.json';
import marketEn from '../../src/i18n/parts/market.en.json';
import pickAr from '../../src/i18n/parts/pick.ar.json';
import pickEn from '../../src/i18n/parts/pick.en.json';
import placesAr from '../../src/i18n/parts/places.ar.json';
import placesEn from '../../src/i18n/parts/places.en.json';
import rangeAr from '../../src/i18n/parts/range.ar.json';
import rangeEn from '../../src/i18n/parts/range.en.json';

type Words = Record<string, string>;
type Part = { name: string; en: Words; ar: Words; review: Words };

const PARTS: Part[] = [
  {
    name: 'answer',
    en: answerEn.strings,
    ar: answerAr.strings,
    review: answerAr.review,
  },
  {
    name: 'guide',
    en: guideEn.strings,
    ar: guideAr.strings,
    review: guideAr.review,
  },
  {
    name: 'market',
    en: marketEn.strings,
    ar: marketAr.strings,
    review: marketAr.review,
  },
  {
    name: 'pick',
    en: pickEn.strings,
    ar: pickAr.strings,
    review: pickAr.review,
  },
  {
    name: 'places',
    en: placesEn.strings,
    ar: placesAr.strings,
    review: placesAr.review,
  },
  {
    name: 'range',
    en: rangeEn.strings,
    ar: rangeAr.strings,
    review: rangeAr.review,
  },
];

function faults(part: Part): string[] {
  const keys = Object.keys(part.en);
  return [
    ...(keys.slice().sort().join() === Object.keys(part.ar).sort().join()
      ? []
      : ['languages differ']),
    ...(keys.every((key) => key.startsWith(`${part.name}.`))
      ? []
      : ['foreign key']),
    ...(keys.some((key) => key in en.strings || key in ar.strings)
      ? ['key of the main files']
      : []),
    ...(keys.every((key) => key in part.review) ? [] : ['no review mark']),
    ...([...Object.values(part.en), ...Object.values(part.ar)].some((value) =>
      /\p{Nd}/u.test(value),
    )
      ? ['numeral']
      : []),
  ];
}

describe('the words of the parts under construction', () => {
  it.each(PARTS)('holds $name in both languages under its own name', (part) => {
    expect(faults(part)).toEqual([]);
  });
  it('names each planted fault', () => {
    const good: Part = {
      name: 'answer',
      en: { 'answer.a': 'Plain' },
      ar: { 'answer.a': 'كلمة' },
      review: { 'answer.a': 'pending-native-review' },
    };
    expect(faults(good)).toEqual([]);
    expect(faults({ ...good, ar: {} })).toEqual(['languages differ']);
    expect(faults({ ...good, name: 'market' })).toEqual(['foreign key']);
    expect(faults({ ...good, review: {} })).toEqual(['no review mark']);
    expect(faults({ ...good, en: { 'answer.a': 'Top 5' } })).toEqual([
      'numeral',
    ]);
  });
});

it.each(['opening', 'atlas'])(
  'T11 publishes every %s string in both languages with a review mark',
  (name) => {
    const parts = import.meta.glob('../../src/i18n/parts/*.*.json', {
      eager: true,
      import: 'default',
    });
    const english = parts[`../../src/i18n/parts/${name}.en.json`] as {
      strings: Words;
    };
    const arabic = parts[`../../src/i18n/parts/${name}.ar.json`] as {
      strings: Words;
      review: Words;
    };
    expect(english?.strings).toBeDefined();
    expect(arabic?.strings).toBeDefined();
    const part = {
      name,
      en: english.strings,
      ar: arabic.strings,
      review: arabic.review,
    };
    expect(faults(part)).toEqual([]);
    expect(Object.keys(part.review).sort()).toEqual(
      Object.keys(part.en).sort(),
    );
    for (const [key, word] of Object.entries(part.en)) {
      expect(word.trim()).not.toBe('');
      expect(part.ar[key]).toMatch(/\p{Script=Arabic}/u);
      expect(part.review[key]).toBe('pending-native-review');
    }
  },
);

it('renders neither review marks nor bare keys from the joined word tables', async () => {
  const { text, hasText, reviewMarks } = await import('../../src/i18n');
  const parts = import.meta.glob<{ strings: Words }>(
    '../../src/i18n/parts/*.*.json',
    { eager: true, import: 'default' },
  );
  const keys = new Set(
    [en, ar, ...Object.values(parts)].flatMap((part) =>
      Object.keys(part.strings),
    ),
  );
  const marks = new Set(reviewMarks());
  for (const key of keys) {
    expect(hasText(key), key).toBe(true);
    if (hasText(key))
      for (const language of ['en', 'ar'] as const) {
        const word = text(language, key).trim();
        expect(marks.has(word), key).toBe(false);
        expect(keys.has(word), key).toBe(false);
        expect(word, key).not.toMatch(/^[a-z][\w-]*(?:\.[a-z][\w-]*)+$/iu);
      }
  }
});
