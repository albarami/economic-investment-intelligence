import { afterEach, expect, it, vi } from 'vitest';

import { GLYPH_TEMPLATE, extractStyle } from '../../src/stage/basemap';
import { EXTRACT_URL } from '../../src/app/App';

/** S3-T27 (71072c453): the extract style reads its glyphs from the same origin. */
const ORIGIN = 'http://map.test';

afterEach(() => {
  vi.unstubAllGlobals();
});

it('uses an absolute same-origin glyph template for the mounted extract', () => {
  vi.stubGlobal('location', { origin: ORIGIN });
  expect(GLYPH_TEMPLATE).toBe('/fonts/{fontstack}/{range}.pbf');
  for (const theme of ['dark', 'light'] as const) {
    const style = extractStyle({
      theme,
      language: 'en',
      extractUrl: EXTRACT_URL,
    });
    expect(style.glyphs).toBe(`${ORIGIN}/fonts/{fontstack}/{range}.pbf`);
  }
});

it('refuses a glyph template without a page origin', () => {
  vi.stubGlobal('location', { origin: '' });
  expect(() =>
    extractStyle({ theme: 'dark', language: 'en', extractUrl: EXTRACT_URL }),
  ).toThrow('glyph template needs a page origin');
});
