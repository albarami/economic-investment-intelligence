// @vitest-environment jsdom
import { act, cleanup, fireEvent } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { resetArea } from '../../src/state/area-actions';
import { loadTurns } from '../support/answer-page';
import {
  acceptArea,
  forgetSeen,
  page,
  renderShell,
} from '../support/answer-shell';

vi.mock('../../src/api/release', () => ({ loadBasemapUrl: async () => null }));

const turns = await loadTurns();

/** Every key, value and area of the walk below. None is a word of the page. */
const HELD = [
  'people_by_hour',
  'invented_column',
  'cafe',
  'hotel',
  'evening',
  'wakrah',
  'INVENTED-area-leak',
  'INVENTED-district-leak',
];

type Sinks = {
  requests: string[];
  logs: string[];
  entries: number;
};

/** The stand-in for the network of the page; it keeps what was sent. */
let send: (
  input: unknown,
  init?: { method?: string; body?: unknown },
) => Promise<{ ok: boolean }> = async () => ({ ok: false });

function watch(): Sinks {
  const sinks: Sinks = { requests: [], logs: [], entries: history.length };
  send = async (input, init) => {
    sinks.requests.push(`${String(input)} ${String(init?.body ?? '')}`);
    return { ok: false };
  };
  vi.stubGlobal('fetch', send);
  for (const level of ['log', 'info', 'warn', 'error', 'debug'] as const)
    vi.spyOn(console, level).mockImplementation((...parts: unknown[]) => {
      sinks.logs.push(parts.map(String).join(' '));
    });
  return sinks;
}

function stored(storage: Storage): string {
  return Object.entries({ ...storage })
    .flat()
    .join(' ');
}

/** The places where a held word was found, by the name of the place. */
function leaks(sinks: Sinks): string[] {
  const places: Record<string, string> = {
    address: location.href,
    history: `${JSON.stringify(history.state)} ${history.length - sinks.entries}`,
    storage: `${stored(localStorage)} ${stored(sessionStorage)} ${document.cookie}`,
    request: sinks.requests.join(' '),
    log: sinks.logs.join(' '),
  };
  return Object.entries(places)
    .filter(
      ([name, held]) =>
        HELD.some((word) => held.includes(word)) ||
        (name === 'history' && !held.endsWith(' 0')),
    )
    .map(([name]) => name);
}

afterEach(() => {
  cleanup();
  act(() => {
    turns.startOver();
    resetArea();
  });
  forgetSeen();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
  history.replaceState(null, '', '/');
});

function walk(container: HTMLElement) {
  const press = (selector: string) => {
    const control = container.querySelector<HTMLElement>(selector);
    expect(control, `the control ${selector}`).not.toBeNull();
    act(() => {
      fireEvent.click(control as HTMLElement);
    });
  };
  acceptArea('INVENTED-area-leak');
  act(() =>
    turns.ask({
      key: 'invented_column',
      values: { business: 'cafe', when: 'evening', municipality: 'wakrah' },
      districts: ['INVENTED-district-leak'],
    }),
  );
  press('[data-kind="business"] [data-action="change"]');
  press('[data-kind="business"] [data-choice="hotel"]');
  press('[data-kind="when"] [data-action="remove"]');
  act(() => turns.ask({ key: 'people_by_hour', values: { business: 'cafe' } }));
  press('[data-action="language"]');
  press('[data-control="theme-dark"]');
  press('[data-action="answer-back"]');
}

describe('what stays in the page', () => {
  it('T7 puts no question, value or area into the address, the history, the storage, a request or a log', () => {
    const sinks = watch();
    const { container } = renderShell();
    walk(container);
    expect(page(container)?.dataset.question).toBe('invented_column');
    expect(leaks(sinks)).toEqual([]);
    // The address holds the language and the theme, and nothing else.
    expect(location.search).toBe('?lang=ar&theme=dark');
  });

  it.each([
    ['address', () => history.replaceState(null, '', '/?q=people_by_hour')],
    ['history', () => history.replaceState({ asked: 'cafe' }, '')],
    ['history', () => history.pushState(null, '', location.href)],
    ['storage', () => localStorage.setItem('INVENTED', 'evening')],
    ['storage', () => sessionStorage.setItem('INVENTED-area-leak', '')],
    ['request', () => void send('/api/INVENTED?area=INVENTED-area-leak')],
    [
      'request',
      () =>
        void send('/api/INVENTED', {
          method: 'POST',
          body: 'wakrah',
        }),
    ],
    ['log', () => console.info('asked', 'hotel')],
  ] as const)('T7 names a planted leak into the %s', (place, plant) => {
    const sinks = watch();
    const { container } = renderShell();
    walk(container);
    expect(leaks(sinks)).toEqual([]);
    plant();
    expect(leaks(sinks)).toEqual([place]);
  });
});
