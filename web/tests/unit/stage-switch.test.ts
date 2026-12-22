// @vitest-environment jsdom
import { createElement } from 'react';
import { act, cleanup } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { Stage } from '../../src/stage/Stage';
import { chooseUse, resetUseChoice } from '../../src/stage/layers/land-use';
import { fixture, mountedStage } from './drawn-stage';

afterEach(() => {
  cleanup();
  resetUseChoice();
  vi.unstubAllGlobals();
});

it('retires a changed binding before mount and forwards only live land snapshots', async () => {
  const { change, handle, plate, props, rerender } = await mountedStage();
  expect(plate()?.dataset.layer).toBe('zone_electricity_growth');
  // Change one identity at a time, before the asynchronous mount can run.
  const other = fixture('zone_electricity_growth');
  for (const update of [
    { layerPayload: other.layerPayload },
    { registry: other.registry },
  ]) {
    rerender(createElement(Stage, { ...props, ...update }));
    expect(plate()).toBeNull();
    await change({});
    expect(plate()?.dataset.layer).toBe('zone_electricity_growth');
  }
  await change({ compactControls: false });
  expect(plate()).toBeNull();

  const land = fixture('land_prices');
  const group = land.layerPayload.layers[0]!.class_breaks![1]!;
  const snapshot = {
    onAdd: vi.fn(),
    onRemove: vi.fn(),
    getPayloadLayers: () => [],
  };
  const overlayFactory = () => snapshot;
  const mount = vi.mocked(handle.mountOverlay);
  await change({ ...land, overlayFactory });
  mount.mockClear();
  act(() => chooseUse(group.group_key!));
  expect(mount).toHaveBeenCalledTimes(1);
  expect(mount).toHaveBeenCalledWith(snapshot);
  expect(
    plate()?.querySelector('[data-group]')?.getAttribute('data-group'),
  ).toBe(group.group_key);
  for (const next of [land, { overlayFactory }]) {
    await change(next);
    mount.mockClear();
    act(() => resetUseChoice());
    expect(mount).not.toHaveBeenCalled();
  }
});
