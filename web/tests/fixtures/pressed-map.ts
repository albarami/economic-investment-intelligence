/**
 * The invented map of the card tests, and the factories of the three mocks
 * that a test file names. Nothing of the page is read here, so that a mock
 * can load this file while the page itself is still loading.
 */
import { vi } from 'vitest';

/** The side of the invented map in pixels: jsdom measures no size. */
export const FRAME = 320;
type At = { x: number; y: number };
type Listener = (event: Record<string, unknown>) => void;
const listeners = new Map<string, Set<Listener>>();

/** The invented map says what a real map says, when a test tells it to. */
export const map = {
  emit(type: string, at: At = { x: 0, y: 0 }): void {
    for (const listener of [...(listeners.get(type) ?? [])])
      listener({ type, ...at });
  },
  forget(): void {
    listeners.clear();
  },
};

export const mapBoot = {
  startMap: () => ({
    camera: vi.fn(),
    remove: vi.fn(),
    restoreGestures: vi.fn(),
    suspendGestures: vi.fn(),
    bind(type: string, listener: Listener) {
      if (!listeners.has(type)) listeners.set(type, new Set());
      listeners.get(type)!.add(listener);
    },
    unbind(type: string, listener: Listener) {
      listeners.get(type)?.delete(listener);
    },
    mountOverlay: vi.fn(),
    bindView: vi.fn(),
    unbindView: vi.fn(),
    project: (at: { longitude: number; latitude: number }) => ({
      x: at.longitude * FRAME,
      y: at.latitude * FRAME,
    }),
    unproject: ({ x, y }: At) => ({
      longitude: x / FRAME,
      latitude: y / FRAME,
    }),
    centre: () => ({ longitude: 0.5, latitude: 0.5 }),
  }),
};

export const overlay = {
  overlayFor: () => ({}),
  firstLabelLayerId: () => null,
};

/** The answers of the two searchable lists; the page fixture sets them. */
export const lists: { answer: ((key: string) => unknown) | null } = {
  answer: null,
};

export const publicLayer = {
  loadPublicLayer: async (key: string) => lists.answer?.(key),
};
