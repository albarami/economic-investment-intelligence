/**
 * A window of a given size for the component tests: `matchMedia` answers the
 * width and height conditions of a query, and `resize` tells every listener.
 */
import { act } from '@testing-library/react';
import { vi } from 'vitest';

export function viewport(width = 390, height = 844) {
  const listeners = new Set<() => void>();
  vi.stubGlobal('matchMedia', (query: string) => ({
    get matches() {
      return query.split(' and ').every((part) => {
        const match = /^\((min|max)-(width|height): (\d+)px\)$/.exec(part);
        if (!match) throw new Error(query);
        const size = match[2] === 'width' ? width : height;
        return match[1] === 'min'
          ? size >= Number(match[3])
          : size <= Number(match[3]);
      });
    },
    addEventListener: (type: string, fn: () => void) => {
      if (type === 'change') listeners.add(fn);
    },
    removeEventListener: (type: string, fn: () => void) => {
      if (type === 'change') listeners.delete(fn);
    },
  }));
  return {
    listeners,
    resize(w: number, h: number) {
      width = w;
      height = h;
      act(() => listeners.forEach((notify) => notify()));
    },
  };
}
