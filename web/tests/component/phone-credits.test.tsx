// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { AreaOutline } from '../../src/controls/AreaOutline';
import { text, type Language } from '../../src/i18n';
import { readBuildingHeights } from '../../src/stage/buildings3d';
import { HeightCredits } from '../../src/stage/HeightCredits';
import { MapCredits } from '../../src/stage/Stage';
import {
  dispatch,
  registerPort,
  releasePort,
} from '../../src/state/area-actions';
import { clearArea, getArea } from '../../src/state/store';
import { heightsBody } from '../fixtures/building-heights';
import { completeRegistry, makeSource } from '../fixtures/facts';
import { layerSourceRow } from '../fixtures/layer-registry';
import { plainPort } from '../fixtures/plain-port';

// jsdom has the element but no modal methods. Leave keyboard handling and
// focus restoration to the component. Playwright also drives the native API.
Object.assign(HTMLDialogElement.prototype, {
  showModal(this: HTMLDialogElement) {
    this.open = true;
    this.querySelector('button')!.focus();
  },
  close(this: HTMLDialogElement) {
    this.open = false;
    this.dispatchEvent(new Event('close'));
  },
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  clearArea();
});

const licence = {
  en: 'Map data: Open Database License (ODbL)',
  ar: 'بيانات الخريطة: رخصة قاعدة البيانات المفتوحة (ODbL)',
};

// All notices, one credited height and one refusal, as in credit-strip-lines.
function longestRead() {
  const body = heightsBody();
  body.buildings[0]!.height_source = '3dglobfp';
  body.footprint_datasets.push(
    'USGS Lidar',
    'Microsoft ML Buildings',
    'unconfirmed',
    'Instituto Geográfico Nacional (España)',
  );
  const result = readBuildingHeights(body);
  if (!result.ok) throw new Error(result.reason);
  return result.read;
}

const area = { mountedArea: true, heights: longestRead() };

function viewport(width = 390, height = 844) {
  const listeners = new Set<() => void>();
  vi.stubGlobal('matchMedia', (query: string) => ({
    get matches() {
      return query.split(' and ').every((part) => {
        const match = /^\((min|max)-(width|height): (\d+)px\)$/.exec(part);
        if (!match) throw new Error(query);
        const size = match[2] === 'width' ? width : height;
        return match[1] === 'min'
          ? size >= Number(match[3])
          : size <= Number(match[3]);
      });
    },
    addEventListener: (type: string, fn: () => void) => {
      if (type === 'change') listeners.add(fn);
    },
    removeEventListener: (type: string, fn: () => void) => {
      if (type === 'change') listeners.delete(fn);
    },
  }));
  return {
    listeners,
    resize(w: number, h: number) {
      width = w;
      height = h;
      act(() => listeners.forEach((notify) => notify()));
    },
  };
}

function strip() {
  return document.querySelector('.stage-credits')!;
}

function button(language: Language = 'en') {
  return screen.queryByRole('button', {
    name: text(language, 'mapModes.credits'),
  });
}

function openCredits(language: Language = 'en') {
  const trigger = button(language);
  expect(trigger).not.toBeNull();
  trigger!.focus();
  fireEvent.click(trigger!);
  return screen.getByRole('dialog', {
    name: text(language, 'mapModes.credits'),
  });
}

for (const language of ['en', 'ar'] as const) {
  const base = text(language, 'stage.attribution');

  it(`small strip shows only the basemap, licence and control (${language})`, () => {
    viewport();
    render(<MapCredits {...area} language={language} />);
    expect(strip().querySelectorAll(':scope > p')).toHaveLength(1);
    expect(strip().querySelector('p')?.textContent).toBe(
      `${base} ${licence[language]}`,
    );
    expect(
      strip().querySelector('a, [data-credit], [data-fact-chip]'),
    ).toBeNull();
    expect(button(language)?.parentElement).toBe(strip());
  });

  it(`equal lines in the dialog and full strip (${language})`, () => {
    const media = viewport(768, 501);
    const view = render(<MapCredits {...area} language={language} />);
    const lines = [...strip().children].slice(1).map((line) => line.outerHTML);
    expect(lines).toHaveLength(9);
    media.resize(390, 844);
    const dialog = openCredits(language);
    expect(dialog.firstElementChild?.textContent).toBe(
      text(language, 'drawer.close'),
    );
    expect(dialog.querySelector('p')?.textContent).toBe(
      `${base} ${licence[language]}`,
    );
    expect(
      [...dialog.querySelectorAll('p')].slice(1).map((line) => line.outerHTML),
    ).toEqual(lines);

    const heights = { ...area.heights, footprint_datasets: ['OpenStreetMap'] };
    view.rerender(
      <MapCredits {...area} language={language} heights={heights} />,
    );
    expect(screen.getByRole('dialog')).toBe(dialog);
    expect(dialog.querySelectorAll('[data-credit^="footprint:"]')).toHaveLength(
      0,
    );
    expect(
      dialog.querySelector('[data-credit="footprints-ovt"]'),
    ).not.toBeNull();
    view.rerender(<MapCredits {...area} language={language} heights={null} />);
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(button(language)).toBeNull();
  });

  it(`without matchMedia all lines stay in the open (${language})`, () => {
    vi.stubGlobal('matchMedia', undefined);
    render(<MapCredits {...area} language={language} />);
    expect(strip().children).toHaveLength(10);
    expect(strip().firstElementChild?.textContent).toBe(base);
    expect(button(language)).toBeNull();
  });

  it(`basemap alone has its licence and no button (${language})`, () => {
    viewport();
    render(<MapCredits {...area} language={language} heights={null} />);
    expect(button(language)).toBeNull();
    expect(strip().textContent).toBe(`${base} ${licence[language]}`);
  });

  it(`opening, satellite, photoreal and standalone keep their own credits (${language})`, () => {
    viewport();
    const view = render(
      <MapCredits language={language} heights={area.heights} />,
    );
    expect(strip().children).toHaveLength(10);
    const opening = {
      revision: 1,
      loading: false,
      missing: [],
      layers: [],
      points: [],
      sources: [layerSourceRow(makeSource())],
      registry: completeRegistry(),
      payload: null,
    };
    view.rerender(<MapCredits language={language} opening={opening} />);
    expect(screen.getByRole('button').textContent).toBe(
      text(language, 'opening.sources'),
    );
    expect(strip().querySelector('[data-source]')).not.toBeNull();
    for (const mode of ['satellite', 'photoreal'] as const) {
      view.rerender(
        <MapCredits
          {...area}
          language={language}
          mode={mode}
          credit="SYN-provider"
        />,
      );
      expect(strip().querySelector('button')).toBeNull();
      expect(strip().textContent).not.toContain(licence[language]);
      expect(
        strip().querySelector(
          mode === 'satellite'
            ? 'details p'
            : '[data-record="map-photoreal-credit"]',
        )?.textContent,
      ).toBe('SYN-provider');
    }
  });
}

it('window follows fractional width and short height both ways, then releases its listener', () => {
  const media = viewport(768, 501);
  const view = render(<MapCredits {...area} language="en" />);
  expect(button()).toBeNull();
  media.resize(767.5, 501);
  expect(button(), '767.5 px').not.toBeNull();
  media.resize(768, 501);
  expect(strip().children).toHaveLength(10);
  media.resize(844, 500);
  expect(button(), '500 px high').not.toBeNull();
  expect(media.listeners.size).toBe(1);
  view.unmount();
  expect(media.listeners.size).toBe(0);
});

it.each(['begun', 'closed'])(
  'Escape closes only the dialog over a %s area and returns focus',
  async (state) => {
    viewport();
    const token = registerPort(plainPort(320, 320));
    try {
      render(
        <>
          <MapCredits {...area} language="en" />
          <AreaOutline language="en" />
        </>,
      );
      act(() => {
        dispatch({ type: 'select-tool', tool: 'polygon' });
        const tap = (x: number, y: number) =>
          dispatch({ type: 'pointer', pointerType: 'touch', x, y });
        tap(110, 170);
        if (state === 'closed') {
          tap(220, 170);
          tap(110, 60);
          tap(110, 170);
        }
      });
      const before = getArea().session;
      expect(before.vertices).toHaveLength(state === 'closed' ? 3 : 1);
      expect(before.closed).toBe(state === 'closed');
      const dialog = openCredits();
      fireEvent.keyDown(dialog.querySelector('button')!, { key: 'Escape' });
      expect(getArea().session).toEqual(before);
      expect(await screen.findByRole('button', { name: 'Map credits' })).toBe(
        document.activeElement,
      );
      expect(screen.queryByRole('dialog')).toBeNull();
    } finally {
      releasePort(token);
    }
  },
);

it('keeps the WSF licence version and copyright year with their Latin labels', () => {
  const { container } = render(
    <HeightCredits
      language="ar"
      drawn={['bldg_wsf3d']}
      inputs={{
        bldg_wsf3d: {
          recordId: 'SYN-source',
          productionYear: '2023',
          retrievalDate: '2026-11-15',
          landingPage: 'https://wsf3d-landing.invalid/',
        },
      }}
    />,
  );
  const pairs = [...container.querySelectorAll('bdi[dir="ltr"]')].filter(
    (node) => node.querySelector('[data-record="SYN-source"]'),
  );
  expect(pairs.some((pair) => pair.textContent?.includes('CC BY 4.0'))).toBe(
    true,
  );
  expect(pairs.some((pair) => pair.textContent?.includes('DLR 2023'))).toBe(
    true,
  );
});
