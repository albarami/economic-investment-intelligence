// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react';
import {
  afterEach,
  assert,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest';

import type {
  AreaOutline as Outline,
  AreaPayload,
  FetchLike,
} from '../../src/api/areas';
import * as presentation from '../../src/controls/present';
import { catalogue, type AnswerDraft } from '../../src/brief/catalogue';
import { AreaOutline } from '../../src/controls/AreaOutline';
import type { MapPort } from '../../src/controls/draw-session';
import { AnswerShell } from '../../src/shell/AnswerShell';
import {
  dispatch,
  registerFetch,
  registerPort,
  releaseAreaClient,
  releasePort,
  setFrame,
  submitArea,
} from '../../src/state/area-actions';
import { plainPort } from '../fixtures/plain-port';
import { clearArea, getArea } from '../../src/state/store';
import { Stage } from '../../src/stage/Stage';
import type { MapHandle } from '../../src/stage/map-boot';
import { areaScene } from '../fixtures/area-source-layers';
import { basePayload, plain } from '../fixtures/layers';
import {
  answersTo,
  listedRows,
  plantedName,
  pressedRows,
} from '../fixtures/press';
import { completeRegistry, factId } from '../fixtures/facts';
import { sceneRegistry } from '../fixtures/layer-registry';
import { routeRegistry } from '../fixtures/public-route-registry';

const CENTRE = { longitude: 51.53, latitude: 25.28 };

function camera(scale: number, width = 320, height = 320): MapPort {
  return {
    unproject(point) {
      return {
        longitude: CENTRE.longitude + (point.x - width / 2) / scale,
        latitude: CENTRE.latitude - (point.y - height / 2) / scale,
      };
    },
    project(vertex) {
      return {
        x: width / 2 + (vertex.longitude - CENTRE.longitude) * scale,
        y: height / 2 - (vertex.latitude - CENTRE.latitude) * scale,
      };
    },
    suspendGestures() {},
    restoreGestures() {},
    centre() {
      return CENTRE;
    },
  };
}

function draft(): AnswerDraft {
  return {
    catalogueVersion: catalogue.version,
    accountingPassed: true,
    subject: 'area',
    componentKey: 'foundation_note',
    props: [],
    directive: null,
    slots: [
      {
        factId: factId(0),
        provenance: 'public',
        metric: 'people',
      },
    ],
  };
}

function areaReply(
  areaId: string,
  outline: Outline,
  ids: string[],
  shape: string,
  snap: Pick<AreaPayload, 'units' | 'snap_report'> = {
    units: {},
    snap_report: null,
  },
) {
  return {
    status: 200,
    json: async () => ({
      tool: 'make_area',
      call_id: 'INVENTED-call',
      engine: 'embedded',
      blocks: [],
      facts: [],
      caveat_keys: [],
      status: 'OK',
      release_id: 'rel-draw',
      payload: {
        area_id: areaId,
        point_feature_ids: { public_places: ids },
        outline,
        ...snap,
        record: { anchor_cell: null, traffic: 'free_flow', shape },
      },
    }),
  };
}

/** With `named` false no point has a published name, so none has a button. */
function mountPlaces(points: Record<string, [number, number]>, named = true) {
  const layers = basePayload();
  const places = layers.layers[0]!;
  const sample = places.features[0]!;
  places.features = Object.entries(points).map(([feature_id, position]) => ({
    ...sample,
    feature_id,
    ...(named && { name_segments: [plain(plantedName(feature_id))] }),
    position,
  }));
  const { container } = render(
    <AnswerShell
      language="en"
      theme="dark"
      extractUrl={null}
      registry={sceneRegistry()}
      sourceLayers={layers}
    />,
  );
  return container;
}

async function choosePreset(
  container: HTMLElement,
  mode: 'distance' | 'walk' | 'drive',
) {
  const name = mode === 'distance' ? 'Radius' : 'Travel time';
  fireEvent.click(screen.getByRole('button', { name }));
  act(() => dispatch({ type: 'pointer', x: 5, y: 5, pointerType: 'mouse' }));
  fireEvent.click(container.querySelector(`[data-preset="${mode}-a"]`)!);
  fireEvent.click(screen.getByRole('button', { name: 'Use this area' }));
  await waitFor(() => expect(getArea().filtered).not.toBeNull());
}

function drawPolygon(ring: readonly (readonly [number, number])[]) {
  act(() => {
    dispatch({ type: 'select-tool', tool: 'polygon' });
    for (const [x, y] of ring)
      dispatch({
        type: 'pointer',
        x: x * 320,
        y: y * 320,
        pointerType: 'mouse',
      });
  });
}

/** Each mode with points that have a published name, and with none. */
const TRAVEL = [
  ['walk', true],
  ['walk', false],
  ['drive', true],
  ['drive', false],
] as const;

describe('round 2 area drawing', () => {
  let token = 0;

  beforeEach(() => {
    clearArea();
    token = registerPort(plainPort(320, 320));
  });

  afterEach(() => {
    cleanup();
    clearArea();
    releasePort(token);
    releaseAreaClient();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('keeps a registered geographic projection when the frame is measured', () => {
    token = registerPort(camera(100));
    setFrame(400, 300);
    dispatch({ type: 'select-tool', tool: 'radius' });
    dispatch({ type: 'pointer', x: 160, y: 160, pointerType: 'mouse' });
    expect(getArea().session.pin?.longitude).toBeCloseTo(CENTRE.longitude, 4);
    expect(getArea().session.pin?.latitude).toBeCloseTo(CENTRE.latitude, 4);
  });

  it('keeps the same knob focused across consecutive arrow presses', () => {
    const view = render(<AreaOutline language="en" />);
    act(() => {
      dispatch({ type: 'select-tool', tool: 'polygon' });
      dispatch({ type: 'pointer', x: 40, y: 40, pointerType: 'pen' });
    });
    const knob = screen.getByRole('button', { name: 'Vertex' });
    knob.focus();
    fireEvent.keyDown(knob, { key: 'ArrowRight' });
    fireEvent.keyDown(knob, { key: 'ArrowRight' });
    expect(document.activeElement).toBe(knob);
    expect(view.container.querySelector('[data-part="knob"]')).toBe(knob);
    expect(getArea().session.vertices[0]?.longitude).toBeGreaterThan(40 / 320);
  });

  it('drags one knob twice by touch without replacing the button', () => {
    render(<AreaOutline language="en" />);
    act(() => {
      dispatch({ type: 'select-tool', tool: 'polygon' });
      dispatch({ type: 'pointer', x: 80, y: 80, pointerType: 'touch' });
    });
    const knob = screen.getByRole('button', { name: 'Vertex' });
    fireEvent.pointerDown(knob, {
      pointerId: 1,
      button: 0,
      isPrimary: true,
      pointerType: 'touch',
      clientX: 80,
      clientY: 80,
      buttons: 1,
    });
    fireEvent.pointerMove(knob, {
      pointerId: 1,
      pointerType: 'touch',
      clientX: 110,
      clientY: 90,
      buttons: 1,
    });
    fireEvent.pointerMove(knob, {
      pointerId: 1,
      pointerType: 'touch',
      clientX: 140,
      clientY: 100,
      buttons: 1,
    });
    expect(screen.getByRole('button', { name: 'Vertex' })).toBe(knob);
    expect(knob.dataset.activePointer).toBe('1');
    expect(getArea().session.vertices[0]?.longitude).toBeCloseTo(140 / 320, 4);
  });

  it('keeps the closed ring on screen until submission', () => {
    const view = render(<AreaOutline language="en" />);
    act(() => {
      dispatch({ type: 'select-tool', tool: 'polygon' });
      for (const point of [
        { x: 40, y: 40 },
        { x: 120, y: 40 },
        { x: 120, y: 120 },
      ]) {
        dispatch({ type: 'pointer', ...point, pointerType: 'touch' });
      }
      dispatch({ type: 'focus-knob', index: 0 });
      dispatch({ type: 'enter' });
    });
    expect(getArea().session.closed).toBe(true);
    expect(
      view.container.querySelector('[data-part="progress-ring"]'),
    ).not.toBeNull();
  });

  it('lets the map receive pointers after Escape and after submission', () => {
    const view = render(<AreaOutline language="en" />);
    act(() => {
      dispatch({ type: 'select-tool', tool: 'radius' });
    });
    const overlay = view.container.querySelector('.area-overlay');
    expect(overlay?.classList.contains('is-live')).toBe(true);
    act(() => {
      dispatch({ type: 'escape' });
    });
    expect(overlay?.classList.contains('is-live')).toBe(false);
    fireEvent.pointerDown(overlay as Element, {
      button: 0,
      isPrimary: true,
      pointerType: 'mouse',
      clientX: 20,
      clientY: 20,
    });
    expect(getArea().session.pin).toBeNull();
    act(() => {
      dispatch({ type: 'select-tool', tool: 'radius' });
      dispatch({ type: 'submit' });
    });
    expect(overlay?.classList.contains('is-live')).toBe(false);
  });

  it('draws a returned circle boundary and no browser circle', async () => {
    const centre = [0.5, 0.5] as const;
    const calls: string[] = [];
    registerFetch(async (path, init) => {
      calls.push(init.body);
      return {
        status: 200,
        json: async () => ({
          tool: 'make_area',
          call_id: 'INVENTED-call',
          engine: 'embedded',
          blocks: [],
          facts: [],
          caveat_keys: [],
          status: 'OK',
          release_id: 'rel-draw',
          payload: {
            area_id: 'area-draw',
            point_feature_ids: { public_places: ['inside'] },
            outline: {
              type: 'Circle',
              coordinates: centre,
              radius_m: 250,
            },
            units: { cells: ['unit-a'] },
            snap_report: { opaque: true },
            record: {
              anchor_cell: null,
              traffic: 'free_flow',
              shape: 'circle',
            },
          },
        }),
      };
    });
    const scene = areaScene('zoning');
    const inside = scene.payload.layers[0]!.features.find(
      (feature) => feature.feature_id === 'inside',
    )!;
    inside.position = centre;
    const zoning = scene.payload.layers.find((layer) => layer.key === 'zoning');
    const view = render(
      <AnswerShell
        language="en"
        theme="dark"
        extractUrl={null}
        registry={routeRegistry(scene)}
        sourceLayers={scene.payload}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Radius' }));
    fireEvent.keyDown(screen.getByRole('button', { name: 'Crosshair' }), {
      key: 'Enter',
    });
    fireEvent.click(
      view.container.querySelector('[data-preset="distance-a"]') as Element,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Use this area' }));
    await waitFor(() => {
      expect(calls.length).toBeGreaterThan(0);
    });
    const line = view.container.querySelector(
      '[data-outline="circle"] polyline',
    );
    expect(line?.getAttribute('points')?.split(' ').length).toBeGreaterThan(8);
    expect(view.container.querySelector('circle')).toBeNull();
    const body = JSON.parse(calls[0] ?? '{}') as Record<string, unknown>;
    expect(body.pin).toBeUndefined();
    expect(Object.keys(body).sort()).toEqual([
      'cutoff',
      'latitude',
      'longitude',
      'mode',
    ]);
    await waitFor(() => expect(getArea().filtered).not.toBeNull());
    const filteredZoning = getArea().filtered?.layers.find(
      (layer) => layer.key === 'zoning',
    );
    expect(filteredZoning).toBe(zoning);
    expect(
      getArea()
        .filtered?.layers.find((layer) => layer.key === 'public_places')
        ?.features.map((feature) => feature.feature_id),
    ).toEqual(['inside']);
  });

  async function radiusMembership(named: boolean) {
    const pin: [number, number] = [0.015625, 0.015625];
    const reply = areaReply(
      'ma-radius',
      { type: 'Circle', coordinates: pin, radius_m: 250 },
      ['cutoff', 'pin'],
      'radius',
    );
    const client = vi.fn<FetchLike>().mockResolvedValue(reply);
    registerFetch(client);
    const container = mountPlaces(
      {
        pin,
        cutoff: [0.015742666983703777, 0.017870219691019346],
        beyond: [0.015625, 1.015625],
      },
      named,
    );
    await choosePreset(container, 'distance');
    expect(JSON.parse(client.mock.calls[0]![1].body)).toEqual({
      mode: 'distance',
      cutoff: 250,
      latitude: pin[1],
      longitude: pin[0],
    });
    // A press on the map asks for the same membership, with a name or without.
    expect(answersTo(container, 'pin')).toBe(true);
    expect(answersTo(container, 'cutoff')).toBe(true);
    expect(answersTo(container, 'beyond')).toBe(false);
    if (!named) return;
    expect(container.querySelector('[data-feature="pin"]')).not.toBeNull();
    expect(container.querySelector('[data-feature="cutoff"]')).not.toBeNull();
    expect(container.querySelector('[data-feature="beyond"]')).toBeNull();
  }

  it('shows the radius membership and hides the point beyond it', async () => {
    await radiusMembership(true);
  });

  it('shows the radius membership of points without a name', async () => {
    await radiusMembership(false);
  });

  it.each(TRAVEL)(
    'shows walk and drive membership and hides the outside point (%s, named %s)',
    async (mode, named) => {
      const vertex: [number, number] = [0.015625, 0.015625];
      const reply = areaReply(
        `ma-${mode}`,
        {
          type: 'Polygon',
          coordinates: [
            [
              vertex,
              [0.015635, 0.015625],
              [0.015635, 0.015635],
              [0.015625, 0.015635],
              vertex,
            ],
          ],
        },
        ['edge', 'vertex'],
        mode,
      );
      const client = vi.fn<FetchLike>().mockResolvedValue(reply);
      registerFetch(client);
      const container = mountPlaces(
        {
          vertex,
          edge: [0.01563, 0.015625],
          outside: [0.015625, 1.015625],
        },
        named,
      );
      await choosePreset(container, mode);
      expect(JSON.parse(client.mock.calls[0]![1].body)).toEqual({
        mode,
        cutoff: 5,
        latitude: vertex[1],
        longitude: vertex[0],
      });
      expect(answersTo(container, 'vertex')).toBe(true);
      expect(answersTo(container, 'edge')).toBe(true);
      expect(answersTo(container, 'outside')).toBe(false);
      if (!named) return;
      expect(container.querySelector('[data-feature="vertex"]')).not.toBeNull();
      expect(container.querySelector('[data-feature="edge"]')).not.toBeNull();
      expect(container.querySelector('[data-feature="outside"]')).toBeNull();
    },
  );

  async function returnedMembership(named: boolean) {
    const a = [
      [0, 0],
      [1, 0],
      [0, 1],
      [0, 0],
    ] as const;
    const b = [
      [0, 0],
      [1, 0],
      [1, 1],
      [0, 0],
    ] as const;
    const first = areaReply(
      'ma-shape-a',
      { type: 'Polygon', coordinates: [a] },
      ['kept-a'],
      'polygon',
    );
    const second = areaReply(
      'ma-shape-b',
      { type: 'Polygon', coordinates: [b] },
      ['kept-b'],
      'polygon',
    );
    const shape = (id: string) => ({
      status: 201,
      json: async () => ({ shape_id: id.repeat(32) }),
    });
    let finish!: (response: typeof first) => void;
    const late = new Promise<typeof first>((resolve) => {
      finish = resolve;
    });
    const client = vi
      .fn<FetchLike>()
      .mockResolvedValueOnce(shape('ab'))
      .mockResolvedValueOnce(first)
      .mockResolvedValueOnce(shape('cd'))
      .mockResolvedValueOnce(second)
      .mockResolvedValueOnce(shape('ab'))
      .mockReturnValueOnce(late);
    registerFetch(client);
    const presented = vi.spyOn(presentation, 'presentAnswer');
    const container = mountPlaces(
      {
        'kept-a': [0.25, 0.625],
        'kept-b': [0.875, 0.5],
      },
      named,
    );
    // The points that answer to a press; with names, the list is the same.
    const shown = () => {
      const pressed = pressedRows(container, ['kept-a', 'kept-b']);
      expect(listedRows(container)).toEqual(named ? pressed : []);
      return pressed;
    };
    drawPolygon(a);
    await act(submitArea);
    expect(presented.mock.calls[0]![0]).toMatchObject({
      envelope: {
        payload: {
          area_id: 'ma-shape-a',
          point_feature_ids: { public_places: ['kept-a'] },
        },
      },
    });
    expect(shown()).toEqual(['kept-a']);
    drawPolygon(b);
    await act(submitArea);
    expect(
      client.mock.calls.slice(0, 4).map(([, init]) => JSON.parse(init.body)),
    ).toEqual([
      { geometry: { type: 'Polygon', coordinates: [a] } },
      { shape_id: 'ab'.repeat(32) },
      { geometry: { type: 'Polygon', coordinates: [b] } },
      { shape_id: 'cd'.repeat(32) },
    ]);
    const answer = presented.mock.calls[1]![0];
    assert(answer.kind === 'envelope');
    const payload = answer.envelope.payload!;
    expect(payload.area_id).toBe('ma-shape-b');
    expect(payload.outline).toEqual({ type: 'Polygon', coordinates: [b] });
    expect(payload.point_feature_ids).toEqual({ public_places: ['kept-b'] });
    expect(getArea().presented?.outline).toEqual(payload.outline);
    expect(shown()).toEqual(payload.point_feature_ids!.public_places);

    // Another tool leaves B (decision 0224 item 3). Edit a pending replay of A
    // so that its late response is stale: neither of the two comes back.
    drawPolygon(a);
    const replay = submitArea();
    await waitFor(() => expect(client).toHaveBeenCalledTimes(6));
    act(() => dispatch({ type: 'drag-knob', index: 2, x: 80, y: 240 }));
    await act(async () => {
      finish(first);
      await replay;
    });
    expect(getArea().filtered).toBeNull();
    expect(getArea().presented).toBeNull();
    expect(shown()).toEqual(['kept-a', 'kept-b']);
  }

  it('the rendered points are the membership of the returned area id', async () => {
    await returnedMembership(true);
  });

  it('points without a name answer for the returned area id too', async () => {
    await returnedMembership(false);
  });

  it('posts through the shell button without a registered client', async () => {
    const calls: string[] = [];
    vi.stubGlobal('fetch', async (input: string, init: { body: string }) => {
      calls.push(`${input}:${init.body}`);
      if (input.endsWith('/shapes')) {
        return {
          status: 201,
          json: async () => ({ shape_id: 'ab'.repeat(32) }),
        };
      }
      return {
        status: 200,
        json: async () => ({
          tool: 'make_area',
          call_id: 'INVENTED-call',
          engine: 'embedded',
          blocks: [],
          facts: [],
          caveat_keys: [],
          status: 'OK',
          release_id: 'rel-draw',
          payload: {
            area_id: 'area-draw',
            point_feature_ids: {
              public_places: ['feat_place_in', 'feat_bare_in'],
            },
            outline: {
              type: 'Polygon',
              coordinates: [
                [
                  [0, 0],
                  [1, 0],
                  [1, 1],
                  [0, 1],
                  [0, 0],
                ],
              ],
            },
            units: {},
            snap_report: null,
            record: {
              anchor_cell: null,
              traffic: 'free_flow',
              shape: 'polygon',
            },
          },
        }),
      };
    });
    const layers = basePayload({
      layers: [
        {
          key: 'public_places',
          visible: true,
          source_chain_fact_id: factId(0),
          source_id: 'src_places',
          features: [
            {
              feature_id: 'feat_place_in',
              name_segments: [plain(plantedName('feat_place_in'))],
              metric_key: 'place_listing',
              provenance: 'public',
              subject: 'place',
              geometry_kind: 'point',
              position: [0.2, 0.2],
            },
            {
              feature_id: 'feat_place_out',
              name_segments: [plain(plantedName('feat_place_out'))],
              metric_key: 'place_listing',
              provenance: 'public',
              subject: 'place',
              geometry_kind: 'point',
              position: [2, 2],
            },
            {
              feature_id: 'feat_bare_in',
              metric_key: 'place_listing',
              provenance: 'public',
              subject: 'place',
              geometry_kind: 'point',
              position: [0.2, 0.2],
            },
            {
              feature_id: 'feat_bare_out',
              metric_key: 'place_listing',
              provenance: 'public',
              subject: 'place',
              geometry_kind: 'point',
              position: [2, 2],
            },
          ],
        },
      ],
    });
    const view = render(
      <AnswerShell
        language="en"
        theme="dark"
        extractUrl={null}
        registry={sceneRegistry()}
        sourceLayers={layers}
      />,
    );
    fireEvent.click(screen.getByRole('button', { name: 'Polygon' }));
    const hair = () => screen.getByRole('button', { name: 'Crosshair' });
    fireEvent.keyDown(hair(), { key: 'Enter' });
    fireEvent.keyDown(hair(), { key: 'ArrowRight' });
    fireEvent.keyDown(hair(), { key: 'Enter' });
    fireEvent.keyDown(hair(), { key: 'ArrowDown' });
    fireEvent.keyDown(hair(), { key: 'Enter' });
    const first = screen.getAllByRole('button', { name: 'Vertex' })[0];
    fireEvent.focus(first as HTMLElement);
    fireEvent.keyDown(first as HTMLElement, { key: 'Enter' });
    fireEvent.click(screen.getByRole('button', { name: 'Use this area' }));
    await waitFor(() => {
      expect(calls.some((call) => call.includes('/api/tools/make_area'))).toBe(
        true,
      );
      expect(
        view.container.querySelector('[data-feature="feat_place_in"]'),
      ).not.toBeNull();
    });
    expect(
      view.container.querySelector('[data-feature="feat_place_in"]'),
    ).not.toBeNull();
    expect(
      view.container.querySelector('[data-feature="feat_place_out"]'),
    ).toBeNull();
    expect(answersTo(view.container, 'feat_place_in')).toBe(true);
    expect(answersTo(view.container, 'feat_place_out')).toBe(false);
    expect(answersTo(view.container, 'feat_bare_in')).toBe(true);
    expect(answersTo(view.container, 'feat_bare_out')).toBe(false);
  });

  it('makes drawing controls inert under the open drawer in both languages', () => {
    for (const language of ['en', 'ar'] as const) {
      const view = render(
        <AnswerShell
          language={language}
          theme="dark"
          extractUrl={null}
          registry={completeRegistry()}
          draft={draft()}
        />,
      );
      const chip = view.container.querySelector('.brief [data-fact-chip]');
      expect(chip).not.toBeNull();
      fireEvent.click(chip as Element);
      const tools = view.container.querySelector('.draw-tools');
      expect(tools?.closest('[inert]')).not.toBeNull();
      const drawer = view.container.querySelector('.drawer');
      expect(drawer).not.toBeNull();
      cleanup();
      clearArea();
    }
  });

  it('projects pins through the live stage port when the camera changes', async () => {
    const scale = { value: 100 };
    const port = camera(1);
    const handle: MapHandle = {
      remove() {},
      mountOverlay() {},
      bind() {},
      unbind() {},
      project(vertex) {
        return {
          x: 160 + (vertex.longitude - CENTRE.longitude) * scale.value,
          y: 160 - (vertex.latitude - CENTRE.latitude) * scale.value,
        };
      },
      unproject(point) {
        return {
          longitude: CENTRE.longitude + (point.x - 160) / scale.value,
          latitude: CENTRE.latitude - (point.y - 160) / scale.value,
        };
      },
      suspendGestures() {},
      restoreGestures() {},
      centre() {
        return CENTRE;
      },
      bindView() {},
      unbindView() {},
    };
    void port;
    const view = render(
      <Stage
        language="en"
        theme="dark"
        extractUrl="pmtiles://fixture.pmtiles"
        mapStarter={async () => handle}
        canvas={<AreaOutline language="en" />}
      />,
    );
    await waitFor(() => {
      expect(
        view.container.querySelector('[data-state="ready"]'),
      ).not.toBeNull();
    });
    dispatch({ type: 'select-tool', tool: 'radius' });
    dispatch({ type: 'pointer', x: 160, y: 160, pointerType: 'mouse' });
    expect(getArea().session.pin).toEqual(CENTRE);
    scale.value = 40;
    const moved = handle.project(CENTRE);
    expect(moved).toEqual({ x: 160, y: 160 });
    const shifted = handle.project({
      longitude: CENTRE.longitude + 0.5,
      latitude: CENTRE.latitude,
    });
    expect(shifted.x).not.toBe(160);
  });
});
