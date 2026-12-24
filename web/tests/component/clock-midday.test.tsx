// @vitest-environment jsdom
/**
 * S3-T16, decision 0225: the page opens at midday and Reset returns to it;
 * the night layer, seen only while the sun is down, brings midnight while the
 * visitor has set no hour; an hour that the visitor set stays until Reset.
 * The clock moves light and sky only. Invented layers and facts only.
 */
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import type { ComponentProps } from 'react';
import { afterEach, expect, it, vi } from 'vitest';

import type { MapHandle } from '../../src/stage/map-boot';
import { Stage } from '../../src/stage/Stage';
import { resetArea } from '../../src/state/area-actions';
import { fakeMap, serve } from '../fixtures/building-stage';
import { fixture } from '../unit/drawn-stage';

type StageProps = ComponentProps<typeof Stage>;

const DAY = '2026-06-01';
/** 12:00 and 00:00 of the invented day in Qatar, as instants. */
const MIDDAY = Date.parse('2026-06-01T09:00:00Z');
const MIDNIGHT = Date.parse('2026-05-31T21:00:00Z');
const HOUR_MS = 60 * 60 * 1000;
const KEY = '.stage > .active-legend';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function clockStage(
  more: Partial<StageProps> = {},
  handle: Partial<MapHandle> = {},
) {
  const fetcher = serve(null);
  const map = fakeMap();
  Object.assign(map.handle, handle);
  const props: StageProps = {
    language: 'en',
    theme: 'dark',
    extractUrl: '/SYN-map.pmtiles',
    dayBasis: DAY,
    mapStarter: () => map.handle,
    compactControls: true,
    overlayFactory: () => ({ onAdd: vi.fn(), onRemove: vi.fn() }),
    ...more,
  };
  const view = render(<Stage {...props} />);
  const change = (update: Partial<StageProps>) =>
    act(async () => view.rerender(<Stage {...props} {...update} />));
  await change({});
  const { container } = view;
  const slider = container.querySelector<HTMLInputElement>(
    '[data-clock] input[type="range"]',
  )!;
  const input = view.getByRole('textbox', {
    name: 'Your inputs',
  }) as HTMLInputElement;
  const setClock = vi.mocked(map.handle.setClock!);
  return {
    container,
    change,
    handle: map.handle,
    slider,
    input,
    setClock,
    fetcher,
    lastClock: () => setClock.mock.lastCall?.[0],
    key: () => container.querySelector(KEY)?.getAttribute('data-layer'),
    scrub: (value: string) => fireEvent.change(slider, { target: { value } }),
    type: (value: string) => fireEvent.change(input, { target: { value } }),
  };
}

it('the page opens at midday: input, slider and the light of the map', async () => {
  const stage = await clockStage();
  expect(stage.setClock.mock.calls[0], 'first_clock').toEqual([MIDDAY]);
  expect(stage.lastClock(), 'clock_at_start').toBe(MIDDAY);
  expect(stage.slider.value, 'slider_at_start').toBe('0.5');
  expect(stage.input.value, 'input_at_start').toBe('0.5');
});

it('Reset returns to midday, input, slider and light together', async () => {
  const stage = await clockStage();
  stage.scrub('0.25');
  expect(stage.lastClock()).toBe(MIDNIGHT + 6 * HOUR_MS);
  expect(stage.input.value).toBe('0.25');
  act(() => resetArea());
  expect(stage.slider.value, 'slider_after_reset').toBe('0.5');
  expect(stage.input.value, 'input_after_reset').toBe('0.5');
  expect(stage.lastClock(), 'clock_after_reset').toBe(MIDDAY);
});

it('choosing Night-time radiance brings midnight with its key, month and acknowledgement; another layer or none brings midday back', async () => {
  const electricity = fixture('zone_electricity_growth');
  const night = fixture('night_lights');
  const before = JSON.stringify(night.layerPayload);
  const stage = await clockStage(electricity);
  expect(stage.key()).toBe('zone_electricity_growth');
  expect(stage.slider.value, 'midday_before_the_night_layer').toBe('0.5');
  await stage.change(night);
  expect(stage.slider.value, 'slider_with_the_night_layer').toBe('0');
  expect(stage.input.value).toBe('0');
  expect(stage.lastClock(), 'clock_with_the_night_layer').toBe(MIDNIGHT);
  expect(stage.key(), 'night_key').toBe('night_lights');
  const key = stage.container.querySelector(KEY)!;
  expect(key.textContent, 'night_month').toContain('March 2026');
  expect(
    stage.container.querySelector('[data-credit="night_lights"]')?.textContent,
    'night_acknowledgement',
  ).not.toBe('');
  expect(
    stage.container.querySelector('[data-credit="night_lights"]'),
  ).not.toBeNull();
  await stage.change(electricity);
  expect(stage.slider.value, 'slider_with_another_layer').toBe('0.5');
  expect(stage.lastClock(), 'clock_with_another_layer').toBe(MIDDAY);
  expect(stage.key()).toBe('zone_electricity_growth');
  await stage.change(night);
  expect(stage.lastClock()).toBe(MIDNIGHT);
  await stage.change({ layerPayload: null });
  expect(stage.slider.value, 'slider_with_no_layer').toBe('0.5');
  expect(stage.lastClock(), 'clock_with_no_layer').toBe(MIDDAY);
  expect(JSON.stringify(night.layerPayload), 'payload_unchanged').toBe(before);
});

it('a night layer that is listed and not shown leaves the clock at midday', async () => {
  const night = fixture('night_lights');
  const hidden = structuredClone(night.layerPayload);
  for (const layer of hidden.layers) layer.visible = false;
  expect(hidden.layers.map((layer) => layer.key)).toContain('night_lights');
  const stage = await clockStage({ ...night, layerPayload: hidden });
  expect(stage.slider.value, 'slider_with_a_hidden_night_layer').toBe('0.5');
  expect(stage.input.value, 'input_with_a_hidden_night_layer').toBe('0.5');
  expect(stage.lastClock(), 'clock_with_a_hidden_night_layer').toBe(MIDDAY);
});

it('an hour that the visitor set stays through every layer choice until Reset, and no request follows the clock', async () => {
  const electricity = fixture('zone_electricity_growth');
  const night = fixture('night_lights');
  const stage = await clockStage(electricity);
  // 21:36 in Qatar: the sun is down at the stand-in map's centre too.
  stage.scrub('0.9');
  const own = MIDNIGHT + 0.9 * 24 * HOUR_MS;
  expect(stage.lastClock()).toBe(own);
  const requests = stage.fetcher.mock.calls.length;
  await stage.change(night);
  expect(stage.slider.value, 'own_hour_with_the_night_layer').toBe('0.9');
  expect(stage.input.value).toBe('0.9');
  expect(stage.lastClock(), 'own_clock_with_the_night_layer').toBe(own);
  expect(stage.key(), 'night_key_at_own_hour').toBe('night_lights');
  await stage.change(electricity);
  expect(stage.slider.value, 'own_hour_with_another_layer').toBe('0.9');
  expect(stage.lastClock()).toBe(own);
  expect(stage.key()).toBe('zone_electricity_growth');
  await stage.change(night);
  act(() => resetArea());
  expect(stage.slider.value, 'reset_with_the_night_layer').toBe('0');
  expect(stage.lastClock()).toBe(MIDNIGHT);
  expect(stage.key(), 'night_key_after_reset').toBe('night_lights');
  await stage.change(electricity);
  expect(stage.slider.value, 'midday_after_reset').toBe('0.5');
  expect(stage.lastClock(), 'clock_after_reset').toBe(MIDDAY);
  expect(stage.fetcher.mock.calls.length, 'requests_with_the_clock').toBe(
    requests,
  );
});

it.each(['', 'bad', '2'])(
  'the text "%s" in the hour field is no hour of the visitor: the night layer still brings its picture and key',
  async (typed) => {
    const stage = await clockStage(fixture('zone_electricity_growth'));
    stage.type(typed);
    expect(stage.input.value, 'text_stays_in_the_field').toBe(typed);
    expect(stage.slider.value, 'slider_with_no_hour').toBe('0.5');
    expect(stage.lastClock(), 'clock_with_no_hour').toBe(MIDDAY);
    await stage.change(fixture('night_lights'));
    expect(stage.lastClock(), 'clock_with_the_night_layer').toBe(MIDNIGHT);
    expect(stage.key(), 'night_key').toBe('night_lights');
    expect(stage.slider.value).toBe('0');
    expect(stage.input.value, 'field_with_the_night_layer').toBe('0');
    stage.type(typed);
    act(() => resetArea());
    expect(stage.input.value, 'field_after_reset').toBe('0');
  },
);

it('a map made anew keeps the last hour of the visitor while the field holds no hour', async () => {
  const stage = await clockStage();
  stage.scrub('0.25');
  stage.type('');
  const drawn = stage.setClock.mock.calls.length;
  await stage.change({ theme: 'light' });
  expect(stage.setClock.mock.calls.length, 'new_map').toBeGreaterThan(drawn);
  expect(stage.lastClock(), 'clock_on_the_new_map').toBe(
    MIDNIGHT + 6 * HOUR_MS,
  );
  expect(stage.slider.value).toBe('0.25');
});

it('Reset while the map restarts gives the hour and the view back', async () => {
  const home = { center: [51, 25], zoom: 8, bearing: 0, pitch: 0 } as const;
  const away = { ...home, zoom: 15 };
  const restoreCamera = vi.fn();
  const stage = await clockStage(
    {},
    {
      cameraState: vi.fn().mockReturnValueOnce(home).mockReturnValue(away),
      restoreCamera,
    },
  );
  stage.scrub('0.25');
  let finish!: (handle: MapHandle) => void;
  await stage.change({
    theme: 'light',
    mapStarter: () =>
      new Promise((resolve) => {
        finish = resolve;
      }),
  });
  act(() => resetArea());
  expect(stage.slider.value, 'slider_after_reset').toBe('0.5');
  expect(stage.input.value, 'input_after_reset').toBe('0.5');
  await act(async () => finish(stage.handle));
  expect(stage.lastClock(), 'clock_on_the_new_map').toBe(MIDDAY);
  expect(restoreCamera, 'view_on_the_new_map').toHaveBeenLastCalledWith(home);
});
