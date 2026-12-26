/**
 * The part of a question without figures: its reviewed sentence, what would
 * answer it, and one small test where the design has the words for it.
 */
import { shortfalls } from '../../atlas/shortfalls';
import { text, type Language, type StringKey } from '../../i18n';
import { useArea } from '../../state/store';
import type { AnswerPartProps, Asked } from './contract';
import { questionRow, sentenceKey, sentenceText } from './questions';

/** Which sentences name figures that are not published here, and which name
 * figures that are held and not shown yet. The others say it all themselves. */
const WOULD: Readonly<Record<string, StringKey>> = {
  drive_time: 'answer.would.figures',
  residents_in_drive: 'answer.would.figures',
  trips_by_origin: 'answer.would.figures',
  not_held: 'answer.would.figures',
  not_joined: 'answer.would.method',
  people_by_hour: 'answer.would.figures',
  pay_and_homes: 'answer.would.figures',
  age_by_area: 'answer.would.figures',
  company_register: 'answer.would.figures',
  tenders: 'answer.would.figures',
  awards: 'answer.would.figures',
  events: 'answer.would.figures',
  no_source: 'answer.would.figures',
  method: 'answer.would.method',
  not_connected: 'answer.would.method',
};

const OWN_WORDS = new Set(['industrial_site', 'break_even', 'revenue_range']);

/** The short count of the design, for people by hour at a chosen place. */
function smallTest(asked: Asked, placed: boolean): readonly StringKey[] {
  if (asked.key !== 'people_by_hour' || !placed) return [];
  return asked.values.business === 'cafe'
    ? ['answer.test.lease', 'answer.test.keep']
    : ['answer.test.count', 'answer.test.door'];
}

export function Sentence({
  asked,
  language,
}: {
  asked: Asked;
  language: Language;
}) {
  const area = useArea();
  const placed =
    // A place that was only typed is not chosen yet: the page confirms it first.
    asked.values.place === 'here' ||
    asked.areaId !== undefined ||
    area.presented?.showLayers === true;
  const detail = shortfalls.get(asked.key)?.detail;
  const would = OWN_WORDS.has(asked.key)
    ? undefined
    : WOULD[sentenceKey(asked.key)];
  const test = smallTest(asked, placed);
  const refused = questionRow(asked.key)?.state === 'not_offered';
  return (
    <div data-part="answer-sentence" data-sentence={sentenceKey(asked.key)}>
      <p className="answer-eyebrow">
        {text(language, refused ? 'answer.decision' : 'answer.missing')}
      </p>
      <p className="answer-lead">{sentenceText(asked.key, language)}</p>
      {detail && <p data-coverage="">{text(language, detail)}</p>}
      {would && (
        <section data-part="answer-would">
          <h3>{text(language, 'answer.would')}</h3>
          <p>{text(language, would)}</p>
        </section>
      )}
      {test.length > 0 && (
        <section data-part="answer-test">
          <h3>{text(language, 'answer.test')}</h3>
          {test.map((key) => (
            <p key={key}>{text(language, key)}</p>
          ))}
        </section>
      )}
    </div>
  );
}

export function SentencePart({ asked, language }: AnswerPartProps) {
  return <Sentence asked={asked} language={language} />;
}
