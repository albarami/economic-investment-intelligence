/** Start and stop the public opening server as one process group. */
import { spawn } from 'node:child_process';

// One bounded grace step between SIGTERM and SIGKILL; never unbounded.
const STOP_WAIT_MS = 5000;

// proc -> its synchronous worker-exit guard, removed by a normal stop.
const exitGuards = new Map();

function signalGroup(proc, signal) {
  if (proc.pid === undefined) return;
  try {
    process.kill(-proc.pid, signal);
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
