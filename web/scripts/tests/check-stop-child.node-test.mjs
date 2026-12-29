import assert from 'node:assert/strict';
import test from 'node:test';
import { once } from 'node:events';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { readStart } from './own-process.mjs';
import { startChild, stopChild } from '../dev-server-process.mjs';

const HANG_MS = 200;

function exitingChild(field) {
  const child = {
    pid: process.pid,
    processStart: readStart(process.pid),
    exitCode: null,
    signalCode: null,
    kills: [],
    listened: 0,
    kill(signal) {
      child.kills.push(signal);
      if (field === 'exitCode') child.exitCode = 0;
      if (field === 'signalCode') child.signalCode = signal;
    },
    once() {
      child.listened += 1;
    },
    removeListener() {},
  };
  return child;
}

function listeningChild() {
  const child = {
    pid: process.pid,
    processStart: readStart(process.pid),
    exitCode: null,
    signalCode: null,
    kills: [],
    listened: 0,
    kill(signal) {
      child.kills.push(signal);
    },
    once(event, onExit) {
      child.listened += 1;
      queueMicrotask(() => {
        child.exitCode = 0;
        onExit();
      });
    },
    removeListener() {},
  };
  return child;
}

async function settle(child) {
  let timer;
  const hung = new Promise((resolve) => {
    timer = setTimeout(() => resolve('hung'), HANG_MS);
  });
  try {
    return await Promise.race([stopChild(child).then(() => 'done'), hung]);
  } finally {
    clearTimeout(timer);
  }
}

test('stopChild settles when kill records one exit field', async () => {
  for (const field of ['exitCode', 'signalCode']) {
    const child = exitingChild(field);
    const result = await settle(child);
    assert.equal(result, 'done', field);
    assert.deepEqual(child.kills, ['SIGTERM'], field);
    assert.equal(child.listened, 0, field);
  }
});

test('stopChild clears the wait when the child exits', async () => {
  const child = listeningChild();
  const result = await settle(child);
  assert.equal(result, 'done');
  assert.equal(child.listened, 1);
  assert.deepEqual(child.kills, ['SIGTERM']);
});

async function realChild(t, body) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'stop-child-'));
  const bin = path.join(dir, 'child.cjs');
  fs.writeFileSync(bin, body);
  const { child } = startChild({
    bin,
    args: [],
    cwd: dir,
    env: { PATH: process.env.PATH },
  });
  t.after(async () => {
    if (child.exitCode === null && child.signalCode === null) {
      assert.equal(readStart(child.pid), child.processStart);
      child.kill('SIGKILL');
      await once(child, 'exit');
    }
    fs.rmSync(dir, { recursive: true, force: true });
  });
  await once(child.stdout, 'data');
  child.releaseExit = () => fs.writeFileSync(bin + '.go', 'go');
  return child;
}

async function collectedStop(t, expireWait) {
  const body =
    "const fs = require('node:fs'); process.stdout.write('ready'); " +
    "setInterval(() => { if (fs.existsSync(__filename + '.go')) process.exit(0); }, 10);";
  const first = await realChild(t, body);
  const second = await realChild(t, body);
  const sent = t.mock.method(second, 'kill', () => true);
  let stopped;
  first.once('exit', () => {
    assert.equal(second.exitCode, null);
    assert.equal(second.signalCode, null);
    assert.equal(
      readStart(second.pid),
      null,
      'second child must already be collected',
    );
    if (expireWait) t.mock.timers.enable({ apis: ['setTimeout'] });
    stopped = stopChild(second);
    if (expireWait) t.mock.timers.tick(5000);
  });
  first.releaseExit();
  second.releaseExit();
  const deadline = Date.now() + 2000;
  while (Date.now() < deadline) {
    const states = [first, second].map(
      (child) =>
        fs
          .readFileSync(`/proc/${child.pid}/stat`, 'utf8')
          .slice(
            fs
              .readFileSync(`/proc/${child.pid}/stat`, 'utf8')
              .lastIndexOf(')') + 2,
          )
          .split(' ')[0],
    );
    if (states.every((state) => state === 'Z')) break;
  }
  const pauseUntil = Date.now() + 100;
  while (Date.now() < pauseUntil) {
    /* let both exit notifications reach libuv */
  }
  await once(first, 'exit');
  await stopped;
  assert.equal(sent.mock.callCount(), 0);
  assert.equal(second.exitCode, 0);
  if (expireWait) t.mock.timers.reset();
}

test('X4 two collected children send nothing and settle in the same turn', async (t) => {
  await collectedStop(t, false);
});

test('X4 collection is checked again before the last signal', async (t) => {
  await collectedStop(t, true);
});

test('X4 a different start time withholds every signal', async (t) => {
  const child = await realChild(
    t,
    "process.stdout.write('ready'); setTimeout(() => process.exit(0), 100);",
  );
  const start = child.processStart;
  child.processStart = String(BigInt(readStart(child.pid)) + 1n);
  const sent = t.mock.method(child, 'kill', () => true);
  await stopChild(child);
  child.processStart = start;
  assert.equal(sent.mock.callCount(), 0);
  assert.equal(child.exitCode, 0);
});

test('X5 a stubborn real child is ended by the last signal', async (t) => {
  const child = await realChild(
    t,
    "process.on('SIGTERM', () => {}); process.stdout.write('ready'); setInterval(() => {}, 1000);",
  );
  const ended = once(child, 'exit');
  let timer;
  const result = await Promise.race([
    stopChild(child).then(() => 'done'),
    new Promise((resolve) => {
      timer = setTimeout(
        () => resolve('stubborn child survived the last signal'),
        5500,
      );
    }),
  ]);
  clearTimeout(timer);
  assert.equal(result, 'done');
  const [code, sig] = await ended;
  assert.equal(code, null);
  assert.equal(sig, 'SIGKILL');
});

test('X6 unreadable start time refuses to signal by number', async (t) => {
  const read = t.mock.method(fs, 'readFileSync', () => {
    const error = new Error('invented unreadable stat');
    error.code = 'EACCES';
    throw error;
  });
  // No fixture file is read while the start-time reader is replaced.
  const { child } = startChild({
    bin: '-e',
    args: ["process.stdout.write('ready'); setInterval(() => {}, 1000);"],
    cwd: process.cwd(),
    env: { PATH: process.env.PATH },
  });
  read.mock.restore();
  const sent = t.mock.method(child, 'kill', () => true);
  t.after(async () => {
    sent.mock.restore();
    if (child.exitCode === null && child.signalCode === null) {
      child.kill('SIGKILL');
      await once(child, 'exit');
    }
  });
  await once(child.stdout, 'data');
  let timer;
  const result = await Promise.race([
    stopChild(child).then(
      () => 'no refusal',
      (error) => error.message,
    ),
    new Promise((resolve) => {
      timer = setTimeout(
        () => resolve('no refusal within the same turn'),
        HANG_MS,
      );
    }),
  ]);
  clearTimeout(timer);
  assert.equal(
    result,
    'child start time unavailable; refusing to signal by number',
  );
  assert.equal(sent.mock.callCount(), 0);
});
