// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import * as opening from '../../src/api/public-opening';
import {
  releaseAreaClient,
  resetArea,
  submitPlaceArea,
} from '../../src/state/area-actions';
import { registerInventedArea } from '../fixtures/mounted-story';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import * as layers from '../../src/api/public-layer';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { text } from '../../src/i18n';
import { completeInput, factId, registryFrom } from '../fixtures/facts';
import * as stage from '../../src/stage/Stage';
import { routeInput } from '../fixtures/public-route-registry';
import responses from '../fixtures/public-layer-responses.json';
import { layerSourceRow } from '../fixtures/layer-registry';
import { basePayload, plain } from '../fixtures/layers';

const venue = 'INVENTED-venue-a';
const tool = '/api/tools/venue_busyness';

function servePlaces(present: boolean, release?: string) {
  const payload = basePayload();
  const layer = payload.layers[0]!;
  layer.features[0]!.name_segments = [plain(venue)];
  const input = completeInput();
  const listing = input.facts[0]!;
  listing.metricKey = 'place_listing';
  listing.fact.geography = { kind: 'public', public_code: 'place:' + venue };
  const lineage = input.lineages[0]!;
  if (release) {
    input.releases[0]!.releaseId = release;
    lineage.releaseId = release;
    listing.fact.release_id = release;
  }
  lineage.tableName = 'pub_place';
  lineage.sourceIds = [layer.source_id];
  input.sources[0]!.sourceId = layer.source_id;
  payload.sources[0] = {
    ...layerSourceRow(input.sources[0]!),
    ...payload.sources[0]!,
  };
  const tables = [lineage.tableName, 'pub_night_lights'];
  if (present) tables.push('pub_venue_busyness');
  input.tables = tables.map((tableName) => ({
    releaseId: lineage.releaseId,
    tableName,
  }));
  return vi
    .spyOn(layers, 'loadPublicLayer')
    .mockImplementation(async (key) => ({
      status: 'ok',
      payload: key === 'public_places' ? payload : { layers: [], sources: [] },
      input,
      registry: registryFrom(input),
    }));
}

afterEach(() => {
  cleanup();
  resetArea();
  releaseAreaClient();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

for (const language of ['en', 'ar'] as const) {
  it.each([true, false])(`C37 table=%s (${language})`, async (present) => {
    servePlaces(present);
    const requests: string[] = [];
    vi.stubGlobal('fetch', async (path: string) => {
      requests.push(path);
      return new Response(null, { status: 404 });
    });
    history.replaceState(null, '', '/?lang=' + language);
    const view = render(<MountedPublicShell extractUrl={null} />);
    fireEvent.click(view.getByText(text(language, 'opening.guided')));
    const picker = view.getByLabelText(text(language, 'layers.select'));
    await act(async () =>
      fireEvent.change(picker, { target: { value: 'public_places' } }),
    );

    const root = view.container;
    const listing = root.querySelector('[data-feature="feat_place_aleph"]');
    expect(listing?.textContent).toBe(venue);
    const source = root.querySelector(
      'button[data-action="source-chain"][data-scope="layer"]',
    );
    expect(source?.getAttribute('data-layer')).toBe('public_places');
    const buttons = root.querySelectorAll('button[data-busyness-place]');
    const label = text(language, 'story.busyness');
    expect(requests).not.toContain(tool);
    expect(buttons).toHaveLength(present ? 1 : 0);
    if (present) {
      const button = buttons[0]!;
      expect(button.getAttribute('data-busyness-place')).toBe(venue);
      expect(button.textContent).toContain(label);
      expect(button.querySelector('.busyness-place')?.textContent).toBe(venue);
      await act(async () => fireEvent.click(button));
      expect(requests).toContain(tool);
    } else {
      expect(
        root.querySelector('[data-busyness-place], .busyness-place'),
      ).toBeNull();
      expect(root.textContent).not.toContain(label);
      expect(root.textContent).not.toContain('BestTime');
      for (const part of ['family', 'tab', 'deck'])
        expect(
          root.querySelector(`[data-context-${part}="venue_busyness"]`),
        ).toBeNull();
    }
  });
}

const updated = 'The data was updated while this page was open.';

async function openPlaces(lang: 'en' | 'ar', older = true) {
  const load = servePlaces(true, older ? 'INVENTED-earlier' : undefined);
  vi.stubGlobal('fetch', async () => new Response(null, { status: 404 }));
  history.replaceState(null, '', '/?lang=' + lang);
  const view = render(<MountedPublicShell extractUrl={null} />);
  registerInventedArea();
  const find = (selector: string) => view.container.querySelector(selector);
  const choose = async (value: string) => {
    await act(async () =>
      fireEvent.change(find('.layer-chooser select')!, { target: { value } }),
    );
  };
  await act(async () => fireEvent.click(find('[data-action="guided-story"]')!));
  await choose('public_places');
  expect(find('[data-feature="feat_place_aleph"]')?.textContent).toBe(venue);
  return { ...view, find, load, choose };
}

async function askForStory(page: Awaited<ReturnType<typeof openPlaces>>) {
  await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
  expect(page.find('[data-busyness-place]')).not.toBeNull();
  vi.spyOn(opening, 'runPublicStory').mockResolvedValue({
    input: contextInput(),
    cards: [contextPayloads[0]!],
    accountingPassed: true,
    chosenArea: 'fixture_area',
    rings: null,
  });
  await expect(
    press(page.find('[data-action="story-next"]')!),
  ).resolves.toBeUndefined();
}

it('T1 contains a same-release merge failure without reporting a change', async () => {
  // These two fixtures give the same fact ID to different observations.
  const page = await openPlaces('en', false);
  await askForStory(page);
  expect(page.find('.layer-chooser')).not.toBeNull();
  expect(page.find('[data-context-family]')).toBeNull();
  expect(page.queryByText(updated)).toBeNull();
  expect(page.queryByText(text('en', 'story.unavailable'))).not.toBeNull();
});

it.each([
  ['en', 'ltr', updated, 'Reload page'],
  [
    'ar',
    'rtl',
    'حُدِّثت البيانات بينما كانت الصفحة مفتوحة.',
    'إعادة تحميل الصفحة',
  ],
] as const)(
  'T1 T10 keeps a new story and withdraws the earlier layer (%s)',
  async (lang, dir, message, button) => {
    const renders = vi.spyOn(stage, 'Stage');
    const page = await openPlaces(lang);
    await askForStory(page);
    // Inspect every render, including the one before the area effect cleans up.
    const frames = renders.mock.calls.filter(([props]) => {
      const row = props.registry?.resolve(factId(0));
      return (
        row?.status === 'ready' &&
        row.binding.metricKey === 'night_lights_radiance'
      );
    });
    expect(frames.length).toBeGreaterThan(0);
    expect(frames.every(([props]) => props.layerPayload === null)).toBe(true);
    expect(
      page.find(
        '[data-context-family="night_lights"] [data-fact-chip="value"]',
      ),
    ).not.toBeNull();
    expect(
      page.find('[data-busyness-place], [data-layer="public_places"]'),
    ).toBeNull();
    expect(page.queryByText(text(lang, 'stage.layerLoading'))).toBeNull();
    expect(document.documentElement.dir).toBe(dir);
    expect(page.queryByText(message)?.getAttribute('role')).toBe('status');
    expect(page.queryAllByRole('button', { name: button })).toHaveLength(1);
  },
);

async function press(button: Element) {
  await act(async () => {
    fireEvent.click(button);
  });
}

async function venueCard(older: boolean) {
  const page = await openPlaces('en', older);
  const input = contextInput();
  input.facts = [input.facts[1]!];
  vi.spyOn(opening, 'loadBusyness').mockResolvedValue({
    input,
    cards: [contextPayloads[1]!],
  });
  await expect(
    press(page.find('[data-busyness-place]')!),
  ).resolves.toBeUndefined();
  expect(
    page.find(
      '[data-context-family="venue_busyness"] [data-fact-chip="value"]',
    ),
  ).not.toBeNull();
  return page;
}

it('T3 closes a venue card before drawing a layer of the next release', async () => {
  const page = await venueCard(false);
  expect(page.queryByText(updated)).toBeNull();
  const layer = structuredClone(responses.zone_electricity_growth);
  for (const fact of layer.facts) fact.release_id = 'INVENTED-next';
  const input = routeInput(
    layer as unknown as Parameters<typeof routeInput>[0],
  );
  page.load.mockResolvedValueOnce({
    input,
    registry: registryFrom(input),
    status: 'ok',
    payload: layer.payload,
  });
  await expect(page.choose('zone_electricity_growth')).resolves.toBeUndefined();
  expect(page.find('[data-part="public-layers"]')).not.toBeNull();
  expect(page.find('[data-context-family="venue_busyness"]')).toBeNull();
  expect(page.find('.layer-chooser select')).toHaveProperty(
    'value',
    'zone_electricity_growth',
  );
  expect(page.queryByText(updated)).not.toBeNull();
});

it('T4 keeps a new venue card without the old layer', async () => {
  const page = await venueCard(true);
  expect(
    page.find('[data-busyness-place], [data-layer="public_places"]'),
  ).toBeNull();
  expect(page.queryByText(updated)).not.toBeNull();
});

it('T4 retires the open source drawer with the old layer when the venue reply arrives', async () => {
  const page = await openPlaces('en');
  const reply =
    Promise.withResolvers<Awaited<ReturnType<typeof opening.loadBusyness>>>();
  vi.spyOn(opening, 'loadBusyness').mockReturnValueOnce(reply.promise);
  await press(page.find('[data-busyness-place]')!);
  await press(
    page.find('button[data-action="source-chain"][data-scope="layer"]')!,
  );
  expect(page.find('.drawer')).not.toBeNull();
  await expect(
    Promise.resolve(
      act(async () =>
        reply.resolve({
          input: contextInput(),
          cards: [contextPayloads[1]!],
        }),
      ),
    ),
  ).resolves.toBeUndefined();
  expect(page.find('.drawer')).toBeNull();
  expect(page.queryByRole('button', { name: 'Reload page' })).not.toBeNull();
});

it('T1 withholds the cards of a venue reply with conflicting releases', async () => {
  const page = await openPlaces('en', false);
  const input = contextInput();
  input.releases.push({ releaseId: 'INVENTED-next' });
  vi.spyOn(opening, 'loadBusyness').mockResolvedValue({
    input,
    cards: [contextPayloads[1]!],
  });
  await expect(
    press(page.find('[data-busyness-place]')!),
  ).resolves.toBeUndefined();
  expect(page.find('.story-selection[open]')).not.toBeNull();
  expect(page.find('[data-context-family="venue_busyness"]')).toBeNull();
  expect(page.find('[data-busyness-place]')).toBeNull();
  expect(page.queryByText(updated)).not.toBeNull();
});

it('T4 closes the old venue source on a new venue reply during a layer request', async () => {
  const page = await venueCard(false);
  const reply =
    Promise.withResolvers<Awaited<ReturnType<typeof opening.loadBusyness>>>();
  vi.mocked(opening.loadBusyness).mockReturnValueOnce(reply.promise);
  await press(page.find('[data-busyness-place]')!);
  const pending =
    Promise.withResolvers<Awaited<ReturnType<typeof layers.loadPublicLayer>>>();
  page.load.mockReturnValueOnce(pending.promise);
  await page.choose('zone_electricity_growth');
  const chip =
    '[data-context-family="venue_busyness"] [data-fact-chip="value"]';
  await press(page.find(chip)!);
  expect(page.find('.drawer')).not.toBeNull();

  const input = contextInput();
  const releaseId = 'INVENTED-next';
  for (const row of [...input.releases, ...input.tables, ...input.lineages])
    row.releaseId = releaseId;
  for (const { fact } of input.facts) fact.release_id = releaseId;
  const card = contextPayloads[1]!;
  if (card.state !== 'ready') throw new Error('expected venue observation');
  input.facts[1]!.fact.fact_id = factId(6);
  await act(async () =>
    reply.resolve({ input, cards: [{ ...card, factId: factId(6) }] }),
  );
  expect(page.find(chip)?.getAttribute('data-fact-id')).toBe(factId(6));
  expect(page.find('.drawer')).toBeNull();
  expect(page.queryByText(updated)).not.toBeNull();
});
