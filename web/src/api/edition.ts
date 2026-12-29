import { useSyncExternalStore } from 'react';

// One document lifetime. Late replies from the first edition are still usable.
let first: string | undefined;
let changed = false;
const listeners = new Set<() => void>();

function subscribe(notify: () => void) {
  listeners.add(notify);
  return () => listeners.delete(notify);
}

const snapshot = () => changed;

export function useEditionChanged() {
  return useSyncExternalStore(subscribe, snapshot, snapshot);
}

export async function editionFetch(input: string, init: RequestInit) {
  const response = await fetch(input, init);
  const value = response.headers?.get?.('EII-Edition');
  if (typeof value === 'string' && /^[0-9a-f]{16}$/.test(value)) {
    first ??= value;
    if (value !== first) {
      changed = true;
      for (const notify of listeners) notify();
      try {
        await response.body?.cancel();
      } catch {
        // A locked or already failed stream cannot change the refusal.
      }
      throw new Error('edition_changed');
    }
  }
  return response;
}
