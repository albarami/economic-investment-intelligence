/**
 * What the answer page reads of the closed question list: the two texts of a
 * question, its state, its reviewed sentence, its next keys, and the words of
 * the closed values. Nothing here is typed by the visitor.
 */
import { shortfalls } from '../../atlas/shortfalls';
import generated from '../map-questions.generated.json' with { type: 'json' };
import { hasText, text, type Language } from '../../i18n';
import type { MatchValues } from '../question-match';

type Row = {
  question_key: string;
  text_en: string;
  text_ar: string;
  state: string;
  read: string;
  next_keys: string[];
};
type Sentence = { sentence_en: string; sentence_ar: string };
type Word = { key: string; words_en: string[]; words_ar: string[] };

export type ValueKind = Exclude<keyof MatchValues, 'hour_named'>;
export const VALUE_KINDS: readonly ValueKind[] = [
  'business',
  'stage',
  'place',
  'municipality',
  'when',
];

const LIST = generated as {
  questions: Row[];
  sentences: Record<string, Sentence>;
  values: Record<ValueKind, Word[]>;
};
const ROWS = new Map(LIST.questions.map((row) => [row.question_key, row]));

/** The sentence of a served question whose part is not in the table yet. */
const WITHOUT_PART = 'not_connected';
/** The sentence of a key that the list does not hold. */
const UNKNOWN = 'needs_answer';

export function questionRow(key: string): Row | null {
  return ROWS.get(key) ?? null;
}

export function questionText(key: string, language: Language): string | null {
  const label = 'atlas.question.' + key;
  if (hasText(label)) return text(language, label);
  const row = questionRow(key);
  return row ? (language === 'ar' ? row.text_ar : row.text_en) : null;
}

/** The key of the reviewed sentence that stands for a question. */
export function sentenceKey(key: string): string {
  const row = questionRow(key);
  if (!row) return UNKNOWN;
  return Object.hasOwn(LIST.sentences, row.read) ? row.read : WITHOUT_PART;
}

export function sentenceText(key: string, language: Language): string {
  const detail = shortfalls.get(key)?.words;
  if (detail) return text(language, detail);
  if (key === 'tenders') return text(language, 'atlas.later.tenders');
  const sentence = LIST.sentences[sentenceKey(key)] as Sentence;
  return language === 'ar' ? sentence.sentence_ar : sentence.sentence_en;
}

export function nextKeys(key: string): readonly string[] {
  return questionRow(key)?.next_keys ?? [];
}

export function served(key: string): boolean {
  return questionRow(key)?.state === 'served';
}

export function valueKeys(kind: ValueKind): readonly string[] {
  return LIST.values[kind].map((word) => word.key);
}

/** The first word of a closed value, in the language of the page. */
export function valueWord(
  kind: ValueKind,
  value: string,
  language: Language,
): string | null {
  const word = LIST.values[kind].find((item) => item.key === value);
  if (!word) return null;
  return (language === 'ar' ? word.words_ar[0] : word.words_en[0]) ?? null;
}
