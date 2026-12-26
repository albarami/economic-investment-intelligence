import { describe, expect, it } from 'vitest';
import ar from '../../src/i18n/ar.json';
import en from '../../src/i18n/en.json';
import answerAr from '../../src/i18n/parts/answer.ar.json';
import answerEn from '../../src/i18n/parts/answer.en.json';
import marketAr from '../../src/i18n/parts/market.ar.json';
import marketEn from '../../src/i18n/parts/market.en.json';
import placesAr from '../../src/i18n/parts/places.ar.json';
import placesEn from '../../src/i18n/parts/places.en.json';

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
    name: 'market',
    en: marketEn.strings,
    ar: marketAr.strings,
    review: marketAr.review,
  },
  {
    name: 'places',
    en: placesEn.strings,
    ar: placesAr.strings,
    review: placesAr.review,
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
