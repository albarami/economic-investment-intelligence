import { afterEach, expect, it, vi } from 'vitest';

import { extractStyle } from '../../src/stage/basemap';
import { EXTRACT_URL } from '../../src/app/App';

/** The same-origin template itself is covered by basemap.test.ts (S3-T27). */
afterEach(() => {
  vi.unstubAllGlobals();
});

it('refuses a glyph template without a page origin', () => {
  vi.stubGlobal('location', { origin: '' });
  expect(() =>
    extractStyle({ theme: 'dark', language: 'en', extractUrl: EXTRACT_URL }),
  ).toThrow('glyph template needs a page origin');
});
