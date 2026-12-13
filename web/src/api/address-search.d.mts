export function requestLocal(
  path: string,
  options: RequestInit,
  fetchImpl?: typeof fetch,
): Promise<Response>;
export function assertRelative(path: string, text: string): void;
export function postAddressSearch(
  text: string,
  lang: string,
  fetchImpl?: typeof fetch,
): Promise<unknown>;
