import { text, type Language } from '../i18n';
import type { SourceRow } from './types';
import { SourceCredit, splitSource } from './SourceCredit';

/** One source line: the publisher, and the four credit fields in a details. */
export function ViewCredit({
  source,
  language,
}: {
  source: SourceRow;
  language: Language;
}) {
  const { credit } = splitSource(source);
  return (
    <div data-part="view-credit" data-source={source.sourceId}>
      <span data-credit-publisher="">{source.publisher}</span>
      <details>
        <summary>{text(language, 'layers.fdi.credits')}</summary>
        <SourceCredit
          credit={credit}
          recordId={source.sourceId}
          language={language}
        />
      </details>
    </div>
  );
}
