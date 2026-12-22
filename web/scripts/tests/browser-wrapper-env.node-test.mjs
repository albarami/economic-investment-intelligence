import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

for (const wrapper of [
  'answer-browser.node-test.mjs',
  'map-browser.node-test.mjs',
]) {
  test(`${wrapper} keeps the uv cache and offline environment`, () => {
    const source = readFileSync(new URL(wrapper, import.meta.url), 'utf8');
    assert.match(
      source,
      /UV_CACHE_DIR:\s*process\.env\.UV_CACHE_DIR \?\?\s*path\.join\(ROOT, '\.overnight', 'tmp', 'uv-cache'\)/,
    );
    assert.match(source, /UV_OFFLINE: '1'/);
  });
}
