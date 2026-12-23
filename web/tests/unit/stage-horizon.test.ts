// @vitest-environment jsdom
import { act, cleanup, fireEvent } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { text } from '../../src/i18n';
import { fixture, mountedStage } from './drawn-stage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('follows the map horizon at fixed time and detaches when the night fill leaves', async () => {
  const { change, handle, listeners, plate } = await mountedStage();
  const original = listeners.size;
  const bind = vi.spyOn(handle, 'bindView');
  await change(fixture('night_lights'));
  expect(plate()?.dataset.layer).toBe('night_lights');
  expect(plate()!.textContent).toContain(text('en', 'layers.night.caveat'));
  fireEvent.click(plate()!.querySelector('[data-action="show-as-table"]')!);
  expect(plate()!.querySelector('th')?.textContent).toBe(
    text('en', 'layers.feature.unnamed'),
  );
  expect(listeners.size).toBe(original + 1);
  vi.mocked(handle.centre).mockReturnValue({ longitude: 180, latitude: 0 });
  act(() => listeners.forEach((listener) => listener()));
  expect(plate()).toBeNull();
  await change({});
  expect(plate()?.dataset.layer).toBe('zone_electricity_growth');
  expect(listeners.size).toBe(original);
  expect(bind).toHaveBeenCalledTimes(1);
});
