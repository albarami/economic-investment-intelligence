import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
} from 'node:fs';
import path from 'node:path';
import { test } from 'node:test';
import { pathToFileURL } from 'node:url';
import { startServerGroup, stopServerGroup } from '../e2e/opening-server.mjs';

const WEB = path.resolve(import.meta.dirname, '../..');
const TMP = path.resolve(WEB, '../.overnight/tmp');
const HELPER_URL = pathToFileURL(
  path.join(WEB, 'tests', 'e2e', 'opening-server.mjs'),
).href;
const BOUND_MS = 10_000;
const POLL_MS = 50;
const SLEEPER = 'setInterval(() => {}, 1e9)';

// Eval'd children: a leader that sleeps, spawns a grandchild sleeper inside
// its own process group and records the grandchild pid in `pidFile`, so a
// test can prove a group signal reached more than the leader.
const leaderScript = (pidFile) =>
  `const c = require('node:child_process').spawn(` +
  `process.execPath, ['-e', '${SLEEPER}'], { stdio: 'ignore' });` +
  `require('node:fs').writeFileSync(${JSON.stringify(pidFile)}, String(c.pid));` +
  SLEEPER;
const exitingLeaderScript = (pidFile) =>
  `const c = require('node:child_process').spawn(` +
  `process.execPath, ['-e', '${SLEEPER}'], { stdio: 'ignore' });` +
  `c.unref();` +
  `require('node:fs').writeFileSync(${JSON.stringify(pidFile)}, String(c.pid));`;
// Records 'R' once the SIGTERM handler is installed, then 'T' if it fires.
const termSpyScript = (marker) =>
  `const fs = require('node:fs');` +
  `process.on('SIGTERM', () => {` +
  `fs.writeFileSync(${JSON.stringify(marker)}, 'T');` +
  `process.exit(0);` +
  `});` +
  `fs.writeFileSync(${JSON.stringify(marker)}, 'R');` +
  SLEEPER;
// Ignores SIGTERM and records 'R' once that handler is installed.
const termDeafScript = (marker) =>
  `process.on('SIGTERM', () => {});` +
  `require('node:fs').writeFileSync(${JSON.stringify(marker)}, 'R');` +
  SLEEPER;

// A simulated worker: starts a group through the helper, reports the leader
// pid (which is the group id) and dies by process.exit without calling stop.
const workerScript = (pidFile) =>
  `const { startServerGroup } = await import(${JSON.stringify(HELPER_URL)});` +
  `const proc = startServerGroup(` +
  `process.execPath,` +
  `['-e', ${JSON.stringify(leaderScript(pidFile))}],` +
  `{ stdio: 'ignore' });` +
  `process.stdout.write(String(proc.pid) + '\\n');` +
  `process.stdin.once('data', () => process.exit(0));`;

function alive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

function groupAlive(pgid) {
  return alive(-pgid);
}

async function poll(fn) {
  const deadline = Date.now() + BOUND_MS;
  while (Date.now() < deadline) {
    if (fn()) return true;
    await new Promise((resolve) => setTimeout(resolve, POLL_MS));
  }
  return fn();
}

function tmpdir() {
  mkdirSync(TMP, { recursive: true });
  return mkdtempSync(path.join(TMP, 'opening-server-'));
}

async function readLine(stream) {
  let text = '';
  for await (const chunk of stream) {
    text += chunk;
    if (text.includes('\n')) return text;
  }
  return text;
}

test('a worker exit without stop reaps the whole detached group', async () => {
  const dir = tmpdir();
  try {
    const pidFile = path.join(dir, 'grandchild.pid');
    const worker = spawn(
      process.execPath,
      ['--input-type=module', '--eval', workerScript(pidFile)],
      { stdio: ['pipe', 'pipe', 'inherit'] },
    );
    try {
      const pgid = Number(await readLine(worker.stdout));
      assert.ok(Number.isInteger(pgid) && pgid > 0, `leader pid: ${pgid}`);
      assert.equal(
        await poll(() => groupAlive(pgid)),
        true,
        'group did not form',
      );
      assert.equal(
        await poll(() => existsSync(pidFile)),
        true,
        'no grandchild',
      );
      const grandchild = Number(readFileSync(pidFile, 'utf8'));
      assert.notEqual(grandchild, pgid);
      worker.stdin.write('\n');
      const [code, signal] = await once(worker, 'exit');
      assert.equal(code, 0);
      assert.equal(signal, null);
      assert.equal(
        await poll(() => !groupAlive(pgid)),
        true,
        'a group member survived the worker exit',
      );
      assert.equal(alive(grandchild), false, 'grandchild survived');
    } finally {
      if (worker.exitCode === null) worker.kill('SIGKILL');
    }
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('stop reaps the leader and its grandchild and lifts the exit guard', async () => {
  const dir = tmpdir();
  try {
    const pidFile = path.join(dir, 'grandchild.pid');
    const listenersBefore = process.listenerCount('exit');
    const proc = startServerGroup(
      process.execPath,
      ['-e', leaderScript(pidFile)],
      { stdio: 'ignore' },
    );
    const pgid = proc.pid;
    assert.ok(typeof pgid === 'number' && pgid > 0);
    assert.equal(
      await poll(() => groupAlive(pgid)),
      true,
      'group did not form',
    );
    assert.equal(await poll(() => existsSync(pidFile)), true, 'no grandchild');
    const grandchild = Number(readFileSync(pidFile, 'utf8'));
    await stopServerGroup(proc);
    assert.equal(alive(pgid), false, 'leader survived');
    assert.equal(
      await poll(() => !alive(grandchild)),
      true,
      'grandchild survived',
    );
    assert.equal(
      await poll(() => !groupAlive(pgid)),
      true,
      'a group member survived',
    );
    assert.equal(
      process.listenerCount('exit'),
      listenersBefore,
      'exit guard left behind',
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('stop signals the group with SIGTERM before it escalates', async () => {
  const dir = tmpdir();
  try {
    const marker = path.join(dir, 'term.txt');
    const proc = startServerGroup(
      process.execPath,
      ['-e', termSpyScript(marker)],
      { stdio: 'ignore' },
    );
    assert.equal(
      await poll(
        () => existsSync(marker) && readFileSync(marker, 'utf8') === 'R',
      ),
      true,
      'handler not installed',
    );
    await stopServerGroup(proc);
    assert.equal(readFileSync(marker, 'utf8'), 'T');
    assert.equal(await poll(() => !groupAlive(proc.pid)), true);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('stop escalates to SIGKILL when the leader ignores SIGTERM', async () => {
  const dir = tmpdir();
  try {
    const marker = path.join(dir, 'ready.txt');
    const proc = startServerGroup(
      process.execPath,
      ['-e', termDeafScript(marker)],
      { stdio: 'ignore' },
    );
    assert.equal(
      await poll(() => existsSync(marker)),
      true,
      'handler not installed',
    );
    await stopServerGroup(proc);
    assert.equal(
      await poll(() => !groupAlive(proc.pid)),
      true,
      'a group member survived the escalation',
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('stop reaps a grandchild after the leader already exited', async () => {
  const dir = tmpdir();
  try {
    const pidFile = path.join(dir, 'grandchild.pid');
    const proc = startServerGroup(
      process.execPath,
      ['-e', exitingLeaderScript(pidFile)],
      { stdio: 'ignore' },
    );
    // An unref'd child's exit does not hold the loop open; poll instead.
    assert.equal(await poll(() => proc.exitCode !== null), true, 'leader ran');

    assert.equal(await poll(() => existsSync(pidFile)), true, 'no grandchild');
    const grandchild = Number(readFileSync(pidFile, 'utf8'));
    assert.equal(
      await poll(() => groupAlive(proc.pid)),
      true,
      'grandchild is not in the group',
    );
    await stopServerGroup(proc);
    assert.equal(
      await poll(() => !groupAlive(proc.pid)),
      true,
      'grandchild survived',
    );
    assert.equal(await poll(() => !alive(grandchild)), true);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('stop settles on a child that never spawned', async () => {
  const proc = startServerGroup('eii-invented-missing-command', [], {
    stdio: 'ignore',
  });
  proc.on('error', () => {});
  await stopServerGroup(proc);
});

test('stop settles on a leader that already exited', async () => {
  const proc = startServerGroup(process.execPath, ['-e', 'process.exit(0)'], {
    stdio: 'ignore',
  });
  assert.equal(await poll(() => proc.exitCode !== null), true, 'leader ran');
  await stopServerGroup(proc);
});
