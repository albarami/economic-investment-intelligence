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
  const response = await fetchImpl(path, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ text, lang }),
  });
  if (response.status === 404) {
    return { state: 'gazetteer_only' };
  }
  const payload = await response.json();
  return { results: payload.results };
}
