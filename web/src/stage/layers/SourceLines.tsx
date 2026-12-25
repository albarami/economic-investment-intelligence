import { useState, type ReactElement } from 'react';
import { text, type Language } from '../../i18n';
import { useLargeMap } from './large-map';

/** A difference of even one character is a different published name. */
export function firstOfEachPublisher<T extends { publisher: string }>(
  sources: readonly T[],
) {
  const first = new Map<string, T>();
  for (const source of sources) {
    if (!first.has(source.publisher)) first.set(source.publisher, source);
  }
  return [...first.values()];
}

export function SourceLines({
  language,
  lines,
}: {
  language: Language;
  lines: { publisher: string; content: ReactElement }[];
}) {
  const [open, setOpen] = useState(false);
  const large = useLargeMap();
  const first = new Set(large ? firstOfEachPublisher(lines) : lines);
  const visible: ReactElement[] = [];
  const more: ReactElement[] = [];
  for (const line of lines) {
    // When publishers interleave, expanding restores the full source order
    // by putting everything from the first repeat onwards in the disclosure.
    if (first.has(line) && (!open || !more.length)) visible.push(line.content);
    else more.push(line.content);
  }
  return (
    <>
      {visible}
      {more.length > 0 && (
        <details
          className="more-sources"
          open={open}
          onToggle={(event) => setOpen(event.currentTarget.open)}
        >
          <summary>{text(language, 'layers.sources.more')}</summary>
          {more}
        </details>
      )}
    </>
  );
}
