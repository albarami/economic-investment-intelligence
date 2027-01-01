import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { test } from 'node:test';

// The opening proofs are five sequential runs: the audit is in three because
// the remaining cases after the word en ran past the 600 s limit; those
// remaining cases split by the word dark, then the other remaining cases,
// and the end-to-end proofs of the opening and of the pressed place.
// On 23 December the build machine took 314 s for 54 audit cases, and the
// hosted machine stopped that one audit run at 600 s. On 24 December the
// build machine took 439 s for 82 audit cases. Each run keeps its own 600 s
// limit so a slow hosted machine cannot stop a still-correct audit, and a
// timeout still names the stalled run.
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
