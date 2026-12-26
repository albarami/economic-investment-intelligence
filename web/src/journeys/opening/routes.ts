import {
  answered,
  examples,
  layers,
  layerQuestion,
  nextAvailable,
} from '../../atlas/bindings';
import { hasText, text } from '../../i18n';
import list from '../map-questions.generated.json' with { type: 'json' };

export { examples };

/** A plan on the opening names the actual map, never a projected outcome. */
export function openingWords(key: string, language: 'ar' | 'en') {
  const label = 'atlas.example.' + key;
  if (hasText(label)) return text(language, label);
  const plan = list.openings.find((row) => row.question_key === key);
  return (plan ?? question(key))[`text_${language}`];
}

const catalogue = new Map(list.questions.map((row) => [row.question_key, row]));

/** Keys come only from the matcher, the topic groups or the catalogue itself. */
export function question(key: string) {
  return catalogue.get(key)!;
}

export function hasDestination(key: string) {
  return answered(key);
}

export function destination(key: string) {
  if (layerQuestion(key)) {
    return {
      kind: 'layer',
      layer: layers[key as keyof typeof layers],
    } as const;
  }
  const row = question(key);
  if (answered(key)) return { kind: 'tool', read: row.read } as const;
  return {
    kind: 'sentence',
    key,
    words: list.sentences[row.read as keyof typeof list.sentences],
    next: nextAvailable(key, row.next_keys),
  } as const;
}
