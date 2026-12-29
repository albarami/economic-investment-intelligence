export function requestLocal(
  path: string,
  options: RequestInit,
  fetchImpl?: typeof fetch,
): Promise<Response>;
export function assertRelative(path: string, text: string): void;
export const STRUCTURED_ADDRESS_PATH: string;
export function postStructuredAddress(
  zone: string,
  street: string,
  building: string,
  fetchImpl?: typeof fetch,
): Promise<unknown>;
