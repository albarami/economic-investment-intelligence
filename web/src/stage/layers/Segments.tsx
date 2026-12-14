import { FactChip } from '../../facts/FactChip';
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

export function SegmentText({
  segments,
  language,
}: {
  segments: readonly TextSegment[];
  language: Language;
}) {
  return segments.map((segment, index) => {
    if (segment.kind === 'plain') {
      return <PlainRun key={index} value={segment.text} language={language} />;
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
