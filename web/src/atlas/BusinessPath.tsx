import { text, type Language } from '../i18n';
import type { Asked } from '../journeys/answer/contract';
import { questionText } from '../journeys/answer/questions';
import { businessPath, planOf, type BusinessTopic } from './business-path';
import './business.css';

type Props = {
  asked: Asked;
  language: Language;
  topic?: BusinessTopic;
  onAsk: (next: Asked) => void;
  previewOnly?: boolean;
  available?: (key: string) => boolean;
};

// Only the comparison settings belong to this part of the turn. No clock
// time, count or new calendar value is inferred from the visitor's question.
const options = ['friday', 'later', 'ramadan'] as const;
type Option = (typeof options)[number];
const plans = new Map<string, readonly Option[]>([
  ['friday', ['friday']],
  ['later', ['later']],
  ['ramadan', ['ramadan']],
  ['fridayLater', ['friday', 'later']],
  ['ramadanLater', ['ramadan', 'later']],
  ['fridayRamadan', ['friday', 'ramadan']],
  ['fridayRamadanLater', options],
]);

function Hours({ asked, language, onAsk }: Props) {
  const active = plans.get(asked.subject ?? '') ?? [];
  function toggle(option: Option) {
    const selected = new Set(active);
    if (!selected.delete(option)) selected.add(option);
    const plan = [...plans].find(
      ([, keys]) =>
        keys.length === selected.size && keys.every((key) => selected.has(key)),
    );
    const next = { ...asked };
    if (plan) next.subject = plan[0];
    else delete next.subject;
    onAsk(next);
  }
  return (
    <fieldset data-preview="hours">
      <legend>{text(language, 'atlas.preview.hours')}</legend>
      <p>{text(language, 'atlas.preview.context')}</p>
      <div className="atlas-periods">
        {options.map((option) => (
          <button
            type="button"
            key={option}
            data-plan={option}
            data-focus-key={`plan:${option}`}
            aria-pressed={active.includes(option)}
            onClick={() => toggle(option)}
          >
            {text(language, `atlas.preview.${option}`)}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

type Preview = 'pay' | 'sites' | 'lease';
const previews = new Map<string, readonly Preview[]>([
  ['people_by_hour', ['pay', 'sites']],
  ['pay_and_homes', ['pay', 'sites', 'lease']],
  ['site_check', ['sites', 'lease']],
  ['site_choice', ['sites', 'lease']],
  ['place_ranking', ['sites', 'lease']],
  ['verdict', ['sites', 'lease']],
  ['next_test', ['lease']],
]);

function PreviewBody({
  kind,
  language,
}: {
  kind: Preview;
  language: Language;
}) {
  if (kind === 'lease')
    return (
      <>
        <p>{text(language, 'atlas.preview.count')}</p>
        <p>{text(language, 'atlas.preview.repeat')}</p>
      </>
    );
  const bands = kind === 'pay';
  const rows = bands
    ? (['low', 'middle', 'high'] as const)
    : (['people', 'earnings'] as const);
  return (
    <>
      <p>
        {text(language, bands ? 'atlas.preview.groups' : 'atlas.preview.same')}
      </p>
      <dl>
        {rows.map((key) => (
          <div key={key}>
            <dt>{text(language, `atlas.preview.${key}`)}</dt>
            <dd>{text(language, 'atlas.preview.none')}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}

export function BusinessPath(props: Props) {
  const { asked, language, topic, onAsk, available } = props;
  const { check, next } = businessPath(asked, topic, available);
  function follow(key: string) {
    const changed = { ...asked, key };
    if (
      (key === 'places_nearby' || key === 'districts_listed') &&
      check === 'atlas.check.hotels' &&
      !changed.values.business
    )
      changed.values = { ...asked.values, business: 'hotel' };
    delete changed.subject;
    onAsk(changed);
  }
  return (
    <div className="atlas-business" key={asked.key}>
      <h3 data-check={check}>{text(language, 'atlas.check.note')}</h3>
      <p>{text(language, check)}</p>
      {(asked.key === 'residents_by_age' ||
        (planOf(asked, topic) === 'opening.healthcare' &&
          ![
            'districts_residents',
            'national_pay',
            'municipality_ages',
          ].includes(asked.key))) && (
        <button
          type="button"
          data-compare="residents"
          onClick={() => follow('districts_residents')}
        >
          {text(language, 'atlas.compare.residents')}
        </button>
      )}
      {asked.key === 'hotel_season' &&
        (!asked.values.business || asked.values.business === 'hotel') && (
          <button
            type="button"
            data-compare="hotels"
            onClick={() => follow('districts_listed')}
          >
            {text(language, 'atlas.compare.hotels')}
          </button>
        )}
      {!props.previewOnly && next.length > 0 && (
        <nav data-part="answer-next" aria-label={text(language, 'answer.next')}>
          <h3>{text(language, 'answer.next')}</h3>
          {next.map((key) => (
            <button
              type="button"
              key={key}
              data-focus-key={`next:${key}`}
              data-next={key}
              onClick={() => follow(key)}
            >
              {questionText(key, language)}
            </button>
          ))}
        </nav>
      )}
      {asked.key === 'people_by_hour' && <Hours {...props} />}
      {previews.get(asked.key)?.map((kind, index) => (
        <details
          key={kind}
          data-preview={kind}
          open={
            index === 0 && !['people_by_hour', 'site_check'].includes(asked.key)
          }
        >
          <summary data-focus-key={`preview:${kind}`}>
            {text(language, `atlas.preview.${kind}`)}
          </summary>
          <PreviewBody kind={kind} language={language} />
        </details>
      ))}
    </div>
  );
}
