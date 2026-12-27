// @vitest-environment jsdom
/** Real PMTiles protocol and decoder. Only the renderer and transport are doubles. */
import { afterEach, expect, it, vi } from 'vitest';
import { EtagMismatch, PMTiles, Protocol } from 'pmtiles';
import { startMap } from '../../src/stage/map-boot';

const renderer = vi.hoisted(() => ({
  maps: [] as object[],
  overlays: [] as object[],
  protocols: new Map<string, Protocol['tile']>(),
  onMap: () => {},
}));
vi.mock('maplibre-gl', async () => {
  const { mapLibreDouble } = await import('../fixtures/renderer-doubles');
  const base = mapLibreDouble(renderer);
  return {
    ...base,
    Map: class extends base.Map {
      constructor(options: { style: unknown }) {
        super(options);
        renderer.onMap();
      }
    },
  };
});
vi.mock('@deck.gl/maplibre', async () => {
  const { overlayDouble } = await import('../fixtures/renderer-doubles');
  return overlayDouble(renderer);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  renderer.onMap = () => {};
  renderer.maps.length = renderer.overlays.length = 0;
});

const header = 'bytes=0-16383';
const directory = 'bytes=20000-20008';
const first = 'bytes=30000-30001';
const second = 'bytes=30002-30003';
const normal = [header, directory, first];

// All directory fields fit in a single varint byte. The root points to
// one leaf with two consecutive, different tile bodies at zoom one.
function inventedArchive() {
  const bytes = new Uint8Array(30004);
  const view = new DataView(bytes.buffer);
  bytes.set(new TextEncoder().encode('PMTiles'));
  bytes[7] = 3;
  [127, 5, 132, 0, 20000, 9, 30000, 4, 2, 2, 2].forEach((value, i) =>
    view.setUint32(8 + 8 * i, value, true),
  );
  bytes.set([1, 1, 1, 1, 1, 1], 96);
  [50, 24, 53, 27].forEach((degrees, i) =>
    view.setInt32(102 + 4 * i, degrees * 1e7, true),
  );
  bytes.set([1, 1, 0, 9, 1], 127);
  bytes.set([2, 1, 1, 1, 1, 2, 2, 1, 0], 20000);
  bytes.set([21, 22, 31, 32], 30000);
  return bytes;
}

const bytes = inventedArchive();
const tileOne = new Uint8Array([21, 22]);
const tileTwo = new Uint8Array([31, 32]);
let serial = 0;

type Fault = (response: Response) => Response | Promise<Response>;
function offline(): never {
  throw new TypeError('SYN-browser-text');
}

function page(faults: Record<string, Fault[]> = {}) {
  // The protocol outlives a map. Give each test a fresh archive key.
  const url = `/tiles/SYN-${++serial}.pmtiles`;
  const source = `pmtiles://${url}`;
  const ranges: string[] = [];
  const requests: RequestInit[] = [];
  const addresses: string[] = [];
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
  vi.stubGlobal('fetch', async (address: string, init: RequestInit) => {
    const range = new Headers(init.headers).get('Range')!;
    addresses.push(address);
    requests.push(init);
    ranges.push(range);
    const [start, end] = range.slice(6).split('-').map(Number);
    const body = bytes.slice(start, end + 1);
    const response = new Response(body, {
      status: 206,
      headers: { 'Content-Length': String(body.length), ETag: '"a"' },
    });
    return faults[range]?.shift()?.(response) ?? response;
  });

  function tile(y = 0, controller = new AbortController()) {
    const read = renderer.protocols.get('pmtiles')!;
    return read({ url: `${source}/1/0/${y}` }, controller).then((r) => r.data);
  }

  function open(duringConstruction = () => {}) {
    renderer.onMap = duringConstruction;
    return startMap(document.createElement('div'), {
      version: 8,
      sources: { protomaps: { type: 'vector', url: source } },
      layers: [],
    });
  }

  return { url, addresses, ranges, requests, warn, tile, open };
}

it.each([
  'Mozilla/5.0 (X11; Linux) Chrome/140',
  'Mozilla/5.0 (Macintosh) Chrome/140',
  'Mozilla/5.0 (Windows NT 10.0) Chrome/140',
  'Mozilla/5.0 (Windows NT 10.0) Firefox/140',
])('T1 uses no-store for every piece on %s', async (userAgent) => {
  vi.stubGlobal('navigator', { userAgent });
  const p = page();
  const map = await p.open();
  expect(await p.tile()).toEqual(tileOne);
  expect(p.ranges).toEqual(normal);
  expect(p.requests.map((r) => r.cache)).toEqual(normal.map(() => 'no-store'));
  expect(p.addresses).toEqual(normal.map(() => p.url));
  for (const request of p.requests) {
    expect(request.credentials).toBeUndefined();
    expect([...new Headers(request.headers).keys()]).toEqual(['range']);
  }
  map.remove();
});

it.each(normal)('T2 recovers one network failure at %s', async (range) => {
  const p = page({ [range]: [offline] });
  const map = await p.open();
  const result = await Promise.allSettled([p.tile()]);
  expect(p.ranges).toEqual(normal.flatMap((r) => (r === range ? [r, r] : r)));
  expect(result).toEqual([{ status: 'fulfilled', value: tileOne }]);
  expect(map.canFrameCountry).toBe(true);
  expect(p.warn).not.toHaveBeenCalled();
  expect(p.addresses).toEqual(p.ranges.map(() => p.url));
  expect(p.requests.every((r) => r.cache === 'no-store')).toBe(true);
  map.remove();
});

function status(code: number): Fault {
  return () => new Response(null, { status: code });
}

function brokenBody(response: Response) {
  vi.spyOn(response, 'arrayBuffer').mockRejectedValue(new Error('SYN-body'));
  return response;
}

function cutShort(response: Response) {
  return new Response(tileOne.slice(0, 1), {
    status: 206,
    headers: response.headers,
  });
}

const transient: [string, Fault][] = [
  ['network', offline],
  ['body read', brokenBody],
  ['truncated body', cutShort],
  ['500', status(500)],
  ['599', status(599)],
];

it.each(transient)('T3 retries %s once', async (_, fail) => {
  const p = page({ [first]: [fail] });
  const map = await p.open();
  const result = await Promise.allSettled([p.tile()]);
  expect(p.ranges).toEqual([...normal, first]);
  expect(result).toEqual([{ status: 'fulfilled', value: tileOne }]);
  expect(p.requests.at(-1)!.signal).toBe(p.requests.at(-2)!.signal);
  map.remove();
});

// Each pair, including a change of failure kind, shares one retry budget.
it.each(
  transient.flatMap(([a, fail]) =>
    transient.map(([b, again]) => [a, b, fail, again] as const),
  ),
)('T3 stops after %s then %s', async (_, _next, fail, again) => {
  const p = page({ [first]: [fail, again] });
  const map = await p.open();
  const result = await Promise.allSettled([p.tile()]);
  expect(p.ranges).toEqual([...normal, first]);
  expect(result).toEqual([
    { status: 'rejected', reason: new Error('operation_failed') },
  ]);
  map.remove();
});

it.each([204, 300, 403, 404, 429, 499])('T3 stops at HTTP %i', async (code) => {
  const p = page({ [first]: [status(code)] });
  const map = await p.open();
  await expect(p.tile()).rejects.toThrow(/^operation_failed$/);
  expect(p.ranges).toEqual(normal);
  map.remove();
});

it.each([null, '3'])(
  'T3 refuses an unbounded 200 with length %s',
  async (length) => {
    const whole = () =>
      new Response(null, {
        status: 200,
        headers: length ? { 'Content-Length': length } : {},
      });
    const p = page({ [first]: [whole] });
    const map = await p.open();
    await expect(p.tile()).rejects.toThrow(/^operation_failed$/);
    expect(p.ranges).toEqual(normal);
    map.remove();
  },
);

function shortHeader(size: number): Fault {
  return () =>
    new Response(null, {
      status: 416,
      headers: { 'Content-Range': `bytes */${size}` },
    });
}

it('T3 a 416 for a short archive negotiates a smaller header range once', async () => {
  const small = bytes.slice(0, 134);
  const view = new DataView(small.buffer);
  [132, 0, 132, 2, 1, 1, 1].forEach((value, i) =>
    view.setUint32(40 + 8 * i, value, true),
  );
  small.set([1, 1, 1, 2, 1, ...tileOne], 127);
  const p = page({
    [header]: [shortHeader(134)],
    'bytes=0-133': [() => new Response(small, { status: 206 })],
  });
  const map = await p.open();
  expect(map.canFrameCountry).toBe(true);
  expect(p.ranges).toEqual([header, 'bytes=0-133']);
  expect(p.requests.map((r) => r.cache)).toEqual(['no-store', 'no-store']);
  map.remove();
});

it.each([
  ['missing', status(416)],
  ['zero', shortHeader(0)],
  ['same', shortHeader(16384)],
] as const)('T3 stops at a header 416 with %s size', async (_, fail) => {
  const p = page({ [header]: [fail] });
  const map = await p.open();
  expect(p.warn).toHaveBeenCalledExactlyOnceWith('operation_failed');
  expect(p.ranges).toEqual([header]);
  map.remove();
});

it('T3 stops after one short header adjustment', async () => {
  const p = page({
    [header]: [shortHeader(134)],
    'bytes=0-133': [shortHeader(133)],
  });
  const map = await p.open();
  expect(p.ranges).toEqual([header, 'bytes=0-133']);
  expect(p.warn).toHaveBeenCalledExactlyOnceWith('operation_failed');
  map.remove();
});

it.each(['signal', 'AbortError', 'cancelled 503'])(
  'T3 never retries an abort by %s',
  async (kind) => {
    const controller = new AbortController();
    const cancel = () => {
      if (kind === 'cancelled 503') {
        controller.abort();
        return new Response(null, { status: 503 });
      }
      if (kind === 'signal') {
        controller.abort('SYN-abort');
        return offline();
      }
      throw new DOMException('SYN-abort', 'AbortError');
    };
    const p = page({ [first]: [cancel] });
    const map = await p.open();
    const result = await Promise.allSettled([p.tile(0, controller)]);
    expect(p.ranges).toEqual(normal);
    expect(result[0]).toMatchObject({
      status: 'rejected',
      reason: { name: 'AbortError', message: 'operation_failed' },
    });
    map.remove();
  },
);

function changed(response: Response) {
  response.headers.set('ETag', '"b"');
  return response;
}

it.each([
  ['strong ETag', changed],
  ['416', status(416)],
] as const)(
  'T3 leaves %s to PMTiles to refresh the header first',
  async (_, fail) => {
    const p = page({ [first]: [fail] });
    const map = await p.open();
    await expect(p.tile()).resolves.toEqual(tileOne);
    expect(p.ranges).toEqual([...normal, header, first]);
    expect(p.requests.map((r) => r.cache)).toEqual(
      p.ranges.map(() => 'no-store'),
    );
    map.remove();
  },
);

it('T3 a second changed ETag ends the library refresh', async () => {
  const p = page({ [first]: [changed, changed] });
  const map = await p.open();
  const result = await Promise.allSettled([p.tile()]);
  expect(p.ranges).toEqual([...normal, header, first]);
  expect(result[0]).toMatchObject({
    status: 'rejected',
    reason: new EtagMismatch('operation_failed'),
  });
  map.remove();
});

it('T3 ignores a weak ETag', async () => {
  const p = page({
    [first]: [
      (response) => {
        response.headers.set('ETag', 'W/"b"');
        return response;
      },
    ],
  });
  const map = await p.open();
  expect(await p.tile()).toEqual(tileOne);
  expect(p.ranges).toEqual(normal);
  map.remove();
});

it.each([
  [header, [header, header], [header, directory, second]],
  [directory, [header, directory, directory], [directory, second]],
] as const)(
  'T4 the next tile can read %s after two failures',
  async (range, before, after) => {
    const p = page({ [range]: [offline, offline] });
    let initial!: Promise<PromiseSettledResult<unknown>[]>;
    const map = await p.open(() => {
      initial = Promise.allSettled([p.tile()]);
    });
    const result = await initial;
    expect(p.ranges).toEqual(before);
    expect(result).toEqual([
      { status: 'rejected', reason: new Error('operation_failed') },
    ]);
    const next = await Promise.allSettled([p.tile(1)]);
    expect(p.ranges).toEqual([...before, ...after]);
    expect(next).toEqual([{ status: 'fulfilled', value: tileTwo }]);
    map.remove();
  },
);

it('T4 drops a rejected directory when PMTiles refreshes its header', async () => {
  const p = page({ [directory]: [changed] });
  const map = await p.open();
  const result = await Promise.allSettled([p.tile()]);
  expect(p.ranges).toEqual([header, directory, header, directory, first]);
  expect(result).toEqual([{ status: 'fulfilled', value: tileOne }]);
  map.remove();
});

it('T4 a failed header refresh does not block the next change', async () => {
  const p = page({
    [header]: [(r) => r, offline, offline],
    [first]: [changed],
    [second]: [changed],
  });
  const map = await p.open();
  const result = await Promise.allSettled([p.tile()]);
  expect(p.ranges).toEqual([...normal, header, header]);
  expect(result).toEqual([
    { status: 'rejected', reason: new Error('operation_failed') },
  ]);
  expect(await p.tile(1)).toEqual(tileTwo);
  expect(p.ranges).toEqual([
    ...normal,
    header,
    header,
    header,
    second,
    header,
    second,
  ]);
  map.remove();
});

it('T5 concurrent changes share one fresh header', async () => {
  const p = page({ [first]: [changed], [second]: [changed] });
  const map = await p.open();
  expect(await Promise.all([p.tile(), p.tile(1)])).toEqual([tileOne, tileTwo]);
  expect(p.ranges.slice(0, 2)).toEqual([header, directory]);
  expect(p.ranges.slice(2, 4).sort()).toEqual([first, second]);
  expect(p.ranges[4]).toBe(header);
  expect(p.ranges.slice(5).sort()).toEqual([first, second]);
  map.remove();
});

it('T5 joins concurrent header and directory reads for distinct tiles', async () => {
  const p = page();
  let both!: Promise<unknown[]>;
  const map = await p.open(() => {
    both = Promise.all([p.tile(), p.tile(1)]);
  });
  expect(await both).toEqual([tileOne, tileTwo]);
  expect(p.ranges.slice(0, 2)).toEqual([header, directory]);
  expect(p.ranges.slice(2).sort()).toEqual([first, second]);
  map.remove();
});

it('T5 cancelling one reader leaves the other directory reader active', async () => {
  const controller = new AbortController();
  const p = page({
    [directory]: [
      (r) => {
        queueMicrotask(() => controller.abort());
        return r;
      },
    ],
  });
  const map = await p.open();
  const [cancelled, active] = await Promise.allSettled([
    p.tile(0, controller),
    p.tile(1),
  ]);
  expect(cancelled).toMatchObject({
    status: 'rejected',
    reason: { name: 'AbortError' },
  });
  expect(active).toEqual({ status: 'fulfilled', value: tileTwo });
  expect(p.ranges).toEqual([header, directory, second]);
  map.remove();
});

it('T5 a late cancellation leaves the replacement directory intact', async () => {
  const started = Promise.withResolvers<void>();
  const late = Promise.withResolvers<Response>();
  const controller = new AbortController();
  const p = page({
    [directory]: [
      () => {
        started.resolve();
        return late.promise;
      },
    ],
  });
  const map = await p.open();
  const cancelled = Promise.allSettled([p.tile(0, controller)]);
  await started.promise;
  controller.abort();
  expect(await p.tile(1)).toEqual(tileTwo);
  late.reject(new DOMException('SYN-late', 'AbortError'));
  expect((await cancelled)[0]).toMatchObject({
    status: 'rejected',
    reason: { name: 'AbortError' },
  });
  expect(await p.tile()).toEqual(tileOne);
  expect(p.ranges).toEqual([header, directory, directory, second, first]);
  map.remove();
});

it.each(['tile', 'frame'])(
  'T6 one archive when the %s asks first',
  async (firstReader) => {
    const added = vi.spyOn(Protocol.prototype, 'add');
    const framed = vi.spyOn(PMTiles.prototype, 'getHeader');
    const loaded = vi.spyOn(PMTiles.prototype, 'getZxy');
    const p = page();
    let early: Promise<unknown> | undefined;
    const map = await p.open(() => {
      if (firstReader === 'tile') early = p.tile();
    });
    expect(await (early ?? p.tile())).toEqual(tileOne);
    const archive = added.mock.contexts[0]!.get(p.url);
    expect(archive).toBeInstanceOf(PMTiles);
    expect(framed).toHaveBeenCalledOnce();
    expect(framed.mock.contexts[0]).toBe(archive);
    expect(loaded.mock.contexts[0]).toBe(archive);
    expect(p.ranges).toEqual(normal);
    expect(p.requests[0]!.cache).toBe('no-store');
    expect(map.cameraState!().center).toEqual([51.5, 25.3]);
    map.remove();
    const again = await p.open();
    expect(framed.mock.contexts[1]).toBe(archive);
    expect(p.ranges).toEqual(normal);
    again.remove();
  },
);

it('T6 a lost header leaves only the closed warning and world camera', async () => {
  const p = page({ [header]: [offline, offline] });
  const map = await p.open();
  expect(p.warn).toHaveBeenCalledExactlyOnceWith('operation_failed');
  expect(map.canFrameCountry).toBe(false);
  expect(map.cameraState!().center).toEqual([0, 0]);
  expect(p.ranges).toEqual([header, header]);
  map.remove();
});
