import fs from 'node:fs';
import path from 'node:path';

export function readStart(pid, procRoot = '/proc') {
  if (!Number.isInteger(pid) || pid <= 1) return null;
  try {
    const text = fs.readFileSync(
      path.join(procRoot, String(pid), 'stat'),
      'utf8',
    );
    const fields = text
      .slice(text.lastIndexOf(')') + 2)
      .trim()
      .split(/\s+/);
    return /^\d+$/.test(fields[19] ?? '') ? fields[19] : null;
  } catch (error) {
    if (error.code === 'ENOENT' || error.code === 'ESRCH') return null;
    throw error;
  }
}
