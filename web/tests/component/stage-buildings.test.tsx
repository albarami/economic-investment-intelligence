// @vitest-environment jsdom
/**
 * S3-T16 in the mounted stage: the fixed heights read, the shadow selection on
 * every view change, building updates through the map handle, picking and the
 * legend. Invented buildings SYN-B-* from the route's own fixture body.
 */
import { readFileSync } from 'node:fs';
import {
  act,
  cleanup,
  fireEvent,
  render,
  renderHook,
  waitFor,
} from '@testing-library/react';
import type { Layer, PickingInfo } from '@deck.gl/core';
import type { ComponentProps } from 'react';
import { afterEach, expect, it, onTestFinished, vi } from 'vitest';

import { text, type Language } from '../../src/i18n';
import { Stage } from '../../src/stage/Stage';
import {
  BUILDINGS_LAYER,
  PROVISIONAL_BUILDING_CAP,
  SHADOWS_LAYER,
  verifyBuildingLayers,
  verifyBuildingWords,
  type BuildingPart,
  type ShadowView,
} from '../../src/stage/buildings3d';
import { scaledCap } from '../../src/stage/frame-budget';
import type { MapHandle } from '../../src/stage/map-boot';
import { useBuildings } from '../../src/stage/use-buildings';
import { heightsBody } from '../fixtures/building-heights';
import { EMPTY, NEAR, fakeMap, serve } from '../fixtures/building-stage';
import { fcPayload, fcRegistry } from '../fixtures/fc-firms';
import { viewport } from '../fixtures/window-size';
import { fixture } from '../unit/drawn-stage';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function keys(layer: Layer | undefined): string[] {
  return ((layer?.props.data ?? []) as BuildingPart[]).map(
    (part) => part.row.building_key,
  );
}

type StageProps = ComponentProps<typeof Stage>;

function stage(
  handle: MapHandle,
  buildingCap?: number,
  more: Partial<StageProps> = {},
) {
  const starter = () => handle;
  const props = {
    language: 'en' as const,
    theme: 'dark' as const,
    extractUrl: '/SYN-map.pmtiles',
    dayBasis: '2026-06-01',
    mapStarter: starter,
    buildingCap,
    ...more,
  };
  const view = render(<Stage {...props} />);
  return {
    ...view,
    pause: () => view.rerender(<Stage {...props} paused />),
    change: (update: Partial<StageProps>) =>
      act(async () => view.rerender(<Stage {...props} {...update} />)),
  };
}

/** Older manifests carry the terms alone. The API still sends the list. */
function olderBody() {
  const body = heightsBody();
  body.height_credits = [];
  return body;
}

function fakeFrames(map: ReturnType<typeof fakeMap>) {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  const pending = new Map<number, FrameRequestCallback>();
  let id = 0;
  let now = 0;
  const request = vi.fn((callback: FrameRequestCallback) => {
    pending.set(++id, callback);
    return id;
  });
  vi.stubGlobal('requestAnimationFrame', request);
  vi.stubGlobal('cancelAnimationFrame', (key: number) => pending.delete(key));
  const tick = (ms: number) => {
    now += ms;
    const callbacks = [...pending.values()];
    pending.clear();
    for (const callback of callbacks) callback(now);
    vi.advanceTimersByTime(0);
  };
  const move = (frames: number, ms: number) => {
    act(() => {
      for (let i = 0; i < frames; i++) {
        for (const listener of map.listeners) listener();
        vi.advanceTimersByTime(ms);
        tick(ms);
      }
    });
  };
  return { move, tick, request, pending };
}

async function movingStage(
  body = heightsBody(),
  more: Partial<StageProps> = {},
) {
  serve(body);
  const map = fakeMap();
  const frames = fakeFrames(map);
  const view = stage(map.handle, 4, more);
  await act(async () => {});
  expect(map.setBuildings).toHaveBeenCalled();
  return { map, frames, view };
}

it('turns shadows off on slow frames and keeps every own-height building', async () => {
  const { map, frames, view } = await movingStage();
  frames.move(41, 40);
  const [layers, cap] = map.setBuildings.mock.lastCall!;
  expect(keys(layers[1])).toEqual([]);
  expect(layers.map((layer) => layer.id)).toEqual([
    BUILDINGS_LAYER,
    SHADOWS_LAYER,
  ]);
  expect(keys(layers[0])).toEqual(['SYN-B-0001', 'SYN-B-0004', 'SYN-B-0005']);
  expect(cap).toBe(scaledCap(4, 40).cap);
  verifyBuildingLayers(layers, cap);
  verifyBuildingWords(view.container, {
    casting: [],
    limited: false,
    shadowsOff: true,
  });
  expect(
    view.container.querySelector('[data-words="shadow-off"]')?.textContent,
  ).toBe('Shadows are off: this device draws the map too slowly with them.');
  expect(
    view.container.querySelector('[data-words="shadow-estimated"]'),
  ).toBeNull();
  expect(
    view.container.querySelector('[data-words="shadow-limited"]'),
  ).toBeNull();
});

it('scales the full cap once and keeps the nearest shadows without oscillating', async () => {
  const { map, frames, view } = await movingStage();
  frames.move(40, 25);
  expect(map.setBuildings.mock.lastCall![1]).toBe(4);
  // The last interval alone must trigger the draw, without a further view event.
  act(() => frames.tick(25));
  const [layers, cap] = map.setBuildings.mock.lastCall!;
  expect(cap).toBe(scaledCap(4, 25).cap);
  expect(keys(layers[1])).toEqual(['SYN-B-0004', 'SYN-B-0005']);
  expect(
    view.container.querySelector('[data-words="shadow-limited"]')?.textContent,
  ).toBe(text('en', 'buildings.shadowLimited'));
  expect(view.container.querySelector('[data-words="shadow-off"]')).toBeNull();
  const draws = map.setBuildings.mock.calls.length;
  frames.move(40, 10);
  expect(map.setBuildings.mock.lastCall![1]).toBe(cap);
  frames.move(40, 25);
  frames.move(40, 26);
  expect(map.setBuildings.mock.lastCall![1]).toBe(cap);
  expect(map.setBuildings).toHaveBeenCalledTimes(draws);
});

it('samples only in motion, ignores one long frame and stops on idle or map removal', async () => {
  const { map, frames, view } = await movingStage();
  expect(frames.request).not.toHaveBeenCalled();
  frames.move(20, 10);
  expect(frames.pending.size).toBe(1);
  act(() => frames.tick(5000));
  frames.move(20, 10);
  expect(map.setBuildings.mock.lastCall![1]).toBe(4);
  frames.move(1, 0);
  act(() => {
    vi.advanceTimersByTime(249);
  });
  expect(frames.pending.size).toBe(1);
  act(() => {
    vi.advanceTimersByTime(1);
  });
  expect(frames.pending.size).toBe(0);
  frames.move(1, 10);
  expect(frames.pending.size).toBe(1);
  view.pause();
  expect(frames.pending.size).toBe(0);
});

it('keeps intervals across stops, excludes the pause and resets on a new map', async () => {
  serve(heightsBody());
  const map = fakeMap();
  const frames = fakeFrames(map);
  const isLive = () => true;
  const hook = renderHook(
    ({ handle, hidden }) =>
      useBuildings({ handle, hidden, isLive, ready: true, cap: 4 }),
    { initialProps: { handle: map.handle, hidden: false } },
  );
  await act(async () => {});
  frames.move(21, 40);
  expect(frames.pending.size).toBe(1);
  hook.rerender({ handle: map.handle, hidden: true });
  expect(frames.pending.size).toBe(0);
  frames.move(1, 5000);
  expect(frames.pending.size).toBe(0);
  hook.rerender({ handle: map.handle, hidden: false });
  frames.move(20, 40);
  expect(map.setBuildings.mock.lastCall![1]).toBe(4);
  frames.move(1, 40);
  expect(hook.result.current?.selection.shadowsOff).toBe(true);
  const next = fakeMap();
  hook.rerender({ handle: next.handle, hidden: false });
  expect(frames.pending.size).toBe(0);
  expect(next.setBuildings.mock.lastCall![1]).toBe(4);
  expect(keys(next.setBuildings.mock.lastCall![0][1])).toHaveLength(3);
});

it('does not sample when no building can be drawn', async () => {
  const body = heightsBody();
  body.buildings = body.buildings.filter((row) => row.height_m === null);
  const { frames } = await movingStage(body);
  frames.move(2, 40);
  expect(frames.request).not.toHaveBeenCalled();
});

it('keeps the full cap, shadows and words for fast frames', async () => {
  const { map, frames, view } = await movingStage();
  const draws = map.setBuildings.mock.calls.length;
  expect(map.setBuildings.mock.lastCall![1]).toBe(4);
  frames.move(41, 10);
  expect(map.setBuildings).toHaveBeenCalledTimes(draws);
  const [layers, cap] = map.setBuildings.mock.lastCall!;
  expect(cap).toBe(4);
  expect(keys(layers[1])).toEqual(['SYN-B-0004', 'SYN-B-0005', 'SYN-B-0001']);
  expect(
    view.container.querySelector('[data-words="shadow-estimated"]')
      ?.textContent,
  ).toBe(text('en', 'buildings.shadowEstimated'));
  expect(
    view.container.querySelector('[data-words="shadow-limited"]'),
  ).toBeNull();
  expect(view.container.querySelector('[data-words="shadow-off"]')).toBeNull();
});

it('reads the heights, draws own-height buildings with capped shadows and mounts the legend', async () => {
  serve(heightsBody());
  const map = fakeMap();
  const view = stage(map.handle, 2);
  await waitFor(() =>
    expect(
      view.container.querySelector('[data-part="buildings-legend"]'),
    ).not.toBeNull(),
  );
  await waitFor(() =>
    expect(
      view.container.querySelector('[data-words="shadow-limited"]')
        ?.textContent,
    ).toBe(text('en', 'buildings.shadowLimited')),
  );
  const [layers, cap] = map.setBuildings.mock.lastCall!;
  expect(cap).toBe(2);
  expect(layers.map((layer) => layer.id)).toEqual([
    BUILDINGS_LAYER,
    SHADOWS_LAYER,
  ]);
  expect(keys(layers[1])).toEqual(['SYN-B-0004', 'SYN-B-0005']);
  expect(keys(layers[0])).toEqual(['SYN-B-0001']);
  expect(
    view.container.querySelector('[data-words="heights-estimates"]')
      ?.textContent,
  ).toBe(text('en', 'buildings.estimates'));
});

it('selects again when the view moves, and a view with no building casts none', async () => {
  serve(heightsBody());
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
  expect(map.setBuildings.mock.lastCall![1]).toBe(PROVISIONAL_BUILDING_CAP);
  await waitFor(() =>
    expect(
      view.container.querySelector('[data-words="shadow-estimated"]'),
    ).not.toBeNull(),
  );
  await map.move(EMPTY);
  expect(keys(map.setBuildings.mock.lastCall![0][1])).toEqual([]);
  expect(
    view.container.querySelector('[data-words="shadow-estimated"]'),
  ).toBeNull();
  expect(
    view.container.querySelector('[data-words="shadow-limited"]'),
  ).toBeNull();
  const calls = map.setBuildings.mock.calls.length;
  await map.move({ ...EMPTY, centre: [51.201, 25.1] });
  // The same selection is not drawn twice.
  expect(map.setBuildings.mock.calls.length).toBe(calls);
});

it.each(['wsf3d', '3dglobfp'])(
  'a picked %s building opens its own source in More evidence',
  async (source) => {
    const body = heightsBody();
    body.buildings.find((row) => row.height_source === 'wsf3d')!.height_source =
      source;
    serve(body);
    const map = fakeMap();
    const view = stage(map.handle);
    await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
    const shadows = map.setBuildings.mock.lastCall![0][1]!;
    const picked = (shadows.props.data as BuildingPart[]).find(
      (part) => part.row.height_source === source,
    )!;
    const onClick = shadows.props.onClick as (
      info: PickingInfo<BuildingPart>,
    ) => void;
    act(() => onClick({ object: picked } as PickingInfo<BuildingPart>));
    await waitFor(() =>
      expect(
        view.container.querySelector(
          `[data-part="building-evidence"] [data-height-source="${source}"]`,
        ),
      ).not.toBeNull(),
    );
  },
);

it('a refused read draws no building and mounts no legend', async () => {
  const body = heightsBody();
  const entry = body.fallback_errors[0] as Record<string, unknown>;
  [entry.mean_signed_fact_id, entry.mean_abs_fact_id] = [
    entry.mean_abs_fact_id,
    entry.mean_signed_fact_id,
  ];
  serve(body);
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container.querySelector('.stage')?.getAttribute('data-state'),
    ).toBe('ready'),
  );
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  expect(map.setBuildings).not.toHaveBeenCalled();
  expect(
    view.container.querySelector('[data-part="buildings-legend"]'),
  ).toBeNull();
});

it('unbinds its view listener and drops the legend when the stage pauses', async () => {
  serve(heightsBody());
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() => expect(map.listeners.size).toBe(2));
  view.pause();
  await waitFor(() => expect(map.listeners.size).toBe(0));
  expect(map.handle.remove).toHaveBeenCalled();
  expect(
    view.container.querySelector('[data-part="buildings-legend"]'),
  ).toBeNull();
});

it('a map that cannot draw buildings never requests the heights', async () => {
  const fetcher = serve(heightsBody());
  const map = fakeMap();
  const plain: MapHandle = { ...map.handle, setBuildings: undefined };
  const view = stage(plain);
  await waitFor(() =>
    expect(
      view.container.querySelector('.stage')?.getAttribute('data-state'),
    ).toBe('ready'),
  );
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  const paths = fetcher.mock.calls.map((call) => call[0]);
  expect(paths).not.toContain('/api/building-heights');
  expect(
    view.container.querySelector('[data-part="buildings-legend"]'),
  ).toBeNull();
});

it('shows the fallback height credits in the map credits while those heights draw (PUB-110)', async () => {
  const body = heightsBody();
  body.buildings[0]!.height_source = '3dglobfp';
  serve(body);
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container.querySelector('[data-credit="bldg_3dglobfp"]'),
    ).not.toBeNull(),
  );
  await waitFor(() => expect(drawnKeys(map)).toContain('SYN-B-0005'));
  const wsf = view.container.querySelector('[data-credit="bldg_wsf3d"]');
  expect(wsf?.querySelector('[data-kind="calendar_year"]')?.textContent).toBe(
    '2016',
  );
  expect(wsf?.querySelector('a')?.getAttribute('href')).toBe(
    'https://settlement.invalid/SYN/edition',
  );
  const credit = view.container.querySelector('[data-credit="bldg_3dglobfp"]');
  expect(credit?.closest('[data-part="attribution"]')).not.toBeNull();
  expect(credit?.textContent).toContain(text('en', 'credits.heights.lead'));
  expect(credit?.querySelector('[data-fact-chip]')?.textContent ?? '').not.toBe(
    '',
  );
});

it('refuses the WSF 3D credit in place while the read lacks its year and landing page', async () => {
  serve(olderBody());
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container
        .querySelector('[data-height-credit-refused]')
        ?.getAttribute('data-height-credit-refused'),
    ).toBe('wsf3d_edition_year_invalid'),
  );
});

it('shows no height credit when no fallback height draws', async () => {
  const body = heightsBody();
  body.buildings = body.buildings.filter(
    (row) => row.height_source !== 'wsf3d' && row.height_source !== '3dglobfp',
  );
  serve(body);
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container.querySelector('[data-part="buildings-legend"]'),
    ).not.toBeNull(),
  );
  // The footprint credits stay; no fallback height credit shows.
  expect(view.container.querySelector('[data-credit^="bldg_"]')).toBeNull();
  expect(
    view.container.querySelector('[data-height-credit-refused]'),
  ).toBeNull();
});

function drawnKeys(map: ReturnType<typeof fakeMap>): string[] {
  const [layers] = map.setBuildings.mock.lastCall!;
  return layers.flatMap((layer) => keys(layer));
}

it('draws no WSF 3D height while its credit is refused (PUB-110)', async () => {
  serve(olderBody());
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container
        .querySelector('[data-height-credit-refused]')
        ?.getAttribute('data-height-credit-refused'),
    ).toBe('wsf3d_edition_year_invalid'),
  );
  await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
  for (const call of map.setBuildings.mock.calls)
    for (const layer of call[0])
      expect(keys(layer)).not.toContain('SYN-B-0005');
  expect(drawnKeys(map)).toEqual(
    expect.arrayContaining(['SYN-B-0001', 'SYN-B-0004']),
  );
});

it('keeps a credited GloBFP height and its credit while the WSF 3D credit is refused', async () => {
  const body = olderBody();
  const wsf = body.buildings.find((row) => row.height_source === 'wsf3d')!;
  body.buildings.push({
    ...structuredClone(wsf),
    building_key: 'SYN-B-0007',
    height_source: '3dglobfp',
  });
  serve(body);
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container.querySelector('[data-credit="bldg_3dglobfp"]'),
    ).not.toBeNull(),
  );
  expect(
    view.container
      .querySelector('[data-height-credit-refused]')
      ?.getAttribute('data-height-credit-refused'),
  ).toBe('wsf3d_edition_year_invalid');
  await waitFor(() => expect(drawnKeys(map)).toContain('SYN-B-0007'));
  expect(drawnKeys(map)).not.toContain('SYN-B-0005');
});

it('shows the Overture and ODbL footprint credits while footprints draw (PUB-110)', async () => {
  serve(heightsBody());
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container.querySelector('[data-credit="footprints-ovt"]'),
    ).not.toBeNull(),
  );
  const credits = view.container.querySelector('[data-part="attribution"]');
  expect(
    credits?.querySelector('[data-credit="footprint:Google Open Buildings"]'),
  ).not.toBeNull();
  expect(credits?.textContent).toContain('Open Database License');
});

it('draws no building while a footprint contributor has no recorded credit', async () => {
  const body = heightsBody();
  body.footprint_datasets = ['OpenStreetMap', 'SYN unlisted dataset'];
  serve(body);
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container
        .querySelector('[data-footprint-credit-refused]')
        ?.getAttribute('data-footprint-credit-refused'),
    ).toBe('footprint_contributor_unlisted'),
  );
  for (const call of map.setBuildings.mock.calls)
    for (const layer of call[0]) expect(keys(layer)).toEqual([]);
});

/**
 * rv2 F8: a credit names only a source whose rows the layers draw. Each read
 * below draws no building, so no source credit shows; a refused credit keeps
 * its explanation in place.
 */
async function drawnNothing(map: ReturnType<typeof fakeMap>) {
  await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  for (const call of map.setBuildings.mock.calls)
    for (const layer of call[0]) expect(keys(layer)).toEqual([]);
}

function sourceCredits(view: ReturnType<typeof stage>): string[] {
  return [
    ...view.container.querySelectorAll(
      '[data-part="attribution"] [data-credit]',
    ),
  ].map((node) => node.getAttribute('data-credit') ?? '');
}

it('names no source when only an uncredited WSF 3D building is read (rv2 F8)', async () => {
  const body = olderBody();
  body.buildings = body.buildings.filter(
    (row) => row.height_source === 'wsf3d',
  );
  serve(body);
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container
        .querySelector('[data-height-credit-refused]')
        ?.getAttribute('data-height-credit-refused'),
    ).toBe('wsf3d_edition_year_invalid'),
  );
  await drawnNothing(map);
  expect(sourceCredits(view)).toEqual([]);
});

it('names no source when only heightless buildings are read (rv2 F8)', async () => {
  const body = heightsBody();
  body.buildings = body.buildings.filter((row) => row.height_m === null);
  serve(body);
  const map = fakeMap();
  const view = stage(map.handle);
  await drawnNothing(map);
  expect(sourceCredits(view)).toEqual([]);
  expect(
    view.container.querySelector('[data-height-credit-refused]'),
  ).toBeNull();
  expect(
    view.container.querySelector('[data-footprint-credit-refused]'),
  ).toBeNull();
});

it('names no GloBFP or footprint source while an unlisted contributor withholds every footprint (rv2 F8)', async () => {
  const body = heightsBody();
  body.buildings[0]!.height_source = '3dglobfp';
  body.buildings = body.buildings.filter(
    (row) => row.height_source === '3dglobfp',
  );
  body.footprint_datasets = ['OpenStreetMap', 'SYN unlisted dataset'];
  serve(body);
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container
        .querySelector('[data-footprint-credit-refused]')
        ?.getAttribute('data-footprint-credit-refused'),
    ).toBe('footprint_contributor_unlisted'),
  );
  await drawnNothing(map);
  expect(sourceCredits(view)).toEqual([]);
});

// S3-T10: where the note on building heights stands. In a small window with a
// key it is the last part of the key's own box; in a large window, or without
// a key, it stands on its own (FE-52, FE-143, DES-207). The key is the one of
// the invented electricity layer; three own-height buildings stand over a cap
// of two, so the view is limited and all three sentences are shown.
const NOTE = '[data-part="buildings-legend"]';
const KEY = '.stage > .active-legend';
const LIMITED_WORDS = [
  'buildings.estimates',
  'buildings.shadowEstimated',
  'buildings.shadowLimited',
] as const;

/** The mounted area view with the key of the invented electricity layer. */
function areaView(language: Language): Partial<StageProps> {
  return {
    language,
    compactControls: true,
    overlayFactory: () => ({ onAdd: vi.fn(), onRemove: vi.fn() }),
    ...fixture('zone_electricity_growth'),
  };
}

async function keyedStage(language: Language, width: number, height: number) {
  const media = viewport(width, height);
  serve(heightsBody());
  const map = fakeMap();
  const view = stage(map.handle, 2, areaView(language));
  await view.change({});
  return { ...view, map, media };
}

/** The one note of the page: where it stands and what it says in the open. */
function noteOf(container: HTMLElement) {
  const notes = container.querySelectorAll<HTMLElement>(NOTE);
  expect(notes).toHaveLength(1);
  const note = notes[0]!;
  const more = note.querySelector<HTMLDetailsElement>(
    ':scope > details[data-part="more-evidence"]',
  )!;
  return {
    note,
    inKey: note.parentElement === container.querySelector(KEY),
    onStage: note.parentElement === container.querySelector('.stage'),
    sentences: [...note.querySelectorAll(':scope > p[data-words]')].map(
      (line) => line.textContent,
    ),
    everySentence: container.querySelectorAll('[data-words]').length,
    more,
  };
}

// Use the cascade, including Atlas specificity and source order. The browser
// audit separately checks the measured boxes and hit targets.
function applyKeyStyles(container: HTMLElement) {
  container.classList.add('opening-app', 'atlas', 'mounted-opening');
  const style = document.createElement('style');
  style.textContent = ['styles/tokens', 'styles/answer', 'atlas/panels']
    .map((file) => readFileSync(`src/${file}.css`, 'utf8'))
    .join('\n');
  document.head.append(style);
  onTestFinished(() => style.remove());
}

it.each(['active-legend', 'mark-legend'])(
  'T1 gives the %s the only box and scroll area for the heights note',
  async (key) => {
    const { container, change } = await keyedStage('en', 390, 844);
    applyKeyStyles(container);
    if (key === 'mark-legend') {
      const excluded = fixture('zone_electricity_growth');
      const zone = excluded.layerPayload.layers[0]!;
      zone.features.length = 0;
      delete zone.class_breaks;
      await change(excluded);
    }
    const { note } = noteOf(container);
    expect(note.parentElement!.className).toBe(key);
    const style = getComputedStyle(note);
    expect(style.display).toBe('contents');
    expect(style.position || 'static').toBe('static');
    for (const axis of ['block', 'inline']) {
      for (const edge of ['', '-start', '-end']) {
        expect(style.getPropertyValue('inset-' + axis + edge) || 'auto').toBe(
          'auto',
        );
      }
    }
    expect(style.maxBlockSize || 'none').toBe('none');
    expect(style.overflowY || 'visible').toBe('visible');
    const box = getComputedStyle(note.parentElement!);
    expect(box.overflow).toBe('auto');
    expect(box.maxBlockSize).toContain('15.5rem');
  },
);

it('T1 keeps the standalone note in the key corner on small windows', async () => {
  const { container, change, media } = await keyedStage('ar', 390, 844);
  applyKeyStyles(container);
  await change({ layerPayload: null });
  const { note, onStage } = noteOf(container);
  expect(onStage).toBe(true);
  const style = getComputedStyle(note);
  expect(style.position).toBe('absolute');
  expect(style.insetBlock).toBe('var(--eii-space-2) auto');
  expect(style.insetInline).toBe('var(--eii-space-2) auto');
  expect(style.overflowY).toBe('auto');
  expect(style.maxBlockSize).toContain('15.5rem');
  media.resize(1440, 900);
  const large = getComputedStyle(noteOf(container).note);
  expect(large.position).toBe('absolute');
  expect(large.insetInlineEnd).toBe('var(--eii-space-4)');
  expect(large.insetBlockEnd).toBe('var(--eii-space-4)');
  expect(large.maxBlockSize).toBe('50%');
});

function keyContents(key: Element) {
  return [...key.children]
    .filter((part) => !part.matches(NOTE))
    .map((part) => ({
      words: part.textContent,
      fact: part.getAttribute('data-fact-id'),
      sources: [...part.querySelectorAll('[data-fact-id]')].map((chip) =>
        chip.getAttribute('data-fact-id'),
      ),
      display: getComputedStyle(part).display,
    }));
}

// A contents wrapper contributes its children directly to the flex order.
function keyOrder(key: Element) {
  return [...key.children]
    .flatMap((part) =>
      getComputedStyle(part).display === 'contents'
        ? [...part.children]
        : [part],
    )
    .sort(
      (a, b) =>
        Number(getComputedStyle(a).order) - Number(getComputedStyle(b).order),
    );
}

for (const language of ['en', 'ar'] as const) {
  for (const layer of [
    'zone_electricity_growth',
    'night_lights',
    'land_prices',
    'fc_firms_per_tower',
  ] as const) {
    it(`T2 keeps the complete ${layer} key and puts the height warning before the limits (${language})`, async () => {
      const { container, change, media } = await keyedStage(
        language,
        1440,
        900,
      );
      applyKeyStyles(container);
      const scene =
        layer === 'fc_firms_per_tower'
          ? { layerPayload: fcPayload(), registry: fcRegistry() }
          : fixture(layer);
      await change(scene);
      const payload = scene.layerPayload;
      const bands =
        payload.fc_firms?.breaks ?? payload.layers[0]!.class_breaks![0]!.breaks;
      const large = container.querySelector(KEY)!;
      expect(large.getAttribute('data-layer')).toBe(layer);
      expect(noteOf(container).onStage).toBe(true);
      const contents = keyContents(large);
      const words = noteOf(container).note.textContent;
      const limits = [...large.querySelectorAll('li[data-class]')];
      expect(
        limits.map((item) =>
          item.querySelector('.chip')?.getAttribute('data-fact-id'),
        ),
      ).toEqual(bands.map((band) => band.fact_id));
      for (const item of limits) {
        expect(item.querySelector('.chip-num')?.textContent).toBeTruthy();
        if (layer !== 'fc_firms_per_tower')
          expect(
            item.querySelector('.chip')?.previousElementSibling?.textContent,
          ).toBe(text(language, 'layers.class.upTo'));
      }
      if (layer === 'night_lights')
        expect(large.querySelector('[data-legend="unit"]')?.textContent).toBe(
          text(language, 'unit.radiance_nw_cm2_sr'),
        );
      if (layer === 'zone_electricity_growth')
        expect(large.querySelector('[data-legend="scope"]')?.textContent).toBe(
          text(language, 'market.sheet.scope'),
        );

      for (const [width, height] of [
        [390, 844],
        [320, 740],
        [844, 390],
        [1280, 480],
      ] as const) {
        media.resize(width, height);
        const key = container.querySelector(KEY)!;
        expect(keyContents(key)).toEqual(contents);
        const { note, inKey } = noteOf(container);
        expect(inKey).toBe(true);
        expect(note.textContent).toBe(words);
        const order = keyOrder(key);
        const first = note.querySelector('[data-words="heights-estimates"]')!;
        const scale = key.querySelector('[data-part="class-legend"]')!;
        expect(order[0]?.tagName).toBe('STRONG');
        expect(order[1]?.getAttribute('data-fact-chip')).toBe('reference');
        expect(order[2]?.getAttribute('data-legend')).toBe('direction');
        expect(order.indexOf(first)).toBe(3);
        expect(order.indexOf(first)).toBeLessThan(order.indexOf(scale));
        expect(order.indexOf(note.lastElementChild!)).toBeGreaterThan(
          order.indexOf(scale),
        );
      }
    });
  }
}

for (const language of ['en', 'ar'] as const) {
  const limited = LIMITED_WORDS.map((key) => text(language, key));

  it(`in a small window the note is the last part of the key, once, with every sentence (${language})`, async () => {
    const { container } = await keyedStage(language, 390, 844);
    const key = container.querySelector(KEY);
    expect(key).not.toBeNull();
    const found = noteOf(container);
    expect(found.inKey).toBe(true);
    expect(key!.lastElementChild).toBe(found.note);
    expect(found.sentences).toEqual(limited);
    expect(found.everySentence).toBe(3);
    expect(found.more.open).toBe(false);
    expect(found.more.querySelector(':scope > summary')?.textContent).toBe(
      text(language, 'buildings.moreEvidence'),
    );
    expect(found.more.querySelector('[data-words]')).toBeNull();
    expect(key!.firstElementChild?.tagName).toBe('STRONG');
    verifyBuildingWords(key!, {
      casting: [heightsBody().buildings[0]!] as never,
      limited: true,
    });
  });

  it(`in a large window the note stands outside the key, as before (${language})`, async () => {
    const { container } = await keyedStage(language, 1440, 900);
    const key = container.querySelector(KEY);
    expect(key).not.toBeNull();
    const found = noteOf(container);
    expect(found.inKey).toBe(false);
    expect(found.onStage).toBe(true);
    expect(key!.querySelector('[data-words]')).toBeNull();
    expect(found.sentences).toEqual(limited);
    expect(found.everySentence).toBe(3);
    expect(found.more.open).toBe(false);
  });

  for (const [width, height] of [
    [390, 844],
    [1440, 900],
  ] as const) {
    it(`without a key the note stands on its own at ${width}x${height} and never twice as the key comes and goes (${language})`, async () => {
      const { container, change, map } = await keyedStage(
        language,
        width,
        height,
      );
      const withKey = () => noteOf(container).inKey;
      expect(withKey()).toBe(width === 390);
      for (const [reason, update] of Object.entries({
        'before an answer': { layerPayload: null },
        'no fill': fixture('public_places'),
        'below the horizon': fixture('night_lights'),
      })) {
        await change(update);
        if (reason === 'below the horizon') {
          expect(container.querySelector(KEY), reason).not.toBeNull();
          vi.mocked(map.handle.centre).mockReturnValue({
            longitude: 180,
            latitude: 0,
          });
          act(() => map.listeners.forEach((listener) => listener()));
        }
        expect(container.querySelector(KEY), reason).toBeNull();
        const alone = noteOf(container);
        expect(alone.onStage, reason).toBe(true);
        expect(alone.sentences, reason).toEqual(limited);
        expect(alone.everySentence, reason).toBe(3);
        expect(alone.more.open, reason).toBe(false);
        vi.mocked(map.handle.centre).mockReturnValue({
          longitude: 0,
          latitude: 0,
        });
        await change({});
        expect(container.querySelector(KEY), reason).not.toBeNull();
        expect(withKey(), reason).toBe(width === 390);
      }
    });
  }
}

it('a turn of the window moves the note into the key and out again, and leaves one note', async () => {
  // 600 x 900 is narrower than the large window; turned, it is large.
  const { container, media } = await keyedStage('en', 600, 900);
  expect(noteOf(container).inKey).toBe(true);
  media.resize(900, 600);
  expect(noteOf(container).inKey).toBe(false);
  expect(noteOf(container).onStage).toBe(true);
  media.resize(600, 900);
  expect(noteOf(container).inKey).toBe(true);
  // A phone stays a small window either way up.
  media.resize(844, 390);
  expect(noteOf(container).inKey).toBe(true);
  expect(noteOf(container).sentences).toEqual(
    LIMITED_WORDS.map((key) => text('en', key)),
  );
});

for (const language of ['en', 'ar'] as const) {
  it(`in the key the note says in its own sentence that shadows are off (${language})`, async () => {
    viewport(390, 844);
    const { frames, view } = await movingStage(
      heightsBody(),
      areaView(language),
    );
    await view.change({});
    frames.move(41, 40);
    const found = noteOf(view.container);
    expect(found.inKey).toBe(true);
    expect(found.sentences).toEqual([
      text(language, 'buildings.estimates'),
      text(language, 'buildings.shadowOff'),
    ]);
    expect(found.everySentence).toBe(2);
    expect(found.more.open).toBe(false);
  });
}

// S3-T16, decision 0225: flat below zoom 14 and raised from 14 (DES-57), and
// only the buildings in view are raised. Invented buildings SYN-B-* only.
function sentences(container: HTMLElement) {
  return [...container.querySelectorAll('[data-words]')].map(
    (line) => line.textContent,
  );
}

it('below zoom 14 the map takes no building layer and the note keeps one sentence; from 14 the buildings are raised with their words, each time the zoom crosses', async () => {
  serve(heightsBody());
  const map = fakeMap();
  const view = stage(map.handle, 2);
  await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
  for (const zoom of [13.99, 14, 13, 14.5]) {
    await map.move({ ...NEAR, zoom });
    const [layers, cap] = map.setBuildings.mock.lastCall!;
    expect(cap).toBe(2);
    if (zoom < 14) {
      expect(layers, `no_building_layer_at_${zoom}`).toEqual([]);
      expect(sentences(view.container), `words_at_${zoom}`).toEqual([
        text('en', 'buildings.estimates'),
      ]);
      continue;
    }
    expect(
      layers.map((layer) => layer.id),
      `raised_at_${zoom}`,
    ).toEqual([BUILDINGS_LAYER, SHADOWS_LAYER]);
    expect(keys(layers[1])).toEqual(['SYN-B-0004', 'SYN-B-0005']);
    expect(keys(layers[0])).toEqual(['SYN-B-0001']);
    for (const layer of layers) expect(layer.props.extruded).toBe(true);
    verifyBuildingLayers(layers, cap);
    expect(sentences(view.container), `words_at_${zoom}`).toEqual(
      LIMITED_WORDS.map((key) => text('en', key)),
    );
  }
});

it('below zoom 14 a move of the map builds no building layer', async () => {
  serve(heightsBody());
  const map = fakeMap();
  stage(map.handle, 2);
  await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
  await map.move({ ...NEAR, zoom: 13 });
  const calls = map.setBuildings.mock.calls.length;
  await map.move({ ...EMPTY, zoom: 12 });
  await map.move({ ...NEAR, zoom: 13.5 });
  expect(map.setBuildings.mock.calls.length, 'flat_moves').toBe(calls);
  for (const call of map.setBuildings.mock.calls.slice(calls - 1))
    expect(call[0]).toEqual([]);
});

const LIVE = () => true;

it('the selection below zoom 14 casts nothing and is neither limited nor off; from 14 it is the one of the view', async () => {
  serve(heightsBody());
  const map = fakeMap();
  const hook = renderHook(() =>
    useBuildings({
      handle: map.handle,
      hidden: false,
      isLive: LIVE,
      ready: true,
      cap: 2,
    }),
  );
  await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
  await map.move({ ...NEAR, zoom: 13 });
  expect(hook.result.current?.selection, 'flat_selection').toEqual({
    casting: [],
    limited: false,
  });
  await map.move({ ...NEAR, zoom: 14 });
  const raised = hook.result.current!.selection;
  expect(raised.casting.map((row) => row.building_key)).toEqual([
    'SYN-B-0004',
    'SYN-B-0005',
  ]);
  expect(raised.limited).toBe(true);
  expect(raised.shadowsOff).toBeUndefined();
});

/** Two more invented buildings a tenth of a degree to the east. */
function farBody() {
  const body = heightsBody();
  for (const [key, lon] of [
    ['SYN-B-0101', 51.6],
    ['SYN-B-0102', 51.601],
  ] as const)
    body.buildings.push({
      building_key: key,
      footprint: [
        [
          [lon, 25.3],
          [lon + 0.0005, 25.3],
          [lon + 0.0005, 25.3005],
          [lon, 25.3005],
          [lon, 25.3],
        ],
      ],
      height_m: '12.00',
      height_source: 'recorded',
    });
  return body;
}
const NEAR_KEYS = ['SYN-B-0001', 'SYN-B-0004', 'SYN-B-0005'];
const FAR_KEYS = ['SYN-B-0101', 'SYN-B-0102'];
const FAR: ShadowView = {
  centre: [51.6005, 25.30025],
  bounds: [51.59, 25.29, 51.61, 25.31],
};
/** The near centre with the far buildings in view as well. */
const BOTH: ShadowView = {
  centre: NEAR.centre,
  bounds: [51.49, 25.29, 51.61, 25.31],
};

it('raises only the buildings in view and brings the new ones after a move, with shadows on', async () => {
  serve(farBody());
  const map = fakeMap();
  stage(map.handle);
  await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
  expect(drawnKeys(map).sort(), 'in_view_near').toEqual(NEAR_KEYS);
  await map.move(FAR);
  expect(drawnKeys(map).sort(), 'in_view_far').toEqual(FAR_KEYS);
  expect(keys(map.setBuildings.mock.lastCall![0][1]).sort()).toEqual(FAR_KEYS);
});

it('brings the buildings newly in view while the cap keeps the same shadows', async () => {
  serve(farBody());
  const map = fakeMap();
  stage(map.handle, 1);
  await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
  const [near] = map.setBuildings.mock.lastCall!;
  expect(keys(near[1])).toEqual(['SYN-B-0004']);
  expect(keys(near[0]).sort(), 'rest_near').toEqual([
    'SYN-B-0001',
    'SYN-B-0005',
  ]);
  await map.move(BOTH);
  const [both, cap] = map.setBuildings.mock.lastCall!;
  expect(keys(both[1]), 'same_shadows').toEqual(['SYN-B-0004']);
  expect(keys(both[0]).sort(), 'rest_both').toEqual([
    'SYN-B-0001',
    'SYN-B-0005',
    ...FAR_KEYS,
  ]);
  verifyBuildingLayers(both, cap);
});

it('brings the buildings newly in view while the shadows are off', async () => {
  const { map, frames, view } = await movingStage(farBody());
  frames.move(41, 40);
  const [off] = map.setBuildings.mock.lastCall!;
  expect(keys(off[1])).toEqual([]);
  expect(keys(off[0]).sort(), 'in_view_off_near').toEqual(NEAR_KEYS);
  const moved = map.move(FAR);
  vi.advanceTimersByTime(1);
  await moved;
  const [far] = map.setBuildings.mock.lastCall!;
  expect(keys(far[1])).toEqual([]);
  expect(keys(far[0]).sort(), 'in_view_off_far').toEqual(FAR_KEYS);
  expect(
    view.container.querySelector('[data-words="shadow-off"]')?.textContent,
  ).toBe(text('en', 'buildings.shadowOff'));
});

it('raises a tall building whose top reaches into a tilted view from beyond its edge, without a shadow, and none beyond its reach', async () => {
  const body = heightsBody();
  // 111 m south of the near view: 300 m high reaches it, 6 m high does not.
  for (const [key, lon, height] of [
    ['SYN-B-0201', 51.5, '300.00'],
    ['SYN-B-0202', 51.502, '6.00'],
  ] as const)
    body.buildings.push({
      building_key: key,
      footprint: [
        [
          [lon, 25.2885],
          [lon + 0.0005, 25.2885],
          [lon + 0.0005, 25.289],
          [lon, 25.289],
          [lon, 25.2885],
        ],
      ],
      height_m: height,
      height_source: 'recorded',
    });
  serve(body);
  const map = fakeMap();
  stage(map.handle);
  await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
  const [layers, cap] = map.setBuildings.mock.lastCall!;
  expect(drawnKeys(map), 'beyond_reach').not.toContain('SYN-B-0202');
  expect(keys(layers[0]), 'tall_at_the_edge').toEqual(['SYN-B-0201']);
  expect(keys(layers[1]).sort()).toEqual(NEAR_KEYS);
  verifyBuildingLayers(layers, cap);
});

it.each([
  ['over the cap', 2, LIMITED_WORDS],
  ['under the cap', 4, LIMITED_WORDS.slice(0, 2)],
] as const)(
  'the note speaks of shadows only while the sun is up, by the hour and by the centre of the view (%s)',
  async (_, cap, words) => {
    serve(heightsBody());
    const map = fakeMap();
    const view = stage(map.handle, cap);
    await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
    const day = words.map((key) => text('en', key));
    const night = [text('en', 'buildings.estimates')];
    const slider = view.container.querySelector('[data-clock] [type="range"]')!;
    const hour = (value: string) =>
      fireEvent.change(slider, { target: { value } });
    await waitFor(() =>
      expect(sentences(view.container), 'midday').toEqual(day),
    );
    hour('0');
    expect(sentences(view.container), 'midnight').toEqual(night);
    hour('0.5');
    expect(sentences(view.container), 'midday_again').toEqual(day);
    const draws = map.setBuildings.mock.calls.length;
    const centre = vi.mocked(map.handle.centre);
    centre.mockReturnValue({ longitude: 180, latitude: 0 });
    await map.move(NEAR);
    expect(sentences(view.container), 'centre_in_the_dark').toEqual(night);
    centre.mockReturnValue({ longitude: 0, latitude: 0 });
    await map.move(NEAR);
    expect(sentences(view.container), 'centre_in_the_light').toEqual(day);
    expect(map.setBuildings.mock.calls.length, 'same_buildings').toBe(draws);
  },
);
