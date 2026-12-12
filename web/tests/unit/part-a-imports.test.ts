import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { expect, it } from 'vitest';

it('keeps deferred tile layers, loaders and decoders out of Part A source', () => {
  const files = readdirSync('src', {
    recursive: true,
    withFileTypes: true,
  }).filter((entry) => entry.isFile() && /\.[cm]?[jt]sx?$/.test(entry.name));
  for (const file of files) {
    const path = join(file.parentPath, file.name);
    const source = readFileSync(path, 'utf8');
    expect(source, path).not.toMatch(
      /Tile3DLayer|Tiles3DLoader|@loaders\.gl|draco|basis_transcoder/,
    );
  }
});

it('keeps the deferred renderer reason bilingual and Arabic pending native review', () => {
  const en = JSON.parse(readFileSync('src/i18n/en.json', 'utf8'));
  const ar = JSON.parse(readFileSync('src/i18n/ar.json', 'utf8'));
  expect(en.strings['mapModes.renderer_unavailable']).toBe(
    'Renderer unavailable',
  );
  expect(ar.strings['mapModes.renderer_unavailable']).toBe(
    'عارض المشهد غير متاح',
  );
  expect(ar.review['mapModes.renderer_unavailable']).toBe(
    'pending-native-review',
  );
});
