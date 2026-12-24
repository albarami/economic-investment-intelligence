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
} from '../../src/state/area-actions';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import { plainPort } from '../fixtures/plain-port';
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
    fireEvent.click(view.getByRole('button', { name: 'INVENTED-activity' }));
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

  it(`labels the layer picker, selected activity and place, and scopes the boundary message (${language})`, async () => {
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
    fireEvent.click(view.getByRole('button', { name: 'INVENTED-activity' }));
    fireEvent.click(view.getByRole('button', { name: 'INVENTED-place' }));
    expect(
      view.container.querySelector(
        '[data-part="activity-selected"] .selection-caption',
      )?.textContent,
    ).toBe(language === 'ar' ? 'النشاط' : 'Activity');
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
    fireEvent.click(view.container.querySelector('[data-feature]')!);
    expect(
      view.container
        .querySelector('[data-fact-chip="value"]')
        ?.getAttribute('data-fact-id'),
    ).toBe(official.fact_id);
    const late = Promise.withResolvers<unknown>();
    api.layer.mockReturnValueOnce(late.promise);
    await act(async () => {
      dispatch({ type: 'select-tool', tool: 'polygon' });
      for (const [x, y] of [
        [20, 20],
        [150, 20],
        [150, 150],
        [20, 20],
      ] as const)
        dispatch({ type: 'pointer', x, y, pointerType: 'mouse' });
      await submitArea();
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
