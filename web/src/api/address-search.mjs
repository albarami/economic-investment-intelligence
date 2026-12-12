export const ADDRESS_SEARCH_PATH = '/api/address-search';

export function assertRelative(path, text) {
  if (path.includes('://') || path.startsWith('//')) {
    throw new Error('absolute URL');
  }
  if (text !== '' && path.includes(text)) {
    throw new Error('text in URL');
  }
}

export async function postAddressSearch(text, lang, fetchImpl = fetch) {
  const path = ADDRESS_SEARCH_PATH;
  assertRelative(path, text);
  const response = await requestLocal(
    path,
    {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ text, lang }),
    },
    fetchImpl,
  );
  if (response.status === 404) {
    return { state: 'gazetteer_only' };
  }
  const payload = await response.json();
  return { results: payload.results };
}

/** Shared local transport; map availability and tiles use no-store explicitly. */
export function requestLocal(path, options, fetchImpl = fetch) {
  assertRelative(path, '');
  if (!path.startsWith('/api/')) throw new Error('non-local route');
  return fetchImpl(path, options);
}
