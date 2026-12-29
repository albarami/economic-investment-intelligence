import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { alive, endLeaks, readStart, remember } from './own-process.mjs';

async function fixture(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'own-process-'));
  const child = spawn(
    process.execPath,
    [
      '-e',
      `
    const fs = require('node:fs');
    const text = fs.readFileSync('/proc/self/stat', 'utf8');
    process.stdout.write(process.pid + ' ' + text.slice(text.lastIndexOf(')') + 2).split(' ')[19] + '\\n');
    setInterval(() => {}, 1000);
  `,
    ],
    {
      env: { PATH: process.env.PATH },
      stdio: ['ignore', 'pipe', 'inherit'],
    },
  );
  t.after(async () => {
    if (child.exitCode === null && child.signalCode === null) {
      child.kill('SIGKILL');
      await once(child, 'exit');
    }
    fs.rmSync(dir, { recursive: true, force: true });
  });
  const [chunk] = await once(child.stdout, 'data');
  const file = path.join(dir, 'pid');
  fs.writeFileSync(file, chunk);
  return { child, file };
}

test('T1 an own leaking child is reported and ended', async (t) => {
  const { child, file } = await fixture(t);
  const record = remember(file);
  const ended = once(child, 'exit');
  assert.throws(() => endLeaks([record]), /a child was still running/);
  await ended;
  assert.equal(alive(record), false);
});

test('T2 a stranger under the remembered number is left alive without a leak', async (t) => {
  const { child, file } = await fixture(t);
  const [pid, start] = fs.readFileSync(file, 'utf8').trim().split(' ');
  fs.writeFileSync(file, `${pid} ${BigInt(start) + 1n}\n`);
  const record = remember(file);
  assert.equal(alive(record), false);
  assert.doesNotThrow(() => endLeaks([record]));
  assert.equal(child.exitCode, null);
  assert.equal(child.signalCode, null);
  assert.equal(readStart(child.pid), start);
});

test('T3 a number without a start time fails closed without signalling', async (t) => {
  const { child, file } = await fixture(t);
  fs.writeFileSync(file, String(child.pid));
  const record = remember(file);
  assert.throws(() => endLeaks([record]), /a child was still running/);
  assert.equal(child.exitCode, null);
  assert.equal(child.signalCode, null);
  assert.notEqual(readStart(child.pid), null);
});

test('T8 start ticks follow the last bracket of a spaced bracketed comm', (t) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'own-stat-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  fs.mkdirSync(path.join(dir, '42'));
  const fields = ['S', ...Array(18).fill('0'), '739', '0'];
  fs.writeFileSync(
    path.join(dir, '42', 'stat'),
    `42 (odd ) [ name) ${fields.join(' ')}\n`,
  );
  assert.equal(readStart(42, dir), '739');
});

test('T3 malformed identity fields fail closed without signalling', async (t) => {
  const { child, file } = await fixture(t);
  const [pid, start] = fs.readFileSync(file, 'utf8').trim().split(' ');
  for (const text of [
    `0 ${start}`,
    `-3 ${start}`,
    `bad ${start}`,
    `${pid} bad`,
    `${pid} ${start} extra`,
  ]) {
    fs.writeFileSync(file, text);
    assert.throws(
      () => endLeaks([remember(file)]),
      /a child was still running/,
    );
    assert.equal(child.exitCode, null);
    assert.equal(child.signalCode, null);
  }
});
