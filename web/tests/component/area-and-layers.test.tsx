// @vitest-environment jsdom
// A chosen area belongs to the visitor: it and its cards stay when the first map
// layer arrives late and when the visitor chooses another layer. Only a layer of
// another release, after a new one went live, takes them away.
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import * as opening from '../../src/api/public-opening';
import { text } from '../../src/i18n';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { createRegistry } from '../../src/facts/registry';
import type { RegistryInput } from '../../src/facts/registry';
import type { LayerPayload } from '../../src/stage/layers/payload';
import {
  releaseAreaClient,
  resetArea,
  submitPlaceArea,
} from '../../src/state/area-actions';
import { getArea } from '../../src/state/store';
import * as stage from '../../src/stage/Stage';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import { factId } from '../fixtures/facts';
import { registerInventedArea } from '../fixtures/mounted-story';

const api = vi.hoisted(() => ({
  basemap: vi.fn(),
  layer: vi.fn(),
  story: vi.fn(),
}));
vi.mock('../../src/api/release', () => ({ loadBasemapUrl: api.basemap }));
vi.mock('../../src/api/public-layer', () => ({ loadPublicLayer: api.layer }));
vi.mock('../../src/api/public-opening', async (original) => ({
  ...(await original<typeof import('../../src/api/public-opening')>()),
  runPublicStory: api.story,
}));

afterEach(() => {
  cleanup();
  resetArea();
  releaseAreaClient();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
  history.replaceState(null, '', '/');
});

const EMPTY: LayerPayload = {
  layers: [],
  sources: [],
  gazetteer_points: [],
};

/** The invented chain as the release that went live after it would send it. */
function nextRelease(): RegistryInput {
  const input = contextInput();
  const releaseId = 'INVENTED-next-release';
  return {
    ...input,
    facts: input.facts.map((row) => ({
      ...row,
      fact: { ...row.fact, release_id: releaseId },
    })),
    releases: [{ releaseId }],
    tables: input.tables.map((row) => ({ ...row, releaseId })),
    lineages: input.lineages.map((row) => ({ ...row, releaseId })),
  };
}

const layerAnswer = (input: RegistryInput) => ({
  input,
  registry: createRegistry(input),
  status: 'OK',
  payload: EMPTY,
});

/** Mounts the whole page with a first layer and a story answer held back. */
function open(language: 'en' | 'ar', input = contextInput()) {
  history.replaceState(null, '', '/?lang=' + language);
  const layer = Promise.withResolvers<unknown>();
  const story = Promise.withResolvers<unknown>();
  api.basemap.mockResolvedValue(null);
  api.layer.mockReturnValue(layer.promise);
  api.story.mockReturnValue(story.promise);
  const view = render(<MountedPublicShell extractUrl={null} />);
  const { container } = view;
  registerInventedArea();
  fireEvent.click(container.querySelector('[data-action="guided-story"]')!);
  const next = () =>
    container.querySelector<HTMLButtonElement>('[data-action="story-next"]')!;
  return {
    ...view,
    next,
    cards: () => container.querySelectorAll('[data-context-family]').length,
    layerArrives: () => act(async () => layer.resolve(layerAnswer(input))),
    storyArrives: (cards = [contextPayloads[0]]) =>
      act(async () =>
        story.resolve({
          input,
          cards,
          accountingPassed: true,
        }),
      ),
    chooseLayer: async (next: RegistryInput = input, value = 'land_prices') => {
      api.layer.mockResolvedValue(layerAnswer(next));
      await act(async () =>
        fireEvent.change(
          container.querySelector<HTMLSelectElement>('.layer-chooser select')!,
          { target: { value } },
        ),
      );
      expect(api.layer).toHaveBeenLastCalledWith(value);
    },
    ask: async () => {
      await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
      expect(getArea().presented?.showLayers).toBe(true);
      expect(next().disabled).toBe(false);
      await act(async () => fireEvent.click(next()));
    },
  };
}

for (const language of ['en', 'ar'] as const) {
  it.each([
    [
      'the first layer arrives before the area',
      ['layerArrives', 'ask', 'storyArrives'],
    ],
    [
      'the first layer arrives before the answer',
      ['ask', 'layerArrives', 'storyArrives'],
    ],
    [
      'the first layer arrives after the answer',
      ['ask', 'storyArrives', 'layerArrives'],
    ],
    [
      'another layer is chosen before the answer',
      ['layerArrives', 'ask', 'chooseLayer', 'storyArrives'],
    ],
    [
      'another layer is chosen after the answer',
      ['layerArrives', 'ask', 'storyArrives', 'chooseLayer'],
    ],
  ] as const)(`shows the cards when %s (${language})`, async (_when, steps) => {
    const page = open(language);
    for (const step of steps) await page[step]();
    expect(api.story).toHaveBeenCalledTimes(1);
    expect(page.cards()).toBe(1);
    expect(page.next().disabled).toBe(false);
    expect(getArea().presented?.showLayers).toBe(true);
  });

  it(`goes on without the old area when a new release answers (${language})`, async () => {
    const page = open(language);
    for (const step of ['layerArrives', 'ask', 'storyArrives'] as const)
      await page[step]();
    expect(page.cards()).toBe(1);
    await page.chooseLayer(nextRelease());
    expect(page.next()).not.toBeNull();
    expect(page.cards()).toBe(0);
    expect(page.next().disabled).toBe(true);
    expect(getArea().presented).toBeNull();
  });
}

const updated = 'The data was updated while this page was open.';

async function withStory() {
  const page = open('en');
  await page.layerArrives();
  await page.ask();
  await page.storyArrives();
  expect(page.cards()).toBe(1);
  return page;
}

function emptyLayer(input: RegistryInput) {
  const empty = { ...input, facts: [], lineages: [], sources: [] };
  return { ...layerAnswer(empty), status: 'NO_DATA' };
}

it.each([true, false])(
  'T2 checks an empty layer against the story (release row present %s)',
  async (releaseRow) => {
    const page = await withStory();
    const input = nextRelease();
    api.layer.mockResolvedValueOnce(
      emptyLayer(releaseRow ? input : { ...input, releases: [] }),
    );
    await page.chooseLayer();
    expect(page.cards()).toBe(0);
    expect(page.queryByText(updated)).not.toBeNull();
    expect(page.queryByText(text('en', 'draw.reason.noData'))).not.toBeNull();
  },
);

async function populationStory() {
  const input = contextInput();
  input.facts[2]!.qualifiers = { age_band: '20', sex: 'none' };
  const page = open('en', input);
  await page.layerArrives();
  await page.ask();
  await page.storyArrives([
    contextPayloads[0],
    { ...contextPayloads[2], sex: 'none' },
  ]);
  fireEvent.click(
    page.container.querySelector('[data-context-tab="population_age_sex"]')!,
  );
  return page;
}

async function chooseFemale(page: ReturnType<typeof open>) {
  await act(async () =>
    fireEvent.click(page.getByRole('button', { name: 'Female' })),
  );
}

it('T4 keeps only the newer population observation when a split replaces an older story and layer', async () => {
  const page = await populationStory();
  const input = nextRelease();
  const chosen = {
    ...(contextPayloads[2] as opening.PopulationCard),
    factId: factId(6),
  };
  input.facts[2]!.fact.fact_id = chosen.factId;
  vi.spyOn(opening, 'loadPopulationSplit').mockResolvedValue({
    input,
    cards: [chosen],
  });
  await expect(chooseFemale(page)).resolves.toBeUndefined();
  expect(
    page.container
      .querySelector(
        '[data-context-family="population_age_sex"] [data-fact-chip="value"]',
      )
      ?.getAttribute('data-fact-id'),
  ).toBe(chosen.factId);
  expect(
    page.container.querySelector('[data-context-family="night_lights"]'),
  ).toBeNull();
  expect(page.queryByRole('button', { name: 'Both sexes' })).toBeNull();
  expect(page.queryByText(updated)).not.toBeNull();
});

it('T4 explains a split refused for another release and shows no unverified observation', async () => {
  const page = await populationStory();
  vi.stubGlobal('fetch', async () =>
    Response.json({
      tool: 'population_age_sex',
      status: 'NO_DATA',
      release_id: 'INVENTED-next-release',
      facts: [],
    }),
  );
  await chooseFemale(page);
  expect(page.queryByText(updated)).not.toBeNull();
  expect(page.queryByText(text('en', 'story.unavailable'))).toBeNull();
  expect(page.cards()).toBe(0);
});

async function askAcrossSwitch() {
  const page = open('en');
  await page.layerArrives();
  api.story.mockImplementationOnce(async () =>
    opening.mergeInputs([contextInput(), nextRelease()]),
  );
  await page.ask();
  expect(page.queryByText(updated)).not.toBeNull();
  return page;
}

it('T5 explains two releases within one story', async () => {
  const page = await askAcrossSwitch();
  expect(page.queryByText(text('en', 'story.unavailable'))).toBeNull();
  expect(page.cards()).toBe(0);
});

it('T7 keeps the refusal, network failure and no-data messages for one release', async () => {
  const page = await withStory();
  expect(page.queryByText(updated)).toBeNull();
  api.story.mockRejectedValueOnce(new Error('story_refused'));
  await act(async () => fireEvent.click(page.next()));
  expect(page.queryByText(text('en', 'story.unavailable'))).not.toBeNull();
  expect(page.queryByText(updated)).toBeNull();
  api.layer.mockRejectedValueOnce(new TypeError('INVENTED-offline'));
  await page.chooseLayer();
  expect(page.queryByText(text('en', 'layers.unavailable'))).not.toBeNull();
  expect(page.queryByText(updated)).toBeNull();
  api.layer.mockResolvedValueOnce(emptyLayer(contextInput()));
  await page.chooseLayer(contextInput(), 'night_lights');
  expect(page.queryByText(text('en', 'draw.reason.noData'))).not.toBeNull();
  expect(page.queryByText(updated)).toBeNull();
});

it.each(['layer', 'reset'])(
  'T9 clears the notice on the next %s',
  async (action) => {
    const page = await withStory();
    await page.chooseLayer(nextRelease());
    expect(page.queryByText(updated)).not.toBeNull();
    if (action === 'reset')
      await act(async () =>
        fireEvent.click(
          page.container.querySelector('[data-control="reset"]')!,
        ),
      );
    else await page.chooseLayer(nextRelease(), 'night_lights');
    expect(page.queryByText(updated)).toBeNull();
    expect(page.queryByRole('button', { name: 'Reload page' })).toBeNull();
  },
);

it('T7 an empty answer with no identity does not establish a change', async () => {
  const page = await withStory();
  api.layer.mockResolvedValueOnce(emptyLayer(opening.mergeInputs([])));
  await page.chooseLayer();
  expect(page.cards()).toBe(1);
  expect(page.queryByText(text('en', 'draw.reason.noData'))).not.toBeNull();
  expect(page.queryByText(updated)).toBeNull();
});

it('T7 an omitted population release is a refusal', async () => {
  const page = await populationStory();
  vi.stubGlobal('fetch', async () =>
    Response.json({
      tool: 'population_age_sex',
      status: 'NO_DATA',
      facts: [],
    }),
  );
  await chooseFemale(page);
  expect(page.queryByText(text('en', 'story.unavailable'))).not.toBeNull();
  expect(page.queryByText(updated)).toBeNull();
});

it('T9 the next successful story clears the notice', async () => {
  const page = await askAcrossSwitch();
  await act(async () => fireEvent.click(page.next()));
  await page.storyArrives();
  expect(page.cards()).toBe(1);
  expect(page.queryByText(updated)).toBeNull();
});

it('T4 a late split cannot displace the empty layer that withdrew its story', async () => {
  const page = await populationStory();
  const pending =
    Promise.withResolvers<
      Awaited<ReturnType<typeof opening.loadPopulationSplit>>
    >();
  vi.spyOn(opening, 'loadPopulationSplit').mockReturnValueOnce(pending.promise);
  await chooseFemale(page);
  api.layer.mockResolvedValueOnce(emptyLayer(nextRelease()));
  await page.chooseLayer();
  await act(async () =>
    pending.resolve({
      input: contextInput(),
      cards: [contextPayloads[2] as opening.PopulationCard],
    }),
  );
  expect(page.queryByText(text('en', 'draw.reason.noData'))).not.toBeNull();
  expect(page.cards()).toBe(0);
  expect(page.queryByText(updated)).not.toBeNull();
});

it('T7 no notice for a story the visitor already left', async () => {
  const page = await withStory();
  await act(async () => submitPlaceArea('INVENTED-b', 'walk-a'));
  expect(page.cards()).toBe(0);
  await page.chooseLayer(nextRelease());
  expect(page.queryByText(updated)).toBeNull();
});

it('T1 withholds an inconsistent reply even if two releases reach the final merge', async () => {
  const page = open('en');
  await page.layerArrives();
  const input = contextInput();
  input.releases.push(nextRelease().releases[0]!);
  api.story.mockResolvedValueOnce({ input, cards: [contextPayloads[0]] });
  await expect(page.ask()).resolves.toBeUndefined();
  expect(getArea().filtered).toBeNull();
  expect(page.container.querySelector('.story-selection[open]')).not.toBeNull();
  expect(page.cards()).toBe(0);
  expect(page.queryByText(updated)).not.toBeNull();
  expect(page.queryByText(text('en', 'story.unavailable'))).toBeNull();
});

it('T1 withholds the previous area filter on the first render of a new story', async () => {
  const page = open('en');
  const story = Promise.withResolvers<unknown>();
  api.story.mockReturnValueOnce(story.promise);
  await page.layerArrives();
  await page.ask();
  expect(getArea().filtered).not.toBeNull();
  const renders = vi.spyOn(stage, 'Stage');
  await expect(
    Promise.resolve(
      act(async () =>
        story.resolve({ input: nextRelease(), cards: [contextPayloads[0]] }),
      ),
    ),
  ).resolves.toBeUndefined();
  expect(page.cards()).toBe(1);
  expect(renders).toHaveBeenCalled();
  for (const [props] of renders.mock.calls)
    expect(props.layerPayload).toBeNull();
  expect(page.queryByText(updated)).not.toBeNull();
});
