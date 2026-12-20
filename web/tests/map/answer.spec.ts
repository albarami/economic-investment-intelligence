/**
 * Production basemap proof: the built bundle on the application server.
 * Nothing under /tiles or /fonts is intercepted; the tile archive, the
 * glyph files and the invented names are generated test assets only.
 */
import { expect, request, test, type Page } from '@playwright/test';
import type { Map as MapLibreMap } from 'maplibre-gl';
import { spawn, spawnSync, type ChildProcess } from 'node:child_process';
import {
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  renameSync,
  rmSync,
  symlinkSync,
} from 'node:fs';
import { createServer } from 'node:net';
import { createServer as createHttpServer, type Server } from 'node:http';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const WEB = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const ROOT = path.resolve(WEB, '..');
const EXTRACT = '/tiles/basemap.pmtiles';
const FONT_URL = '/fonts/Noto%20Sans%20Medium';
const STACK_DIR = 'Noto Sans Medium';

const LAND_TOKEN = { dark: '#1e2630', light: '#e4e1db' } as const;
const LAPTOP_LABEL_PX = { en: [14, 14], ar: [16, 16] } as const;

interface Seen {
  request: string[];
  status: Map<string, number>;
  events: Array<{ url: string; status: number }>;
}

interface AssetRoot {
  tiles: string;
  fonts: string;
}

type InspectedMap = Pick<
  MapLibreMap,
  | 'queryRenderedFeatures'
  | 'getStyle'
  | 'getCenter'
  | 'getZoom'
  | 'getBearing'
  | 'getPitch'
  | 'project'
>;

let BASE = '';
let NO_EXTRACT_BASE = '';
let BROKEN_BASE = '';
let FOREIGN_BASE = '';
let foreignServer: Server | undefined;
let NAMES: { en: string; ar: string };
let work = '';
let fontsDir = '';
const servers: ChildProcess[] = [];

function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const sock = createServer();
    sock.once('error', reject);
    sock.listen(0, '127.0.0.1', () => {
      const address = sock.address();
      sock.close(() =>
        resolve(typeof address === 'object' && address ? address.port : 0),
      );
    });
  });
}

function run(command: string, args: string[], cwd: string): void {
  const result = spawnSync(command, args, {
    cwd,
    encoding: 'utf8',
    timeout: 240_000,
  });
  expect(result.status, `${command} ${args.join(' ')}\n${result.stderr}`).toBe(
    0,
  );
}

async function serve(root: AssetRoot, web: string): Promise<string> {
  const port = await freePort();
  const proc = spawn(
    'uv',
    [
      'run',
      '--locked',
      'python',
      'product/tests/map_assets_server.py',
      '--tile-dir',
      root.tiles,
      '--font-dir',
      root.fonts,
      '--web-dir',
      web,
      '--port',
      String(port),
    ],
    { cwd: ROOT, stdio: 'ignore' },
  );
  servers.push(proc);
  const base = `http://127.0.0.1:${port}`;
  const deadline = Date.now() + 30_000;
  const probeContext = await request.newContext();
  try {
    for (;;) {
      try {
        const probe = await probeContext.get(`${base}/tiles`);
        if (probe.status() === 200) break;
      } catch {
        /* still starting */
      }
      expect(Date.now(), 'application server did not start').toBeLessThan(
        deadline,
      );
      await new Promise((wait) => setTimeout(wait, 100));
    }
  } finally {
    await probeContext.dispose();
  }
  return base;
}

async function serveForeignOrigin(): Promise<string> {
  // A distinct origin whose aborted response is caught by the browser plant.
  // Binding a numeric loopback address avoids any external resolver or egress.
  const server = createHttpServer((incoming) => incoming.socket.destroy());
  foreignServer = server;
  await new Promise<void>((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  const address = server.address();
  if (!address || typeof address === 'string')
    throw new Error('foreign loopback server did not bind');
  return `http://127.0.0.1:${address.port}`;
}

function watch(page: Page): Seen {
  const seen: Seen = { request: [], status: new Map(), events: [] };
  page.on('request', (request) => seen.request.push(request.url()));
  page.on('response', (response) => {
    seen.events.push({ url: response.url(), status: response.status() });
    seen.status.set(response.url(), response.status());
  });
  return seen;
}

function sameOriginViolations(seen: Seen): string[] {
  return seen.request.filter(
    (url) => /^https?:/.test(url) && !url.startsWith(`${BASE}/`),
  );
}

function glyphRanges(seen: Seen): number[] {
  const found: number[] = [];
  for (const [url, status] of seen.status) {
    const match = new RegExp(`${FONT_URL}/(\\d+)-\\d+\\.pbf$`).exec(url);
    if (match && status === 200) found.push(Number(match[1]));
  }
  return found;
}

function cloneSeen(seen: Seen): Seen {
  return {
    request: [...seen.request],
    status: new Map(seen.status),
    events: seen.events.map((event) => ({
      url: event.url,
      status: event.status,
    })),
  };
}

function routeCoverage(seen: Seen): string[] {
  const bad: string[] = [];
  const extractUrl = `${BASE}${EXTRACT}`;
  if (!seen.request.includes(extractUrl)) bad.push('no extract request');
  if (seen.status.get(extractUrl) !== 206) bad.push('no ranged extract bytes');
  const glyphs = seen.request.filter((url) => url.startsWith(`${BASE}/fonts/`));
  if (!glyphs.length) bad.push('no glyph request');
  if (!glyphs.every((url) => seen.status.get(url) === 200))
    bad.push('glyph request refused');
  if (!seen.request.some((url) => url.startsWith(`${BASE}/assets/`)))
    bad.push('no bundled asset request');
  return bad;
}

async function renderedFeatures(page: Page) {
  return page.evaluate(() => {
    const map = (globalThis as { eiiMap?: InspectedMap }).eiiMap;
    if (!map) return null;
    return map.queryRenderedFeatures().map((feature) => ({
      layer: feature.layer.id,
      source: feature.source,
      sourceLayer: feature.sourceLayer,
      nameEn: feature.properties?.['name:en'],
      nameAr: feature.properties?.['name:ar'],
    }));
  });
}

type RenderedFeatures = Awaited<ReturnType<typeof renderedFeatures>>;
type LabelObservation = { features: RenderedFeatures; ranges: number[] };

function cloneFeatures(features: RenderedFeatures): RenderedFeatures {
  return features?.map((feature) => ({ ...feature })) ?? null;
}

function labelProofObservation(
  observation: LabelObservation,
  language: 'en' | 'ar',
): string[] {
  const bad: string[] = [];
  const { features, ranges } = observation;
  if (
    !features?.some(
      (feature) =>
        feature.sourceLayer === 'earth' && feature.source === 'protomaps',
    )
  )
    bad.push('no rendered invented geometry');
  const place = features?.find(
    (feature) => feature.layer === 'places_locality',
  );
  if (!place) {
    bad.push('no rendered place label');
  } else {
    if (place.nameEn !== NAMES.en) bad.push('english name missing');
    if (place.nameAr !== NAMES.ar) bad.push('arabic name missing');
  }
  if (language === 'ar') {
    if (!ranges.some((start) => start >= 64256))
      bad.push('no shaped arabic glyph range served');
  } else if (!ranges.includes(0)) {
    bad.push('no latin glyph range served');
  }
  return bad;
}

async function labelProof(
  page: Page,
  seen: Seen,
  language: 'en' | 'ar',
  supplied?: LabelObservation,
): Promise<string[]> {
  const statusCopy = new Map(seen.status);
  const observation = supplied ?? {
    features: cloneFeatures(await renderedFeatures(page)),
    ranges: glyphRanges({
      request: [...seen.request],
      status: statusCopy,
      events: seen.events.map((event) => ({
        url: event.url,
        status: event.status,
      })),
    }),
  };
  return labelProofObservation(observation, language);
}

function expectedNameField(language: 'en' | 'ar'): unknown {
  if (language === 'ar') return ['get', 'name:ar'];
  return [
    'case',
    ['has', 'name:en'],
    ['get', 'name:en'],
    ['has', 'script'],
    '',
    ['coalesce', ['get', 'name'], ''],
  ];
}

function resolveSelectedName(
  field: unknown,
  place: { nameEn?: unknown; nameAr?: unknown },
): unknown {
  if (Array.isArray(field) && field[0] === 'get') {
    if (field[1] === 'name:ar') return place.nameAr;
    if (field[1] === 'name:en') return place.nameEn;
  }
  if (Array.isArray(field) && field[0] === 'case')
    return place.nameEn ? place.nameEn : '';
  if (typeof field === 'string') return field;
  return undefined;
}

async function readLocalityField(page: Page): Promise<unknown> {
  return page.evaluate(() => {
    const map = (globalThis as { eiiMap?: InspectedMap }).eiiMap;
    if (!map) throw new Error('map inspection handle missing');
    const built = map.getStyle();
    const layer = built.layers.find((item) => item.id === 'places_locality');
    return (layer as Record<string, Record<string, unknown>> | undefined)
      ?.layout?.['text-field'];
  });
}

async function expectActiveTranslationExpression(
  page: Page,
  language: 'en' | 'ar',
): Promise<void> {
  expect(await readLocalityField(page), 'activeTranslationExpressionProof').toEqual(
    expectedNameField(language),
  );
}

async function expectActiveTranslation(
  page: Page,
  language: 'en' | 'ar',
): Promise<void> {
  const features = await renderedFeatures(page);
  const place = features?.find(
    (feature) => feature.layer === 'places_locality',
  );
  const style = await page.evaluate(() => {
    const map = (globalThis as { eiiMap?: InspectedMap }).eiiMap;
    if (!map) throw new Error('map inspection handle missing');
    const built = map.getStyle();
    const layer = built.layers.find((item) => item.id === 'places_locality');
    return {
      field: (layer as Record<string, Record<string, unknown>> | undefined)
        ?.layout?.['text-field'],
      sourceUrl:
        built.sources.protomaps && 'url' in built.sources.protomaps
          ? built.sources.protomaps.url
          : undefined,
    };
  });
  expect(style.field, 'activeTranslationExpressionProof').toEqual(
    expectedNameField(language),
  );
  expect(style.sourceUrl, 'liveVectorSourceUrlProof').toBe(
    'pmtiles:///tiles/basemap.pmtiles',
  );
  expect(place?.source, 'renderedPlaceSourceProof').toBe('protomaps');
  expect(place?.nameEn, 'renderedEnglishPropertyProof').toBe(NAMES.en);
  expect(place?.nameAr, 'renderedArabicPropertyProof').toBe(NAMES.ar);
  const selected = place
    ? resolveSelectedName(style.field, place)
    : undefined;
  expect(selected, 'activeTranslationValueProof').toBe(NAMES[language]);
}

async function mapViewProof(page: Page) {
  return page.evaluate(() => {
    const map = (globalThis as { eiiMap?: InspectedMap }).eiiMap;
    if (!map) return null;
    const centre = map.getCenter();
    const west = map.project({ lng: centre.lng - 0.001, lat: centre.lat });
    const east = map.project({ lng: centre.lng + 0.001, lat: centre.lat });
    const canvas = document.querySelector<HTMLElement>('.maplibregl-canvas');
    const stage = canvas?.closest('.stage') ?? null;
    const chain: HTMLElement[] = [];
    let node: HTMLElement | null = canvas;
    while (node) {
      chain.push(node);
      if (node === stage) break;
      node = node.parentElement;
    }
    const reflected = chain.some((element) => {
      const transform = getComputedStyle(element).transform;
      return transform !== 'none' && new DOMMatrixReadOnly(transform).a < 0;
    });
    const place = map
      .queryRenderedFeatures()
      .find((feature) => feature.layer.id === 'places_locality');
    const geometry = place?.geometry;
    const landmark =
      geometry && geometry.type === 'Point'
        ? map.project({
            lng: geometry.coordinates[0] as number,
            lat: geometry.coordinates[1] as number,
          })
        : null;
    return {
      sourceUrl:
        map.getStyle().sources.protomaps &&
        'url' in map.getStyle().sources.protomaps
          ? map.getStyle().sources.protomaps.url
          : undefined,
      centre: [centre.lng, centre.lat],
      zoom: map.getZoom(),
      bearing: map.getBearing(),
      pitch: map.getPitch(),
      reflected,
      eastRight: east.x > west.x,
      landmark: landmark ? [landmark.x, landmark.y] : null,
    };
  });
}

async function attributionViolations(page: Page): Promise<string[]> {
  const text = await page
    .locator('[data-part="attribution"]')
    .first()
    .textContent({ timeout: 3_000 })
    .catch(() => null);
  const bad: string[] = [];
  if (!text?.includes('OpenStreetMap')) bad.push('missing osm credit');
  if (!text?.includes('Protomaps')) bad.push('missing protomaps credit');
  return bad;
}

async function liveCheck(
  page: Page,
  language: 'en' | 'ar',
  theme: 'dark' | 'light',
): Promise<void> {
  const seen = watch(page);
  await page.goto(`${BASE}/?lang=${language}&theme=${theme}`);
  await expect(page.locator('.stage')).toHaveAttribute(
    'data-state',
    /ready|error|asset-absent/,
  );
  expect(
    (await mapViewProof(page))?.sourceUrl,
    'settledLiveVectorSourceProof',
  ).toBe('pmtiles:///tiles/basemap.pmtiles');
  await page.locator('.stage[data-state="ready"]').waitFor({ timeout: 60_000 });
  await expect
    .poll(
      async () =>
        (await renderedFeatures(page))?.some(
          (feature) => feature.layer === 'places_locality',
        ),
      { timeout: 30_000 },
    )
    .toBe(true);

  expect(await page.locator('.maplibregl-canvas').count()).toBeGreaterThan(0);
  await expect(page.locator('.stage')).toHaveAttribute('dir', 'ltr');
  await expect(page.locator('.shell')).toHaveAttribute(
    'dir',
    language === 'ar' ? 'rtl' : 'ltr',
  );
  const directions = await page.evaluate(() => ({
    language: document.documentElement.lang,
    document: document.documentElement.dir,
    stage: document.querySelector('.stage')?.getAttribute('dir'),
    shell: document.querySelector('.shell')?.getAttribute('dir'),
  }));
  expect(directions, 'liveDocumentAndStageDirectionProof').toEqual({
    language,
    document: language === 'ar' ? 'rtl' : 'ltr',
    stage: 'ltr',
    shell: language === 'ar' ? 'rtl' : 'ltr',
  });

  const style = await page.evaluate(() => {
    const map = (globalThis as { eiiMap?: InspectedMap }).eiiMap;
    if (!map) throw new Error('map inspection handle missing');
    const built = map.getStyle();
    const part = (id: string, group: 'layout' | 'paint', key: string) => {
      const layer = built.layers.find((item) => item.id === id);
      return (layer as Record<string, Record<string, unknown>> | undefined)?.[
        group
      ]?.[key];
    };
    return {
      glyphs: built.glyphs,
      land: part('earth', 'paint', 'fill-color'),
      placeSizes: ['places_locality', 'places_subplace'].map((id) =>
        part(id, 'layout', 'text-size'),
      ),
    };
  });
  expect(style.glyphs).toBe(`${BASE}/fonts/{fontstack}/{range}.pbf`);
  // The token probe reads the requested theme and the laptop label size of
  // the language at this 1440 px viewport (DES-53, DES-27, DES-28).
  expect(style.land).toBe(LAND_TOKEN[theme]);
  expect(style.placeSizes).toEqual(LAPTOP_LABEL_PX[language]);
  await expectActiveTranslationExpression(page, language);
  if (language === 'ar') {
    expect(
      seen.request.some((url) => url.includes('rtl-text')),
      'retained rtl plugin was never loaded',
    ).toBe(true);
  }

  const fontsLoaded = await page.evaluate(async () => {
    const faces = await Promise.all([
      document.fonts.load('16px "IBM Plex Sans"'),
      document.fonts.load('16px "IBM Plex Sans Arabic"'),
    ]);
    return faces.flat().length;
  });
  expect(fontsLoaded).toBeGreaterThan(0);

  expect(sameOriginViolations(seen)).toEqual([]);
  const routeObservation = cloneSeen(seen);
  expect(routeCoverage(routeObservation), 'liveRouteCoverageProof').toEqual([]);
  expect(await labelProof(page, seen, language), 'liveLabelProof').toEqual([]);
  await expectActiveTranslation(page, language);
  expect(await attributionViolations(page)).toEqual([]);
  const beforeFlip = await mapViewProof(page);
  expect(beforeFlip?.reflected, 'unmirroredTransformChainProof').toBe(false);
  expect(beforeFlip?.eastRight, 'projectedEastRemainsRightProof').toBe(true);

  const next = language === 'en' ? 'ar' : 'en';
  await page.locator('[data-action="language"]').click();
  await expect(page.locator('html')).toHaveAttribute('lang', next);
  await page.locator('.stage[data-state="ready"]').waitFor({ timeout: 60_000 });
  await expect
    .poll(
      async () =>
        (await renderedFeatures(page))?.some(
          (feature) => feature.layer === 'places_locality',
        ),
      { timeout: 30_000 },
    )
    .toBe(true);
  await expectActiveTranslationExpression(page, next);
  await expectActiveTranslation(page, next);
  expect(sameOriginViolations(seen), 'flippedSameOriginProof').toEqual([]);
  const afterFlip = await mapViewProof(page);
  expect(afterFlip?.reflected, 'flippedUnmirroredTransformChainProof').toBe(
    false,
  );
  expect(afterFlip?.eastRight, 'flippedProjectedEastRemainsRightProof').toBe(
    true,
  );
  expect(
    afterFlip && {
      centre: afterFlip.centre,
      zoom: afterFlip.zoom,
      bearing: afterFlip.bearing,
      pitch: afterFlip.pitch,
      landmark: afterFlip.landmark,
    },
    'languageFlipViewProof',
  ).toEqual(
    beforeFlip && {
      centre: beforeFlip.centre,
      zoom: beforeFlip.zoom,
      bearing: beforeFlip.bearing,
      pitch: beforeFlip.pitch,
      landmark: beforeFlip.landmark,
    },
  );
}

test.beforeAll(async () => {
  work = mkdtempSync(path.join(tmpdir(), 'eii-map-'));
  const tiles = path.join(work, 'tiles');
  const fonts = path.join(work, 'fonts');
  fontsDir = fonts;
  const manifestPath = path.join(work, 'manifest.json');
  run(
    'uv',
    [
      'run',
      '--locked',
      'python',
      'product/tests/map_assets.py',
      '--tile-dir',
      tiles,
      '--font-dir',
      fonts,
      '--manifest',
      manifestPath,
    ],
    ROOT,
  );
  const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'));
  NAMES = manifest.names;
  expect(existsSync(path.join(tiles, 'basemap.pmtiles'))).toBe(true);

  const web = path.join(work, 'web');
  run(
    'npx',
    ['--no-install', 'vite', 'build', '--outDir', web, '--emptyOutDir'],
    WEB,
  );
  expect(existsSync(path.join(web, 'index.html'))).toBe(true);

  BASE = await serve({ tiles, fonts }, web);
  mkdirSync(path.join(work, 'empty-tiles'));
  mkdirSync(path.join(work, 'empty-fonts'));
  BROKEN_BASE = await serve(
    {
      tiles: path.join(work, 'empty-tiles'),
      fonts: path.join(work, 'empty-fonts'),
    },
    web,
  );
  NO_EXTRACT_BASE = await serve(
    { tiles: path.join(work, 'empty-tiles'), fonts },
    web,
  );
  FOREIGN_BASE = await serveForeignOrigin();
});

test.afterAll(async () => {
  for (const proc of servers) proc.kill('SIGTERM');
  if (foreignServer) {
    await new Promise<void>((resolve, reject) => {
      foreignServer?.close((error) => (error ? reject(error) : resolve()));
    });
  }
  rmSync(work, { recursive: true, force: true });
});

const MATRIX: Array<{ lang: 'en' | 'ar'; theme: 'dark' | 'light' }> = [
  { lang: 'en', theme: 'dark' },
  { lang: 'en', theme: 'light' },
  { lang: 'ar', theme: 'dark' },
  { lang: 'ar', theme: 'light' },
];

for (const combo of MATRIX) {
  test(`offline invented basemap (${combo.lang}/${combo.theme})`, async ({
    page,
  }) => {
    await liveCheck(page, combo.lang, combo.theme);
  });
}

async function liveRouteCapture(page: Page): Promise<Seen> {
  const seen = watch(page);
  await page.goto(`${BASE}/?lang=en&theme=dark`);
  await page.locator('.stage[data-state="ready"]').waitFor({ timeout: 60_000 });
  await expect
    .poll(
      async () =>
        (await renderedFeatures(page))?.some(
          (feature) => feature.layer === 'places_locality',
        ),
      { timeout: 30_000 },
    )
    .toBe(true);
  expect(routeCoverage(seen), 'routeCoverageCleanCapture').toEqual([]);
  return seen;
}

const ROUTE_REASON_CASES: Array<{
  key: string;
  reason: string;
  change: (seen: Seen) => void;
}> = [
  {
    key: 'NoExtractRequest',
    reason: 'no extract request',
    change: (seen) => {
      seen.request = seen.request.filter((url) => url !== `${BASE}${EXTRACT}`);
    },
  },
  {
    key: 'NoRangedExtractBytes',
    reason: 'no ranged extract bytes',
    change: (seen) => {
      seen.status.delete(`${BASE}${EXTRACT}`);
    },
  },
  {
    key: 'NoGlyphRequest',
    reason: 'no glyph request',
    change: (seen) => {
      seen.request = seen.request.filter(
        (url) => !url.startsWith(`${BASE}/fonts/`),
      );
    },
  },
  {
    key: 'GlyphRequestRefused',
    reason: 'glyph request refused',
    change: (seen) => {
      seen.status.delete(`${BASE}${FONT_URL}/0-255.pbf`);
    },
  },
  {
    key: 'NoBundledAssetRequest',
    reason: 'no bundled asset request',
    change: (seen) => {
      seen.request = seen.request.filter(
        (url) => !url.startsWith(`${BASE}/assets/`),
      );
    },
  },
];
for (const row of ROUTE_REASON_CASES)
  test(`routeCoverage ${row.key}`, async ({ page }) => {
    const live = await liveRouteCapture(page);
    const seen = cloneSeen(live);
    row.change(seen);
    expect(routeCoverage(seen), `routeCoverageReasonProof ${row.reason}`).toEqual([
      row.reason,
    ]);
  });

const LABEL_REASON_CASES: Array<{
  key: string;
  reason: string;
  language: 'en' | 'ar';
  change: (observation: LabelObservation) => void;
}> = [
  {
    key: 'earth',
    reason: 'no rendered invented geometry',
    language: 'en',
    change: (observation) => {
      observation.features = observation.features?.filter(
        (feature) => feature.sourceLayer !== 'earth',
      );
    },
  },
  {
    key: 'place',
    reason: 'no rendered place label',
    language: 'en',
    change: (observation) => {
      observation.features = observation.features?.filter(
        (feature) => feature.layer !== 'places_locality',
      );
    },
  },
  {
    key: 'english',
    reason: 'english name missing',
    language: 'en',
    change: (observation) => {
      const place = observation.features?.find(
        (feature) => feature.layer === 'places_locality',
      );
      if (place) place.nameEn = undefined;
    },
  },
  {
    key: 'arabic',
    reason: 'arabic name missing',
    language: 'ar',
    change: (observation) => {
      const place = observation.features?.find(
        (feature) => feature.layer === 'places_locality',
      );
      if (place) place.nameAr = undefined;
    },
  },
  {
    key: 'arabicRange',
    reason: 'no shaped arabic glyph range served',
    language: 'ar',
    change: (observation) => {
      observation.ranges = observation.ranges.filter((start) => start < 64256);
    },
  },
  {
    key: 'latinRange',
    reason: 'no latin glyph range served',
    language: 'en',
    change: (observation) => {
      observation.ranges = observation.ranges.filter((start) => start !== 0);
    },
  },
];
for (const row of LABEL_REASON_CASES)
  test(`labelProof ${row.key}`, async ({ page }) => {
    const seen = watch(page);
    await page.goto(`${BASE}/?lang=${row.language}&theme=dark`);
    await page.locator('.stage[data-state="ready"]').waitFor({ timeout: 60_000 });
    await expect
      .poll(
        async () =>
          (await renderedFeatures(page))?.some(
            (feature) => feature.layer === 'places_locality',
          ),
        { timeout: 30_000 },
      )
      .toBe(true);
    expect(routeCoverage(seen), `labelProofCleanRoutes ${row.key}`).toEqual([]);
    const capturedFeatures = await renderedFeatures(page);
    const capturedRanges = glyphRanges(seen);
    const original = {
      features: cloneFeatures(capturedFeatures),
      ranges: [...capturedRanges],
    };
    expect(
      labelProofObservation(original, row.language),
      `labelProofOriginalProof ${row.key}`,
    ).toEqual([]);
    const faulted = {
      features: cloneFeatures(original.features),
      ranges: [...original.ranges],
    };
    if (row.key === 'arabicRange' || row.key === 'latinRange') {
      const statusCopy = new Map(seen.status);
      for (const [url, status] of statusCopy) {
        const match = new RegExp(`${FONT_URL}/(\\d+)-\\d+\\.pbf$`).exec(url);
        if (!match || status !== 200) continue;
        const start = Number(match[1]);
        if (row.key === 'arabicRange' && start >= 64256)
          statusCopy.delete(url);
        if (row.key === 'latinRange' && start === 0) statusCopy.delete(url);
      }
      faulted.ranges = glyphRanges({
        request: [...seen.request],
        status: statusCopy,
        events: seen.events.map((event) => ({
          url: event.url,
          status: event.status,
        })),
      });
    } else {
      row.change(faulted);
    }
    expect(
      labelProofObservation(faulted, row.language),
      `labelProofReasonProof ${row.reason}`,
    ).toEqual([row.reason]);
  });

test('planted absent archive and glyphs fail every proof', async ({ page }) => {
  const seen = watch(page);
  await page.goto(`${BROKEN_BASE}/?lang=en&theme=dark`);
  await expect(
    page.getByRole('alert'),
    'brokenMountVisibleAlertProof',
  ).toBeVisible();
  await expect(
    page.locator('[data-scene]'),
    'brokenMountZeroScenesProof',
  ).toHaveCount(0);
  const capturedFeatures = await renderedFeatures(page);
  const features = cloneFeatures(capturedFeatures);
  expect(
    features?.some((feature) => feature.sourceLayer === 'earth'),
    'brokenMountNoEarthProof',
  ).toBeFalsy();
  const capturedRequests = [...seen.request];
  const capturedStatus = new Map(seen.status);
  const glyphs = capturedRequests.filter((url) =>
    url.startsWith(`${BROKEN_BASE}/fonts/`),
  );
  const glyphRequestCopy = [...glyphs];
  expect(
    glyphRequestCopy.length > 0 &&
      glyphRequestCopy.every((url) =>
        url.startsWith(`${BROKEN_BASE}/fonts/`),
      ),
    'brokenMountGlyphRequestProof',
  ).toBe(true);
  const glyphStatusCopy = new Map(capturedStatus);
  const failedGlyph = glyphRequestCopy.find(
    (url) => glyphStatusCopy.get(url) !== 404,
  );
  expect(
    glyphRequestCopy.every((url) => glyphStatusCopy.get(url) === 404),
    `brokenMountGlyphStatusesProof ${failedGlyph ?? ''}`,
  ).toBe(true);
  const requestCopy = [...seen.request];
  expect(
    requestCopy,
    'brokenMountNoExtractRequestProof',
  ).not.toContain(`${BROKEN_BASE}${EXTRACT}`);
  const extractStatusCopy = new Map(seen.status);
  expect(
    extractStatusCopy.get(`${BROKEN_BASE}${EXTRACT}`),
    'brokenMountNoExtractResponseProof',
  ).toBeUndefined();
});

test('a planted missing glyph file fails the arabic proof', async ({
  page,
}) => {
  const missing = path.join(fontsDir, STACK_DIR, '65024-65279.pbf');
  const held = `${missing}.held`;
  renameSync(missing, held);
  try {
    const seen = watch(page);
    const refused = page.waitForResponse(
      (response) => response.url().includes('65024-65279.pbf'),
      { timeout: 30_000 },
    );
    await page.goto(`${BASE}/?lang=ar&theme=dark`);
    await refused;
    await expect(page.getByRole('alert')).toBeVisible();
    await expect(page.locator('[data-scene]')).toHaveCount(0);
    expect(seen.status.get(`${BASE}${FONT_URL}/65024-65279.pbf`)).toBe(404);
    expect(routeCoverage(seen)).toContain('glyph request refused');
  } finally {
    renameSync(held, missing);
  }
});

test('a missing extract with valid fonts fails the map proof', async ({
  page,
}) => {
  const glyph = await page.request.get(
    `${NO_EXTRACT_BASE}${FONT_URL}/1536-1791.pbf`,
  );
  expect(glyph.status(), 'noExtractDirectGlyphStatusProof').toBe(200);

  // Keep every response. A later refusal must not mask a successful range.
  const extracts: number[] = [];
  const glyphs: number[] = [];
  page.on('response', (response) => {
    const url = response.url();
    if (url === NO_EXTRACT_BASE + EXTRACT) extracts.push(response.status());
    if (url.startsWith(`${NO_EXTRACT_BASE}/fonts/`))
      glyphs.push(response.status());
  });
  await page.goto(`${NO_EXTRACT_BASE}/?lang=ar&theme=dark`, {
    waitUntil: 'networkidle',
  });
  const glyphCopy = [...glyphs];
  const extractCopy = [...extracts];
  expect(glyphCopy, 'noExtractGlyphSuccessProof').toContain(200);
  expect(
    glyphCopy.filter((status) => status >= 400 && status < 500),
    'noExtractGlyphRefusalProof',
  ).toEqual([]);
  expect(extractCopy, 'noExtractArchiveNotFoundProof').toContain(404);
  expect(extractCopy, 'noExtractArchiveNoRangeProof').not.toContain(206);
  const capturedFeatures = (await renderedFeatures(page)) ?? [];
  const features = capturedFeatures.map((feature) => ({ ...feature }));
  expect(
    features.some((feature) => feature.sourceLayer === 'earth'),
    'noExtractNoEarthProof',
  ).toBe(false);
});

test('a planted wrong-type file and a symlink escape are refused', async ({
  page,
}) => {
  const wrong = path.join(fontsDir, STACK_DIR, '0-255.woff2');
  cpSync(path.join(fontsDir, STACK_DIR, '0-255.pbf'), wrong);
  try {
    const response = await page.request.get(`${BASE}${FONT_URL}/0-255.woff2`);
    expect(response.status()).toBe(404);
  } finally {
    rmSync(wrong);
  }

  const stack = path.join(fontsDir, STACK_DIR);
  const escaped = path.join(work, 'escaped-stack');
  const latin = path.join(escaped, '0-255.pbf');
  mkdirSync(escaped);
  cpSync(path.join(stack, '0-255.pbf'), latin);
  renameSync(stack, `${stack}.held`);
  symlinkSync(escaped, stack, 'dir');
  try {
    const response = await page.request.get(`${BASE}${FONT_URL}/0-255.pbf`);
    expect(response.status()).toBe(404);
    const seen = watch(page);
    const refused = page.waitForResponse((response) =>
      response.url().includes(`${FONT_URL}/0-255.pbf`),
    );
    await page.goto(`${BASE}/?lang=en&theme=dark`);
    await refused;
    await expect(page.getByRole('alert')).toBeVisible();
    await expect(page.locator('[data-scene]')).toHaveCount(0);
    expect(routeCoverage(seen)).toContain('glyph request refused');
    expect(glyphRanges(seen)).toEqual([]);
  } finally {
    rmSync(stack, { force: true });
    renameSync(`${stack}.held`, stack);
  }
});

test('a foreign request fails the same-origin guard', async ({ page }) => {
  const seen = watch(page);
  await page.goto(`${BASE}/?lang=en&theme=dark`);
  await page.locator('.stage[data-state="ready"]').waitFor({ timeout: 60_000 });
  const foreignUrl = `${FOREIGN_BASE}/pixel.css`;
  expect(new URL(foreignUrl).origin).not.toBe(new URL(BASE).origin);
  expect(new URL(foreignUrl).hostname).toBe('127.0.0.1');
  const outcome = await page.evaluate(
    (url) =>
      new Promise<string>((resolve) => {
        const planted = new XMLHttpRequest();
        planted.open('GET', url);
        planted.addEventListener('error', () => resolve('caught failure'));
        planted.addEventListener('load', () => resolve('unexpected response'));
        planted.send();
      }),
    foreignUrl,
  );
  expect(outcome).toBe('caught failure');
  await expect.poll(() => seen.request.includes(foreignUrl)).toBe(true);
  expect(sameOriginViolations(seen)).toEqual([foreignUrl]);
  expect(seen.status.has(foreignUrl)).toBe(false);
});

test('a removed attribution fails the credit guard', async ({ page }) => {
  await page.goto(`${BASE}/?lang=en&theme=dark`);
  await page.locator('.stage[data-state="ready"]').waitFor({ timeout: 60_000 });
  expect(await attributionViolations(page)).toEqual([]);
  await page.evaluate(() => {
    document.querySelector('[data-part="attribution"]')?.remove();
  });
  expect(await attributionViolations(page)).toContain('missing osm credit');
});

test('a fixture log without production routes fails coverage', async () => {
  const fabricated: Seen = {
    request: [`${BASE}/`, `${BASE}/assets/index.js`],
    status: new Map([
      [`${BASE}/`, 200],
      [`${BASE}/assets/index.js`, 200],
    ]),
    events: [
      { url: `${BASE}/`, status: 200 },
      { url: `${BASE}/assets/index.js`, status: 200 },
    ],
  };
  expect(routeCoverage(fabricated).length).toBeGreaterThan(0);
});
