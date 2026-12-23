// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import * as layers from '../../src/api/public-layer';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { text } from '../../src/i18n';
import { completeInput, registryFrom } from '../fixtures/facts';
import { layerSourceRow } from '../fixtures/layer-registry';
import { basePayload, plain } from '../fixtures/layers';

const venue = 'INVENTED-venue-a';
const tool = '/api/tools/venue_busyness';

function servePlaces(present: boolean) {
  const payload = basePayload();
  const layer = payload.layers[0]!;
  layer.features[0]!.name_segments = [plain(venue)];
  const input = completeInput();
  const listing = input.facts[0]!;
  listing.metricKey = 'place_listing';
  listing.fact.geography = { kind: 'public', public_code: 'place:' + venue };
  const lineage = input.lineages[0]!;
  lineage.tableName = 'pub_place';
  lineage.sourceIds = [layer.source_id];
  input.sources[0]!.sourceId = layer.source_id;
  payload.sources[0] = {
    ...layerSourceRow(input.sources[0]!),
    ...payload.sources[0]!,
  };
  const tables = [lineage.tableName, 'pub_night_lights'];
  if (present) tables.push('pub_venue_busyness');
  input.tables = tables.map((tableName) => ({
    releaseId: lineage.releaseId,
    tableName,
  }));
  vi.spyOn(layers, 'loadPublicLayer').mockImplementation(async (key) => ({
    payload: key === 'public_places' ? payload : { layers: [], sources: [] },
    input,
    registry: registryFrom(input),
  }));
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

for (const language of ['en', 'ar'] as const) {
  it.each([true, false])(`C37 table=%s (${language})`, async (present) => {
    servePlaces(present);
    const requests: string[] = [];
    vi.stubGlobal('fetch', async (path: string) => {
      requests.push(path);
      return new Response(null, { status: 404 });
    });
    history.replaceState(null, '', '/?lang=' + language);
    const view = render(<MountedPublicShell extractUrl={null} />);
    fireEvent.click(view.getByText(text(language, 'opening.guided')));
    const picker = view.getByLabelText(text(language, 'layers.select'));
    await act(async () =>
      fireEvent.change(picker, { target: { value: 'public_places' } }),
    );

    const root = view.container;
    const listing = root.querySelector('[data-feature="feat_place_aleph"]');
    expect(listing?.textContent).toBe(venue);
    const source = root.querySelector(
      'button[data-action="source-chain"][data-scope="layer"]',
    );
    expect(source?.getAttribute('data-layer')).toBe('public_places');
    const buttons = root.querySelectorAll('button[data-busyness-place]');
    const label = text(language, 'story.busyness');
    expect(requests).not.toContain(tool);
    expect(buttons).toHaveLength(present ? 1 : 0);
    if (present) {
      const button = buttons[0]!;
      expect(button.getAttribute('data-busyness-place')).toBe(venue);
      expect(button.textContent).toContain(label);
      expect(button.querySelector('.busyness-place')?.textContent).toBe(venue);
      await act(async () => fireEvent.click(button));
      expect(requests).toContain(tool);
    } else {
      expect(
        root.querySelector('[data-busyness-place], .busyness-place'),
      ).toBeNull();
      expect(root.textContent).not.toContain(label);
      expect(root.textContent).not.toContain('BestTime');
      for (const part of ['family', 'tab', 'deck'])
        expect(
          root.querySelector(`[data-context-${part}="venue_busyness"]`),
        ).toBeNull();
    }
  });
}
