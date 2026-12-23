import { FactChip } from '../../facts/FactChip';
import type { FactRegistry } from '../../facts/registry';
import { direction, type Language } from '../../i18n';
import type { TextSegment } from './payload';

// Keep multiword names and licence codes together, but leave the Arabic
// separators and the parentheses around abbreviations in the page direction.
const LATIN_RUN =
  /(\p{Script=Latin}[\p{Script=Latin}\p{M}]*(?:[ ._’'-]+[\p{Script=Latin}\p{M}]+)*\.?)/u;
const NON_LATIN_LETTER = /(?!\p{Script=Latin})\p{L}/u;

export function PlainRun({
  value,
  language,
}: {
  value: string;
  language: Language;
}) {
  if (/\p{Script_Extensions=Arabic}/u.test(value)) {
    return (
      <bdi dir={direction(language)} lang="ar">
        {value.split(LATIN_RUN).map((part, index) =>
          index % 2 === 0 ? (
            part
          ) : (
            <bdi key={index} dir="ltr" lang="en">
              {part}
            </bdi>
          ),
        )}
      </bdi>
    );
  }
  const latin = LATIN_RUN.test(value) && !NON_LATIN_LETTER.test(value);
  return (
    <bdi dir={latin ? 'ltr' : 'auto'} lang={latin ? 'en' : undefined}>
      {value}
    </bdi>
  );
}

export interface SegmentFacts {
  registry: FactRegistry;
  onOpen: (factId: string) => void;
}

export function SegmentText({
  segments,
  language,
  facts,
}: {
  segments: readonly TextSegment[];
  language: Language;
  facts?: SegmentFacts;
}) {
  return segments.map((segment, index) => {
    if (segment.kind === 'plain') {
      return <PlainRun key={index} value={segment.text} language={language} />;
    }
    // Only a field slot opts in. A filter label can carry a fact ID too.
    if (facts) {
      return (
        <FactChip
          key={index}
          variant="value"
          size="standard"
          factId={segment.recordId}
          language={language}
          registry={facts.registry}
          onOpen={facts.onOpen}
        />
      );
    }
    return (
      <FactChip
        key={index}
        variant="reference"
        language={language}
        kind={segment.referenceKind}
        value={segment.value}
        recordId={segment.recordId}
      />
    );
  });
}

type Name = readonly TextSegment[] | undefined;

/**
 * The name a page shows: on the Arabic page the source's own Arabic name
 * where the row publishes one, and the name as published everywhere else.
 */
export function pageName(language: Language, original: Name, arabic: Name) {
  return language === 'ar' ? (arabic ?? original) : original;
}

/** The direction and the language mark of the name `pageName` picks. */
export function nameMark(language: Language, arabic: Name) {
  return language === 'ar' && arabic
    ? ({ dir: 'rtl', lang: 'ar' } as const)
    : ({ dir: 'ltr', lang: 'en' } as const);
}

/** The English name below an Arabic one, because the source publishes both. */
export function EnglishName({
  language,
  original,
  arabic,
}: {
  language: Language;
  original: Name;
  arabic: Name;
}) {
  if (language !== 'ar' || !arabic || !original?.length) return null;
  return (
    <p data-label="name-english">
      <bdi dir="ltr" lang="en">
        <SegmentText language={language} segments={original} />
      </bdi>
    </p>
  );
}
