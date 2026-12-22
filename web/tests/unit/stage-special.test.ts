// @vitest-environment jsdom
import { cleanup, fireEvent } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { text } from '../../src/i18n';
import { fcPayload, fcRegistry, FC_DISTRICT } from '../fixtures/fc-firms';
import { mountedStage } from './drawn-stage';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('distinguishes a district fill from points and reports only supplied coverage and breaks', async () => {
  const { change, container, plate } = await mountedStage();
  const registry = fcRegistry();
  const firms = fcPayload();
  const section = firms.fc_firms!;
  const layer = firms.layers[0]!;
  const withSection = (patch: Partial<typeof section>) =>
    change({
      registry,
      layerPayload: { ...firms, fc_firms: { ...section, ...patch } },
    });
  await withSection({ no_data: true });
  expect(plate()?.dataset.layer).toBe('fc_firms_per_tower');
  expect(plate()!.textContent).toContain(text('en', 'layers.fc.nodata'));
  expect(plate()!.textContent).toContain(text('en', 'layers.fc.district'));
  await withSection({});
  expect(plate()!.textContent).not.toContain(text('en', 'layers.fc.nodata'));
  await withSection({ coverage_note_keys: [] });
  expect(plate()!.textContent).not.toContain(text('en', 'layers.fc.zone'));

  await withSection({ breaks: [] });
  expect(plate()!.querySelector('[data-swatch]')).toBeNull();
  expect(
    plate()!.querySelector('[data-fact-id]')?.getAttribute('data-fact-id'),
  ).toBe(FC_DISTRICT);
  expect(plate()!.querySelector('table')).toBeNull();
  const toggle = plate()!.querySelector('[data-action="show-as-table"]')!;
  fireEvent.click(toggle);
  expect(plate()!.querySelector('table')?.textContent).toContain(
    'Invented North District',
  );
  fireEvent.click(toggle);
  expect(plate()!.querySelector('table')).toBeNull();

  // A point with valid source geometry and a ramp token is still a point.
  const point = layer.features[0]!;
  const points = [
    {
      ...point,
      position: undefined,
      geometry: { type: 'Point' as const, coordinates: point.position! },
    },
  ];
  await change({
    registry,
    layerPayload: { ...firms, layers: [{ ...layer, features: points }] },
  });
  expect(container.querySelector('[data-refusal]')).toBeNull();
  expect(plate()).toBeNull();
});
