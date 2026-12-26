// @vitest-environment jsdom
// R1-TOPBAR: the bar's Reset clears a populated area, answer, guided step and
// drawer, and keeps language and theme (S3-T15). The shell is a double that
// keeps a drawer open beside the brief: in the real shell the open drawer
// makes the sheet inert, so this reaches the reset handler without clicking
// an inert control.
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import type { AnswerShell } from '../../src/shell/AnswerShell';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { createRegistry } from '../../src/facts/registry';
import {
  registerPort,
  releaseAreaClient,
  releasePort,
  resetArea,
  selectedAreaRequest,
  submitPlaceArea,
} from '../../src/state/area-actions';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import { registerInventedArea } from '../fixtures/mounted-story';
import { plainPort } from '../fixtures/plain-port';

const api = vi.hoisted(() => ({ layer: vi.fn(), story: vi.fn() }));
vi.mock('../../src/api/release', () => ({ loadBasemapUrl: async () => null }));
vi.mock('../../src/api/public-layer', async (original) => ({
  ...(await original<typeof import('../../src/api/public-layer')>()),
  loadPublicLayer: api.layer,
}));
vi.mock('../../src/api/public-opening', async (original) => ({
  ...(await original<typeof import('../../src/api/public-opening')>()),
  runPublicStory: api.story,
}));
vi.mock('../../src/journeys/ResolvePicker', async () => ({
  ResolvePicker: (await import('../fixtures/mounted-story'))
    .InventedResolvePicker,
}));
vi.mock('../../src/shell/AnswerShell', async () => {
  const { useState } = await import('react');
  return {
    AnswerShell: ({
      renderBrief,
      language,
      theme,
    }: React.ComponentProps<typeof AnswerShell>) => {
      const [drawer, setDrawer] = useState<string | null>(null);
      document.documentElement.lang = language;
      document.documentElement.dataset.theme = theme;
      return (
        <div>
          {renderBrief?.(setDrawer, () => setDrawer(null))}
          {drawer ? <div role="dialog" data-drawer-fact={drawer} /> : null}
        </div>
      );
    },
  };
});

let port = 0;
afterEach(() => {
  cleanup();
  resetArea();
  releasePort(port);
  releaseAreaClient();
  vi.resetAllMocks();
  history.replaceState(null, '', '/');
  delete document.documentElement.dataset.theme;
});

for (const language of ['en', 'ar'] as const)
  it(`Reset clears a populated area, answer, guided step and drawer, keeping language and theme (${language})`, async () => {
    history.replaceState(null, '', `/?lang=${language}&theme=light`);
    const input = contextInput();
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
    const recentre = vi.fn();
    port = registerPort({ ...plainPort(320, 320), recentre });
    const view = render(<MountedPublicShell extractUrl={null} />);
    const find = (selector: string) =>
      view.container.querySelector<HTMLElement>(selector);
    await act(async () => undefined);
    fireEvent.click(find('[data-action="guided-story"]')!);
    await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
    await act(async () =>
      fireEvent.change(find('.layer-chooser select')!, {
        target: { value: 'parcels' },
      }),
    );
    await act(async () => fireEvent.click(find('[data-action="story-next"]')!));
    fireEvent.click(find('[data-part="guided"] button:last-child')!);
    fireEvent.click(find('button[data-fact-chip]')!);
    // Populated: area, answer, guided step, layer and drawer.
    expect(selectedAreaRequest()).not.toBeNull();
    expect(find('[data-context-family]')).not.toBeNull();
    expect(find('[data-part="guided"]')!.getAttribute('data-guided-step')).toBe(
      'area',
    );
    expect(find('.layer-chooser select')).toHaveProperty('value', 'parcels');
    expect(find('[role="dialog"]')).not.toBeNull();
    expect(recentre).not.toHaveBeenCalled();

    await act(async () => fireEvent.click(find('[data-control="reset"]')!));
    expect(recentre).toHaveBeenCalledTimes(1);
    expect(find('[role="dialog"]')).toBeNull();
    expect(find('[data-scene="opening"]')).not.toBeNull();
    expect(find('[data-scene="area"]')).toBeNull();
    expect(find('[data-part="guided"]')).toBeNull();
    expect(find('[data-context-family]')).toBeNull();
    expect(selectedAreaRequest()).toBeNull();
    expect(document.documentElement.lang).toBe(language);
    expect(document.documentElement.dataset.theme).toBe('light');
    // The question entry after Reset carries no leftover guided step.
    const example = find('[data-question="electricity_growth"]');
    expect(example).not.toBeNull();
    fireEvent.click(example!);
    expect(find('[data-scene="area"]')).not.toBeNull();
    expect(find('[data-part="guided"]')).toBeNull();
    fireEvent.click(find('[data-control="reset"]')!);
    // The next start opens on the first step, the default layer and no answer.
    fireEvent.click(find('[data-action="guided-story"]')!);
    expect(find('[data-part="guided"]')!.getAttribute('data-guided-step')).toBe(
      'place',
    );
    expect(find('.layer-chooser select')).toHaveProperty(
      'value',
      'zone_electricity_growth',
    );
    expect(find('[data-context-family]')).toBeNull();
    expect(find('[data-part="activity-selected"]')).toBeNull();
  });
