import { text, type Language } from '../i18n';
import type { SourceRow } from './types';
import { FactChip } from './FactChip';
import { Pair, SourceCredit, splitSource } from './SourceCredit';

/** Publishers without an Arabic letter keep English direction on an Arabic page. */
export function Publisher({
  language,
  name,
  recordId,
}: {
  language: Language;
  name: string;
  recordId?: string;
}) {
  const english =
    language === 'ar' && !/(?=\p{Letter})\p{Script=Arabic}/u.test(name);
  return (
    <bdi
      data-credit-publisher=""
      lang={english ? 'en' : undefined}
      dir={english ? 'ltr' : undefined}
    >
      {recordId ? (
        <FactChip
          variant="reference"
          language={language}
          kind="published_text"
          recordId={recordId}
          value={name}
        />
      ) : (
        name
      )}
    </bdi>
  );
}

/** One source line: the publisher, and the four credit fields in a details. */
export function ViewCredit({
  source,
  withRetrieval,
  language,
}: {
  source: SourceRow;
  withRetrieval?: boolean;
  language: Language;
}) {
  const { credit } = splitSource(source);
  return (
    <div data-part="view-credit" data-source={source.sourceId}>
      <Publisher
        name={source.publisher}
        language={language}
        recordId={withRetrieval ? source.sourceId : undefined}
      />
      <details>
        <summary>{text(language, 'layers.fdi.credits')}</summary>
        <SourceCredit
          credit={credit}
          recordId={source.sourceId}
          language={language}
        />
        {withRetrieval && (
          <Pair
            label={text(language, 'drawer.retrieved')}
            kind="calendar_date"
            value={source.retrievalDate}
            recordId={source.sourceId}
            language={language}
          />
        )}
      </details>
    </div>
  );
}
