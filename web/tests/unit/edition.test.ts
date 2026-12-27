import { expect, it, vi } from 'vitest';
import { editionFetch } from '../../src/api/edition';
import { createSameOriginFetch } from '../../src/api/areas';

const sources = import.meta.glob<string>('../../src/api/**/*.{ts,tsx}', {
  query: '?raw',
  import: 'default',
  eager: true,
});

it('T4 sends all nine API requests through the edition check', () => {
  const callers: string[] = [];
  const direct: string[] = [];
  for (const [path, source] of Object.entries(sources)) {
    const file = path.slice('../../src/api/'.length);
    for (const call of source.matchAll(/\b(fetch|editionFetch)\s*\(/g)) {
      if (call[1] === 'fetch') direct.push(file);
      else if (file !== 'edition.ts') callers.push(file);
    }
  }
  expect(direct).toEqual(['edition.ts']);
  expect(callers.sort()).toEqual([
    'areas.ts',
    'market-reads.ts',
    'place-reads.ts',
    'public-layer.ts',
    'public-opening.ts',
    'public-opening.ts',
    'public-opening.ts',
    'public-opening.ts',
    'release.ts',
  ]);
});

it('T5 keeps the first edition through a switch and accepts a late reply', async () => {
  const first = '0a1b2c3d4e5f6789';
  const next = '98765fedcba43210';
  const init = {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: '{}',
  };
  const request = vi.fn();
  vi.stubGlobal('fetch', request);
  const ask = () => createSameOriginFetch()('/api/tools/make_area', init);
  const reply = (edition: unknown) => ({
    headers: {
      get: (name: string) =>
        name.toLowerCase() === 'eii-edition' ? edition : null,
    },
    status: 200,
    json: vi.fn(),
  });
  const ignored = [
    { status: 200 },
    { headers: {} },
    ...[
      null,
      undefined,
      '',
      {},
      [next],
      next.toUpperCase(),
      next + ', ' + next,
      next + '\n',
      ' ' + next,
      next + ' ',
      next.repeat(1024),
      ...Array.from({ length: 18 }, (_, i) => 'b'.repeat(i === 16 ? 18 : i)),
      ...Array.from(next, (_, i) => next.slice(0, i) + 'g' + next.slice(i + 1)),
    ].map(reply),
  ];
  try {
    for (const value of [...ignored, reply(first), reply(first), ...ignored]) {
      request.mockResolvedValueOnce(value);
      await expect(ask()).resolves.toBe(value);
    }
    let deliver!: (value: ReturnType<typeof reply>) => void;
    request.mockReturnValueOnce(
      new Promise((resolve) => {
        deliver = resolve;
      }),
    );
    const late = ask();
    const other = reply(next);
    request.mockResolvedValueOnce(other);
    await expect(ask()).rejects.toThrow(/^edition_changed$/);
    expect(other.json).not.toHaveBeenCalled();
    const old = reply(first);
    deliver(old);
    await expect(late).resolves.toBe(old);
    request.mockResolvedValueOnce(other);
    await expect(ask()).rejects.toThrow(/^edition_changed$/);
    expect(request).toHaveBeenCalledTimes(2 * ignored.length + 5);
    for (const args of request.mock.calls) {
      expect(args).toEqual(['/api/tools/make_area', init]);
    }
  } finally {
    vi.unstubAllGlobals();
  }
});

it.each(['closed', 'rejected', 'threw'])(
  'T7 closes a different edition before refusing it (%s)',
  async (mode) => {
    const order: string[] = [];
    const cancel = vi.fn(() => {
      if (mode === 'threw') throw new Error('locked');
      return Promise.resolve().then(async () => {
        // Give an unawaited refusal a chance to reach the caller first.
        await Promise.resolve();
        order.push('closed');
        if (mode === 'rejected') throw new Error('locked');
      });
    });
    const request = vi
      .fn()
      .mockResolvedValueOnce({ headers: { get: () => '0a1b2c3d4e5f6789' } })
      .mockResolvedValueOnce({
        headers: { get: () => '98765fedcba43210' },
        body: { cancel },
      });
    vi.stubGlobal('fetch', request);
    try {
      await editionFetch('/api', {});
      await expect(
        editionFetch('/api', {}).finally(() => order.push('refused')),
      ).rejects.toThrow(/^edition_changed$/);
      expect(cancel).toHaveBeenCalledTimes(1);
      expect(order).toEqual(
        mode === 'threw' ? ['refused'] : ['closed', 'refused'],
      );
    } finally {
      vi.unstubAllGlobals();
    }
  },
);
