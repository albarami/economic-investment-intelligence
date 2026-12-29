import { createContext, useSyncExternalStore } from 'react';

// A null Stage payload can mean loading, unavailable, or no data.
export const LayerLoadingContext = createContext(false);
// Suppress drawing independently of the answer's sources and the clock.
export const LayerHiddenContext = createContext(false);

function subscribe(resize: () => void) {
  window.addEventListener('resize', resize);
  return () => window.removeEventListener('resize', resize);
}

function largeMap() {
  return window.innerWidth >= 1440 && window.innerHeight >= 900;
}

export function useLargeMap() {
  return useSyncExternalStore(subscribe, largeMap, () => false);
}
