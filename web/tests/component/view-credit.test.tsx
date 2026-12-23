// @vitest-environment jsdom
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { AddressCameraContext } from '../../src/controls/AddressSearch';
import { AreaSummary } from '../../src/controls/AreaSummary';
import { text, type Language } from '../../src/i18n';
import { ResolvePicker } from '../../src/journeys/ResolvePicker';
import { clearArea, replaceArea } from '../../src/state/store';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  clearArea();
});

const gazetteer = {
  sourceId: 'gis_landmarks',
  kind: 'public_dataset',
  inputClass: 'public',
  publisher: 'INVENTED gazetteer publisher',
  datasetOrPage: 'INVENTED gazetteer dataset',
  licenceOrTerms: 'INVENTED-licence',
  licenceBasis: 'portal_terms',
  termsWords: 'INVENTED gazetteer terms',
  termsReadOn: '2025-03-11',
  retrievalDate: '2026-01-02',
  sha256: 'ab'.repeat(32),
};

const roads = {
  ...gazetteer,
  sourceId: 'roads_osm',
  publisher: 'INVENTED roads publisher',
  datasetOrPage: 'INVENTED roads dataset',
  licenceBasis: 'dataset',
  termsWords: 'INVENTED roads terms',
  termsReadOn: '2024-08-19',
};

const languages = ['en', 'ar'] as const;

it.each(languages)(
  'shows the picker publisher and opens the four credit fields (%s)',
  async (lang: Language) => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json({
          tool: 'resolve',
          status: 'OK',
          call_id: 'SYN-call',
          engine: 'embedded',
          release_id: 'SYN-release',
          blocks: [],
          facts: [],
          caveat_keys: [],
          payload: {
            candidates: [
              {
                kind: 'place',
                key: 'INVENTED-landmark-a',
                label_en: 'INVENTED-Garden',
                label_ar: 'حديقة مخترعة',
                source: 'gazetteer',
                match: 'exact',
                source_id: 'gis_landmarks',
              },
            ],
            sources: [gazetteer],
          },
        }),
      ),
    );
    const { container } = render(
      <AddressCameraContext.Provider value={{ flyTo: vi.fn() }}>
        <ResolvePicker kind="place" language={lang} onSelect={vi.fn()} />
      </AddressCameraContext.Provider>,
    );
    const form = container.querySelector('[data-picker="place"] form')!;
    fireEvent.change(form.querySelector('input')!, {
      target: { value: 'INVENTED-Garden' },
    });
    await act(async () => {
      fireEvent.submit(form);
    });
    const credit = container.querySelector('[data-part="view-credit"]');
    expect(credit).not.toBeNull();
    expect(credit!.textContent).toContain('INVENTED gazetteer publisher');
    const details = credit!.querySelector('details')!;
    expect(details.querySelector('summary')!.textContent).toBe(
      text(lang, 'layers.fdi.credits'),
    );
    details.open = true;
    expect(details.textContent).toContain('INVENTED gazetteer terms');
    expect(details.textContent).toContain('portal_terms');
    expect(container.querySelector('[data-candidate]')).not.toBeNull();
  },
);

it.each(languages)(
  'shows the drive-area publisher in the summary (%s)',
  (lang: Language) => {
    replaceArea({
      session: {
        tool: 'pin',
        mode: 'drive',
        cutoff: 10,
        pin: { latitude: 1, longitude: 1 },
        closed: true,
        vertices: [],
      } as never,
      presented: {
        status: 'OK',
        caveatKeys: [],
        line: 'accent',
        outline: {
          type: 'Polygon',
          coordinates: [
            [
              [1, 1],
              [1.1, 1],
              [1.1, 1.1],
              [1, 1],
            ],
          ],
        },
        ownRing: [],
        showPin: true,
        showRefusal: false,
        showSummary: true,
        showLayers: true,
        anchorCell: '1',
        shapeKind: 'drive',
        mode: 'drive',
        cutoff: 10,
        freeFlow: true,
        sources: [roads],
      },
      filtered: null,
      ownPin: { latitude: 1, longitude: 1 },
    });
    const { container } = render(<AreaSummary language={lang} />);
    const credit = container.querySelector('[data-part="view-credit"]');
    expect(credit).not.toBeNull();
    expect(credit!.textContent).toContain('INVENTED roads publisher');
    const details = credit!.querySelector('details')!;
    details.open = true;
    expect(details.textContent).toContain('INVENTED roads terms');
  },
);

it('names a missing drive credit and keeps the summary', () => {
  replaceArea({
    session: {
      tool: 'pin',
      mode: 'drive',
      cutoff: 10,
      pin: { latitude: 1, longitude: 1 },
      closed: true,
      vertices: [],
    } as never,
    presented: {
      status: 'OK',
      caveatKeys: [],
      line: 'accent',
      outline: {
        type: 'Polygon',
        coordinates: [
          [
            [1, 1],
            [1.1, 1],
            [1.1, 1.1],
            [1, 1],
          ],
        ],
      },
      ownRing: [],
      showPin: true,
      showRefusal: false,
      showSummary: true,
      showLayers: true,
      anchorCell: '1',
      shapeKind: 'drive',
      mode: 'drive',
      cutoff: 10,
      freeFlow: true,
      sources: [],
    },
    filtered: null,
    ownPin: { latitude: 1, longitude: 1 },
  });
  const { container } = render(<AreaSummary language="en" />);
  expect(container.querySelector('[data-part="area-summary"]')).not.toBeNull();
  expect(container.textContent).toContain(text('en', 'drawer.link.credit'));
});
