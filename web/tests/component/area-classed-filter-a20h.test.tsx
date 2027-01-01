// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import {
  act,
  cleanup,
  fireEvent,
  isInaccessible,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { afterEach, expect, it, onTestFinished, vi } from 'vitest';
import { areaScene } from '../fixtures/area-source-layers';
import { InventedResolvePicker } from '../fixtures/mounted-story';
import { factId } from '../fixtures/facts';
import { plainPort } from '../fixtures/plain-port';
import { contextInput } from '../fixtures/public-context';
import { catalogue } from '../../src/brief/catalogue';
import type { Fact, RegistryInput } from '../../src/facts/types';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { text } from '../../src/i18n';
import * as picker from '../../src/journeys/ResolvePicker';
import * as publicContextCard from '../../src/cards/PublicContextCard';

vi.mock('../../src/cards/PublicContextCard', { spy: true });
import {
  registerPort,
  releaseAreaClient,
  releasePort,
} from '../../src/state/area-actions';
import { clearArea, getArea } from '../../src/state/store';
import { resetUseChoice } from '../../src/stage/layers/land-use';

let token = 0;
afterEach(() => {
  cleanup();
  clearArea();
  releasePort(token);
  releaseAreaClient();
  resetUseChoice();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

const CARD_CHECKS = {
  Sources: true,
  Assumptions: true,
  'Nothing invented': true,
  Scope: true,
  'Limits stated': true,
};

const AREA_ID = 'INVENTED-area';
const SHAPE_ID = 'ab'.repeat(32);
const FIXTURE_VALUE = {
  night_lights: '7',
  population_age_sex: '23',
} as const;

interface ChosenOutline {
  ring: number[][] | null;
  pin: { latitude: number; longitude: number; cutoff: number } | null;
}

interface CapturedCall {
  path: string;
  body: string | null;
}

type ServedOutline =
  | { type: 'Polygon'; coordinates: number[][][] }
  | { type: 'Circle'; coordinates: [number, number]; radius_m: number };

interface ServedArea {
  areaId: string | null;
  outline: ServedOutline | null;
  shapeId: string | null;
  night: Fact | null;
  population: Fact | null;
  liveNight: Fact | null;
  livePopulation: Fact | null;
}

function cardStream(areaId: string, night: Fact, population: Fact): string {
  const evidence = (kind: string, fact: Fact) => ({
    kind: 'evidence',
    data: {
      kind,
      facts: [fact],
      fact_ids: [fact.fact_id],
      area_id: areaId,
    },
  });
  const items = [
    {
      kind: 'stage',
      data: {
        directive: 'fly',
        target: { area_id: areaId },
        zoom: 'street',
      },
    },
    {
      kind: 'stage',
      data: { directive: 'rings', area_ids: [areaId] },
    },
    evidence('night_lights', night),
    evidence('population_age_sex', population),
    {
      kind: 'receipt',
      data: { 'Checked before display': CARD_CHECKS, egress: [] },
    },
    { kind: 'status', data: { writer: 'template' } },
    { kind: 'narrative', data: 'never rendered prose' },
    {
      kind: 'done',
      data: {
        brief: {
          catalogue_version: catalogue.version,
          headline_key: 'foundation_headline',
          decision_template_key: 'foundation_decision',
        },
      },
    },
  ];
  return items
    .map(
      (frame) =>
        `event: ${frame.kind}\ndata: ${JSON.stringify(frame.data)}\n\n`,
    )
    .join('');
}

function httpReply(status: number, data: unknown) {
  const text = typeof data === 'string' ? data : JSON.stringify(data);
  return {
    status,
    ok: status >= 200 && status < 300,
    json: async () => (typeof data === 'string' ? JSON.parse(data) : data),
    text: async () => text,
  };
}

function releaseBody(night: Fact, input: RegistryInput) {
  return {
    release_id: night.release_id,
    release_kind: 'public_only',
    rules_version_id: 'INVENTED-rules',
    tables: input.tables,
    artefacts: [
      {
        releaseId: night.release_id,
        path: 'INVENTED/artefact.bin',
        sha256: 'ab'.repeat(32),
      },
    ],
    hour_keys: [],
    day_keys: [],
    month_keys: [],
    basemap_url: null,
  };
}

function bindArea(fact: Fact, areaId: string): Fact {
  return {
    ...fact,
    geography: { kind: 'area_shape', area_id: areaId },
  };
}

function areaEnvelope(outline: ServedOutline, circle: boolean) {
  return {
    tool: 'make_area',
    call_id: 'INVENTED-call',
    // One process serves one release: the area answers from the release of
    // the layer facts above.
    release_id: contextInput().facts[0]!.fact.release_id,
    engine: 'embedded',
    status: 'OK',
    blocks: [],
    facts: [],
    caveat_keys: [],
    payload: {
      area_id: AREA_ID,
      outline,
      point_feature_ids: { public_places: ['inside'] },
      units: {},
      snap_report: null,
      record: {
        anchor_cell: null,
        traffic: 'free_flow',
        shape: circle ? 'circle' : 'polygon',
      },
    },
  };
}

function requestPath(input: RequestInfo | URL): string {
  if (typeof input === 'string') return input;
  if (input instanceof URL) return input.pathname;
  return new URL(input.url).pathname;
}

function outlineFromPost(
  posted: Record<string, unknown>,
  polygon: ServedOutline | null,
): ServedOutline {
  if (
    typeof posted.latitude === 'number' &&
    typeof posted.longitude === 'number'
  )
    return {
      type: 'Circle',
      coordinates: [posted.longitude, posted.latitude],
      radius_m: posted.cutoff as number,
    };
  if (polygon?.type === 'Polygon') return polygon;
  throw new Error('unexpected_make_area');
}

function installCardFetch(calls: CapturedCall[], served: ServedArea) {
  const input = contextInput();
  input.facts[2]!.qualifiers = { age_band: '20', sex: 'none' };
  const night = input.facts[0]!.fact;
  const population = input.facts[2]!.fact;
  const scene = areaScene('zone_electricity_growth');
  const release = releaseBody(night, input);
  let postedPolygon: ServedOutline | null = null;
  const answer = vi.fn(
    async (resource: RequestInfo | URL, init?: RequestInit) => {
      const path = requestPath(resource);
      const body = typeof init?.body === 'string' ? init.body : null;
      calls.push({ path, body });
      if (path === '/api/map-modes') return httpReply(404, {});
      if (path === '/api/layers/zone_electricity_growth')
        return httpReply(200, {
          coverage_report: null,
          facts: [],
          payload: scene.payload,
          status: 'ok',
        });
      if (path.endsWith('/shapes')) {
        const posted = JSON.parse(body ?? '{}') as {
          geometry: ServedOutline;
        };
        postedPolygon = posted.geometry;
        served.shapeId = SHAPE_ID;
        return httpReply(201, { shape_id: SHAPE_ID });
      }
      if (path.endsWith('/make_area')) {
        const posted = JSON.parse(body ?? '{}') as Record<string, unknown>;
        const outline = outlineFromPost(posted, postedPolygon);
        served.areaId = AREA_ID;
        served.outline = outline;
        return httpReply(200, areaEnvelope(outline, outline.type === 'Circle'));
      }
      if (path === '/api/playbooks/site_check')
        return httpReply(202, {
          answer_id: 'abc-def',
          events_url: '/api/answers/abc-def/events',
        });
      if (path === '/api/answers/abc-def/events') {
        if (!served.areaId) throw new Error('area_not_served');
        const boundNight = bindArea(night, served.areaId);
        const boundPopulation = bindArea(population, served.areaId);
        return httpReply(
          200,
          cardStream(served.areaId, boundNight, boundPopulation),
        );
      }
      if (path === '/api/tools/night_lights') {
        if (!served.areaId) throw new Error('area_not_served');
        const bound = bindArea(night, served.areaId);
        served.night = JSON.parse(JSON.stringify(bound)) as Fact;
        served.liveNight = bound;
        return httpReply(200, {
          tool: 'night_lights',
          status: 'OK',
          facts: [bound],
        });
      }
      if (path === '/api/tools/population_age_sex') {
        if (!served.areaId) throw new Error('area_not_served');
        const bound = bindArea(population, served.areaId);
        served.population = JSON.parse(JSON.stringify(bound)) as Fact;
        served.livePopulation = bound;
        return httpReply(200, {
          tool: 'population_age_sex',
          status: 'OK',
          facts: [bound],
        });
      }
      if (path === '/api/release') return httpReply(200, release);
      const binding = input.facts.find(
        (row) => path === '/api/facts/' + row.fact.fact_id + '/lineage',
      );
      if (!binding) throw new Error('unexpected_fixture_route:' + path);
      return httpReply(200, {
        fact_id: binding.fact.fact_id,
        release_id: binding.fact.release_id,
        lineage: input.lineages.find(
          (row) => row.lineageId === binding.fact.lineage_ref,
        ),
        sources: input.sources.map((row) => ({ ...row, publisherPage: null })),
        binding: {
          metricKey: binding.metricKey,
          presentation: binding.presentation,
          qualifiers: binding.qualifiers ?? {},
        },
      });
    },
  );
  vi.stubGlobal('fetch', answer);
  return answer;
}

function drawOutline(
  view: ReturnType<typeof render>,
  circle: boolean,
): ChosenOutline {
  fireEvent.click(
    screen.getByRole('button', { name: circle ? 'Radius' : 'Polygon' }),
  );
  const hair = () => screen.getByRole('button', { name: 'Crosshair' });
  fireEvent.keyDown(hair(), { key: 'Enter' });
  if (circle) {
    fireEvent.click(
      view.container.querySelector('[data-preset="distance-a"]')!,
    );
  } else {
    fireEvent.keyDown(hair(), { key: 'ArrowRight' });
    fireEvent.keyDown(hair(), { key: 'Enter' });
    fireEvent.keyDown(hair(), { key: 'ArrowDown' });
    fireEvent.keyDown(hair(), { key: 'Enter' });
    const first = screen.getAllByRole('button', { name: 'Vertex' })[0]!;
    fireEvent.focus(first);
    fireEvent.keyDown(first, { key: 'Enter' });
  }
  const session = getArea().session;
  if (circle && session.pin && session.cutoff !== null)
    return {
      ring: null,
      pin: {
        latitude: session.pin.latitude,
        longitude: session.pin.longitude,
        cutoff: session.cutoff,
      },
    };
  const ring = session.vertices.map((vertex) => [
    vertex.longitude,
    vertex.latitude,
  ]);
  return { ring: [...ring, ring[0]!], pin: null };
}

function keptPositions(): readonly (readonly [number, number])[] {
  return getArea().filtered!.layers.flatMap((layer) =>
    layer.features.flatMap((feature) =>
      feature.position ? [feature.position] : [],
    ),
  );
}

function expectPostedOutline(
  circle: boolean,
  chosen: ChosenOutline,
  calls: CapturedCall[],
) {
  if (circle) {
    const posted = JSON.parse(
      calls.find((call) => call.path.endsWith('/make_area'))?.body ?? '{}',
    ) as Record<string, unknown>;
    expect(posted).toEqual({
      latitude: chosen.pin?.latitude,
      longitude: chosen.pin?.longitude,
      mode: 'distance',
      cutoff: chosen.pin?.cutoff,
    });
    expect(keptPositions()).not.toContainEqual([
      chosen.pin?.longitude,
      chosen.pin?.latitude,
    ]);
    return;
  }
  const posted = JSON.parse(
    calls.find((call) => call.path.endsWith('/shapes'))?.body ?? '{}',
  ) as { geometry?: { type?: string; coordinates?: number[][][] } };
  expect(posted).toEqual({
    geometry: { type: 'Polygon', coordinates: [chosen.ring] },
  });
  expect(keptPositions()).not.toContainEqual(chosen.ring?.[0]);
}

function drawnOutline(circle: boolean, chosen: ChosenOutline): ServedOutline {
  if (circle && chosen.pin)
    return {
      type: 'Circle',
      coordinates: [chosen.pin.longitude, chosen.pin.latitude],
      radius_m: chosen.pin.cutoff,
    };
  return { type: 'Polygon', coordinates: [chosen.ring ?? []] };
}

function oneCall(calls: CapturedCall[], path: string): CapturedCall {
  const matched = calls.filter((call) => call.path === path);
  expect(matched).toHaveLength(1);
  return matched[0]!;
}

function expectServerCards(
  circle: boolean,
  chosen: ChosenOutline,
  calls: CapturedCall[],
  served: ServedArea,
  view: ReturnType<typeof render>,
) {
  const night = contextInput().facts[0]!.fact;
  const chosenAreaId = served.areaId;
  expect(chosenAreaId).not.toBeNull();
  expect(served.outline).toEqual(drawnOutline(circle, chosen));
  const story = JSON.parse(
    oneCall(calls, '/api/playbooks/site_check').body!,
  ) as {
    lang: unknown;
    pin?: { lat: number; lon: number };
    mode?: string;
    cutoff?: number;
    shape_id?: string;
  };
  expect(story).not.toHaveProperty('activity');
  if (circle)
    expect(story).toMatchObject({
      pin: { lat: chosen.pin?.latitude, lon: chosen.pin?.longitude },
      mode: 'distance',
      cutoff: chosen.pin?.cutoff,
    });
  else {
    expect(oneCall(calls, '/api/tools/make_area').body).not.toBeNull();
    expect(JSON.parse(oneCall(calls, '/api/tools/make_area').body!)).toEqual({
      shape_id: served.shapeId,
    });
    expect(story.shape_id).toBe(served.shapeId);
  }
  const { lang, ...area } = story;
  expect(lang).toBe('en');
  expect(area).toEqual(
    circle
      ? {
          pin: {
            lat: chosen.pin!.latitude,
            lon: chosen.pin!.longitude,
          },
          mode: 'distance',
          cutoff: chosen.pin!.cutoff,
        }
      : { shape_id: served.shapeId },
  );
  expect(JSON.parse(oneCall(calls, '/api/tools/night_lights').body!)).toEqual({
    area_id: chosenAreaId,
    month_key: night.period,
  });
  expect(
    JSON.parse(oneCall(calls, '/api/tools/population_age_sex').body!),
  ).toEqual({
    area_id: chosenAreaId,
    split: 'none',
  });
  expect(served.night?.geography.area_id).toBe(chosenAreaId);
  expect(served.population?.geography.area_id).toBe(chosenAreaId);
  expect(served.liveNight).toEqual(served.night);
  expect(served.livePopulation).toEqual(served.population);
  for (const family of ['night_lights', 'population_age_sex'] as const) {
    const tab = view.container.querySelector(`[data-context-tab="${family}"]`);
    expect(tab).not.toBeNull();
    expect(isInaccessible(tab!)).toBe(false);
    console.info(
      `a20h-tab-before family=${family} inaccessible=${String(isInaccessible(tab!))}`,
    );
    console.info(
      `a20h-tab-before family=${family} enabled=${String(tab!.matches('button:enabled'))}`,
    );
    expect(
      tab!.matches('button:enabled'),
      `tab ${family} enabled before activation`,
    ).toBe(true);
  }
  for (const family of ['night_lights', 'population_age_sex'] as const) {
    const tab = view.container.querySelector(`[data-context-tab="${family}"]`);
    fireEvent.click(tab!);
    const deck = view.container.querySelector(
      `[data-context-deck="${family}"]`,
    ) as HTMLElement | null;
    expect(deck).not.toBeNull();
    expect(deck!.hidden).toBe(false);
    const chip = deck!.querySelector('[data-fact-chip="value"]');
    expect(chip?.getAttribute('data-state')).toBe('ready');
    const number = chip!.querySelector('.chip-num');
    expect(number).not.toBeNull();
    expect(isInaccessible(number!)).toBe(false);
    expect(number!.textContent).toBe(FIXTURE_VALUE[family]);
    expect(chip?.querySelector('.chip-num')?.textContent).toBe(
      FIXTURE_VALUE[family],
    );
    expect(chip?.getAttribute('data-fact-id')).toBe(
      family === 'night_lights' ? factId(0) : factId(2),
    );
    expect(deck!.querySelector('[data-part="chosen-area"]')).not.toBeNull();
    const shownFactId = chip!.getAttribute('data-fact-id') ?? '';
    const renderedCards = vi
      .mocked(publicContextCard.PublicContextCard)
      .mock.calls.filter((call) => {
        const payload = call[0].payload;
        return (
          payload.family === family &&
          payload.state === 'ready' &&
          payload.factId === shownFactId
        );
      });
    expect(renderedCards.length).toBeGreaterThan(0);
    const registry = renderedCards[renderedCards.length - 1]![0].registry;
    const resolved = registry.resolve(shownFactId);
    expect.soft(resolved.status, `registry status ${family}`).toBe('ready');
    if (resolved.status === 'ready') {
      const expectedSnapshot =
        family === 'night_lights' ? served.night : served.population;
      expect
        .soft(resolved.binding.fact, `registry binding ${family}`)
        .toEqual(expectedSnapshot);
    }
    let accessibleName = '';
    const valueButton = within(deck!).getByRole('button', {
      name: (name, element) => {
        if (element !== chip) return false;
        accessibleName = name;
        return true;
      },
    });
    expect(valueButton).toBe(chip);
    const expectedNumber = FIXTURE_VALUE[family];
    expect
      .soft(
        accessibleName.trim().split(/\s+/u)[0],
        `accessible number ${family}`,
      )
      .toBe(expectedNumber);
    for (const shownFamily of ['night_lights', 'population_age_sex'] as const) {
      const shownTab = view.container.querySelector(
        `[data-context-tab="${shownFamily}"]`,
      );
      expect(shownTab).not.toBeNull();
      expect(
        isInaccessible(shownTab!),
        `tab ${shownFamily} after activating ${family}`,
      ).toBe(false);
      console.info(
        `a20h-tab-after shown=${shownFamily} after=${family} enabled=${String(shownTab!.matches('button:enabled'))}`,
      );
      expect(
        shownTab!.matches('button:enabled'),
        `tab ${shownFamily} enabled after activating ${family}`,
      ).toBe(true);
    }
  }
  expect(
    getArea()
      .filtered!.layers.find((layer) => layer.key === 'public_places')
      ?.features.map((feature) => feature.feature_id),
  ).toEqual(['inside']);
}

function emptyArea(): ServedArea {
  return {
    areaId: null,
    outline: null,
    shapeId: null,
    night: null,
    population: null,
    liveNight: null,
    livePopulation: null,
  };
}

async function proveAreaCards(circle: boolean): Promise<void> {
  clearArea();
  history.replaceState(null, '', '/');
  token = registerPort(plainPort(320, 320));
  const calls: CapturedCall[] = [];
  const served = emptyArea();
  installCardFetch(calls, served);
  vi.mocked(publicContextCard.PublicContextCard).mockClear();
  const view = render(<MountedPublicShell extractUrl={null} />);
  const question = screen.queryByRole('button', {
    name: 'I’m planning a factory. Where has power use grown?',
  });
  expect(question).not.toBeNull();
  fireEvent.click(question!);
  await waitFor(() =>
    expect(
      view.container.querySelector('[data-part="public-layers"]'),
    ).not.toBeNull(),
  );
  fireEvent.click(view.container.querySelector('.drawing-disclosure summary')!);
  const drawn = drawOutline(view, circle);
  if (circle) {
    expect(drawn.pin).toEqual({
      latitude: 0.5,
      longitude: 0.5,
      cutoff: 250,
    });
  } else {
    expect(drawn.ring).toEqual([
      [0.5, 0.5],
      [0.55, 0.5],
      [0.55, 0.55],
      [0.5, 0.5],
    ]);
  }
  fireEvent.click(screen.getByRole('button', { name: 'Use this area' }));
  await waitFor(() => expect(getArea().filtered).not.toBeNull());
  expectPostedOutline(circle, drawn, calls);
  fireEvent.click(
    screen.getByRole('button', { name: 'Show the area evidence' }),
  );
  await waitFor(() => {
    expect(
      calls.filter((call) => call.path === '/api/tools/night_lights'),
    ).toHaveLength(1);
    expect(
      calls.filter((call) => call.path === '/api/tools/population_age_sex'),
    ).toHaveLength(1);
  });
  expectServerCards(circle, drawn, calls, served, view);
}

it('A20 (h): mounted polygon submission posts the drawn vertices and shows the server area cards', async () => {
  await proveAreaCards(false);
});

it('A20 (h): mounted circle submission posts the centre and radius and shows the server area cards', async () => {
  await proveAreaCards(true);
});

// A layer carries the same abort signal from its request to its release
// lookup, even when the two opening responses arrive out of order.
function recordReaders(status: number) {
  const served = emptyArea();
  const answer = installCardFetch([], served);
  const layers = new Map<AbortSignal, string>();
  const reads: string[] = [];
  let tool = '';
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
    if (path.startsWith('/api/layers/')) {
      layers.set(init.signal!, path.slice('/api/layers/'.length));
      if (!path.endsWith('/zone_electricity_growth'))
        return httpReply(200, {
          coverage_report: null,
          facts: [],
          payload: { layers: [] },
          status: 'NO_DATA',
        });
    }
    if (path.endsWith('/make_area')) {
      served.areaId = AREA_ID;
      return httpReply(
        200,
        areaEnvelope(
          { type: 'Circle', coordinates: [0.5, 0.5], radius_m: 250 },
          true,
        ),
      );
    }
    if (path.startsWith('/api/tools/')) {
      tool = path.slice('/api/tools/'.length);
      reads.push('tool ' + tool);
    }
    if (path === '/api/release') {
      const reader = init.signal ? layers.get(init.signal) : tool;
      reads.push('release ' + reader);
      if (reader === 'night_lights' && status === 503)
        return httpReply(status, {});
    }
    return answer(path, init);
  });
  return reads;
}

it.each([200, 503])(
  'T4 isolates the English story card release (%i) after every map reader',
  async (status) => {
    history.replaceState(null, '', '/?lang=en');
    const resolve = vi
      .spyOn(picker, 'ResolvePicker')
      .mockImplementation(InventedResolvePicker);
    onTestFinished(() => resolve.mockRestore());
    token = registerPort({ ...plainPort(1280, 720), preview: () => () => {} });
    const reads = recordReaders(status);
    const { container } = render(<MountedPublicShell extractUrl={null} />);
    await act(async () => {});
    for (const selector of [
      '[data-action="guided-story"]',
      '[data-picker="place"] button',
      '[data-place-preset="walk-a"]',
      '[data-action="story-next"]',
    ]) {
      await act(async () => {
        fireEvent.click(container.querySelector(selector)!);
      });
    }
    const before = reads.indexOf('tool night_lights');
    expect(reads.slice(0, before).sort()).toEqual([
      'release health_centres',
      'release landmarks',
      'release rail_plan',
      'release zone_electricity_growth',
    ]);
    expect(reads.slice(before, before + 2)).toEqual([
      'tool night_lights',
      'release night_lights',
    ]);
    const card = container.querySelector(
      '[data-context-family="night_lights"] [data-fact-chip="value"]',
    );
    if (status === 503) {
      expect(reads).toHaveLength(before + 2);
      expect(card).toBeNull();
      expect(
        container.querySelector('.public-story [role="alert"]')?.textContent,
      ).toBe(text('en', 'story.unavailable'));
    } else expect(card).not.toBeNull();
    const plant = readFileSync('tests/e2e/remote-check-plants.spec.ts', 'utf8');
    expect(Number(/const LAYER_READS = (\d+);/.exec(plant)?.[1])).toBe(before);
  },
);
