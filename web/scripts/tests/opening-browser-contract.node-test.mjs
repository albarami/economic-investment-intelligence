import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const webRoot = fileURLToPath(new URL('../..', import.meta.url));
const stub = new URL('./fixtures/opening-timeout-stub.mjs', import.meta.url);
const run = spawnSync(
  process.execPath,
  [
    '--test',
    '--test-reporter=tap',
    '--import',
    stub.href,
    'scripts/tests/opening-browser.node-test.mjs',
  ],
  {
    cwd: webRoot,
    encoding: 'utf8',
    // Do not inherit Node's parent test-runner context into the TAP child.
    env: { PATH: process.env.PATH ?? '', LANG: 'C' },
  },
);

test('opening proofs launch separately in order with their own 600 s limits', () => {
  assert.ifError(run.error);
  assert.equal(run.status, 1, run.stdout + run.stderr);
  assert.match(run.stdout, /code: 'ERR_ASSERTION'/);
  const launches = [...run.stdout.matchAll(/^# launch (.+)$/gm)].map((match) =>
    JSON.parse(match[1]),
  );
  assert.deepEqual(
    launches,
    ['audit', 'e2e'].map((spec) => [
      [
        'test',
        '--config',
        'playwright.opening.config.ts',
        `${spec}/opening.spec.ts`,
      ],
      600_000,
    ]),
  );
});

test('opening proofs report a distinct exact timeout reason for each spec', () => {
  const messages = [
    ...run.stdout.matchAll(/opening_\w*timeout: no result within \d+ ms/g),
  ].map((match) => match[0]);
  assert.deepEqual(messages, [
    'opening_audit_proof_timeout: no result within 600000 ms',
    'opening_e2e_proof_timeout: no result within 600000 ms',
  ]);
});
