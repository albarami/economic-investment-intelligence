// @vitest-environment jsdom
import { cleanup, fireEvent } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';

import { text } from '../../src/i18n';
import { resetUseChoice } from '../../src/stage/layers/land-use';
import { fcPayload, fcRegistry } from '../fixtures/fc-firms';
import { fixture, mountedStage } from './drawn-stage';

afterEach(() => {
  cleanup();
  resetUseChoice();
  vi.unstubAllGlobals();
});

it('follows the active land group, the district fill and the night clock in both languages', async () => {
  for (const language of ['en', 'ar'] as const) {
    const { change, container, plate, unmount } = await mountedStage(language);
    const land = fixture('land_prices');
    await change(land);
    expect(plate()?.dataset.layer).toBe('land_prices');
    expect(plate()?.textContent).toContain(text(language, 'layers.guide.name'));
    const groups = land.layerPayload.layers[0]!.class_breaks!;
    for (const group of groups) {
      fireEvent.click(
        container.querySelector(`[data-use="${group.group_key}"]`)!,
      );
      const scale = plate()!.querySelector('[data-part="class-legend"]')!;
      expect(scale.getAttribute('data-group')).toBe(group.group_key);
      expect(
        scale.querySelector('[data-fact-id]')?.getAttribute('data-fact-id'),
      ).toBe(group.breaks[0]!.fact_id);
    }
    const firms = fcPayload();
    await change({ layerPayload: firms, registry: fcRegistry() });
    expect(plate()?.textContent).toContain(text(language, 'layers.fc.name'));
    expect(plate()?.textContent).toContain(text(language, 'layers.fc.zone'));
    expect(plate()?.querySelectorAll('[data-swatch]')).toHaveLength(
      firms.fc_firms!.breaks.length,
    );
    const night = fixture('night_lights');
    await change(night);
    expect(plate()?.textContent).toContain(
      text(language, 'layers.name.night_lights'),
    );
    expect(plate()?.textContent).toContain(text(language, 'direction.higher'));
    expect(
      plate()
        ?.querySelector('[data-kind="calendar_month"]')
        ?.getAttribute('data-record'),
    ).toBe(night.layerPayload.night!.month);
    const clock = container.querySelector('input[type="range"]')!;
    fireEvent.change(clock, { target: { value: '0.5' } });
    expect(plate()).toBeNull();
    fireEvent.change(clock, { target: { value: '0' } });
    expect(plate()?.dataset.layer).toBe('night_lights');
    unmount();
    resetUseChoice();
  }
});

it('shows the sentence on the real stage when a classed group has one class', async () => {
  for (const language of ['en', 'ar'] as const) {
    const { change, plate, unmount } = await mountedStage(language);
    const hero = fixture('zone_electricity_growth');
    const layer = hero.layerPayload.layers[0]!;
    layer.features = layer.features.slice(0, 1);
    layer.class_breaks = [
      { group_key: null, breaks: layer.class_breaks![0]!.breaks.slice(0, 1) },
    ];
    await change(hero);
    expect(plate()?.dataset.layer).toBe('zone_electricity_growth');
    const bands = [...plate()!.querySelectorAll('li[data-class]')];
    expect(bands).toHaveLength(1);
    expect(bands[0]!.textContent).toContain(
      text(language, 'stage.scale.single'),
    );
    expect(bands[0]!.textContent).not.toContain(
      text(language, 'layers.night.class.band_low'),
    );
    expect(bands[0]!.querySelector('[data-swatch="band_low"]')).not.toBeNull();
    expect(bands[0]!.querySelector('[data-fact-id]')).not.toBeNull();
    unmount();
  }
});

it('keeps the class word of the firms per tower layer when it has one break', async () => {
  for (const language of ['en', 'ar'] as const) {
    const { change, container, plate, unmount } = await mountedStage(language);
    const firms = fcPayload();
    for (const feature of firms.layers[0]!.features)
      feature.class_id = 'band_low';
    firms.fc_firms = {
      ...firms.fc_firms!,
      breaks: firms.fc_firms!.breaks.slice(0, 1),
    };
    await change({ layerPayload: firms, registry: fcRegistry() });
    expect(plate()?.dataset.layer).toBe('fc_firms_per_tower');
    const bands = [...plate()!.querySelectorAll('li[data-class]')];
    expect(bands).toHaveLength(1);
    expect(bands[0]!.textContent).toContain(
      text(language, 'layers.night.class.band_low'),
    );
    const word = text(language, 'layers.night.class.band_low');
    for (const legend of container.querySelectorAll(
      '[data-part="fc-firms-legend"]',
    ))
      expect(legend.querySelector('li[data-class]')?.textContent).toContain(
        word,
      );
    expect(container.textContent).not.toContain(
      text(language, 'stage.scale.single'),
    );
    unmount();
  }
});
