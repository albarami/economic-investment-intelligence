/** The answer suite takes one free loopback port per run and hands it to workers. */
import { spawnSync } from 'node:child_process';
import { createServer, type Server } from 'node:net';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import { afterEach, describe, expect, it } from 'vitest';

const WEB = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const CONFIG = path.join(WEB, 'playwright.answer.config.ts');
const STAND_IN_CONFIG = path.join(
  WEB,
  'tests/fixtures/answer-own-server.playwright.ts',
);
const PROBE_MARK = 'ANSWER_OWN_SERVER_PROBE_RAN';
const TIMED_END_MARK = 'ANSWER_STAND_IN_TIMED_END';
const TOUCHED = [
  'EII_ANSWER_PORT',
  'TEST_WORKER_INDEX',
  'PLAYWRIGHT_BROWSERS_PATH',
] as const;

const saved = new Map<string, string | undefined>();
for (const name of TOUCHED) saved.set(name, process.env[name]);

afterEach(() => {
  for (const name of TOUCHED) {
    const value = saved.get(name);
    if (value === undefined) delete process.env[name];
    else process.env[name] = value;
  }
});

type Loaded = {
  baseURL: string;
  command: string;
  waitStdout: string | null;
  hasUrl: boolean;
  hasPort: boolean;
  env: Record<string, string> | null;
  reuseExistingServer: boolean;
  stored: string | null;
};

function childEnv(
  overrides: Record<string, string | undefined>,
): NodeJS.ProcessEnv {
  const env: NodeJS.ProcessEnv = { ...process.env };
  for (const [name, value] of Object.entries(overrides)) {
    if (value === undefined) delete env[name];
    else env[name] = value;
  }
  return env;
}

function loadConfig(overrides: Record<string, string | undefined>): {
  status: number | null;
  loaded: Loaded | null;
  error: string;
} {
  const script = `
    const mod = await import(${JSON.stringify(CONFIG)});
    const config = mod.default;
    process.stdout.write(JSON.stringify({
      baseURL: config.use.baseURL,
      command: config.webServer.command,
      waitStdout: config.webServer.wait?.stdout?.source ?? null,
      hasUrl: Object.hasOwn(config.webServer, 'url'),
      hasPort: Object.hasOwn(config.webServer, 'port'),
      env: config.webServer.env ?? null,
      reuseExistingServer: config.webServer.reuseExistingServer,
      stored: process.env.EII_ANSWER_PORT ?? null,
    }));
  `;
  const result = spawnSync(
    process.execPath,
    ['--experimental-strip-types', '--input-type=module', '-e', script],
    {
      cwd: WEB,
      encoding: 'utf8',
      env: childEnv(overrides),
    },
  );
  if (result.status !== 0) {
    return {
      status: result.status,
      loaded: null,
      error: `${result.stderr ?? ''}${result.stdout ?? ''}`,
    };
  }
  return {
    status: result.status,
    loaded: JSON.parse(result.stdout) as Loaded,
    error: '',
  };
}

function portOf(loaded: Loaded): number {
  const fromBase = Number(new URL(loaded.baseURL).port);
  const match = /--port ([0-9]+)/.exec(loaded.command);
  expect(match, 'server command names a port').not.toBeNull();
  const fromCommand = Number(match?.[1]);
  expect(fromBase).toBe(fromCommand);
  expect(loaded.waitStdout).not.toBeNull();
  const wait = new RegExp(loaded.waitStdout!);
  expect(wait.test(`  Local:   http://127.0.0.1:${fromBase}/`)).toBe(true);
  expect(loaded.command).toContain('--strictPort');
  expect(loaded.command).toContain('--host 127.0.0.1');
  expect(loaded.reuseExistingServer).toBe(false);
  expect(loaded.stored).toBe(String(fromBase));
  return fromBase;
}

function holdPort(port: number): Promise<Server> {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once('error', reject);
    server.listen(port, '127.0.0.1', () => resolve(server));
  });
}

function closeServer(server: Server): Promise<void> {
  return new Promise((resolve, reject) => {
    server.close((error) => (error ? reject(error) : resolve()));
  });
}

function systemPort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const socket = createServer();
    socket.once('error', reject);
    socket.listen(0, '127.0.0.1', () => {
      const address = socket.address();
      socket.close(() =>
        resolve(typeof address === 'object' && address ? address.port : 0),
      );
    });
  });
}

function runStandIn(print: '0' | '1' | 'split'): {
  status: number | null;
  output: string;
} {
  const result = spawnSync(
    process.execPath,
    [
      'node_modules/@playwright/test/cli.js',
      'test',
      `--config=${STAND_IN_CONFIG}`,
      '--workers=1',
    ],
    {
      cwd: WEB,
      encoding: 'utf8',
      env: childEnv({
        TEST_WORKER_INDEX: undefined,
        EII_ANSWER_PORT: undefined,
        EII_ANSWER_STAND_IN_PRINT: print,
      }),
      timeout: 15_000,
    },
  );
  return {
    status: result.status,
    output: `${result.stdout ?? ''}${result.stderr ?? ''}`,
  };
}

describe('answer browser port', () => {
  it('gives one free port in all three places as a main process', () => {
    const first = loadConfig({
      TEST_WORKER_INDEX: undefined,
      EII_ANSWER_PORT: undefined,
    });
    expect(first.status, first.error).toBe(0);
    expect(first.loaded).not.toBeNull();
    const port = portOf(first.loaded!);
    expect(port).toBeGreaterThan(0);
    expect(port).toBeLessThanOrEqual(65535);
  });

  it('picks another port when the first is held', async () => {
    const first = loadConfig({
      TEST_WORKER_INDEX: undefined,
      EII_ANSWER_PORT: undefined,
    });
    expect(first.status, first.error).toBe(0);
    const held = portOf(first.loaded!);
    const server = await holdPort(held);
    try {
      const second = loadConfig({
        TEST_WORKER_INDEX: undefined,
        EII_ANSWER_PORT: undefined,
      });
      expect(second.status, second.error).toBe(0);
      const next = portOf(second.loaded!);
      expect(next).not.toBe(held);
    } finally {
      await closeServer(server);
    }
  });

  it('does not take a number a main process finds in the environment', async () => {
    const found = await systemPort();
    const server = await holdPort(found);
    try {
      const loaded = loadConfig({
        TEST_WORKER_INDEX: undefined,
        EII_ANSWER_PORT: String(found),
      });
      expect(loaded.status, loaded.error).toBe(0);
      const port = portOf(loaded.loaded!);
      expect(port).not.toBe(found);
    } finally {
      await closeServer(server);
    }
  });

  it('takes exactly the number of its run in a worker', async () => {
    const given = await systemPort();
    const loaded = loadConfig({
      TEST_WORKER_INDEX: '0',
      EII_ANSWER_PORT: String(given),
    });
    expect(loaded.status, loaded.error).toBe(0);
    expect(portOf(loaded.loaded!)).toBe(given);
  });

  it('waits for the exact Vite line without an address probe', async () => {
    const given = await systemPort();
    const loaded = loadConfig({
      TEST_WORKER_INDEX: '0',
      EII_ANSWER_PORT: String(given),
    });
    expect(loaded.status, loaded.error).toBe(0);
    const entry = loaded.loaded!;
    expect(entry.hasUrl).toBe(false);
    expect(entry.hasPort).toBe(false);
    expect(entry.env).toEqual({ NO_COLOR: '1', FORCE_COLOR: '0' });
    const port = portOf(entry);
    const wait = new RegExp(entry.waitStdout!);
    const otherPort = port === 65535 ? port - 1 : port + 1;
    expect(wait.test(`  Local:   http://127.0.0.1:${port}/`)).toBe(true);
    expect(wait.test(`  Local:   http://127.0.0.1:${otherPort}/`)).toBe(false);
    expect(wait.test(`  Local:   http://localhost:${port}/`)).toBe(false);
    expect(wait.test(`Port ${port} is already in use`)).toBe(false);
  });

  it('does not run a probe for a foreign HTTP answer', () => {
    const result = runStandIn('0');
    expect(result.status, result.output).not.toBe(0);
    expect(result.output).toContain(
      'Process from config.webServer was not able to start',
    );
    expect(result.output).toContain(TIMED_END_MARK);
    expect(result.output).not.toContain(PROBE_MARK);
  }, 15_000);

  it('runs the probe for its own printed Vite line', () => {
    const result = runStandIn('1');
    expect(result.status, result.output).toBe(0);
    expect(result.output).toContain(PROBE_MARK);
    expect(result.output).toContain('1 passed');
  }, 15_000);

  it('knows the line of its own server when it arrives in two pieces', () => {
    const result = runStandIn('split');
    expect(result.status, result.output).toBe(0);
    expect(result.output).toContain(PROBE_MARK);
    expect(result.output).toContain('1 passed');
  }, 15_000);

  it('refuses a missing number in a worker', () => {
    const loaded = loadConfig({
      TEST_WORKER_INDEX: '0',
      EII_ANSWER_PORT: undefined,
    });
    expect(loaded.status).not.toBe(0);
    expect(loaded.error).toContain('EII_ANSWER_PORT is missing');
  });

  it('refuses a malformed number in a worker', () => {
    const loaded = loadConfig({
      TEST_WORKER_INDEX: '0',
      EII_ANSWER_PORT: 'not-a-port',
    });
    expect(loaded.status).not.toBe(0);
    expect(loaded.error).toContain('EII_ANSWER_PORT is malformed');
  });
});
