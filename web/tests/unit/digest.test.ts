import { createHash } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { afterEach, expect, it, vi } from 'vitest';
import { sha256 } from '../../src/api/digest';

afterEach(() => vi.unstubAllGlobals());

const reference = (value: string) =>
  createHash('sha256').update(value, 'utf8').digest('hex');

it('gives the published value of the standard for its own short message', () => {
  expect(sha256('abc')).toBe(
    'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
  );
});

it('agrees with the platform at every length around the block edges', () => {
  for (let length = 0; length <= 200; length += 1) {
    const value = 'q'.repeat(length);
    expect(sha256(value), String(length)).toBe(reference(value));
  }
});

it('agrees for Arabic, for a long text and for signs outside the basic plane', () => {
  for (const value of [
    'الخليج الغربي',
    '\u{1F5FA} خريطة',
    JSON.stringify({ a: 'ب'.repeat(5000) }),
  ])
    expect(sha256(value)).toBe(reference(value));
});

it('needs nothing that only a secure address has', () => {
  vi.stubGlobal('crypto', undefined);
  expect(sha256('ma1/a')).toBe(reference('ma1/a'));
});

it('is the only way the page hashes', () => {
  const root = join(process.cwd(), 'src');
  const users = readdirSync(root, { recursive: true, encoding: 'utf8' })
    .filter((name) => /\.tsx?$/.test(name))
    .filter((name) =>
      /crypto\s*\.\s*subtle/.test(readFileSync(join(root, name), 'utf8')),
    );
  expect(users).toEqual([]);
});
