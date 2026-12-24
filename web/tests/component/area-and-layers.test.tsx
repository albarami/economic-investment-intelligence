// @vitest-environment jsdom
// A chosen area belongs to the visitor: it and its cards stay when the first map
// layer arrives late and when the visitor chooses another layer. Only a layer of
// another release, after a new one went live, takes them away.
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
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
import { contextInput, contextPayloads } from '../fixtures/public-context';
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
  };
}

const layerAnswer = (input: RegistryInput) => ({
  input,
  registry: createRegistry(input),
  status: 'OK',
  payload: EMPTY,
});

/** Mounts the whole page with a first layer and a story answer held back. */
function open(language: 'en' | 'ar') {
  history.replaceState(null, '', '/?lang=' + language);
  const input = contextInput();
  const layer = Promise.withResolvers<unknown>();
  const story = Promise.withResolvers<unknown>();
  api.basemap.mockResolvedValue(null);
  api.layer.mockReturnValue(layer.promise);
  api.story.mockReturnValue(story.promise);
  const { container } = render(<MountedPublicShell extractUrl={null} />);
  registerInventedArea();
  fireEvent.click(container.querySelector('[data-action="guided-story"]')!);
  const next = () =>
    container.querySelector<HTMLButtonElement>('[data-action="story-next"]')!;
  return {
    next,
    cards: () => container.querySelectorAll('[data-context-family]').length,
    layerArrives: () => act(async () => layer.resolve(layerAnswer(input))),
    storyArrives: () =>
      act(async () =>
        story.resolve({
          input,
          cards: [contextPayloads[0]],
          accountingPassed: true,
        }),
      ),
    chooseLayer: async (next: RegistryInput = input) => {
      api.layer.mockResolvedValue(layerAnswer(next));
      await act(async () =>
        fireEvent.change(
          container.querySelector<HTMLSelectElement>('.layer-chooser select')!,
          { target: { value: 'land_prices' } },
        ),
      );
      expect(api.layer).toHaveBeenLastCalledWith('land_prices');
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
