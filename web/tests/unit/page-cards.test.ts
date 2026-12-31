import { expect, it } from 'vitest';
import list from '../../src/journeys/map-questions.generated.json';
import { groups } from '../../src/journeys/opening/groups';
import { destination } from '../../src/journeys/opening/routes';
import { nextKeys, questionText } from '../../src/journeys/answer/questions';
import { matchQuestion } from '../../src/journeys/question-match';

const cards = [
  {
    key: 'transit_users',
    tool: 'transit_sheet',
    topic: 'opening.transport',
    from: 'planned_rail',
    en: ['bus passengers', 'public transport users', 'metro ridership'],
    ar: ['ركاب الترام', 'مستخدمي النقل العام', 'ركاب الحافلات'],
  },
  {
    key: 'activity_profile',
    tool: 'business_size_sheet',
    topic: 'opening.hotels',
    from: 'national_pay',
    en: ['large is the market', 'spread by size'],
    ar: ['حجم سوق', 'ملف سوق'],
  },
  {
    key: 'licences_issued_cancelled',
    tool: 'licence_changes',
    topic: 'opening.shop',
    from: 'licences',
    en: [
      'licences issued',
      'licences cancelled',
      'how many licences were issued?',
    ],
    ar: ['الرخص الصادرة', 'الرخص الملغاة', 'كم رخصة صدرت؟'],
  },
  {
    key: 'municipality_ages',
    tool: 'residents_sheet',
    topic: 'opening.healthcare',
    from: 'residents_by_age',
    en: [
      'residents by municipality',
      'population of Qatar by age',
      'ages in each municipality',
    ],
    ar: ['سكان كل بلدية', 'أعمار سكان قطر', 'السكان حسب البلدية'],
  },
  {
    key: 'national_pay',
    tool: 'pay_sheet',
    topic: 'opening.jobs',
    from: 'pay_and_homes',
    en: [
      'national pay by occupation',
      'average monthly pay',
      'pay by occupation',
    ],
    ar: ['الأجر حسب المهنة', 'متوسط الأجر الشهري', 'الأجور حسب المهنة'],
  },
  {
    key: 'venue_visits',
    tool: 'visits_sheet',
    topic: 'opening.healthcare',
    from: 'health_cover',
    en: ['museum visits', 'visits of health centres', 'museum'],
    ar: ['زيارات المتاحف', 'زيارات المراكز الصحية', 'متحف'],
  },
];

it('T8 offers published visits in healthcare and hotels', () => {
  expect(
    groups
      .filter(([, keys]) => keys.some((k) => k === 'venue_visits'))
      .map(([topic]) => topic),
  ).toEqual(['opening.hotels', 'opening.healthcare']);
});

it('T8 offers establishment sizes only in relevant topics', () => {
  expect(
    groups
      .filter(([, keys]) => keys.some((k) => k === 'activity_profile'))
      .map(([topic]) => topic),
  ).toEqual(['opening.hotels', 'opening.market', 'opening.client']);
});

it.each(cards)(
  'T1 offers $key by topic, words and follow-up',
  ({ key, tool, topic, from, en, ar }) => {
    expect(list.questions.find((row) => row.question_key === key)?.state).toBe(
      'served',
    );
    expect(destination(key)).toEqual({ kind: 'tool', read: 'tool:' + tool });
    expect(groups.find(([label]) => label === topic)?.[1]).toContain(key);
    expect(nextKeys(from)).toContain(key);
    for (const lang of ['en', 'ar'] as const) {
      for (const phrase of [
        ...(lang === 'en' ? en : ar),
        questionText(key, lang)!,
      ])
        expect(matchQuestion(phrase).keys, phrase).toEqual([key]);
    }
    for (const other of [
      'residents_by_age',
      'licences',
      'pay_and_homes',
      'places_nearby',
      'land_prices',
    ]) {
      for (const lang of ['en', 'ar'] as const) {
        const words = list.questions.find((row) => row.question_key === other)![
          `text_${lang}`
        ];
        expect(matchQuestion(words).keys, words).toEqual([other]);
      }
    }
  },
);

it('T1 keeps the other subjects and whole words when a phrase gains a prefix or suffix', () => {
  expect(
    list.questions.some((q) => q.question_key === 'municipality_ages'),
  ).toBe(true);
  for (const row of list.questions) {
    for (const words of [
      row.text_en,
      row.text_ar,
      ...row.wordings_en,
      ...row.wordings_ar,
    ])
      expect(matchQuestion(words).keys, words).toEqual([row.question_key]);
  }
  for (const card of cards) {
    const row = list.questions.find((q) => q.question_key === card.key)!;
    expect(row, card.key).toBeDefined();
    for (const phrase of new Set([
      ...card.en,
      ...card.ar,
      ...row.wordings_en,
      ...row.wordings_ar,
    ])) {
      const arabic = /\p{Script=Arabic}/u.test(phrase);
      const prefix = arabic ? 'غ' : 'x';
      const tight = phrase
        .replace(/[?؟]/gu, '')
        .split(' ')
        .map((word) => prefix + word + prefix)
        .join(' ');
      expect(matchQuestion(tight).keys, tight).not.toContain(card.key);
      for (const side of ['left', 'right']) {
        const near = phrase
          .replace(/[?؟]/gu, '')
          .split(' ')
          .map((w) => (side === 'left' ? prefix + w : w + prefix))
          .join(' ');
        expect(matchQuestion(near).keys, near).not.toContain(card.key);
      }
      if (arabic)
        for (const attached of ['و', 'ف', 'ب', 'ل', 'ك'])
          expect(matchQuestion(attached + phrase).keys, phrase).toContain(
            card.key,
          );
    }
  }
});
