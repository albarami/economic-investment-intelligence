// @vitest-environment jsdom
import { readFileSync } from 'node:fs';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { AddressCameraContext } from '../../src/controls/AddressSearch';
import { AreaSummary } from '../../src/controls/AreaSummary';
import { text, type Language } from '../../src/i18n';
import { ViewCredit } from '../../src/facts/ViewCredit';
import { ListedCandidates } from '../../src/journeys/ListedCandidates';
import { makeSource } from '../fixtures/facts';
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
                place_kind: 'landmark',
                within: null,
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
    expect(gazetteer.licenceBasis).toBe('portal_terms');
    expect(details.textContent).not.toContain('portal_terms');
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

it.each(languages)(
  'T12 names only publishers that differ within a tie (%s)',
  (language) => {
    const first = makeSource();
    const second = makeSource({
      sourceId: 'src-second',
      publisher: 'SYN-Second',
    });
    const same = { ...first, sourceId: 'src-same' };
    const district = {
      kind: 'place',
      key: 'district:SYN-hill',
      place_kind: 'district',
      within: null,
      label_en: 'SYN-Hill',
      label_ar: 'تَل مبتكر',
      source: 'gazetteer',
      match: 'exact',
      source_id: first.sourceId,
    } as const;
    const names = [
      district,
      {
        ...district,
        place_kind: 'municipality',
        key: 'municipality:SYN-hill',
        label_en: 'syn-hill',
        label_ar: 'هضبة مبتكرة',
        source_id: second.sourceId,
      },
      {
        ...district,
        place_kind: 'zone',
        key: 'zone:SYN-ridge',
        label_en: 'SYN-Ridge',
        label_ar: 'تل مبـتكر',
      },
      {
        ...district,
        place_kind: 'station',
        key: 'lm-SYN-ridge',
        label_en: 'SYN-Ridge',
        label_ar: '',
        source_id: same.sourceId,
        within: {
          label_en: 'SYN-West',
          label_ar: 'غرب مبتكر',
          source_id: first.sourceId,
        },
      },
      {
        ...district,
        place_kind: 'municipality',
        key: 'municipality:SYN-slope',
        label_en: 'SYN-Slope',
        label_ar: 'تـل مبتكر',
      },
    ] as const;
    const { container } = render(
      <ListedCandidates
        language={language}
        candidates={names}
        sources={[first, second, same]}
        onSelect={vi.fn()}
      />,
    );
    const lines = [...container.querySelectorAll('[data-part="place-line"]')];
    const words =
      language === 'en'
        ? ['District', 'Municipality', 'Zone', 'SYN-West']
        : ['الحيّ', 'البلدية', 'المنطقة', 'غرب مبتكر'];
    expect(lines.map((line) => line.textContent)).toEqual([
      words[0] + ' · ' + first.publisher,
      words[1] + ' · ' + second.publisher,
      words[2],
      words[3],
      words[1],
    ]);
    expect(lines[1]!.querySelector('bdi')?.getAttribute('lang')).toBe(
      language === 'ar' ? 'en' : null,
    );
  },
);

it('T13 marks English but leaves Arabic publishers in the page language', () => {
  const { container } = render(
    <>
      <ViewCredit
        language="ar"
        source={makeSource({ publisher: 'SYN-Press،' })}
      />
      <ViewCredit
        language="ar"
        source={makeSource({ publisher: 'دار مبتكرة' })}
      />
    </>,
  );
  const publishers = container.querySelectorAll('[data-credit-publisher]');
  expect(publishers[0]!.getAttribute('lang')).toBe('en');
  expect(publishers[0]!.getAttribute('dir')).toBe('ltr');
  expect(publishers[1]!.getAttribute('lang')).toBeNull();
  expect(publishers[1]!.getAttribute('dir')).toBeNull();
});

it('T13 a credit spans both columns of the search form', () => {
  const { container } = render(
    <div className="address-search">
      <form>
        <ViewCredit language="en" source={makeSource()} />
      </form>
    </div>,
  );
  const sheet = document.createElement('style');
  sheet.textContent = readFileSync('src/styles/answer.css', 'utf8');
  document.head.append(sheet);
  try {
    const credit = container.querySelector('[data-part="view-credit"]')!;
    expect(getComputedStyle(credit).gridColumn).toBe('1 / -1');
  } finally {
    sheet.remove();
  }
});

it('T12 no publisher alone when neither boundary gives a name', () => {
  const first = makeSource();
  const other = makeSource({ sourceId: 'src-other', publisher: 'SYN-Other' });
  const place = {
    kind: 'place',
    key: 'lm-SYN-falls',
    label_en: 'SYN-Falls',
    label_ar: '',
    source: 'gazetteer',
    match: 'exact',
    source_id: first.sourceId,
    place_kind: 'landmark',
    within: null,
  } as const;
  const { container } = render(
    <ListedCandidates
      language="en"
      candidates={[
        place,
        {
          ...place,
          key: 'district:SYN-falls',
          place_kind: 'district',
          source_id: other.sourceId,
        },
      ]}
      sources={[first, other]}
      onSelect={vi.fn()}
    />,
  );
  const buttons = container.querySelectorAll('[data-candidate]');
  expect(buttons[0]!.querySelector('[data-part="place-line"]')).toBeNull();
  expect(buttons[0]!.textContent).toBe(place.label_en);
  expect(buttons[1]!.textContent).toBe('SYN-Falls District · SYN-Other');
});
