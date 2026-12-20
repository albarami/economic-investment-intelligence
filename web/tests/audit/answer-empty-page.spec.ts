import { expect, test } from '@playwright/test';
import { createServer as createHttpServer } from 'node:http';

test('the empty page requests no tile and reaches no foreign origin', async ({
  page,
}) => {
  const tiles: string[] = [];
  const requests: string[] = [];
  page.on('request', (request) => {
    const url = request.url();
    requests.push(url);
    if (url.includes('pmtiles') || url.includes('/tiles/')) tiles.push(url);
  });
  const foreignServer = createHttpServer((incoming) =>
    incoming.socket.destroy(),
  );
  await new Promise<void>((resolve, reject) => {
    foreignServer.once('error', reject);
    foreignServer.listen(0, '127.0.0.1', resolve);
  });
  const address = foreignServer.address();
  if (!address || typeof address === 'string')
    throw new Error('foreign loopback server did not bind');
  // eslint-disable-next-line @typescript-eslint/no-unused-vars -- plant hook: the A-G10 foreign plants use this origin
  const foreign = `http://127.0.0.1:${address.port}`;
  try {
    await page.goto('/');
    await expect(
      page.getByRole('alert'),
      'emptyPageVisibleAlertProof',
    ).toBeVisible();
    expect(tiles, 'emptyPageTileProof').toEqual([]);
    const own = new URL(page.url()).origin;
    for (const url of requests)
      expect(new URL(url).origin, `emptyPageOriginProof ${url}`).toBe(own);
  } finally {
    await new Promise<void>((resolve, reject) => {
      foreignServer.close((error) => (error ? reject(error) : resolve()));
    });
  }
});
