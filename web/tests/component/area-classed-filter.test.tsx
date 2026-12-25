// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import responses from '../fixtures/public-layer-responses.json';
import type { AreaOutline, PublicPointIds } from '../../src/api/areas';
import { areaScene } from '../fixtures/area-source-layers';
import { routeRegistry } from '../fixtures/public-route-registry';
import { AnswerShell } from '../../src/shell/AnswerShell';
import {
  dispatch,
  registerPort,
  releasePort,
  releaseAreaClient,
} from '../../src/state/area-actions';
import { clearArea, getArea } from '../../src/state/store';
import { plainPort } from '../fixtures/plain-port';
import { answersTo, pressFeature } from '../fixtures/press';
import { resetUseChoice } from '../../src/stage/layers/land-use';
import type { LayerRequest } from '../../src/stage/layers/payload';
let token = 0;
afterEach(() => {
  cleanup();
  clearArea();
  releasePort(token);
  releaseAreaClient();
  resetUseChoice();
  vi.unstubAllGlobals();
});

function mountScene(
  body: Parameters<typeof routeRegistry>[0],
  outline: AreaOutline,
  membership: PublicPointIds,
) {
  clearArea();
  token = registerPort(plainPort(320, 320));
  const posts: unknown[] = [];
  vi.stubGlobal('fetch', async (path: string, init: { body: string }) => {
    posts.push(JSON.parse(init.body));
    return {
      status: path.endsWith('/shapes') ? 201 : 200,
      json: async () =>
        path.endsWith('/shapes')
          ? { shape_id: 'ab'.repeat(32) }
          : {
              tool: 'make_area',
              call_id: 'INVENTED-call',
              release_id: 'INVENTED-release',
              engine: 'embedded',
              status: 'OK',
              blocks: [],
              facts: [],
              caveat_keys: [],
              payload: {
                area_id: 'INVENTED-area',
                outline,
                point_feature_ids: membership,
                units: {},
                snap_report: null,
                record: {
                  anchor_cell: null,
                  traffic: 'free_flow',
                  shape: outline.type === 'Circle' ? 'circle' : 'polygon',
                },
              },
            },
    };
  });
  const view = render(
    <AnswerShell
      language="en"
      theme="dark"
      extractUrl={null}
      registry={routeRegistry(body)}
      sourceLayers={body.payload}
    />,
  );
  return { view, posts };
}

const square = [
  [0, 0],
  [1, 0],
  [1, 1],
  [0, 1],
  [0, 0],
] as const;
const polygon = { type: 'Polygon', coordinates: [square] } as const;

it('shows every public point layer for one polygon membership', async () => {
  const keys = [
    'public_places',
    'commercial_points',
    'address_points',
    'landmarks',
    'fdi_projects',
  ] as const;
  const points = {
    edge: [0.5, 1],
    inside: [0.5, 0.5],
    vertex: [1, 1],
    outside: [2, 2],
  } as const;
  // The five invented routes share a source. Keep the project's credits.
  const routes = keys.map(
    (key) => responses[key] as unknown as Parameters<typeof routeRegistry>[0],
  );
  const body = {
    facts: routes.flatMap((route) => route.facts),
    payload: {
      ...routes.find((route) => route.payload.credits)!.payload,
      layers: routes.map(({ payload }) => {
        const layer = payload.layers[0]!;
        return {
          ...layer,
          features: Object.entries(points).map(([id, position]) => ({
            ...layer.features[0]!,
            feature_id: `${layer.key}-${id}`,
            position,
          })),
        };
      }),
    },
  };
  const membership = Object.fromEntries(
    keys.map((key) => [key, [`${key}-edge`, `${key}-inside`, `${key}-vertex`]]),
  );
  const { view, posts } = mountScene(body, polygon, membership);
  act(() => {
    dispatch({ type: 'select-tool', tool: 'polygon' });
    for (const [x, y] of square)
      dispatch({
        type: 'pointer',
        x: x * 320,
        y: y * 320,
        pointerType: 'mouse',
      });
  });
  fireEvent.click(screen.getByRole('button', { name: 'Use this area' }));
  await waitFor(() => expect(getArea().filtered).not.toBeNull());
  expect(posts).toEqual([{ geometry: polygon }, { shape_id: 'ab'.repeat(32) }]);
  for (const key of keys) {
    for (const id of ['edge', 'inside', 'vertex'])
      expect(
        view.container.querySelector(`[data-feature="${key}-${id}"]`),
      ).not.toBeNull();
    expect(
      view.container.querySelector(`[data-feature="${key}-outside"]`),
    ).toBeNull();
  }
});

for (const key of ['land_prices', 'zone_electricity_growth', 'zoning'] as const)
  for (const empty of key === 'land_prices' ? [false, true] : [false])
    it(`keeps ${key} whole through mounted ${empty ? 'empty circle' : 'polygon'} submission`, async () => {
      const body = areaScene(key);
      const outline: AreaOutline = empty
        ? { type: 'Circle', coordinates: [0.7, 0.7], radius_m: 250 }
        : polygon;
      const { view } = mountScene(body, outline, {
        public_places: empty ? [] : ['inside'],
      });
      fireEvent.click(
        screen.getByRole('button', { name: empty ? 'Radius' : 'Polygon' }),
      );
      const hair = () => screen.getByRole('button', { name: 'Crosshair' });
      fireEvent.keyDown(hair(), { key: 'Enter' });
      if (empty)
        fireEvent.click(
          view.container.querySelector('[data-preset="distance-a"]')!,
        );
      if (!empty) {
        fireEvent.keyDown(hair(), { key: 'ArrowRight' });
        fireEvent.keyDown(hair(), { key: 'Enter' });
        fireEvent.keyDown(hair(), { key: 'ArrowDown' });
        fireEvent.keyDown(hair(), { key: 'Enter' });
        const first = screen.getAllByRole('button', { name: 'Vertex' })[0]!;
        fireEvent.focus(first);
        fireEvent.keyDown(first, { key: 'Enter' });
      }
      fireEvent.click(screen.getByRole('button', { name: 'Use this area' }));
      await waitFor(() => expect(getArea().filtered).not.toBeNull());
      expect(
        view.container.querySelector('[data-part="layer-refusal"]'),
      ).toBeNull();
      expect(
        view.container.querySelector('[data-feature="inside"]') !== null,
      ).toBe(!empty);
      expect(
        view.container.querySelector('[data-feature="outside"]'),
      ).toBeNull();
      expect(getArea().filtered!.layers[1]).toEqual(body.payload.layers[1]);
      if (key === 'zone_electricity_growth')
        for (const zone of body.payload.layers[1]!.not_ranked!) {
          const button = view.container.querySelector(
            `[data-not-ranked="${zone.feature_id}"]`,
          )!;
          expect(button).not.toBeNull();
          act(() => fireEvent.click(button));
          expect(
            view.container
              .querySelector('[data-part="not-ranked-panel"]')
              ?.getAttribute('data-reason'),
          ).toBe(zone.reason_key);
        }
      const features = body.payload.layers[1]!.features.filter(
        (f) => key !== 'land_prices' || f.class_group === 'invented_commercial',
      );
      for (const feature of features)
        if (key === 'zoning')
          // The recorded zones are named by their record code alone: no
          // button lists them, so each is pressed on the map.
          expect(
            answersTo(view.container, feature.feature_id),
            feature.feature_id,
          ).toBe(true);
        else
          expect(
            view.container.querySelector(
              `[data-feature="${feature.feature_id}"]`,
            ),
          ).not.toBeNull();
      for (const group of body.payload.layers[1]!.class_breaks ?? [])
        if (
          group.group_key === null ||
          group.group_key === 'invented_commercial'
        )
          for (const band of group.breaks)
            expect(
              view.container.querySelector(`[data-fact-id="${band.fact_id}"]`),
            ).not.toBeNull();
    });

const SOURCE_GEOGRAPHY_KEYS = new Set([
  'land_prices',
  'zone_electricity_growth',
  'zoning',
]);

function renderedFactIds(container: ParentNode): string[] {
  return [
    ...new Set(
      [...container.querySelectorAll('[data-fact-id]')]
        .map((node) => node.getAttribute('data-fact-id'))
        .filter((id): id is string => id !== null),
    ),
  ].sort();
}

async function submitMounted(
  key: 'land_prices' | 'zone_electricity_growth' | 'zoning',
  empty: boolean,
  pointIds: readonly string[],
) {
  clearArea();
  token = registerPort(plainPort(320, 320));
  const body = areaScene(key);
  const beforeLayers = structuredClone(body.payload.layers);
  const outline = empty
    ? {
        type: 'Circle' as const,
        coordinates: [0.7, 0.7] as [number, number],
        radius_m: 250,
      }
    : {
        type: 'Polygon' as const,
        coordinates: [
          [
            [0, 0],
            [1, 0],
            [1, 1],
            [0, 1],
            [0, 0],
          ],
        ],
      };
  vi.stubGlobal('fetch', async (path: string) => ({
    status: path.endsWith('/shapes') ? 201 : 200,
    json: async () =>
      path.endsWith('/shapes')
        ? { shape_id: 'ab'.repeat(32) }
        : {
            tool: 'make_area',
            call_id: 'INVENTED-call',
            release_id: 'INVENTED-release',
            engine: 'embedded',
            status: 'OK',
            blocks: [],
            facts: [],
            caveat_keys: [],
            payload: {
              area_id: 'INVENTED-area',
              outline,
              point_feature_ids: { public_places: pointIds },
              units: {},
              snap_report: null,
              record: {
                anchor_cell: null,
                traffic: 'free_flow',
                shape: empty ? 'circle' : 'polygon',
              },
            },
          },
  }));
  const view = render(
    <AnswerShell
      language="en"
      theme="dark"
      extractUrl={null}
      registry={routeRegistry(body)}
      sourceLayers={body.payload}
    />,
  );
  const beforeFactIds = renderedFactIds(view.container);
  fireEvent.click(
    screen.getByRole('button', { name: empty ? 'Radius' : 'Polygon' }),
  );
  const hair = () => screen.getByRole('button', { name: 'Crosshair' });
  fireEvent.keyDown(hair(), { key: 'Enter' });
  if (empty)
    fireEvent.click(
      view.container.querySelector('[data-preset="distance-a"]')!,
    );
  if (!empty) {
    fireEvent.keyDown(hair(), { key: 'ArrowRight' });
    fireEvent.keyDown(hair(), { key: 'Enter' });
    fireEvent.keyDown(hair(), { key: 'ArrowDown' });
    fireEvent.keyDown(hair(), { key: 'Enter' });
    const first = screen.getAllByRole('button', { name: 'Vertex' })[0]!;
    fireEvent.focus(first);
    fireEvent.keyDown(first, { key: 'Enter' });
  }
  fireEvent.click(screen.getByRole('button', { name: 'Use this area' }));
  await waitFor(() => expect(getArea().filtered).not.toBeNull());
  return { view, body, beforeFactIds, beforeLayers };
}

function expectWholeFeatures(
  container: ParentNode,
  kept: LayerRequest,
  input: LayerRequest,
) {
  for (const [index, feature] of kept.features.entries()) {
    expect.soft(feature).toStrictEqual(input.features[index]);
    expect.soft(feature).not.toHaveProperty('apportioned_from');
  }

  const selected = input.features[0]!;
  const button = container.querySelector(
    `[data-feature="${selected.feature_id}"]`,
  );
  if (input.key === 'zoning') {
    // The recorded zones are named by their record code alone: no button
    // lists them, so the zone is pressed on the map.
    expect(button).toBeNull();
    pressFeature(selected.feature_id);
  } else {
    expect(button).not.toBeNull();
    fireEvent.click(button!);
  }
  const panel = container.querySelector(
    `[data-part="feature-panel"][data-layer="${input.key}"]`,
  );
  expect(panel).not.toBeNull();
  expect(panel!.querySelector('[data-part="apportion"]')).toBeNull();
}

it('A20 (g): mounted polygon submission keeps fact ids and source-geography features', async () => {
  const { view, beforeLayers, beforeFactIds } = await submitMounted(
    'land_prices',
    false,
    ['inside', 'outside', 'unplaced'],
  );
  expect(beforeFactIds.length).toBeGreaterThan(0);
  expect(renderedFactIds(view.container)).toEqual(beforeFactIds);
  expect(view.container.querySelector('[data-part="apportion"]')).toBeNull();
  const filtered = getArea().filtered;
  for (const [index, input] of beforeLayers.entries()) {
    if (!SOURCE_GEOGRAPHY_KEYS.has(input.key)) continue;
    const kept = filtered?.layers[index];
    expect(kept?.features.length).toBe(input.features.length);
    expect(kept?.features.map((feature) => feature.feature_id)).toEqual(
      input.features.map((feature) => feature.feature_id),
    );
    expectWholeFeatures(view.container, kept!, input);
  }
});

it('A20 (g): mounted circle submission keeps fact ids and source-geography features', async () => {
  const { view, beforeLayers, beforeFactIds } = await submitMounted(
    'zoning',
    true,
    ['inside', 'outside', 'unplaced'],
  );
  expect(renderedFactIds(view.container)).toEqual(beforeFactIds);
  expect(view.container.querySelector('[data-part="apportion"]')).toBeNull();
  const filtered = getArea().filtered;
  for (const [index, input] of beforeLayers.entries()) {
    if (!SOURCE_GEOGRAPHY_KEYS.has(input.key)) continue;
    const kept = filtered?.layers[index];
    expect(kept?.features.length).toBe(input.features.length);
    expect(kept?.features.map((feature) => feature.feature_id)).toEqual(
      input.features.map((feature) => feature.feature_id),
    );
    expectWholeFeatures(view.container, kept!, input);
  }
});

it('A20 (j): selectable rows of a carried classed layer stay after mounted submission', async () => {
  const { view, body } = await submitMounted('zone_electricity_growth', false, [
    'inside',
  ]);
  const layer = body.payload.layers[1]!;
  expect(layer.features.length).toBeGreaterThan(0);
  for (const feature of layer.features)
    expect(
      view.container.querySelector(`[data-feature="${feature.feature_id}"]`),
    ).not.toBeNull();
  for (const zone of layer.not_ranked ?? [])
    expect(
      view.container.querySelector(`[data-not-ranked="${zone.feature_id}"]`),
    ).not.toBeNull();
  for (const group of layer.class_breaks ?? [])
    for (const band of group.breaks)
      expect(
        view.container.querySelector(`[data-fact-id="${band.fact_id}"]`),
      ).not.toBeNull();
});
