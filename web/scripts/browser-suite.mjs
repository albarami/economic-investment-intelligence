import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { test } from 'node:test';

// Locally the opening audit took 213.2 s and the end-to-end proof took 151.1 s.
// Hosted web-checks took 1.24× as long on PR 387 as on main. Give each proof
// its own budget so a timeout identifies the stalled spec.
const LIMIT_MS = 600_000;

export function browserSuite(label, config, timeoutReason) {
  test(label, () => {
    const run = spawnSync(
      process.execPath,
      [
        path.resolve('node_modules/playwright/cli.js'),
        'test',
        '--config',
        ...(Array.isArray(config) ? config : [config]),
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
        `${timeoutReason}: no result within ${LIMIT_MS} ms\n` +
          (run.stdout ?? '') +
          (run.stderr ?? ''),
      );
    assert.equal(run.status, 0, run.stdout + run.stderr);
  });
}
