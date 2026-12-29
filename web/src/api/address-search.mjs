export function assertRelative(path, text) {
  if (path.includes('://') || path.startsWith('//')) {
    throw new Error('absolute URL');
  }
  if (text !== '' && path.includes(text)) {
    throw new Error('text in URL');
  }
}

export const STRUCTURED_ADDRESS_PATH = '/api/address-search/structured';

/**
 * The offline structured lookup (decision 0079 items 4 and 5): exactly the
 * three digit strings as they were typed. No number is made of them, so a
 * leading zero stays, and no typed text goes with them.
 */
export async function postStructuredAddress(
  zone,
  street,
  building,
  fetchImpl = fetch,
) {
  const response = await requestLocal(
    STRUCTURED_ADDRESS_PATH,
    {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ zone, street, building }),
    },
    fetchImpl,
  );
  if (!response.ok) return null;
  return response.json();
}

/** Shared local transport; map availability and tiles use no-store explicitly. */
export function requestLocal(path, options, fetchImpl = fetch) {
  assertRelative(path, '');
  if (!path.startsWith('/api/')) throw new Error('non-local route');
  return fetchImpl(path, options);
}
