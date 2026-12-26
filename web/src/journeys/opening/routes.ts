import { examples, layers } from '../../atlas/bindings';
import list from '../map-questions.generated.json' with { type: 'json' };

export { examples };

const catalogue = new Map(list.questions.map((row) => [row.question_key, row]));

/** Keys come only from the matcher, the topic groups or the catalogue itself. */
export function question(key: string) {
  return catalogue.get(key)!;
}

export function hasDestination(key: string) {
  return question(key).state === 'served' && Object.hasOwn(layers, key);
}

export function destination(key: string) {
  if (hasDestination(key)) {
    return {
      kind: 'layer',
      layer: layers[key as keyof typeof layers],
    } as const;
  }
  const row = question(key);
  return {
    kind: 'sentence',
    words: list.sentences[row.read as keyof typeof list.sentences],
    next: row.next_keys.find(hasDestination) ?? examples[0],
  } as const;
}
