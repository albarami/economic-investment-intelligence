// @vitest-environment jsdom
import { act, cleanup } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { fixture, mountedStage } from './drawn-stage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('withholds the active legend during a pending mount', async () => {
  const { promise, resolve } = Promise.withResolvers<void>();
  const { caught, handle, plate, props } = await mountedStage('en', promise);
  expect(caught()).toBeNull();
  expect(props.overlayFactory).toHaveBeenCalled();
  expect(handle.mountOverlay).not.toHaveBeenCalled();
  expect(plate()).toBeNull();

  await act(async () => resolve());
  expect(caught()).toBeNull();
  expect(handle.mountOverlay).toHaveBeenCalled();
  expect(plate()?.dataset.layer).toBe('zone_electricity_growth');
});

it('binds the plate to a mounted, accepted fill and removes it on loss of that fill', async () => {
  const { change, container, handle, plate, props } = await mountedStage();
  expect(handle.mountOverlay).toHaveBeenCalled();
  expect(plate()?.dataset.layer).toBe('zone_electricity_growth');
  const layer = props.layerPayload!.layers[0]!;
  const refusal = () =>
    container.querySelector<HTMLElement>('[data-refusal]')?.dataset.refusal;

  for (const [reason, update] of Object.entries({
    quiet: { quiet: true },
    paused: { paused: true },
    absent: { extractUrl: null },
    empty: { layerPayload: null },
    missing: { registry: null },
    points: fixture('public_places'),
    transparent: fixture('property_prices'),
  })) {
    await change(update);
    expect(plate(), reason).toBeNull();
    if (reason === 'missing') expect(refusal()).toBe('registry_absent');
    await change({});
    expect(plate(), reason).not.toBeNull();
  }

  for (const [reason, patch] of Object.entries({
    hidden: { visible: false },
    refused: { class_breaks: undefined },
    outline: {
      features: layer.features.map((row, i) =>
        i === 0 ? { ...row, geometry_kind: 'outline' as const } : row,
      ),
    },
    unplaced: {
      features: layer.features.map((row) => ({ ...row, ring: undefined })),
    },
  })) {
    await change({
      layerPayload: {
        ...props.layerPayload!,
        layers: [{ ...layer, ...patch }],
      },
    });
    expect(plate(), reason).toBeNull();
    expect(refusal()).toBe(
      reason === 'refused' ? 'class_break_missing' : undefined,
    );
  }

  await change({
    overlayFactory: () => {
      throw new Error('fixture mount');
    },
  });
  expect(container.querySelector('.stage')?.getAttribute('data-state')).toBe(
    'error',
  );
  expect(plate()).toBeNull();
});
