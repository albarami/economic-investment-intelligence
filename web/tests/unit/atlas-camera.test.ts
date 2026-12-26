// @vitest-environment jsdom
import { createElement } from 'react';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { direction, text, type Language } from '../../src/i18n';
import { Stage } from '../../src/stage/Stage';
import { fakeMap } from '../fixtures/building-stage';
import { operationalMeter } from '../fixtures/operational-meter';
import { mountedStage } from './drawn-stage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function opening(language: Language) {
  const view = await mountedStage(language);
  const camera = vi.fn();
  const state = { center: [1, 2], bearing: 45, zoom: 14, pitch: 30 };
  Object.assign(view.handle, {
    canFrameCountry: true,
    camera,
    cameraState: () => state,
  });
  await view.change({
    quiet: true,
    opening: {
      revision: 0,
      select: vi.fn(),
      selected: undefined,
      changed: false,
      loading: false,
      points: [],
      missing: [],
      registry: view.props.registry!,
    },
  });
  const button = (name: string) => {
    const control = view.queryByRole('button', { name, exact: true });
    expect(control, name).not.toBeNull();
    return control!;
  };
  return { ...view, button, camera, state };
}

for (const language of ['en', 'ar'] as const) {
  it(`offers All Qatar, north up, zoom and home on the ${language} map`, async () => {
    const { button, camera, state, listeners } = await opening(language);
    const compass = button(text(language, 'atlas.map.northUp'));
    const needle = compass.querySelector('svg')!;
    expect(needle.style.transform).toBe('rotate(-45deg)');
    state.bearing = -30;
    for (const listener of listeners) listener();
    expect(needle.style.transform).toBe('rotate(30deg)');
    fireEvent.click(compass);
    expect(camera).toHaveBeenCalledWith('northUp');
    fireEvent.click(button(text(language, 'atlas.map.country')));
    expect(camera).toHaveBeenCalledWith('country');
    for (const command of ['zoomIn', 'zoomOut', 'recentre'] as const) {
      fireEvent.click(button(text(language, `map.${command}`)));
      expect(camera).toHaveBeenLastCalledWith(command);
    }
  });

  it(`keeps geographic directions physical and returns focus on Escape in ${language}`, async () => {
    const { button, camera } = await opening(language);
    const pan = button(text(language, 'map.pan'));
    expect(pan.closest('.opening-camera')?.getAttribute('dir')).toBe(
      direction(language),
    );
    expect(pan.getAttribute('aria-expanded')).toBe('false');
    expect(document.querySelector('.map-directions')).toBeNull();
    fireEvent.click(pan);
    expect(pan.getAttribute('aria-expanded')).toBe('true');
    for (const command of ['north', 'west', 'east', 'south'] as const) {
      const arrow = button(text(language, `map.${command}`));
      expect(arrow.closest('[dir]')?.getAttribute('dir')).toBe('ltr');
      fireEvent.click(arrow);
      expect(camera).toHaveBeenLastCalledWith(command);
    }
    fireEvent.keyDown(button(text(language, 'map.east')), { key: 'Escape' });
    expect(pan.getAttribute('aria-expanded')).toBe('false');
    expect(document.querySelector('.map-directions')).toBeNull();
    expect(document.activeElement).toBe(pan);
    fireEvent.click(pan);
    fireEvent.blur(pan, { relatedTarget: button(text(language, 'map.east')) });
    expect(pan.getAttribute('aria-expanded')).toBe('true');
    fireEvent.blur(pan, {
      relatedTarget: button(text(language, 'map.zoomIn')),
    });
    expect(pan.getAttribute('aria-expanded')).toBe('false');
  });
}

it('omits the extent control if no archive extent was obtained', async () => {
  const view = await mountedStage();
  fireEvent.click(
    view.container.querySelector('.map-control-panel > summary')!,
  );
  expect(view.container.querySelector('[data-camera="country"]')).toBeNull();
  expect(view.container.querySelector('[data-camera="east"]')).not.toBeNull();
});

it('reports the missing asset and gives no working camera on an absent map', async () => {
  const view = await mountedStage();
  await view.change({ extractUrl: null });
  expect(view.container.querySelector('.stage-status')?.textContent).toBe(
    text('en', 'stage.error'),
  );
  expect(view.container.querySelector('[data-camera]:enabled')).toBeNull();
});

async function mapOptions(change?: 'satellite' | 'photoreal' | 'meter') {
  const offline = (name: string) => (name === change ? 'offline' : 'no_key');
  vi.stubGlobal('fetch', async () => ({
    ok: true,
    json: async () => ({
      open: { available: true, reason: null },
      satellite: { available: false, reason: offline('satellite') },
      photoreal: {
        available: false,
        reason: offline('photoreal'),
        meter: change === 'meter' ? operationalMeter : null,
      },
    }),
  }));
  const { handle } = fakeMap();
  const view = render(
    createElement(Stage, {
      compactControls: true,
      language: 'en',
      theme: 'light',
      extractUrl: '/SYN-map.pmtiles',
      mapStarter: () => handle,
    }),
  );
  await act(async () => {});
  fireEvent.click(
    view.container.querySelector('.map-control-panel > summary')!,
  );
  expect(view.container.querySelector('[data-clock]')).not.toBeNull();
  return view;
}

it('keeps clock controls but omits the switch when neither optional map has a key', async () => {
  const view = await mapOptions();
  expect(view.container.querySelector('.map-mode-switch')).toBeNull();
  expect(view.container.querySelector('.operational-meter')).toBeNull();
});

it.each(['satellite', 'photoreal'] as const)(
  'keeps the disabled reason when the %s mode is offline',
  async (mode) => {
    const view = await mapOptions(mode);
    expect(
      view.container.querySelector(`#map-reason-${mode}`)?.textContent,
    ).toBe(text('en', 'mapModes.offline'));
  },
);

it('never hides a returned spend meter even if neither mode has a key', async () => {
  const view = await mapOptions('meter');
  expect(
    view.container.querySelector('.operational-meter [role="status"]')
      ?.textContent,
  ).toBe(text('en', 'operational.warning'));
});
