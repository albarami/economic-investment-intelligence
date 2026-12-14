// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it } from 'vitest';
import {
  ARABIC_LINE_HEIGHT_FLOOR,
  contrastFloor,
  contrastRatio,
  meetsFloor,
  relativeLuminance,
} from '../audit/floors';
import { auditSample } from './audit-floors-page';

const control =
  'color: #595959; background: white; border: 1px solid black; font-size: 100px; line-height: 160px';

beforeEach(() => {
  document.documentElement.style.cssText =
    '--eii-text: #595959; --eii-text-2: #5a5a5a; --eii-text-3: #767676';
});

afterEach(() => {
  document.documentElement.removeAttribute('style');
  document.body.replaceChildren();
});

it('reports separate text and control edge floors', async () => {
  const report = await auditSample(control);
  expect(report.problems).toEqual([]);
  expect(report.contrast).toMatchObject([
    { role: 'text', floor: 7 },
    { role: 'required-graphic', floor: 3 },
  ]);
});

it('rejects primary text below 7 even when it clears 4.5', async () => {
  const report = await auditSample(`${control}; background: #fefefe`);
  expect(report.problems).toEqual(['contrast']);
  expect(report.contrast[0]).toMatchObject({ role: 'text', floor: 7 });
});

it('rejects secondary text below 7', async () => {
  const report = await auditSample(`${control}; color: #5a5a5a`);
  expect(report.problems).toEqual(['contrast']);
  expect(report.contrast[0]).toMatchObject({ role: 'text-2', floor: 7 });
});

it('allows text-3 just above 4.5, without raising it to 7', async () => {
  const report = await auditSample(`${control}; color: #767676`);
  expect(report.problems).toEqual([]);
  expect(report.contrast[0]).toMatchObject({ role: 'text-3', floor: 4.5 });
});

it('refuses an unmatched colour even at maximum contrast', async () => {
  const report = await auditSample(`${control}; color: black`);
  expect(report.problems).toEqual(['contrast-role-unknown']);
  expect(report.contrast[0]).toMatchObject({ role: 'unknown', ratio: 21 });
});

it('keeps the contrast problem for unreadable off-token copy', async () => {
  const report = await auditSample(`${control}; color: white`);
  expect(report.problems).toContain('contrast');
  expect(report.problems).toContain('contrast-role-unknown');
});

it('rejects a single control edge below 3', async () => {
  const report = await auditSample(`${control}; border-left-color: #959595`);
  expect(report.problems).toEqual(['contrast']);
  expect(report.contrast).toContainEqual(
    expect.objectContaining({
      role: 'required-graphic',
      foreground: 'rgb(149, 149, 149)',
      floor: 3,
    }),
  );
});

it('does not count a transparent edge as a black boundary', async () => {
  const report = await auditSample(`${control}; border-color: transparent`);
  expect(report.problems).toEqual(['contrast']);
});

it('rejects 1.59 Arabic leading and admits exactly 1.6', async () => {
  expect((await auditSample(control, 'ar')).problems).toEqual([]);
  const tight = `${control}; line-height: 159px`;
  expect((await auditSample(tight, 'en')).problems).toEqual([]);
  expect((await auditSample(tight, 'ar')).problems).toEqual(['arabic-type']);
});

it('rejects Arabic leading of 1.55', async () => {
  const report = await auditSample(`${control}; line-height: 155px`, 'ar');
  expect(report.problems).toEqual(['arabic-type']);
});

it('cannot certify an unmeasurable Arabic line height', async () => {
  const report = await auditSample(`${control}; line-height: normal`, 'ar');
  expect(report.problems).toEqual(['arabic-type']);
});

it('sets the Arabic line-height floor at 1.6', () => {
  expect(ARABIC_LINE_HEIGHT_FLOOR).toBe(1.6);
});

it.each([
  ['text', 7],
  ['text-2', 7],
  ['text-3', 4.5],
  ['map-label-1', 4.5],
  ['map-label-2', 4.5],
  ['required-graphic', 3],
] as const)('admits %s at exactly %d:1', (role, expected) => {
  const floor = contrastFloor(role);
  expect(floor).toBe(expected);
  expect(meetsFloor(expected, floor)).toBe(true);
});

it.each(['text-20', '', 'constructor'])('refuses role "%s"', (role) => {
  expect(() => contrastFloor(role)).toThrow(/^contrast_role_unknown$/);
});

it('does not coerce a non-string role into a caption', () => {
  expect(() => contrastFloor(['text-3'])).toThrow(/^contrast_role_unknown$/);
});

it('uses the WCAG channel weights and black/white endpoints', () => {
  expect(relativeLuminance('#ff0000')).toBe(0.2126);
  expect(relativeLuminance('#00ff00')).toBe(0.7152);
  expect(relativeLuminance('#0000ff')).toBe(0.0722);
  expect(contrastRatio('#000000', '#ffffff')).toBe(21);
});

it.each([
  [7, '#5a5a5a', '#595959'],
  [4.5, '#777777', '#767676'],
  [3, '#959595', '#949494'],
] as const)('separates greys around %d:1', (floor, below, above) => {
  expect(contrastRatio(below, '#ffffff')).toBeLessThan(floor);
  expect(contrastRatio(above, '#ffffff')).toBeGreaterThan(floor);
});

it('has symmetric, increasing contrast to black for every grey', () => {
  let previous = 0;
  for (let byte = 0; byte <= 255; byte++) {
    const grey = `rgb(${byte}, ${byte}, ${byte})`;
    const ratio = contrastRatio(grey, '#000000');
    expect(ratio).toBeGreaterThan(previous);
    expect(contrastRatio('#000000', grey)).toBe(ratio);
    expect(contrastRatio(grey, grey)).toBe(1);
    previous = ratio;
  }
});
