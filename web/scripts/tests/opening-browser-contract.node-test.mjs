import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const webRoot = fileURLToPath(new URL('../..', import.meta.url));
const stub = new URL('./fixtures/opening-timeout-stub.mjs', import.meta.url);
const playwrightCli = fileURLToPath(
  new URL('../../node_modules/playwright/cli.js', import.meta.url),
);
const stubRun = (file) =>
  spawnSync(
    process.execPath,
    ['--test', '--test-reporter=tap', '--import', stub.href, file],
    {
      cwd: webRoot,
      encoding: 'utf8',
      // Do not inherit Node's parent test-runner context into the TAP child.
      env: { PATH: process.env.PATH ?? '', LANG: 'C' },
    },
  );
const runs = [
  stubRun('scripts/tests/opening-browser.node-test.mjs'),
  stubRun('scripts/tests/answer-width-browser.node-test.mjs'),
];

function stubLaunches(from = runs) {
  const output = from.map((run) => run.stdout).join('');
  // Node's TAP reporter doubles every backslash in a comment line.
  return [...output.matchAll(/^# launch (.+)$/gm)].map((match) =>
    JSON.parse(match[1].replaceAll('\\\\', '\\')),
  );
}

function listedTitles(output) {
  const titles = [];
  for (const line of output.split('\n')) {
    const at = line.indexOf('] › ');
    if (at === -1) continue;
    const rest = line.slice(at + 4);
    const sep = rest.indexOf(' › ');
    titles.push(sep === -1 ? rest.trim() : rest.slice(sep + 3).trim());
  }
  return titles;
}

function listCases(args) {
  const listed = spawnSync(
    process.execPath,
    [playwrightCli, ...args, '--list'],
    {
      cwd: webRoot,
      encoding: 'utf8',
      env: { PATH: process.env.PATH ?? '', LANG: 'C' },
    },
  );
  const titles = listedTitles(listed.stdout);
  // Playwright --list exits 1 when a grep matches no case; the partition
  // test then names the cases that fell in no run.
  if (
    listed.status !== 0 &&
    titles.length === 0 &&
    listed.stdout.includes('Total: 0 tests')
  ) {
    return titles;
  }
  assert.equal(listed.status, 0, listed.stdout + listed.stderr);
  return titles;
}

test('opening proofs launch separately in order with their own 600 s limits', () => {
  for (const run of runs) {
    assert.ifError(run.error);
    assert.equal(run.status, 1, run.stdout + run.stderr);
    assert.match(run.stdout, /code: 'ERR_ASSERTION'/);
  }
  // Five runs stand in the opening file, one in the file of the answer width.
  assert.deepEqual(
    runs.map((run) => stubLaunches([run]).length),
    [5, 1],
  );
  const launches = stubLaunches();
  assert.deepEqual(launches, [
    [
      [
        'test',
        '--config',
        'playwright.opening.config.ts',
        'audit/opening.spec.ts',
        '--grep',
        '\\ben\\b',
      ],
      600_000,
    ],
    [
      [
        'test',
        '--config',
        'playwright.opening.config.ts',
        'audit/opening.spec.ts',
        '--grep',
        '\\bdark\\b',
        '--grep-invert',
        '\\ben\\b',
      ],
      600_000,
    ],
    [
      [
        'test',
        '--config',
        'playwright.opening.config.ts',
        'audit/opening.spec.ts',
        '--grep-invert',
        '\\b(en|dark)\\b',
      ],
      600_000,
    ],
    [
      [
        'test',
        '--config',
        'playwright.opening.config.ts',
        'e2e/opening.spec.ts',
      ],
      600_000,
    ],
    [
      ['test', '--config', 'playwright.opening.config.ts', 'e2e/press.spec.ts'],
      600_000,
    ],
    [
      [
        'test',
        '--config',
        'playwright.opening.config.ts',
        'audit/riders-sizes.spec.ts',
      ],
      600_000,
    ],
    [
      [
        'test',
        '--config',
        'playwright.opening.config.ts',
        'audit/sideways.spec.ts',
        // Playwright empties its output folder at each start. This run can
        // stand beside an opening run, so it never shares that folder.
        '--output',
        '../.overnight/tmp/S3-T39-answer-width-results',
      ],
      600_000,
    ],
  ]);
});

test('opening proofs report a distinct exact timeout reason for each spec', () => {
  const messages = runs.flatMap((run) =>
    [
      ...run.stdout.matchAll(/opening_\w*timeout: no result within \d+ ms/g),
    ].map((match) => match[0]),
  );
  assert.deepEqual(messages, [
    'opening_audit_en_proof_timeout: no result within 600000 ms',
    'opening_audit_rest_dark_proof_timeout: no result within 600000 ms',
    'opening_audit_rest_others_proof_timeout: no result within 600000 ms',
    'opening_e2e_proof_timeout: no result within 600000 ms',
    'opening_press_proof_timeout: no result within 600000 ms',
    'opening_national_proof_timeout: no result within 600000 ms',
    'opening_sideways_proof_timeout: no result within 600000 ms',
  ]);
});

test('the three audit launches partition every opening audit case by title', () => {
  const launches = stubLaunches();
  const auditLaunches = launches.filter((entry) =>
    entry[0].includes('audit/opening.spec.ts'),
  );
  assert.equal(
    auditLaunches.length,
    3,
    'the runner must print three audit launches',
  );
  const listed = auditLaunches.map((launch) => listCases(launch[0]));
  const whole = listCases([
    'test',
    '--config',
    'playwright.opening.config.ts',
    'audit/opening.spec.ts',
  ]);
  const assigned = listed.flat();
  const leftOut = whole.filter((title) => !assigned.includes(title));
  assert.deepEqual(leftOut, [], `cases left out: ${leftOut.join(' | ')}`);
  const shared = assigned.filter(
    (title, index) => assigned.indexOf(title) !== index,
  );
  assert.deepEqual(shared, [], `cases in two runs: ${shared.join(' | ')}`);
  for (const [index, titles] of listed.entries()) {
    assert.ok(titles.length > 0, `audit list ${index + 1} is empty`);
  }
  assert.deepEqual([...assigned].sort(), [...whole].sort());
  // A case that is dropped must be a decision, so the whole list is pinned.
  const OPENING_AUDIT_CASE_COUNT = 130;
  assert.equal(whole.length, OPENING_AUDIT_CASE_COUNT);
});

test('the pressed card suite is exactly the named browser cases', () => {
  // A case that is dropped or exchanged must be a decision, so each is named.
  const ground = 'a press on the ground chooses that point and shows the card';
  const sheet = 'the card keeps inside its sheet';
  const pin = 'the pin and the keyboard target stand on the ground they name';
  const expected = [
    `${ground} (en)`,
    `${ground} (ar)`,
    'a drag, a wheel zoom and a double press choose nothing',
    'the keyboard target moves with the arrows and Enter chooses, never mirrored',
    'a second press offers compare, change and cancel, and compares side by side',
    `${sheet} (3413x1440 en)`,
    `${sheet} (3413x1440 ar)`,
    `${sheet} (2560x1440 en)`,
    `${sheet} (2560x1440 ar)`,
    `${sheet} (1920x1080 en)`,
    `${sheet} (1920x1080 ar)`,
    `${sheet} (1440x900 en)`,
    `${sheet} (1440x900 ar)`,
    `${sheet} (390x844 en)`,
    `${sheet} (390x844 ar)`,
    `${pin} (3413x1440 en)`,
    `${pin} (3413x1440 ar)`,
    `${pin} (1920x1080 en)`,
    `${pin} (1920x1080 ar)`,
    `${pin} (844x390 en)`,
    `${pin} (844x390 ar)`,
    `${pin} (390x844 en)`,
    `${pin} (390x844 ar)`,
  ];
  const cases = listCases([
    'test',
    '--config',
    'playwright.opening.config.ts',
    'e2e/press.spec.ts',
  ]);
  assert.deepEqual([...cases].sort(), [...expected].sort());
});
