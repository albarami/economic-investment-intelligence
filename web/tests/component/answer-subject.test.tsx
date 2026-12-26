// @vitest-environment jsdom
import { cleanup, fireEvent, render, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type { MapSubject } from '../../src/journeys/answer/contract';
import { Stage } from '../../src/stage/Stage';
import { creditSources, layerSourceRow } from '../fixtures/layer-registry';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function handle() {
  return {
    remove: vi.fn(),
    mountOverlay: vi.fn(),
    bind: vi.fn(),
    unbind: vi.fn(),
    project: ({
      longitude,
      latitude,
    }: {
      longitude: number;
      latitude: number;
    }) => ({
      x: longitude * 10,
      y: latitude * 10,
    }),
    unproject: () => ({ longitude: 0, latitude: 0 }),
    suspendGestures: vi.fn(),
    restoreGestures: vi.fn(),
    centre: () => ({ longitude: 0, latitude: 0 }),
    bindView: vi.fn(),
    unbindView: vi.fn(),
  };
}

const SOURCES = creditSources('src-invented-a', 'src-invented-b').map(
  layerSourceRow,
);

/** Three invented entries; the last two lie on one another. */
const SUBJECT: MapSubject = {
  districts: [],
  listed: [
    { id: 'INVENTED-one', position: [51.5, 25.3] },
    { id: 'INVENTED-two', position: [51.6, 25.4] },
    { id: 'INVENTED-three', position: [51.6, 25.4] },
  ],
  selected: 'INVENTED-three',
  sources: SOURCES,
};

async function stage(subject: MapSubject | null, onPick = vi.fn()) {
  vi.stubGlobal('fetch', async () => ({ ok: false }));
  const map = handle();
  const view = render(
    <Stage
      language="en"
      theme="light"
      extractUrl="/INVENTED.pmtiles"
      mapStarter={() => map}
      subject={subject}
      onPickSubject={onPick}
      compactControls
    />,
  );
  await waitFor(() =>
    expect(
      view.container.querySelector('.stage')?.getAttribute('data-state'),
    ).toBe('ready'),
  );
  return { ...view, onPick, map };
}

describe('the subject of an answer on the map', () => {
  it('T8 draws the points, a ring for two at one place and the chosen one, and gives a press back', async () => {
    const { container, onPick } = await stage(SUBJECT);
    const points = [
      ...container.querySelectorAll<HTMLElement>('[data-subject-point]'),
    ];
    expect(points.map((point) => point.dataset.members)).toEqual([
      'INVENTED-one',
      'INVENTED-two INVENTED-three',
    ]);
    const [single, group] = points as [HTMLElement, HTMLElement];
    expect(single.hasAttribute('data-group')).toBe(false);
    expect(group.hasAttribute('data-group')).toBe(true);
    expect(single.style.transform).toBe(
      'translate(515px,253px) translate(-50%,-50%)',
    );
    // The chosen one is told by more than its colour.
    expect(group.getAttribute('aria-pressed')).toBe('true');
    expect(group.hasAttribute('data-chosen')).toBe(true);
    expect(group.textContent).toBe('Grouped entries · Selected');
    expect(single.getAttribute('aria-pressed')).toBe('false');
    expect(single.textContent).toBe('Listed entry');
    fireEvent.click(single);
    expect(onPick).toHaveBeenCalledWith('INVENTED-one');
    // No numeral stands on a mark.
    expect(
      container.querySelector('[data-part="answer-subject"]')?.textContent,
    ).not.toMatch(/\p{Nd}/u);
  });

  it('T8 keeps the credit of every drawn row with the map credits', async () => {
    const { container } = await stage(SUBJECT);
    const credits = container.querySelector('[data-part="attribution"]');
    expect(
      [...(credits?.querySelectorAll<HTMLElement>('[data-source]') ?? [])].map(
        (credit) => credit.dataset.source,
      ),
    ).toEqual(['src-invented-a', 'src-invented-b']);
  });

  it('T8 draws nothing for an empty subject and for none (counter-case)', async () => {
    for (const subject of [null, { ...SUBJECT, listed: [] }]) {
      const { container, unmount } = await stage(subject);
      expect(container.querySelector('[data-subject-point]')).toBeNull();
      expect(
        container.querySelector('[data-part="answer-subject"]'),
      ).toBeNull();
      expect(
        container.querySelector('[data-part="attribution"] [data-source]'),
      ).toBeNull();
      unmount();
    }
  });
});
