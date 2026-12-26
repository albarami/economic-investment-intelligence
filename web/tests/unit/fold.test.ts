import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

type FoldCase = { name: string; input: string; expected: string };

const TABLE = resolve('../core/tests/fixtures/folding-cases.json');

describe('page folding', () => {
  it('matches every case of the shared table', async () => {
    const foldPath = resolve('src/journeys/fold.ts');
    expect(existsSync(foldPath), 'fold.ts is missing').toBe(true);
    const { fold } = await import('../../src/journeys/fold');
    const cases = JSON.parse(readFileSync(TABLE, 'utf8')) as FoldCase[];
    expect(cases.length).toBeGreaterThan(0);
    for (const item of cases) {
      expect(fold(item.input), item.name).toBe(item.expected);
    }
  });
});
