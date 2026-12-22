import { readFileSync } from 'node:fs';
import { expect, it } from 'vitest';

it('reserves the collapsed drawing handle ring and keeps the Brief at its full text height', () => {
  const css = readFileSync('src/styles/answer.css', 'utf8');
  const sheet = `.shell:has(.stage-plain + details.draw-tools)
    .answer-sheet[data-expanded='false']`;
  const rule = (target: string) =>
    css.split(`${sheet}\n    ${target} {`)[1]?.split('}')[0] ?? '';
  expect(rule('.sheet-toggle')).toContain(
    'margin-block-end: var(--eii-space-2)',
  );
  expect(rule('.brief')).toContain('flex: none');
  expect(rule('.brief')).toContain('overflow: visible');
  expect(rule("[data-part='area-summary']\n    p")).toContain(
    'margin-block: 0',
  );
});
