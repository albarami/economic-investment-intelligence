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
