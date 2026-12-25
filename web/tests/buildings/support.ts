/** Build of the invented scene and its page: every request is answered here. */
import { expect, type Page } from '@playwright/test';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

import { BLOCKS, heightRow, type View } from './geometry';

const PAGE = 'http://invented.invalid';

export const SIZES = {
  desktop: { width: 1440, height: 900 },
  phone: { width: 390, height: 844 },
} as const;

/** Midnight, midday and dusk of the invented day, as fractions of the clock. */
export const HOURS = [
  ['midnight', 0],
  ['midday', 0.5],
  ['dusk', 0.75],
] as const;

export function buildScene(): string {
  const dist = fs.mkdtempSync(path.join(os.tmpdir(), 'eii-buildings-'));
  const result = spawnSync(
    process.execPath,
    [
      'node_modules/vite/bin/vite.js',
      'build',
      '--config',
      'tests/buildings/vite.config.ts',
    ],
    {
      encoding: 'utf8',
      env: {
        PATH: process.env.PATH,
        HOME: process.env.HOME,
        TMPDIR: process.env.TMPDIR,
        EII_BUILDINGS_TEST_DIST: dist,
      },
    },
  );
  expect(result.status, result.stdout + '\n' + result.stderr).toBe(0);
  return dist;
}

/** The heights fixture of the unit tests with the invented blocks as its rows. */
export function heightsBody(rows: unknown[] = BLOCKS.map(heightRow)): string {
  const fixture = JSON.parse(
    fs.readFileSync('tests/fixtures/building-heights.json', 'utf8'),
  ) as Record<string, unknown>;
  return JSON.stringify({ ...fixture, buildings: rows });
}

function mime(name: string): string {
  if (name.endsWith('.js')) return 'text/javascript';
  if (name.endsWith('.css')) return 'text/css';
  if (name.endsWith('.html')) return 'text/html';
  if (name.endsWith('.wasm')) return 'application/wasm';
  return 'application/octet-stream';
}

export async function openScene(
  page: Page,
  dist: string,
  query: string,
  body: string = heightsBody(),
): Promise<void> {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  await page.route('**/*', async (route) => {
    const url = new URL(route.request().url());
    expect(url.origin, 'scene_external_request').toBe(PAGE);
    if (url.pathname === '/api/building-heights')
      return route.fulfill({
        body,
        contentType: 'application/json',
        headers: { 'cache-control': 'no-store' },
      });
    const relative =
      url.pathname === '/'
        ? 'tests/buildings/index.html'
        : url.pathname.slice(1);
    const file = path.join(dist, relative);
    expect(fs.existsSync(file), relative).toBe(true);
    return route.fulfill({
      body: fs.readFileSync(file),
      contentType: mime(relative),
    });
  });
  await page.goto(`${PAGE}/?${query}`);
  await page.evaluate(async () => {
    await globalThis.buildingsScene.ready;
  });
  expect(errors, 'scene_page_errors').toEqual([]);
}

export type Points = Record<string, [number, number, number]>;

/**
 * Each named pixel with the square of pixels around it, as `name@dx,dy` to
 * the right and down; a reach of nought is the named pixel alone.
 */
function around(
  points: Record<string, { x: number; y: number }>,
  reach: number,
): Record<string, { x: number; y: number }> {
  const steps = Array.from(
    { length: 2 * reach + 1 },
    (_, index) => index - reach,
  );
  return Object.fromEntries(
    Object.entries(points).flatMap(([name, { x, y }]) =>
      steps.flatMap((dy) =>
        steps.map((dx) => [
          dx === 0 && dy === 0 ? name : `${name}@${dx},${dy}`,
          { x: x + dx, y: y + dy },
        ]),
      ),
    ),
  );
}

/**
 * One view at one hour: the keys of the raised buildings and the named
 * pixels, with the pixels within `reach` of each of them.
 */
export async function capture(
  page: Page,
  view: View,
  fraction: number,
  points: Points,
  buildings = true,
  reach = 0,
): Promise<{ raised: string[]; colours: Record<string, string> }> {
  const shown = await page.evaluate(
    ([where, hour, named, on]) =>
      globalThis.buildingsScene.show(where, hour, named, on),
    [view, fraction, points, buildings] as const,
  );
  expect(shown.failures, 'scene_map_errors').toEqual([]);
  const size = page.viewportSize()!;
  for (const [name, point] of Object.entries(shown.points)) {
    const inside =
      point.x >= 0 &&
      point.x < size.width &&
      point.y >= 0 &&
      point.y < size.height;
    expect(inside, `${name}_off_the_picture`).toBe(true);
  }
  const shot = await page.screenshot();
  const colours = await page.evaluate(
    ([encoded, named]) => globalThis.buildingsScene.pixels(encoded, named),
    [shot.toString('base64'), around(shown.points, reach)] as const,
  );
  return { raised: shown.raised, colours };
}

export function bytes(colour: string): number[] {
  return [1, 3, 5].map((start) =>
    Number.parseInt(colour.slice(start, start + 2), 16),
  );
}

/** One line of the report of the measured pixels; no test reads it back. */
export function report(kind: string, row: Record<string, unknown>): void {
  console.log(`${kind} ${JSON.stringify(row)}`);
}
