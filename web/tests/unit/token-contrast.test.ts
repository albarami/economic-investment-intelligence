// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { afterAll, describe, expect, it } from 'vitest';
import {
  contrastFloor,
  contrastRatio,
  type ContrastRole,
} from '../audit/floors';
import { auditSample } from './audit-floors-page';

// EII_TOKEN_CSS points at a temporary copy for a one-token regression test.
const sheet = document.createElement('style');
sheet.textContent = readFileSync(
  process.env.EII_TOKEN_CSS ?? 'src/styles/tokens.css',
  'utf8',
);
document.head.append(sheet);
afterAll(() => {
  sheet.remove();
  delete document.documentElement.dataset.theme;
  document.body.replaceChildren();
});

const surfaces = ['bg', 'surface-1', 'surface-2', 'surface-3'];
const map = ['map-land', 'map-water'];
const all = [...surfaces, ...map];

for (const theme of ['dark', 'light']) {
  describe(theme, () => {
    document.documentElement.dataset.theme = theme;
    const style = getComputedStyle(document.documentElement);

    function token(name: string): string {
      const value = style.getPropertyValue(`--eii-${name}`).trim();
      expect(value, `${theme} --eii-${name}`).toMatch(/^#[\da-f]{6}$/i);
      return value;
    }

    function pairs(name: string, role: ContrastRole, backgrounds: string[]) {
      for (const background of backgrounds) {
        it(`--eii-${name} on --eii-${background}`, () => {
          const ratio = contrastRatio(token(name), token(background));
          expect(ratio).toBeGreaterThanOrEqual(contrastFloor(role));
        });
      }
    }

    // DES-15: secondary copy and captions sit on plates, map labels on land/water.
    pairs('text', 'text', all);
    pairs('text-2', 'text-2', surfaces);
    pairs('text-3', 'text-3', surfaces);
    pairs('line-strong', 'required-graphic', all);
    pairs('accent', 'required-graphic', all);
    // The planned rail line is the only sign of its layer on the map.
    pairs('map-boundary', 'required-graphic', map);
    for (const label of ['map-label-1', 'map-label-2'] as const) {
      const name = `--eii-${label}`;
      if (style.getPropertyValue(name)) pairs(label, label, map);
      else
        it(`${name} is absent from the theme`, () => {
          expect(Array.from(style)).not.toContain(name);
        });
    }

    it('assigns the secondary text floor from the active theme', async () => {
      document.documentElement.dataset.theme = theme;
      const report = await auditSample(
        `color: ${token('text-2')}; background: ${token('surface-3')}; border: 1px solid ${token('line-strong')}`,
      );
      expect(report.contrast[0]).toMatchObject({ role: 'text-2', floor: 7 });
      expect(report.problems).toEqual([]);
    });
  });
}
