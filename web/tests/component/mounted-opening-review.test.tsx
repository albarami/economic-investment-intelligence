// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import type { AnswerShell } from '../../src/shell/AnswerShell';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { createRegistry } from '../../src/facts/registry';
import {
  resetArea,
  releaseAreaClient,
  submitPlaceArea,
} from '../../src/state/area-actions';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import { text } from '../../src/i18n';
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
vi.mock('../../src/shell/AnswerShell', () => ({
  AnswerShell: ({ renderBrief }: React.ComponentProps<typeof AnswerShell>) => (
    <div>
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
