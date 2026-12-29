import fs from 'node:fs';
import { readStart } from '../process-start.mjs';

export { readStart } from '../process-start.mjs';

export function remember(file) {
  const fields = fs.readFileSync(file, 'utf8').trim().split(/\s+/);
  const pid = Number(fields[0]);
  const start = fields[1];
  const valid =
    fields.length === 2 &&
    Number.isInteger(pid) &&
    pid > 1 &&
    /^\d+$/.test(start ?? '');
  return { pid, start: valid ? start : null };
}

export function alive(record) {
  return record.start !== null && readStart(record.pid) === record.start;
}

export function endLeaks(records) {
  let leaked = false;
  for (const record of records) {
    if (record.start === null) {
      leaked = true;
      continue;
    }
    // Read again immediately before sending: a reused number is no leak.
    if (readStart(record.pid) !== record.start) continue;
    try {
      process.kill(record.pid, 'SIGKILL');
      leaked = true;
    } catch (error) {
      if (error.code !== 'ESRCH') throw error;
    }
  }
  if (leaked) throw new Error('a child was still running');
}
