// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  within,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import * as opening from '../../src/api/public-opening';
import { sourceRow } from '../../src/api/release';
import * as layers from '../../src/api/public-layer';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { createRegistry } from '../../src/facts/registry';
import { text } from '../../src/i18n';
import * as areas from '../../src/state/area-actions';
import { factId } from '../fixtures/facts';
import { registerInventedArea } from '../fixtures/mounted-story';
import { chainFetch, firmsChain } from '../fixtures/opening-firms-chain';
import { contextInput } from '../fixtures/public-context';

vi.mock('../../src/journeys/ResolvePicker', async () => {
  const { InventedResolvePicker } = await import('../fixtures/mounted-story');
  return { ResolvePicker: InventedResolvePicker };
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  areas.resetArea();
  areas.releaseAreaClient();
});

/** Use the existing invented registry and its HTTP reader, with independent
 * entry, Fact and lineage values so each case can break just one link. */
function servePopulation() {
  const input = contextInput();
  const { fact, ...binding } = input.facts[2]!;
  const total = { ...fact, fact_id: factId(4) };
  const story: opening.StoryEvidence = {
    chosenArea: fact.geography.area_id!,
    accountingPassed: true,
    rings: null,
    input: {
      ...input,
      sources: input.sources.map(sourceRow),
      facts: [
        {
          ...binding,
          fact: total,
          qualifiers: { age_band: '20', sex: 'none' },
        },
      ],
    },
    cards: [
      {
        family: 'population_age_sex',
        state: 'ready',
        factId: total.fact_id,
        ageBand: '20',
        sex: 'none',
      },
    ],
  };
  const chain = firmsChain();
  chain.release.tables = input.tables;
  const entries = ['female', 'male'].map((sex, i) => ({
    fact_id: factId(i + 2),
    age_band: '20',
    sex,
  }));
  const facts = entries.map(({ fact_id }) => ({
    ...fact,
    fact_id,
    geography: { ...fact.geography },
  }));
  const body = {
    tool: 'population_age_sex',
    status: 'OK',
    release_id: fact.release_id,
    facts,
    payload: { entries },
  };
  const qualifiers = entries.map(({ age_band, sex }) => ({ age_band, sex }));
  chain.lineages = Object.fromEntries(
    entries.map(({ fact_id }, i) => [
      fact_id,
      {
        fact_id,
        release_id: fact.release_id,
        lineage: input.lineages[2],
        sources: input.sources,
        binding: { ...binding, qualifiers: qualifiers[i] },
      },
    ]),
  );
  const read = chainFetch(chain);
  const post = vi.fn(async () => Response.json(body));
  vi.stubGlobal('fetch', (path: string) =>
    path === '/api/tools/population_age_sex' ? post() : read(path),
  );
  return { story, body, entries, facts, qualifiers, post, chain };
}

type Fixture = ReturnType<typeof servePopulation>;
type Change = (fixture: Fixture) => void;
const refusals: Record<string, Change> = {
  tool: ({ body }) => (body.tool = 'night_lights'),
  release: ({ body }) => (body.release_id = 'INVENTED-other'),
  facts: ({ body }) => Object.assign(body, { facts: null }),
  status: ({ body }) => (body.status = 'NO_DATA'),
  entries: ({ body }) => Object.assign(body.payload, { entries: null }),
  duplicate_fact: ({ facts }) => facts.push(facts[0]!),
  fact: ({ entries }) => (entries[0]!.fact_id = factId(6)),
  duplicate: ({ entries }) => entries.push(entries[0]!),
  area: ({ facts }) => (facts[1]!.geography.area_id = 'INVENTED-other'),
  sex: ({ entries }) => (entries[1]!.sex = 'none'),
  band: ({ entries }) => (entries[1]!.age_band = 'INVENTED-band'),
  binding: ({ qualifiers }) => (qualifiers[1]!.age_band = 'INVENTED-band'),
  incomplete: ({ entries }) => entries.pop(),
};

function refuse(reason: string, change: Change) {
  const fixture = servePopulation();
  change(fixture);
  return expect(opening.loadPopulationSplit(fixture.story)).rejects.toThrow(
    new Error(reason),
  );
}

it.each(Object.entries(refusals))(
  'refuses a split with invalid %s',
  (key, change) => refuse('population_refused:' + key, change),
);

it('refuses HTTP failure even with an intact body', () =>
  refuse('story_refused', ({ post, body }) =>
    post.mockResolvedValue(Response.json(body, { status: 503 })),
  ));

it('refuses an absent chain', () =>
  refuse('chain_refused', ({ chain }) => delete chain.lineages[factId(3)]));

it('refuses an additional entry field', () =>
  refuse('chain_refused', ({ entries }) =>
    Object.assign(entries[0]!, { extra: true }),
  ));

it.each(['fact_id', 'age_band'])('refuses blank %s', (field) =>
  refuse('chain_refused', ({ entries }) =>
    Object.assign(entries[0]!, { [field]: ' ' }),
  ),
);

it('refuses a null entry', () =>
  refuse('chain_refused', ({ entries }) =>
    Object.assign(entries, { 0: null }),
  ));

it('refuses a total in the chain', () =>
  refuse(
    'population_refused:binding',
    ({ qualifiers }) => (qualifiers[1]!.sex = 'none'),
  ));

function missingInput({ body, entries, facts }: Fixture, all: boolean) {
  if (all) body.status = 'NO_DATA';
  facts.splice(0, all ? facts.length : 1);
  Object.assign(body.payload, {
    entries: [
      { status: 'NO_DATA', reason_key: 'missing_input' },
      ...(all ? [] : entries.slice(1)),
    ],
  });
}

it('refuses only the status changed to OK on an empty result', () =>
  refuse('population_refused:incomplete', (fixture) => {
    missingInput(fixture, true);
    fixture.body.status = 'OK';
  }));

it('binds both categories by ID in every entry and Fact order', async () => {
  for (const flipFacts of [true, false]) {
    for (const flipEntries of [true, false]) {
      const { story, entries, facts } = servePopulation();
      if (flipFacts) facts.reverse();
      if (flipEntries) entries.reverse();
      const { cards, input } = await opening.loadPopulationSplit(story);
      expect(cards.map((card) => [card.sex, card.factId])).toEqual(
        entries.map((entry) => [entry.sex, entry.fact_id]),
      );
      for (const id of [factId(2), factId(3), factId(4)])
        expect(createRegistry(input).resolve(id).status).toBe('ready');
    }
  }
});

async function mount(story: opening.StoryEvidence) {
  vi.spyOn(layers, 'loadPublicLayer').mockResolvedValue({
    payload: { layers: [], sources: [], gazetteer_points: [] },
    input: story.input,
    registry: createRegistry(story.input),
  });
  vi.spyOn(opening, 'runPublicStory').mockResolvedValue(story);
  registerInventedArea();
  const view = render(<MountedPublicShell extractUrl={null} />);
  // Let the initial layer register before submitting an area on it.
  await act(async () => undefined);
  const action = (name: string) =>
    view.container.querySelector(`[data-action="${name}"]`)!;
  const button = (name: string) =>
    view.getByRole('button', { name, exact: true });
  async function start() {
    fireEvent.click(action('guided-story'));
    fireEvent.click(button('INVENTED-activity'));
    await act(() => areas.submitPlaceArea('INVENTED-place', 'walk-a'));
    expect(action('story-next').hasAttribute('disabled')).toBe(false);
    await act(async () => {
      fireEvent.click(action('story-next'));
    });
  }
  await start();
  const deck = () =>
    view.container.querySelector<HTMLElement>(
      '[data-context-deck="population_age_sex"]',
    )!;
  const value = () =>
    deck()
      .querySelector('[data-fact-chip="value"]')
      ?.getAttribute('data-fact-id');
  expect(value()).toBe(factId(4));
  return { action, button, deck, start, value, rerender: view.rerender };
}

it.each(['area', 'band', 'total'])(
  'shows unavailable for a misbound %s, without a relabelled total',
  async (change) => {
    const { story, facts, qualifiers } = servePopulation();
    if (change === 'area') facts[0]!.geography.area_id = 'INVENTED-other';
    if (change === 'band') qualifiers[0]!.age_band = 'INVENTED-other';
    if (change === 'total') qualifiers[0]!.sex = 'none';
    const { button, deck, value } = await mount(story);
    fireEvent.click(button('Female'));
    const alert = await within(deck()).findByRole('alert');
    expect(alert.textContent).toBe(text('en', 'story.unavailable'));
    expect(value()).toBeUndefined();
    fireEvent.click(button('Both sexes'));
    expect(value()).toBe(factId(4));
    expect(within(deck()).queryByRole('alert')).toBeNull();
  },
);

it.each(['NO_DATA', 'missing category'])(
  'keeps %s separate from totals',
  async (gap) => {
    const fixture = servePopulation();
    missingInput(fixture, gap === 'NO_DATA');
    const { button, deck, value } = await mount(fixture.story);
    await act(async () => {
      fireEvent.click(button('Female'));
    });
    expect(deck().querySelector('[data-state="NO_DATA"]')?.textContent).toBe(
      'No figure is available for this selection.',
    );
    expect(value()).toBeUndefined();
  },
);

it.each(['Both sexes', 'Male', 'new story', 'new area', 'reset'])(
  'drops a reply after %s',
  async (change) => {
    const { story, post, body } = servePopulation();
    const held = Promise.withResolvers<Response>();
    post.mockReturnValueOnce(held.promise);
    const { action, button, deck, start, value } = await mount(story);
    fireEvent.click(button('Female'));
    expect(within(deck()).getByRole('status').textContent).toBe(
      text('en', 'story.loading'),
    );
    expect(value()).toBeUndefined();
    if (change === 'new area')
      await act(() => areas.submitPlaceArea('INVENTED-other', 'walk-a'));
    else if (change === 'reset') {
      fireEvent.click(action('story-reset'));
      await start();
    } else if (change === 'new story')
      await act(async () => {
        fireEvent.click(action('story-next'));
      });
    else
      await act(async () => {
        fireEvent.click(button(change));
      });
    await act(async () => held.resolve(Response.json(body)));
    if (change === 'new area') {
      expect(deck()).toBeNull();
      await act(async () => {
        fireEvent.click(action('story-next'));
      });
    }
    expect(value()).toBe(change === 'Male' ? factId(3) : factId(4));
    expect(
      button(change === 'Male' ? 'Male' : 'Both sexes').getAttribute(
        'aria-pressed',
      ),
    ).toBe('true');
  },
);

it('discards the result when the selection changes before the view updates', async () => {
  const { story, post, body } = servePopulation();
  const held = Promise.withResolvers<Response>();
  post.mockReturnValueOnce(held.promise);
  const { button, value, rerender } = await mount(story);
  fireEvent.click(button('Female'));
  const selection = vi
    .spyOn(areas, 'selectedAreaRequest')
    .mockReturnValueOnce(null);
  await act(async () => held.resolve(Response.json(body)));
  expect(selection).toHaveBeenCalled();
  // The render guard can also hide a stale story. Read again with the
  // original selection to prove the reply was never committed.
  selection.mockRestore();
  rerender(<MountedPublicShell extractUrl={null} />);
  expect(value()).toBeUndefined();
  fireEvent.click(button('Both sexes'));
  expect(value()).toBe(factId(4));
});

it('uses one split read until returning to totals and clears it on reset', async () => {
  const { story, post } = servePopulation();
  const { button, action, value, start } = await mount(story);
  await act(async () => {
    fireEvent.click(button('Male'));
  });
  expect(value()).toBe(factId(3));
  fireEvent.click(button('Female'));
  expect(value()).toBe(factId(2));
  expect(post).toHaveBeenCalledTimes(1);
  fireEvent.click(action('story-reset'));
  await start();
  expect(value()).toBe(factId(4));
  await act(async () => {
    fireEvent.click(button('Female'));
  });
  expect(post).toHaveBeenCalledTimes(2);
});
