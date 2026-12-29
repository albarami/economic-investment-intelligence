/** Start and stop the public opening server as one process group. */
import { spawn } from 'node:child_process';
import fs from 'node:fs';

// One bounded grace step between SIGTERM and SIGKILL; never unbounded.
const STOP_WAIT_MS = 5000;

// proc -> its synchronous worker-exit guard, removed by a normal stop.
const exitGuards = new Map();
const identities = new WeakMap();

function statOf(pid) {
  try {
    const text = fs.readFileSync(`/proc/${pid}/stat`, 'utf8');
    const fields = text
      .slice(text.lastIndexOf(')') + 2)
      .trim()
      .split(/\s+/);
    return {
      start: fields[19],
      group: Number(fields[2]),
      session: Number(fields[3]),
    };
  } catch (error) {
    if (error.code === 'ENOENT' || error.code === 'ESRCH') return null;
    throw error;
  }
}

// A surviving group/session keeps its leader's number reserved after Node reaps
// that leader. A new leader at the number is always checked against startup.
export function groupAlive(record) {
  if (!record || !record.start) return false;
  const leader = statOf(record.pid);
  if (leader !== null) return leader.start === record.start;
  return fs.readdirSync('/proc').some((name) => {
    if (!/^\d+$/.test(name)) return false;
    const member = statOf(Number(name));
    return (
      member !== null &&
      member.group === record.pid &&
      member.session === record.pid
    );
  });
}

export function signalGroup(proc, signal) {
  const record = identities.get(proc);
  if (!groupAlive(record)) return;
  try {
    process.kill(-record.pid, signal);
  } catch (error) {
    if (error.code !== 'ESRCH') throw error;
  }
}

function waitForExit(proc, ms) {
  return new Promise((resolve) => {
    if (proc.exitCode !== null || proc.signalCode !== null) {
      resolve();
      return;
    }
    const done = () => {
      clearTimeout(timer);
      proc.removeListener('exit', done);
      proc.removeListener('error', done);
      resolve();
    };
    const timer = setTimeout(done, ms);
    proc.once('exit', done);
    proc.once('error', done);
  });
}

/**
 * Spawn `command` detached so it leads its own process group, and register a
 * synchronous exit guard that SIGKILLs the group if this process exits by any
 * path before a normal stop.
 */
export function startServerGroup(command, args, options) {
  const proc = spawn(command, args, { ...options, detached: true });
  if (proc.pid !== undefined) {
    identities.set(proc, { pid: proc.pid, start: statOf(proc.pid)?.start });
  }
  // The group never holds the worker's event loop open; the exit guard is
  // the only owner of its teardown.
  proc.unref();
  const reap = () => signalGroup(proc, 'SIGKILL');
  exitGuards.set(proc, reap);
  process.on('exit', reap);
  return proc;
}

/**
 * Signal the whole group: SIGTERM, one bounded wait, then SIGKILL. Removes
 * the exit guard, and always settles inside two waits.
 */
export async function stopServerGroup(proc) {
  const reap = exitGuards.get(proc);
  try {
    signalGroup(proc, 'SIGTERM');
    await waitForExit(proc, STOP_WAIT_MS);
    signalGroup(proc, 'SIGKILL');
    await waitForExit(proc, STOP_WAIT_MS);
  } finally {
    if (reap !== undefined) {
      process.removeListener('exit', reap);
      exitGuards.delete(proc);
    }
  }
}
