import { categories, type PlaceKind } from '../../../api/place-reads';
import { text } from '../../../i18n';
import type { AnswerPartProps, Asked } from '../contract';

// A generic shop could be a clothing shop or a food shop. Ask first.
const businessKinds = new Map<string, PlaceKind>([
  ['cafe', 'cafes'],
  ['restaurant', 'restaurants'],
  ['food_shop', 'food_shops'],
  ['hotel', 'hotels'],
  ['mall', 'shopping_malls'],
  ['pharmacy', 'pharmacies'],
  ['gym', 'gyms'],
]);

export function placeKind({ values, subject }: Asked): PlaceKind | null {
  if (values.business) return businessKinds.get(values.business) ?? null;
  return subject && Object.hasOwn(categories, subject)
    ? (subject as PlaceKind)
    : null;
}

export function KindChoices({ asked, language, onAsk }: AnswerPartProps) {
  function choose(kind: PlaceKind) {
    const values = { ...asked.values };
    delete values.business;
    const next = { ...asked, values };
    delete next.subject;
    const match = [...businessKinds].find(([, value]) => value === kind);
    if (match) values.business = match[0];
    else next.subject = kind;
    onAsk(next);
  }
  const label = text(language, 'places.which');
  return (
    <div className="places-options" role="group" aria-label={label}>
      <h3>{label}</h3>
      {(Object.keys(categories) as PlaceKind[]).map((kind) => (
        <button type="button" key={kind} onClick={() => choose(kind)}>
          {text(language, `places.kind.${kind}`)}
        </button>
      ))}
    </div>
  );
}

export function changeKind({ asked, onAsk }: AnswerPartProps) {
  const next = { ...asked, values: { ...asked.values } };
  delete next.subject;
  delete next.values.business;
  onAsk(next);
}
