// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import type { AnswerShell } from '../../src/shell/AnswerShell';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { createRegistry, type RegistryInput } from '../../src/facts/registry';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import type { LayerPayload } from '../../src/stage/layers/payload';
import permitFixture from '../fixtures/construction-pipeline.json';
import {
  dispatch,
  registerPort,
  releasePort,
  submitArea,
  resetArea,
  releaseAreaClient,
  submitPlaceArea,
  selectedAreaRequest,
} from '../../src/state/area-actions';
import { getArea } from '../../src/state/store';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import { plainPort } from '../fixtures/plain-port';
import { pressFeature } from '../fixtures/press';
import { text } from '../../src/i18n';
import { registerInventedArea } from '../fixtures/mounted-story';

const api = vi.hoisted(() => ({
  visible: vi.fn(),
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
vi.mock('../../src/shell/AnswerShell', () => ({
  AnswerShell: ({
    renderBrief,
    sourceLayers,
  }: React.ComponentProps<typeof AnswerShell>) => (
    <div>
      {api.visible(sourceLayers)}
      {renderBrief?.(
        () => undefined,
        () => undefined,
      )}
    </div>
  ),
}));
vi.mock('../../src/journeys/ResolvePicker', async () => ({
  ResolvePicker: (await import('../fixtures/mounted-story'))
    .InventedResolvePicker,
}));

afterEach(() => {
  cleanup();
  resetArea();
  releaseAreaClient();
  vi.resetAllMocks();
  history.replaceState(null, '', '/');
});

function setup(language: 'en' | 'ar') {
  history.replaceState(null, '', '/?lang=' + language);
  const input = contextInput();
  api.basemap.mockResolvedValue(null);
  api.layer.mockResolvedValue({
    input,
    registry: createRegistry(input),
    payload: { layers: [], sources: [] },
  });
  api.story.mockResolvedValue({
    input,
    cards: [contextPayloads[0]],
    accountingPassed: true,
  });
  registerInventedArea();
  return render(<MountedPublicShell extractUrl={null} />);
}

for (const language of ['en', 'ar'] as const) {
  it(`replaces the selected area without retaining the previous story cards (${language})`, async () => {
    const view = setup(language);
    await act(async () => undefined);
    fireEvent.click(
      view.container.querySelector('[data-action="guided-story"]')!,
    );
    await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
    await act(async () =>
      fireEvent.click(
        view.container.querySelector('[data-action="story-next"]')!,
      ),
    );
    expect(
      view.container.querySelector('[data-context-family]'),
    ).not.toBeNull();
    expect(api.story).toHaveBeenCalledTimes(1);
    await act(async () => submitPlaceArea('INVENTED-b', 'walk-a'));
    expect(view.container.querySelector('[data-context-family]')).toBeNull();
    expect(api.story).toHaveBeenCalledTimes(1);
    await act(async () =>
      fireEvent.click(
        view.container.querySelector('[data-action="story-next"]')!,
      ),
    );
    expect(
      view.container.querySelector('[data-context-family]'),
    ).not.toBeNull();
    expect(api.story.mock.calls[1]?.[2]).toEqual({
      place_key: 'INVENTED-b',
      mode: 'walk',
      cutoff: 5,
    });
  });

  // S3-T10: an area alone is enough; the story then runs with no activity.
  it(`runs the story once with no activity once an area is presented (${language})`, async () => {
    const view = setup(language);
    await act(async () => undefined);
    fireEvent.click(
      view.container.querySelector('[data-action="guided-story"]')!,
    );
    const answer = () =>
      view.container.querySelector<HTMLButtonElement>(
        '[data-action="story-next"]',
      )!;
    expect(answer().disabled).toBe(true);
    await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
    expect(answer().disabled).toBe(false);
    await act(async () => fireEvent.click(answer()));
    expect(api.story).toHaveBeenCalledExactlyOnceWith(null, language, {
      place_key: 'INVENTED-a',
      mode: 'walk',
      cutoff: 5,
    });
    expect(
      view.container.querySelector('[data-part="activity-selected"]'),
    ).toBeNull();
    expect(
      view.container.querySelector('[data-context-family]'),
    ).not.toBeNull();
  });

  it(`a refused night-lights chain is an alert with unavailable wording (${language})`, async () => {
    const view = setup(language);
    await act(async () => undefined);
    fireEvent.click(
      view.container.querySelector('[data-action="guided-story"]')!,
    );
    api.layer.mockRejectedValue(new Error('layer_refused'));
    await act(async () =>
      fireEvent.change(view.getByRole('combobox'), {
        target: { value: 'night_lights' },
      }),
    );
    expect(view.getByRole('alert').textContent).toBe(
      language === 'ar'
        ? 'طبقة الخريطة هذه غير متاحة.'
        : 'This map layer is unavailable.',
    );
    expect(view.queryByText(text(language, 'layers.fc.nodata'))).toBeNull();
  });

  it(`labels the layer picker and selected place, and scopes the boundary message (${language})`, async () => {
    const view = setup(language);
    await act(async () => undefined);
    fireEvent.click(
      view.container.querySelector('[data-action="guided-story"]')!,
    );
    expect(
      view.getByRole('combobox', {
        name: language === 'ar' ? 'طبقة الخريطة' : 'Map layer',
      }),
    ).toBeTruthy();
    fireEvent.click(view.getByRole('button', { name: 'INVENTED-place' }));
    expect(
      view.container.querySelector('[data-part="activity-selected"]'),
    ).toBeNull();
    expect(
      view.container.querySelector(
        '[data-part="place-selected"] .selection-caption',
      )?.textContent,
    ).toBe(language === 'ar' ? 'المكان' : 'Place');
    const boundaries = view.getByText(
      text(language, 'layers.boundaries.absent'),
    );
    expect(boundaries.closest('.story-selection')).not.toBeNull();
    expect(boundaries.classList.contains('story-caption')).toBe(true);
  });
}

/** The parts of the mounted page that the visitor's choice of an area moves. */
function parts({ container }: ReturnType<typeof setup>) {
  const find = (part: string) => container.querySelector<HTMLElement>(part);
  return {
    next: () => find('[data-action="story-next"]') as HTMLButtonElement,
    cards: () => find('[data-context-family]'),
    named: () => find('[data-part="place-selected"]'),
    preset: () => find('[data-place-preset="walk-a"]'),
    choosePlace: () =>
      act(async () =>
        fireEvent.click(find('[data-picker="place"] button[type="button"]')!),
      ),
    open: () =>
      act(async () => fireEvent.click(find('[data-action="guided-story"]')!)),
  };
}
const PLACE = { place_key: 'INVENTED-place', mode: 'walk', cutoff: 5 };

/** Closes a square with the chosen polygon tool and uses it. */
async function closeSquare() {
  for (const [x, y] of [
    [20, 20],
    [150, 20],
    [150, 150],
    [20, 20],
  ] as const)
    dispatch({ type: 'pointer', x, y, pointerType: 'mouse' });
  await submitArea();
}

for (const language of ['en', 'ar'] as const) {
  it.each(['named place', 'drawn area'])(
    `shows no activity before or after the answer for a %s (${language})`,
    async (selection) => {
      const view = setup(language);
      const page = parts(view);
      await page.open();
      if (selection === 'named place') {
        await page.choosePlace();
        await act(async () => fireEvent.click(page.preset()!));
        expect(page.named()).not.toBeNull();
        expect(selectedAreaRequest()).toEqual(PLACE);
      } else {
        const port = registerPort(plainPort(320, 320));
        await act(async () =>
          dispatch({ type: 'select-tool', tool: 'polygon' }),
        );
        await act(closeSquare);
        releasePort(port);
        expect(selectedAreaRequest()).toEqual({ shape_id: 'ab'.repeat(32) });
      }
      const expectAreaOnly = () => {
        const area = view.container.querySelector('[data-scene="area"]')!;
        expect(area.querySelector('[data-picker="activity"]')).toBeNull();
        expect(
          area.querySelector('[data-part="activity-selected"]'),
        ).toBeNull();
        expect(
          area.querySelector('.story-selection > summary')?.textContent,
        ).toBe(language === 'ar' ? 'المنطقة' : 'Area');
      };
      expectAreaOnly();
      await act(async () => fireEvent.click(page.next()));
      expect(page.cards()).not.toBeNull();
      expectAreaOnly();
    },
  );

  // Decision 0224 item 3: the visitor's own act takes the old area away.
  it(`another place takes the old area and its cards with it (${language})`, async () => {
    const page = parts(setup(language));
    await page.open();
    await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
    await act(async () => fireEvent.click(page.next()));
    expect(page.cards()).not.toBeNull();
    await page.choosePlace();
    expect(page.named()).not.toBeNull();
    expect(page.cards()).toBeNull();
    expect(page.next().disabled).toBe(true);
    expect(getArea().presented).toBeNull();
    await act(async () => fireEvent.click(page.preset()!));
    expect(selectedAreaRequest()).toEqual(PLACE);
    // The same place chosen once more is no other place.
    await page.choosePlace();
    expect(selectedAreaRequest()).toEqual(PLACE);
    expect(page.next().disabled).toBe(false);
  });

  it(`the story of the place before neither holds nor fails the next (${language})`, async () => {
    const view = setup(language);
    const page = parts(view);
    const late = Promise.withResolvers<unknown>();
    api.story.mockReturnValueOnce(late.promise);
    await page.open();
    await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
    await act(async () => fireEvent.click(page.next()));
    expect(page.next().disabled).toBe(true);
    await page.choosePlace();
    await act(async () => fireEvent.click(page.preset()!));
    expect(page.next().disabled).toBe(false);
    await act(async () => late.reject(new Error('INVENTED')));
    expect(view.queryByRole('alert')).toBeNull();
    expect(page.cards()).toBeNull();
    await act(async () => fireEvent.click(page.next()));
    expect(page.cards()).not.toBeNull();
    expect(api.story.mock.calls[1]?.[2]).toEqual(PLACE);
  });

  it(`a story that failed says so for its own area only (${language})`, async () => {
    const view = setup(language);
    const page = parts(view);
    api.story.mockRejectedValueOnce(new Error('INVENTED'));
    await page.open();
    await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
    await act(async () => fireEvent.click(page.next()));
    expect(view.getByRole('alert').textContent).toBe(
      text(language, 'story.unavailable'),
    );
    await page.choosePlace();
    await act(async () => fireEvent.click(page.preset()!));
    expect(selectedAreaRequest()).toEqual(PLACE);
    expect(view.queryByRole('alert')).toBeNull();
  });

  it(`another tool takes the area and Next away; a drawn area has no place name (${language})`, async () => {
    const page = parts(setup(language));
    const port = registerPort(plainPort(320, 320));
    await page.open();
    await page.choosePlace();
    await act(async () => fireEvent.click(page.preset()!));
    await act(async () => fireEvent.click(page.next()));
    expect(page.cards()).not.toBeNull();
    await act(async () => dispatch({ type: 'select-tool', tool: 'polygon' }));
    expect(getArea().presented).toBeNull();
    expect(page.cards()).toBeNull();
    expect(page.next().disabled).toBe(true);
    await act(closeSquare);
    expect(selectedAreaRequest()).toEqual({ shape_id: 'ab'.repeat(32) });
    expect(page.next().disabled).toBe(false);
    expect(page.named()).toBeNull();
    expect(page.preset()).toBeNull();
    // The same place chosen again after the drawing is another place.
    await page.choosePlace();
    expect(page.named()).not.toBeNull();
    expect(getArea().presented).toBeNull();
    releasePort(port);
  });
}

it('P9 drops an area estimate arriving after a layer change or reset', async () => {
  const view = setup('en');
  await act(async () => undefined);
  fireEvent.click(
    view.container.querySelector('[data-action="guided-story"]')!,
  );
  const select = async (value: string) =>
    act(async () =>
      fireEvent.change(view.getByRole('combobox'), { target: { value } }),
    );
  expect(view.queryByRole('option', { name: 'Building permits' })).toBeTruthy();
  const { payload, registry } = permitFixture as {
    payload: LayerPayload;
    registry: RegistryInput;
  };
  const layer = payload.layers[0]!;
  const official = layer.features[0]!;
  const published = {
    layers: [{ ...layer, features: [official] }],
    sources: payload.sources,
  };
  const facts = createRegistry(registry);
  api.visible.mockImplementation((value) =>
    value === published || value === payload ? (
      <PublicLayers
        payload={value}
        registry={facts}
        language="en"
        onOpenChain={() => undefined}
      />
    ) : null,
  );
  const port = registerPort(plainPort(320, 320));
  for (const action of ['switch', 'reset']) {
    await act(async () => resetArea());
    api.layer.mockResolvedValueOnce({
      input: contextInput(),
      payload: published,
    });
    await select('construction_pipeline');
    pressFeature(official.feature_id);
    expect(
      view.container
        .querySelector('[data-fact-chip="value"]')
        ?.getAttribute('data-fact-id'),
    ).toBe(official.fact_id);
    const late = Promise.withResolvers<unknown>();
    api.layer.mockReturnValueOnce(late.promise);
    await act(async () => {
      dispatch({ type: 'select-tool', tool: 'polygon' });
      await closeSquare();
    });
    expect(api.layer).toHaveBeenLastCalledWith('construction_pipeline', {
      area_id: 'INVENTED-area',
    });
    if (action === 'switch') await select('parcels');
    else
      fireEvent.click(
        view.container.querySelector('[data-action="story-reset"]')!,
      );
    await act(async () => undefined);
    const current = api.visible.mock.lastCall?.[0];
    if (action === 'reset') expect(current).toBeNull();
    else expect(current?.layers).toEqual([]);
    await act(async () =>
      late.resolve({
        input: contextInput(),
        payload,
      }),
    );
    expect(view.container.querySelector('[data-part="apportion"]')).toBeNull();
    expect(api.visible.mock.lastCall?.[0]).toBe(current);
  }
  releasePort(port);
});
