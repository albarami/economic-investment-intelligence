/** Match a typed question against the closed map-question list. */

import generated from './map-questions.generated.json' with { type: 'json' };
import { fold } from './fold';

export type MatchValues = {
  business?: string;
  stage?: string;
  municipality?: string;
  when?: string;
  place?: string;
  hour_named?: boolean;
};

export type MatchResult = {
  keys: string[];
  values: MatchValues;
  followed: boolean;
};

type QuestionRow = {
  question_key: string;
  wordings_en: string[];
  wordings_ar: string[];
};

type ValueRow = {
  key: string;
  words_en: string[];
  words_ar: string[];
};

type Generated = {
  questions: QuestionRow[];
  values: {
    business: ValueRow[];
    stage: ValueRow[];
    municipality: ValueRow[];
    when: ValueRow[];
    place: ValueRow[];
  };
};

const LIST = generated as Generated;
// District comparison is a page action, separate from the catalogue reads.
const QUESTIONS: QuestionRow[] = [
  ...LIST.questions,
  {
    question_key: 'districts_residents',
    wordings_en: ['compare districts', 'two districts'],
    wordings_ar: ['مقارنة حيّين', 'مقارنة الأحياء'], // pending-native-review
  },
];
const PREFIXES = new Set(['و', 'ف', 'ب', 'ل', 'ك']);
const CONTINUE = [
  'and',
  'what about',
  'now',
  'then',
  'also',
  'و',
  'وماذا عن',
  'وفي',
  'والان',
];
const TOKEN = /[^\p{L}\p{N}]+/u;
const DIGIT = /\p{Nd}/u;
const MAX_KEYS = 3;

/** What the page can show for a trade that is typed without a question. Each
 * key is served, and the visitor chooses among them. */
const TRADE_KEYS: Readonly<Record<string, readonly string[]>> = {
  cafe: ['places_nearby', 'licences', 'land_prices'],
  restaurant: ['places_nearby', 'licences', 'land_prices'],
  food_shop: ['places_nearby', 'licences', 'land_prices'],
  shop: ['licences', 'land_prices'],
  hotel: ['hotel_season', 'places_nearby', 'land_prices'],
  mall: ['places_nearby', 'land_prices'],
  gym: ['places_nearby', 'land_prices'],
  pharmacy: ['places_nearby', 'health_centres', 'land_prices'],
  clinic: ['health_centres', 'land_prices'],
  dental: ['health_centres', 'land_prices'],
  physiotherapy: ['health_centres', 'land_prices'],
  medical: ['imports_by_origin', 'licences', 'health_centres'],
  factory: ['electricity_growth'],
};
const OTHER_TRADE = ['land_prices', 'building_permits'] as const;
/** Words that stand around a trade and ask nothing. */
const AROUND =
  'a an the in at near for my i we want would like to open start run plan ' +
  'planning new business company project ' +
  'في عند قرب من أن أريد نريد أود أفتح نفتح فتح إنشاء جديد جديدة مشروع شركة';
const KINDS = ['business', 'stage', 'municipality', 'when', 'place'] as const;

function tokens(text: string): string[] {
  return fold(text)
    .split(TOKEN)
    .map((item) => item.trim())
    .filter((item) => item.length > 0);
}

function variants(token: string): string[] {
  const found = [token];
  let current = token;
  while (current.length > 2 && PREFIXES.has(current[0] ?? '')) {
    current = current.slice(1);
    found.push(current);
  }
  if (current.startsWith('ال') && current.length > 3) {
    found.push(current.slice(2));
  }
  return found;
}

function sameToken(left: string, right: string): boolean {
  const lefts = variants(left);
  const rights = variants(right);
  return lefts.some((item) => rights.includes(item));
}

function containsPhrase(haystack: string[], needle: string[]): boolean {
  if (needle.length === 0 || needle.length > haystack.length) return false;
  for (let start = 0; start <= haystack.length - needle.length; start += 1) {
    let matched = true;
    for (let offset = 0; offset < needle.length; offset += 1) {
      const left = haystack[start + offset];
      const right = needle[offset];
      if (
        left === undefined ||
        right === undefined ||
        !sameToken(left, right)
      ) {
        matched = false;
        break;
      }
    }
    if (matched) return true;
  }
  return false;
}

function wordingScore(query: string[], wordings: string[]): number {
  let best = 0;
  for (const wording of wordings) {
    const parts = tokens(wording);
    if (containsPhrase(query, parts) && parts.length > best) {
      best = parts.length;
    }
  }
  return best;
}

// Typing a complete topic label should behave like picking that topic.
// Keep every key for a shared label. Longer questions still use wordings.
const labels = new Map<string, Set<string>>();
for (const row of generated.questions) {
  for (const label of [row.text_en, row.text_ar]) {
    const words = tokens(label).join(' ');
    if (!words) continue;
    const keys = labels.get(words) ?? new Set<string>();
    keys.add(row.question_key);
    labels.set(words, keys);
  }
}

function namedKeys(query: string[]): string[] {
  const exact = labels.get(query.join(' '));
  if (exact) return exact.size <= MAX_KEYS ? [...exact].sort() : [];
  const scored: { key: string; score: number }[] = [];
  for (const row of QUESTIONS) {
    const score = Math.max(
      wordingScore(query, row.wordings_en),
      wordingScore(query, row.wordings_ar),
    );
    if (score > 0) scored.push({ key: row.question_key, score });
  }
  if (scored.length === 0) return [];
  // A licence describes the business in a question about rent or land price.
  const price = scored.some(
    ({ key }) => key === 'rents' || key === 'land_prices',
  );
  const candidates = price
    ? scored.filter(({ key }) => key !== 'licences')
    : scored;
  const top = Math.max(...candidates.map((item) => item.score));
  const keys = candidates
    .filter((item) => item.score === top)
    .map((item) => item.key)
    .sort();
  if (keys.length > MAX_KEYS) return [];
  return keys;
}

function namedValue(query: string[], group: ValueRow[]): string | undefined {
  let bestKey: string | undefined;
  let best = 0;
  let tied = false;
  for (const row of group) {
    const score = Math.max(
      wordingScore(query, row.words_en),
      wordingScore(query, row.words_ar),
    );
    if (score > best) {
      best = score;
      bestKey = row.key;
      tied = false;
    } else if (score > 0 && score === best) {
      tied = true;
    }
  }
  if (tied || best === 0) return undefined;
  return bestKey;
}

function readValues(text: string, query: string[]): MatchValues {
  const values: MatchValues = {};
  for (const kind of KINDS) {
    const found = namedValue(query, LIST.values[kind]);
    if (found !== undefined) values[kind] = found;
  }
  if (DIGIT.test(text)) values.hour_named = true;
  return values;
}

/** A trade alone, or with a place: the questions that the page can answer for
 * it. Any other word is a question of its own and ends in none. */
function tradeKeys(query: string[], values: MatchValues): string[] {
  if (values.business === undefined) return [];
  const known = tokens(AROUND);
  for (const kind of ['business', 'municipality', 'place'] as const) {
    const row = LIST.values[kind].find((item) => item.key === values[kind]);
    if (row)
      known.push(...tokens([...row.words_en, ...row.words_ar].join(' ')));
  }
  const alone = query.every((word) =>
    known.some((other) => sameToken(word, other)),
  );
  return alone ? [...(TRADE_KEYS[values.business] ?? OTHER_TRADE)] : [];
}

function mergeValues(former: MatchValues, named: MatchValues): MatchValues {
  return { ...former, ...named };
}

function continuing(query: string[]): boolean {
  const joined = query.join(' ');
  return CONTINUE.some((item) => {
    const parts = tokens(item);
    return containsPhrase(query, parts) || joined === fold(item);
  });
}

function empty(): MatchResult {
  return { keys: [], values: {}, followed: false };
}

/** Find the closed keys and values of one typed text. */
export function matchQuestion(text: string, former?: MatchResult): MatchResult {
  try {
    const query = tokens(text);
    const values = readValues(text, query);
    const keys = namedKeys(query);
    if (keys.length > 0) {
      const onlyFormer =
        former !== undefined && keys.length === 1 && keys[0] === former.keys[0];
      if (onlyFormer) {
        return {
          keys: [...former.keys],
          values: mergeValues(former.values, values),
          followed: true,
        };
      }
      return {
        keys,
        values: former ? mergeValues(former.values, values) : values,
        followed: false,
      };
    }
    if (
      former !== undefined &&
      former.keys.length > 0 &&
      (continuing(query) || Object.keys(values).length > 0)
    ) {
      return {
        keys: [...former.keys],
        values: mergeValues(former.values, values),
        followed: true,
      };
    }
    if (query.length === 0) return empty();
    return { keys: tradeKeys(query, values), values, followed: false };
  } catch {
    return empty();
  }
}
