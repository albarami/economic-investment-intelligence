import { existsSync } from 'node:fs';
import { createServer } from 'node:net';
import { fileURLToPath } from 'node:url';
import { defineConfig } from '@playwright/test';

const PORT_NAME = 'EII_ANSWER_PORT';
const MIN_PORT = 1;
const MAX_PORT = 65535;
const PORT_DIGITS = /^[1-9][0-9]*$/;

function browserHome(moduleUrl: string): string {
  let dir = fileURLToPath(new URL('.', moduleUrl));
  if (dir.endsWith('/')) dir = dir.slice(0, -1);
  for (let step = 0; step < 8; step += 1) {
    if (
      existsSync(`${dir}/pins.toml`) &&
      existsSync(`${dir}/web/package.json`)
    ) {
      return `${dir}/data/tools/playwright`;
    }
    const slash = dir.lastIndexOf('/');
    const parent = slash <= 0 ? dir : dir.slice(0, slash);
    if (parent === dir) break;
    dir = parent;
  }
  throw new Error('repository root was not found');
}

function parseAnswerPort(raw: string | undefined): number {
  if (raw === undefined || raw === '') {
    throw new Error('EII_ANSWER_PORT is missing');
  }
  if (!PORT_DIGITS.test(raw)) {
    throw new Error('EII_ANSWER_PORT is malformed');
  }
  const port = Number(raw);
  if (!Number.isInteger(port) || port < MIN_PORT || port > MAX_PORT) {
    throw new Error('EII_ANSWER_PORT is malformed');
  }
  return port;
}

async function freeAnswerPort(): Promise<number> {
  const port = await new Promise<number>((resolve, reject) => {
    const socket = createServer();
    socket.once('error', reject);
    socket.listen(0, '127.0.0.1', () => {
      const address = socket.address();
      socket.close(() =>
        resolve(typeof address === 'object' && address ? address.port : 0),
      );
    });
  });
  if (port < MIN_PORT) {
    throw new Error('EII_ANSWER_PORT is missing');
  }
  return port;
}

async function answerPort(): Promise<number> {
  if (process.env.TEST_WORKER_INDEX !== undefined) {
    return parseAnswerPort(process.env[PORT_NAME]);
  }
  const port = await freeAnswerPort();
  process.env[PORT_NAME] = String(port);
  return port;
}

process.env.PLAYWRIGHT_BROWSERS_PATH = browserHome(import.meta.url);

const port = await answerPort();
const origin = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: './tests',
  testMatch: [
    '**/answer.spec.ts',
    '**/answer-empty-page.spec.ts',
    '**/answer-figures.spec.ts',
    '**/draw.spec.ts',
    '**/source-geometry.spec.ts',
  ],
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: 'list',
  timeout: 30_000,
  use: {
    baseURL: origin,
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
    locale: 'en-QA',
    timezoneId: 'UTC',
    hasTouch: true,
    serviceWorkers: 'block',
  },
  webServer: {
    command: `npx --no-install vite --host 127.0.0.1 --port ${port} --strictPort`,
    wait: {
      stdout: new RegExp(`Local:\\s+http://127\\.0\\.0\\.1:${port}/`),
    },
    // Playwright takes colour marks out of each piece of output on its own, so a
    // mark cut in two would hide the line above. The server prints without them.
    env: { NO_COLOR: '1', FORCE_COLOR: '0' },
    reuseExistingServer: false,
    timeout: 30_000,
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
});
