import type { postAddressSearch } from '../api/address-search.mjs';

export function createPlaceSearch(poster: typeof postAddressSearch): {
  search(text: string, lang: string): Promise<unknown>;
  readonly results: unknown;
  close(): void;
};
