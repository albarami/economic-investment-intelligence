import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { test } from 'node:test';

import {
  STRUCTURED_ADDRESS_PATH,
  assertRelative,
  postStructuredAddress,
} from '../../src/api/address-search.mjs';

const WEB = path.resolve(import.meta.dirname, '../..');

test('the poster uses the relative path and puts the text in the body only', async () => {
  const seen = [];
  const fetchImpl = async (url, options) => {
    seen.push({ url, options });
    return {
      ok: true,
      async json() {
        return { results: [] };
      },
    };
  };
  await postStructuredAddress('07', '045', '0012', fetchImpl);
  assert.equal(seen.length, 1);
  assert.equal(seen[0].url, '/api/address-search/structured');
  assert.equal(seen[0].url, STRUCTURED_ADDRESS_PATH);
  assert.equal(seen[0].url.includes('://'), false);
  assert.equal(seen[0].url.includes('0012'), false);
  assert.equal(seen[0].options.method, 'POST');
  assert.equal(
    seen[0].options.body,
    '{"zone":"07","street":"045","building":"0012"}',
  );
});

test('an absolute url and text in the url are refused', () => {
  assert.throws(
    () => assertRelative('https://example.test/api/address-search', 'SYN-lane'),
    /absolute URL/,
  );
  assert.throws(
    () => assertRelative('/api/address-search?text=SYN-lane', 'SYN-lane'),
    /text in URL/,
  );
});

test('a failed request keeps upstream text out of the page', async () => {
  assert.equal(
    await postStructuredAddress('07', '045', '0012', async () => ({
      ok: false,
      json: () => ({ message: 'SYN-private' }),
    })),
    null,
  );
});

test('a structured search write nothing to browser local storage', async () => {
  const writes = [];
  const storage = {
    setItem(key, value) {
      writes.push(`${key}=${value}`);
    },
    getItem() {
      return null;
    },
    removeItem(key) {
      writes.push(`remove:${key}`);
    },
    clear() {
      writes.push('clear');
    },
  };
  const previousStorage = globalThis.localStorage;
  const previousWindow = globalThis.window;
  globalThis.localStorage = storage;
  globalThis.window = { localStorage: storage };
  try {
    await postStructuredAddress('07', '045', '0012', async () => ({
      ok: true,
      json: () => ({ status: 'not-found', candidates: [] }),
    }));
    assert.deepEqual(writes, []);
  } finally {
    globalThis.localStorage = previousStorage;
    globalThis.window = previousWindow;
  }
});

test('the control source does not call fetch and the markers stay', () => {
  const control = fs.readFileSync(
    path.join(WEB, 'src/controls/AddressSearch.tsx'),
    'utf8',
  );
  assert.equal(/\bfetch\b/.test(control), false);
  assert.equal(fs.existsSync(path.join(WEB, 'src/api/.gitkeep')), true);
  assert.equal(fs.existsSync(path.join(WEB, 'src/controls/.gitkeep')), true);
});
