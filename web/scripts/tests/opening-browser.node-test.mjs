import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { test } from 'node:test';

// Twice the observed whole run inside test:checks (about 270 s), so a stalled
// proof ends with a named reason long before the web-checks lane does.
const LIMIT_MS = 600_000;

test('S3-T10 built opening and audit browser proofs', () => {
  const run = spawnSync(
    process.execPath,
    [
      path.resolve('node_modules/playwright/cli.js'),
      'test',
      '--config',
      'playwright.opening.config.ts',
    ],
    {
      cwd: process.cwd(),
      encoding: 'utf8',
      env: {
        PATH: process.env.PATH ?? '',
        HOME: process.env.HOME ?? '',
        TMPDIR: process.env.TMPDIR ?? '',
        TMP: process.env.TMP ?? '',
        TEMP: process.env.TEMP ?? '',
        LANG: process.env.LANG ?? 'C',
        PLAYWRIGHT_BROWSERS_PATH: path.resolve('../data/tools/playwright'),
        UV_CACHE_DIR:
          process.env.UV_CACHE_DIR ??
          path.resolve('../.overnight/tmp/uv-cache'),
        EII_DECISION_PROVIDER: 'none',
        UV_OFFLINE: '1',
      },
      timeout: LIMIT_MS,
    },
  );
  if (run.error?.code === 'ETIMEDOUT')
    assert.fail(
      `opening_proof_timeout: no result within ${LIMIT_MS} ms\n` +
        (run.stdout ?? '') +
        (run.stderr ?? ''),
    );
  assert.equal(run.status, 0, run.stdout + run.stderr);
});
