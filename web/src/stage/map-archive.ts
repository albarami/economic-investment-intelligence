/**
 * One local PMTiles archive. Retry a transient range failure once on demand.
 * A visible tile lost twice can stay missing until the map asks for it again.
 */
import {
  EtagMismatch,
  PMTiles,
  SharedPromiseCache,
  type RangeResponse,
  type Source,
} from 'pmtiles';
import { editionFetch } from '../api/edition';

const FAILED = 'operation_failed';

async function readRange(
  url: string,
  offset: number,
  length: number,
  signal?: AbortSignal,
  expected?: string,
  allowShortHeader = true,
): Promise<RangeResponse> {
  const headers = new Headers({
    range: `bytes=${offset}-${offset + length - 1}`,
  });
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      signal?.throwIfAborted();
      const response = await editionFetch(url, {
        headers,
        signal,
        cache: 'no-store',
      });
      const { status } = response;
      // As in PMTiles, a tiny archive can answer the initial range with
      // its actual size. Negotiate a smaller range only once.
      if (status === 416 && offset === 0) {
        const value = response.headers.get('Content-Range') ?? '';
        const size = Number(/^bytes \*\/(\d+)$/.exec(value)?.[1]);
        if (allowShortHeader && size > 0 && size < length)
          return readRange(url, offset, size, signal, expected, false);
        break;
      }

      const tag = response.headers.get('ETag');
      const etag = tag && !tag.startsWith('W/') ? tag : undefined;
      if (status === 416 || (expected && etag && etag !== expected))
        throw new EtagMismatch(FAILED);
      if (status >= 500) continue;
      const size = Number(response.headers.get('Content-Length'));
      if (status !== 206 && !(status === 200 && size > 0 && size <= length)) {
        void response.body?.cancel().catch(() => {});
        break;
      }
      const data = await response.arrayBuffer();
      if (data.byteLength < (offset === 0 ? size : length)) continue;
      return {
        data,
        etag,
        cacheControl: response.headers.get('Cache-Control') ?? undefined,
        expires: response.headers.get('Expires') ?? undefined,
      };
    } catch (error) {
      if (error instanceof EtagMismatch) throw error;
      if (
        signal?.aborted ||
        (error as { name?: string } | null)?.name === 'AbortError'
      )
        throw new DOMException(FAILED, 'AbortError');
      // A rejected fetch or body read uses the same two-attempt budget.
    }
  }
  throw new Error(FAILED);
}

type Entry = Parameters<SharedPromiseCache['cache']['set']>[1];

/** Keep PMTiles' request sharing, reference-counted aborts and pruning. */
class ArchiveEntries extends Map<string, Entry> {
  constructor(private readonly pending: SharedPromiseCache['pendingFetches']) {
    super();
  }

  override set(key: string, entry: Entry) {
    entry.data.catch(() => {
      // A cancelled directory may already have a new reader under this key.
      if (this.get(key) === entry) {
        this.delete(key);
        this.pending.delete(key);
      }
    });
    return super.set(key, entry);
  }
}

class ArchiveCache extends SharedPromiseCache {
  override cache = new ArchiveEntries(this.pendingFetches);

  // PMTiles calls invalidate without awaiting it and immediately reads the
  // shared header. That read reports any failure. End the refresh either way.
  override async invalidate(source: Source) {
    const key = source.getKey();
    if (this.invalidations.has(key)) return;
    this.cache.delete(key);
    const finish = () => {
      this.invalidations.delete(key);
    };
    this.invalidations.set(key, this.getHeader(source).then(finish, finish));
  }
}

export function openArchive(url: string): PMTiles {
  return new PMTiles(
    {
      getKey: () => url,
      getBytes: (...args) => readRange(url, ...args),
    },
    new ArchiveCache(),
  );
}
