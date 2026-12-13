import { expect, it } from 'vitest';
import { layerSource } from '../fixtures/layers';
import { CARD_STYLES } from '../question_lab/styles';

const [tokens, answer, context] = CARD_STYLES;
const legends = ['ClassLegend.tsx', 'FcFirmsLegend.tsx'].map(layerSource);
const lines = [answer, context, ...legends].flatMap((file) => file.split('\n'));

it.each([
  ['target-min', '44px', ''],
  ['thread', '2px', ''],
  ['space-3', '12px', ''],
  ['z-overlay', '1', 'z-index'],
  ['z-tools', '2', 'z-index'],
  ['type-tracking', '0', 'letter-spacing'],
])('uses --eii-%s instead of literal %s', (name, expected, property) => {
  const definition = new RegExp(`--eii-${name}:\\s*([^;]+);`, 'g');
  const values = [...tokens.matchAll(definition)].map((match) => match[1]);
  expect([...new Set(values)]).toEqual([expected]);
  const prefix = property ? `${property}\\s*:\\s*` : '';
  const literal = new RegExp(`${prefix}\\b${values[0]}\\b`);
  expect(lines.filter((line) => literal.test(line))).toEqual([]);
  expect(lines.some((line) => line.includes(`var(--eii-${name})`))).toBe(true);
});

function declarations(selector: string) {
  return answer.split(`${selector} {`)[1]?.split('}')[0] ?? '';
}

it('uses loaded weights and SemiBold for the wordmark and current step', () => {
  const pattern = /\b(?:font-weight|fontWeight)\s*:\s*['"]?([\w.-]+)/g;
  const weights = Array.from(lines.join('\n').matchAll(pattern), (m) => m[1]);
  expect(weights.filter((w) => !['400', '500', '600'].includes(w))).toEqual([]);
  expect(declarations('.topbar .wordmark')).toContain('font-weight: 600;');
  expect(declarations(".guided-story [aria-current='step']")).toContain(
    'font-weight: 600;',
  );
});

it('sizes the control glyph on the 24px grid with the thread stroke', () => {
  expect(tokens).toContain('--eii-space-5: 24px;');
  const glyph = declarations('.topbar .control-glyph');
  expect(glyph).toContain('stroke-width: var(--eii-thread);');
  expect(glyph).toContain('inline-size: var(--eii-space-5);');
  expect(glyph).toContain('block-size: var(--eii-space-5);');
});

it.each([
  ['h3', 'title'],
  ['h4', 'label'],
])('sets building legend %s in the %s face', (heading, role) => {
  expect(declarations(`.buildings-legend ${heading}`)).toContain(
    `font: var(--eii-type-${role});`,
  );
});
