// @vitest-environment jsdom
import { cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { text, type Language } from '../../src/i18n';
import { releaseAreaClient, resetArea } from '../../src/state/area-actions';

const subjects = [
  ['public_places', 'commercial_points', 'landmarks', 'address_points'],
  ['parcels', 'zoning', 'land_prices', 'property_prices'],
  ['health_centres', 'rail_plan', 'construction_pipeline', 'fdi_projects'],
  ['zone_electricity_growth', 'night_lights'],
] as const;

afterEach(() => {
  cleanup();
  resetArea();
  releaseAreaClient();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

function open(language: Language) {
  history.replaceState(null, '', '/?lang=' + language);
  vi.stubGlobal('innerWidth', 1920);
  vi.stubGlobal('innerHeight', 1080);
  const request = vi.fn(() => Promise.withResolvers<Response>().promise);
  vi.stubGlobal('fetch', request);
  const { container } = render(<MountedPublicShell extractUrl={null} />);
  return { container, request };
}

describe.each(['en', 'ar'] as const)('atlas layers in %s', (language) => {
  it('groups the visible map choices by subject in the area view', () => {
    const { container } = open(language);
    fireEvent.click(container.querySelector('[data-action="guided-story"]')!);
    const groups = container.querySelectorAll('.layer-chooser select optgroup');
    expect(
      [...groups].map((group) =>
        [
          ...group.querySelectorAll<HTMLOptionElement>('option:not([hidden])'),
        ].map((o) => o.value),
      ),
    ).toEqual(subjects);
  });

  it('opens the same subjects and selects their layers without typing', () => {
    const { container, request } = open(language);
    const openIndex = container.querySelector('[data-action="atlas-layers"]');
    expect(openIndex).not.toBeNull();
    fireEvent.click(openIndex!);
    const index = container.querySelector('.atlas-layers');
    const entries = [...index!.querySelectorAll('button[data-open-layer]')];
    expect(entries.map((entry) => entry.textContent)).toEqual(
      subjects.flat().map((key) => text(language, `layers.name.${key}`)),
    );
    const headings = [...index!.querySelectorAll('.atlas-layer-index h3')];
    expect(headings).toHaveLength(subjects.length);
    request.mockClear();
    fireEvent.click(entries[subjects.flat().indexOf('rail_plan')]!);
    const select = container.querySelector('.layer-chooser select');
    expect(select).toHaveProperty('value', 'rail_plan');
    expect(
      container.querySelector('.story-selection')?.hasAttribute('open'),
    ).toBe(false);
    expect(
      container.querySelector('details.layer-chooser summary')?.textContent,
    ).toBe(text(language, 'layers.name.rail_plan'));
    expect(request).toHaveBeenCalledWith(
      '/api/layers/rail_plan',
      expect.anything(),
    );
    expect(
      [...select!.querySelectorAll('optgroup')].map((g) => g.label),
    ).toEqual(headings.map((heading) => heading.textContent));
  });
});
