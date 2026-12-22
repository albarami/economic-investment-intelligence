import { execFileSync } from 'node:child_process';
import { describe, expect, it } from 'vitest';

describe('answer browser coverage', () => {
  it('lists the box 6 checks in the figures spec only', () => {
    const listing = execFileSync(
      process.execPath,
      [
        'node_modules/@playwright/test/cli.js',
        'test',
        '--config=playwright.answer.config.ts',
        '--list',
      ],
      { encoding: 'utf8' },
    );
    const rows = listing.split('\n');
    for (const title of [
      'G1 interface fonts load from the page origin',
      'G2 equal tabular digits at every size and G3 column figures in chips',
    ]) {
      const matches = rows.filter((row) => row.endsWith(` › ${title}`));
      expect(matches, title).toContainEqual(
        expect.stringContaining('› audit/answer-figures.spec.ts:'),
      );
      expect(matches, title).not.toContainEqual(
        expect.stringMatching(/(?:\/|› )answer\.spec\.ts:/),
      );
    }
  }, 15_000);
});
