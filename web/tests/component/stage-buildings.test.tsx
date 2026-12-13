// @vitest-environment jsdom
/**
 * S3-T16 in the mounted stage: the fixed heights read, the shadow selection on
 * every view change, building updates through the map handle, picking and the
 * legend. Invented buildings SYN-B-* from the route's own fixture body.
 */
import { act, cleanup, render, waitFor } from '@testing-library/react';
import type { Layer, PickingInfo } from '@deck.gl/core';
import { afterEach, expect, it, vi } from 'vitest';

import { text } from '../../src/i18n';
import { Stage } from '../../src/stage/Stage';
import {
  BUILDINGS_LAYER,
  PROVISIONAL_BUILDING_CAP,
  SHADOWS_LAYER,
  type BuildingPart,
} from '../../src/stage/buildings3d';
import type { MapHandle } from '../../src/stage/map-boot';
import { heightsBody } from '../fixtures/building-heights';
import { EMPTY, fakeMap, serve } from '../fixtures/building-stage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function keys(layer: Layer | undefined): string[] {
  return ((layer?.props.data ?? []) as BuildingPart[]).map(
    (part) => part.row.building_key,
  );
}

function stage(handle: MapHandle, buildingCap?: number) {
  const starter = () => handle;
  const props = {
    language: 'en' as const,
    theme: 'dark' as const,
    extractUrl: '/SYN-map.pmtiles',
    dayBasis: '2026-06-01',
    mapStarter: starter,
    buildingCap,
  };
  const view = render(<Stage {...props} />);
  return {
    ...view,
    pause: () => view.rerender(<Stage {...props} paused />),
  };
}

/**
 * The fixture's WSF 3D row as a GloBFP row: the read carries no WSF 3D year of
 * production or landing page, so a WSF 3D height never draws (PUB-110).
 */
function creditedBody() {
  const body = heightsBody();
  for (const row of body.buildings)
    if (row.height_source === 'wsf3d') row.height_source = '3dglobfp';
  return body;
}

it('reads the heights, draws own-height buildings with capped shadows and mounts the legend', async () => {
  serve(creditedBody());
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

it('a picked building opens its own source in More evidence', async () => {
  serve(creditedBody());
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() => expect(map.setBuildings).toHaveBeenCalled());
  const shadows = map.setBuildings.mock.lastCall![0][1]!;
  const picked = (shadows.props.data as BuildingPart[]).find(
    (part) => part.row.height_source === '3dglobfp',
  )!;
  const onClick = shadows.props.onClick as (
    info: PickingInfo<BuildingPart>,
  ) => void;
  act(() => onClick({ object: picked } as PickingInfo<BuildingPart>));
  await waitFor(() =>
    expect(
      view.container.querySelector(
        '[data-part="building-evidence"] [data-height-source="3dglobfp"]',
      ),
    ).not.toBeNull(),
  );
});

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
  // Only GloBFP and recorded heights draw: its credit line shows, dated by its row.
  for (const row of body.buildings)
    if (row.height_source === 'wsf3d') row.height_source = '3dglobfp';
  serve(body);
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container.querySelector('[data-credit="bldg_3dglobfp"]'),
    ).not.toBeNull(),
  );
  const credit = view.container.querySelector('[data-credit="bldg_3dglobfp"]');
  expect(credit?.closest('[data-part="attribution"]')).not.toBeNull();
  expect(credit?.textContent).toContain(text('en', 'credits.heights.lead'));
  expect(credit?.querySelector('[data-fact-chip]')?.textContent ?? '').not.toBe(
    '',
  );
});

it('refuses the WSF 3D credit in place while the read lacks its year and landing page', async () => {
  serve(heightsBody());
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container
        .querySelector('[data-height-credit-refused]')
        ?.getAttribute('data-height-credit-refused'),
    ).toBe('wsf3d_production_year_invalid'),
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
  serve(heightsBody());
  const map = fakeMap();
  const view = stage(map.handle);
  await waitFor(() =>
    expect(
      view.container
        .querySelector('[data-height-credit-refused]')
        ?.getAttribute('data-height-credit-refused'),
    ).toBe('wsf3d_production_year_invalid'),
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
  const body = heightsBody();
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
  ).toBe('wsf3d_production_year_invalid');
  await waitFor(() => expect(drawnKeys(map)).toContain('SYN-B-0007'));
  expect(drawnKeys(map)).not.toContain('SYN-B-0005');
});

it('shows the Overture and ODbL footprint credits while footprints draw (PUB-110)', async () => {
  serve(creditedBody());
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
  const body = creditedBody();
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
  const body = heightsBody();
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
    ).toBe('wsf3d_production_year_invalid'),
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
  const body = creditedBody();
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
