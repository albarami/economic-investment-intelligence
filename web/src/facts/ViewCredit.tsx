import { text, type Language } from '../i18n';
import type { SourceRow } from './types';
import { SourceCredit, splitSource } from './SourceCredit';

/** Publishers without an Arabic letter keep English direction on an Arabic page. */
export function Publisher({
  language,
  name,
}: {
  language: Language;
  name: string;
}) {
  const english =
    language === 'ar' && !/(?=\p{Letter})\p{Script=Arabic}/u.test(name);
  return (
    <bdi
      data-credit-publisher=""
      lang={english ? 'en' : undefined}
      dir={english ? 'ltr' : undefined}
    >
      {name}
    </bdi>
  );
}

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
      <Publisher name={source.publisher} language={language} />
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
