// @vitest-environment jsdom
/**
 * S3-T10, the repair of the owner's page: a press on the map answers in
 * words, no record code is a name, no list of thousands, and the credits take
 * their short form on every window. Invented rows only.
 */
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react';
import type { Map as LibreMap } from 'maplibre-gl';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { Fact } from '../../src/facts/types';
import { text, type Language } from '../../src/i18n';
import {
  buildingLayers,
  NO_SHADOWS,
  readBuildingHeights,
  type BuildingPart,
} from '../../src/stage/buildings3d';
import { overlayFor, PRESS_RADIUS_PX } from '../../src/stage/layers/overlay';
import type {
  LayerFeature,
  LayerPayload,
  TextSegment,
} from '../../src/stage/layers/payload';
import {
  drawnSamples,
  FEATURE_BUTTON_LIMIT,
  PublicLayers,
} from '../../src/stage/layers/PublicLayers';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { publishSelection } from '../../src/stage/layers/selection';
import { MapCredits, Stage } from '../../src/stage/Stage';
import {
  dispatch,
  registerPort,
  releasePort,
} from '../../src/state/area-actions';
import { clearArea, getArea } from '../../src/state/store';
import { heightsBody } from '../fixtures/building-heights';
import { fakeMap, serve } from '../fixtures/building-stage';
import { sceneRegistry } from '../fixtures/layer-registry';
import { basePayload, CHAIN_ID, plain } from '../fixtures/layers';
import { middleOf } from '../fixtures/middle-of-map';
import { plainPort } from '../fixtures/plain-port';
import responses from '../fixtures/public-layer-responses.json';
import { routeRegistry } from '../fixtures/public-route-registry';
import { viewport } from '../fixtures/window-size';
import { fixture } from '../unit/drawn-stage';

// jsdom has the element but no modal methods (as in phone-credits).
Object.assign(HTMLDialogElement.prototype, {
  showModal(this: HTMLDialogElement) {
    this.open = true;
  },
  close(this: HTMLDialogElement) {
    this.open = false;
    this.dispatchEvent(new Event('close'));
  },
});

const scrolled = vi.fn();
beforeEach(() => {
  scrolled.mockClear();
  Element.prototype.scrollIntoView = scrolled;
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  clearArea();
});

const LANGUAGES = ['en', 'ar'] as const;
const WINDOWS = [
  [1440, 900],
  [390, 844],
] as const;

type Body = { facts: Fact[]; payload: LayerPayload };
type Recorded = keyof typeof responses;

function recorded(key: Recorded): Body {
  return structuredClone(responses[key]) as unknown as Body;
}

/** The record identifier of a recorded feature: its id after the layer key. */
function code(key: string, feature: LayerFeature): string {
  return feature.feature_id.slice(key.length + 1);
}

/** The plate inside the box of the mounted area view. */
function plate(body: Body, language: Language, registry = routeRegistry(body)) {
  const chain = vi.fn();
  const element = (payload: LayerPayload) => (
    <details className="layer-inspector">
      <summary>{text(language, 'layers.choose')}</summary>
      <PublicLayers
        payload={payload}
        language={language}
        registry={registry}
        onOpenChain={chain}
      />
    </details>
  );
  const view = render(element(body.payload));
  const box = view.container.querySelector<HTMLDetailsElement>('details')!;
  return {
    ...view,
    box,
    chain,
    arrive: (payload: LayerPayload) => view.rerender(element(payload)),
    root: () => box.querySelector<HTMLElement>('[data-part="public-layers"]')!,
    answer: () =>
      box.querySelector<HTMLElement>(
        '[data-part="feature-panel"],[data-part="places-panel"],[data-part="not-ranked-panel"]',
      ),
  };
}

function press(featureId: string) {
  act(() => publishSelection(featureId));
}

/** Every text a visitor sees and every name a screen reader says. */
function spoken(root: HTMLElement): string[] {
  const names = [...root.querySelectorAll('*')].flatMap((node) =>
    ['aria-label', 'title', 'alt', 'aria-description'].flatMap((name) =>
      node.hasAttribute(name) ? [node.getAttribute(name)!] : [],
    ),
  );
  return [root.textContent ?? '', ...names];
}

function longestRead() {
  const body = heightsBody();
  body.buildings[0]!.height_source = '3dglobfp';
  body.footprint_datasets.push('USGS Lidar', 'Microsoft ML Buildings');
  const result = readBuildingHeights(body);
  if (!result.ok) throw new Error(result.reason);
  return result.read;
}

describe('short credits on every window (result 4)', () => {
  for (const language of LANGUAGES) {
    const base = text(language, 'stage.attribution');
    const licence = text(language, 'stage.mapDataLicence');
    for (const [width, height] of WINDOWS) {
      it(`the strip is short at ${width} by ${height} and its button holds the whole list of today (${language})`, () => {
        const media = viewport(width, height);
        const heights = longestRead();
        // The lines of today: the page without `mountedArea` shows them all.
        const today = render(
          <MapCredits language={language} heights={heights} />,
        );
        const lines = [
          ...today.container.querySelector('.stage-credits')!.children,
        ]
          .slice(1)
          .map((line) => line.outerHTML);
        expect(lines.length).toBeGreaterThan(3);
        today.unmount();

        render(
          <MapCredits mountedArea language={language} heights={heights} />,
        );
        const strip = document.querySelector<HTMLElement>('.stage-credits')!;
        expect(strip.dataset.compact, 'short form').toBe('true');
        expect(strip.querySelectorAll(':scope > p')).toHaveLength(1);
        expect(strip.querySelector('p')?.textContent).toBe(
          `${base} ${licence}`,
        );
        expect(strip.querySelector('[data-credit]')).toBeNull();
        const trigger = screen.getByRole('button', {
          name: text(language, 'mapModes.credits'),
        });
        expect(trigger.parentElement).toBe(strip);
        fireEvent.click(trigger);
        const dialog = screen.getByRole('dialog', {
          name: text(language, 'mapModes.credits'),
        });
        expect(dialog.querySelector('p')?.textContent).toBe(
          `${base} ${licence}`,
        );
        expect(
          [...dialog.querySelectorAll(':scope > p')]
            .slice(1)
            .map((line) => line.outerHTML),
        ).toEqual(lines);
        // The credits ask no window size: no listener is held for them.
        expect(media.listeners.size).toBe(0);
      });

      it(`the mounted stage keeps the sentence on estimated heights in the open at ${width} by ${height} while its credits are short (${language})`, async () => {
        viewport(width, height);
        const body = heightsBody();
        body.buildings[0]!.height_source = '3dglobfp';
        serve(body);
        const map = fakeMap();
        const view = render(
          <Stage
            language={language}
            theme="dark"
            extractUrl="/SYN-map.pmtiles"
            dayBasis="2026-06-01"
            mapStarter={() => map.handle}
            compactControls
            overlayFactory={() => ({ onAdd: vi.fn(), onRemove: vi.fn() })}
            {...fixture('zone_electricity_growth')}
          />,
        );
        await waitFor(() =>
          expect(
            view.container.querySelector('[data-words="heights-estimates"]'),
          ).not.toBeNull(),
        );
        const strip =
          view.container.querySelector<HTMLElement>('.stage-credits')!;
        await waitFor(() =>
          expect(strip.querySelector(':scope > button')).not.toBeNull(),
        );
        expect(strip.dataset.compact, 'short form').toBe('true');
        expect(strip.querySelector('[data-credit]')).toBeNull();
        const note = view.container.querySelector<HTMLElement>(
          '[data-words="heights-estimates"]',
        )!;
        expect(note.textContent).toBe(text(language, 'buildings.estimates'));
        expect(note.closest('dialog, details')).toBeNull();
        expect(strip.textContent).not.toContain(
          text(language, 'buildings.estimates'),
        );
        // Only the sentence on fallback heights goes into the list.
        fireEvent.click(strip.querySelector(':scope > button')!);
        expect(
          strip.querySelector('dialog [data-credit="bldg_3dglobfp"]'),
        ).not.toBeNull();
        expect(
          strip
            .querySelector('dialog [data-credit="bldg_wsf3d"] a')
            ?.getAttribute('href'),
        ).toBe('https://settlement.invalid/SYN/edition');
        expect(
          view.container.querySelectorAll('[data-words="heights-estimates"]'),
        ).toHaveLength(1);
      });
    }
  }
});

/** One address point whose record identifier holds digits, as a release sends it. */
function digitAddress(): Body {
  const body = recorded('address_points');
  const feature = body.payload.layers[0]!.features[0]!;
  const record = 'SYN-AP-70412';
  feature.feature_id = `address_points:${record}`;
  feature.name_segments = [
    {
      kind: 'reference',
      referenceKind: 'published_text',
      value: record,
      recordId: record,
    },
  ];
  const fact = body.facts.find((row) => row.fact_id === feature.fact_id)!;
  Object.assign(fact, { value: record, unit: 'published_text' });
  fact.geography = { kind: 'public', public_code: `feature:${record}` };
  return body;
}

describe('no record code is a name (result 2)', () => {
  const cases: [string, () => Body][] = [
    ['address_points', () => recorded('address_points')],
    ['parcels', () => recorded('parcels')],
    ['zoning', () => recorded('zoning')],
    ['public_places', () => recorded('public_places')],
    ['address_points', digitAddress],
  ];
  for (const language of LANGUAGES) {
    cases.forEach(([key, make], index) => {
      it(`a record code of ${key} is neither shown nor read out, case ${index} (${language})`, () => {
        const body = make();
        const feature = body.payload.layers[0]!.features[0]!;
        const record = code(key, feature);
        expect(record.length).toBeGreaterThan(3);
        const view = plate(body, language);
        press(feature.feature_id);
        const answer = view.answer();
        expect(answer, 'the answer of the pressed place').not.toBeNull();
        for (const words of spoken(view.box))
          expect(words, 'record code').not.toContain(record);
        expect(
          view.box.querySelector(
            `button[data-feature="${feature.feature_id}"]`,
          ),
        ).toBeNull();
        expect(answer!.querySelector('[data-label="name"]')?.textContent).toBe(
          text(language, `layers.name.${key}` as never),
        );
        // The identifier stays where it is today: in the source chain.
        fireEvent.click(answer!.querySelector('[data-action="source-chain"]')!);
        expect(view.chain).toHaveBeenCalledWith(feature.fact_id);
      });
    });

    it(`a published name with a digit stays, on its button and as the heading (${language})`, () => {
      const body = recorded('landmarks');
      const layer = body.payload.layers[0]!;
      const named = layer.features[0]!;
      const name: TextSegment[] = [
        {
          kind: 'reference',
          referenceKind: 'published_text',
          value: 'INVENTED Tower 7',
          recordId: 'INVENTED-landmark-a',
        },
      ];
      named.name_segments = name;
      // Beside it, one more landmark that publishes no name of its own.
      const bare = {
        ...named,
        feature_id: 'landmarks:INVENTED-landmark-b',
        name_segments: [plain('INVENTED-landmark-b')],
        position: [1.5, 1.5] as [number, number],
      };
      layer.features.push(bare);
      const view = plate(body, language);
      const buttons = [...view.box.querySelectorAll('button[data-feature]')];
      expect(buttons.map((node) => node.getAttribute('data-feature'))).toEqual([
        named.feature_id,
      ]);
      expect(buttons[0]!.textContent).toBe('INVENTED Tower 7');
      expect(buttons[0]!.getAttribute('aria-label')).toBeNull();
      fireEvent.click(buttons[0]!);
      expect(
        view.answer()!.querySelector('[data-label="name"]')?.textContent,
      ).toBe('INVENTED Tower 7');
      press(bare.feature_id);
      expect(
        view.answer()!.querySelector('[data-label="name"]')?.textContent,
      ).toBe(text(language, 'layers.name.landmarks'));
    });

    it(`an address shows zone, street and building number, each with its signed label (${language})`, () => {
      const body = recorded('address_points');
      const feature = body.payload.layers[0]!.features[0]!;
      const view = plate(body, language);
      press(feature.feature_id);
      const rows = [
        ...view.answer()!.querySelectorAll('[data-part="address-panel"] > *'),
      ];
      expect(
        rows.map((row) => [
          row.querySelector('[data-address-label]')?.textContent,
          row.querySelector('[data-fact-chip="reference"]')?.textContent,
        ]),
      ).toEqual([
        [text(language, 'layers.company.zone'), feature.address!.zone],
        [
          text(language, 'layers.company.street_number'),
          feature.address!.street,
        ],
        [
          text(language, 'layers.company.building_number'),
          feature.address!.building,
        ],
      ]);
    });

    it(`a parcel shows its area chip under the name of its layer (${language})`, () => {
      const body = recorded('parcels');
      const feature = body.payload.layers[0]!.features[0]!;
      const view = plate(body, language);
      press(feature.feature_id);
      const answer = view.answer()!;
      expect(answer.querySelector('[data-label="name"]')?.textContent).toBe(
        text(language, 'layers.name.parcels'),
      );
      const chip = answer.querySelector<HTMLElement>(
        `[data-fact-chip="value"][data-fact-id="${feature.fact_id}"]`,
      );
      expect(chip?.dataset.state).toBe('ready');
    });

    it(`a zone shows its permitted use, and the signed sentence where none is published (${language})`, () => {
      const body = recorded('zoning');
      const feature = body.payload.layers[0]!.features[0]!;
      const withUse = plate(body, language);
      press(feature.feature_id);
      expect(
        withUse.answer()!.querySelector('[data-label="permitted"]')
          ?.textContent,
      ).toBe('INVENTED-use');
      expect(
        withUse.answer()!.querySelector('[data-label="unpublished"]'),
      ).toBeNull();
      withUse.unmount();

      // The source keeps the fields of an empty use, each of them blank.
      const bare = recorded('zoning');
      bare.payload.layers[0]!.features[0]!.words = {
        permitted_use: '{"LU_ARB":" ","LU_ENG":" ","P_COM_OFF":null}',
      };
      const without = plate(bare, language);
      press(feature.feature_id);
      const sentence = without
        .answer()!
        .querySelector('[data-label="unpublished"]');
      expect(sentence, 'the sentence of a zone without a use').not.toBeNull();
      expect(sentence!.textContent).toBe(
        text(language, 'layers.zoning.unpublished' as never),
      );
      expect(
        without.answer()!.querySelector('[data-label="permitted"]'),
      ).toBeNull();
    });
  }
});

/** A digit-free name for the row of an index, as a published name is. */
function letters(index: number): string {
  let rest = index;
  let name = '';
  do {
    name = String.fromCharCode(97 + (rest % 26)) + name;
    rest = Math.floor(rest / 26) - 1;
  } while (rest >= 0);
  return `INVENTED place ${name}`;
}

function places(count: number): Body {
  const payload = basePayload({
    layers: [
      {
        key: 'public_places',
        visible: true,
        source_chain_fact_id: CHAIN_ID,
        source_id: 'src_places',
        features: Array.from({ length: count }, (_, index) => ({
          feature_id: `public_places:INVENTED-row-${letters(index).slice(15)}`,
          metric_key: 'place_listing',
          provenance: 'public' as const,
          subject: 'place' as const,
          geometry_kind: 'point' as const,
          position: [0.5, 0.5] as [number, number],
          name_segments: [plain(letters(index))],
        })),
      },
    ],
  });
  return { facts: [], payload };
}

/** The hero layer with its not-ranked zones multiplied to a given number. */
function heroWith(notRanked: number): Body {
  const body = recorded('zone_electricity_growth');
  const layer = body.payload.layers[0]!;
  const zone = layer.not_ranked![0]!;
  layer.not_ranked = Array.from({ length: notRanked }, (_, index) => ({
    ...zone,
    feature_id: `zone:INVENTED-excluded-${letters(index).slice(15)}`,
    name_segments: [plain(`INVENTED excluded ${letters(index).slice(15)}`)],
  }));
  return body;
}

describe('no list of thousands (result 3)', () => {
  it('the limit is one named layout constant', () => {
    expect(FEATURE_BUTTON_LIMIT).toBe(100);
  });

  for (const language of LANGUAGES) {
    it(`a layer of 100 named features lists them; one of 101 gives the sentence and one button (${language})`, () => {
      const few = plate(places(100), language, sceneRegistry());
      expect(few.box.querySelectorAll('button[data-feature]')).toHaveLength(
        100,
      );
      expect(few.box.querySelector('[data-part="press-hint"]')).toBeNull();
      expect(few.box.querySelector('[data-action="press-centre"]')).toBeNull();
      few.unmount();

      const many = plate(places(101), language, sceneRegistry());
      expect(many.box.querySelectorAll('button[data-feature]')).toHaveLength(0);
      const hint = many.box.querySelector('[data-part="press-hint"]');
      expect(hint, 'the sentence instead of the list').not.toBeNull();
      expect(hint!.textContent).toBe(
        text(language, 'layers.press.hint' as never),
      );
      const centre = many.box.querySelectorAll('[data-action="press-centre"]');
      expect(centre).toHaveLength(1);
      expect(centre[0]!.tagName).toBe('BUTTON');
      expect(centre[0]!.textContent).toBe(
        text(language, 'layers.press.centre' as never),
      );
    });

    it(`the not-ranked buttons count with the named features of their layer (${language})`, () => {
      const named = recorded('zone_electricity_growth').payload.layers[0]!
        .features.length;
      const few = plate(heroWith(100 - named), language);
      expect(
        few.box.querySelectorAll(
          'button[data-feature],button[data-not-ranked]',
        ),
      ).toHaveLength(100);
      expect(few.box.querySelector('[data-part="press-hint"]')).toBeNull();
      few.unmount();

      const many = plate(heroWith(101 - named), language);
      expect(
        many.box.querySelectorAll(
          'button[data-feature],button[data-not-ranked]',
        ),
      ).toHaveLength(0);
      expect(many.box.querySelector('[data-part="press-hint"]')).not.toBeNull();
      // The excluded zone still answers a press with its own reason.
      const id = heroWith(1).payload.layers[0]!.not_ranked![0]!.feature_id;
      press(id);
      expect(many.answer()?.getAttribute('data-zone')).toBe(id);
    });

    it(`lists of other parts stay: the investment projects keep theirs (${language})`, () => {
      const body = recorded('fdi_projects');
      const view = plate(body, language);
      expect(view.box.querySelector('[data-project]')).not.toBeNull();
      // A project has a published name: its button stays and no sentence stands.
      expect(view.box.querySelectorAll('button[data-feature]')).toHaveLength(1);
      expect(view.box.querySelector('[data-part="press-hint"]')).toBeNull();
      // A layer whose only feature has no name of its own gets the sentence.
      view.unmount();
      const bare = plate(recorded('parcels'), language);
      expect(bare.box.querySelector('button[data-feature]')).toBeNull();
      expect(bare.box.querySelector('[data-part="press-hint"]')).not.toBeNull();
    });
  }
});

interface Held {
  _props: {
    pickingRadius?: number;
    onClick?: (info: PressInfo) => unknown;
    layers: { id: string; props: { onClick?: (info: PressInfo) => unknown } }[];
  };
  pickObject: (query: {
    x: number;
    y: number;
    radius?: number;
    layerIds?: string[];
  }) => { object?: unknown } | null;
  onAdd: (map: LibreMap) => HTMLDivElement;
  onRemove: (map: LibreMap) => void;
}

interface PressInfo {
  x: number;
  y: number;
  coordinate?: number[];
  layer?: { props: { onClick?: (info: PressInfo) => unknown } } | null;
  object?: unknown;
}

function held(body: Body): Held {
  return overlayFor(body.payload, null, routeRegistry(body)) as unknown as Held;
}

/**
 * The click of deck.gl 9.4.1 (`Deck._dispatchPickingEvent`): the handler of
 * the picked layer first, and the overlay's own only when that layer did not
 * mark the press as handled.
 */
function deckClick(overlay: Held, info: PressInfo) {
  act(() => {
    const handled = info.layer?.props.onClick?.call(info.layer, info);
    if (!handled) overlay._props.onClick?.(info);
  });
}

describe('the pressed place answers (result 1)', () => {
  for (const language of LANGUAGES) {
    it(`the answer stands after the source lines and before everything else, the not-ranked one too (${language})`, () => {
      const hero = recorded('zone_electricity_growth');
      const layer = hero.payload.layers[0]!;
      const view = plate(hero, language);
      for (const id of [
        layer.features[0]!.feature_id,
        layer.not_ranked![0]!.feature_id,
      ]) {
        press(id);
        const answer = view.answer()!;
        expect(answer, id).not.toBeNull();
        const parts = [...view.root().children];
        const at = parts.indexOf(answer);
        expect(at, id).toBeGreaterThan(0);
        expect(
          parts.slice(0, at).every((part) => part.matches('p[data-credit]')),
          `only source lines before the answer of ${id}`,
        ).toBe(true);
        expect(
          view.root().querySelectorAll(':scope > p[data-credit]'),
        ).toHaveLength(at);
        for (const later of [
          '[data-part="boundaries"]',
          '[data-part="hero-legend"]',
        ])
          expect(
            answer.compareDocumentPosition(view.root().querySelector(later)!) &
              Node.DOCUMENT_POSITION_FOLLOWING,
            `${later} after the answer of ${id}`,
          ).toBeTruthy();
      }
    });

    it(`a press opens the box and brings the answer into view, every time; an arriving layer opens nothing (${language})`, () => {
      const address = recorded('address_points');
      const parcels = recorded('parcels');
      const feature = address.payload.layers[0]!.features[0]!;
      const view = plate(address, language, routeRegistry(address));
      expect(view.box.open).toBe(false);
      // A layer that arrives, changes or goes opens nothing by itself.
      view.arrive(basePayload());
      view.arrive(address.payload);
      expect(view.box.open).toBe(false);
      expect(scrolled).not.toHaveBeenCalled();

      press(feature.feature_id);
      expect(view.answer()).not.toBeNull();
      expect(view.box.open, 'opened by the press').toBe(true);
      expect(scrolled.mock.contexts.at(-1)).toBe(view.answer());
      expect(scrolled).toHaveBeenLastCalledWith({ block: 'nearest' });

      // Closed by hand, the same place pressed again answers again.
      view.box.open = false;
      scrolled.mockClear();
      press(feature.feature_id);
      expect(view.box.open, 'opened by the second press').toBe(true);
      expect(scrolled).toHaveBeenCalledTimes(1);

      view.box.open = false;
      scrolled.mockClear();
      view.arrive(parcels.payload);
      view.arrive(address.payload);
      expect(view.box.open, 'an arriving layer').toBe(false);
      expect(scrolled).not.toHaveBeenCalled();
    });

    it(`Enter and Space on the centre button name each row on one point in turn (${language})`, () => {
      // The recorded places: two that carry only their record code and one
      // with a name, all on the same point.
      const body = recorded('public_places');
      const rows = body.payload.layers[0]!.features;
      expect(rows.map((row) => row.position)).toEqual([
        [1, 1],
        [1, 1],
        [1, 1],
      ]);
      const view = plate(body, language);
      const map = middleOf(1, 1);
      const overlay = held(body);
      act(() => void overlay.onAdd(map.target));
      const centre = view.box.querySelector<HTMLButtonElement>(
        'button[data-action="press-centre"]',
      )!;
      centre.focus();
      const chosen = (key: string) => {
        view.box.open = false;
        fireEvent.keyDown(centre, { key });
        expect(view.box.open, 'the answer is open').toBe(true);
        expect(document.activeElement, 'the focus stays').toBe(centre);
        // Each row has a fact of its own: its source chain names the row.
        fireEvent.click(
          view.answer()!.querySelector('[data-action="source-chain"]')!,
        );
        return view.chain.mock.lastCall![0] as string;
      };
      const facts = rows.map((row) => row.fact_id);
      expect(new Set(facts).size).toBe(3);
      expect(['Enter', ' ', 'Enter', ' '].map(chosen)).toEqual([
        ...facts,
        facts[0],
      ]);
      // Another view starts again with its own first row.
      map.move(1.00001, 1);
      expect(chosen('Enter')).toBe(facts[0]);
      // Another key chooses nothing, and a removed map takes its pick along.
      view.box.open = false;
      fireEvent.keyDown(centre, { key: 'a' });
      expect(view.box.open).toBe(false);
      act(() => overlay.onRemove(map.target));
      fireEvent.keyDown(centre, { key: 'Enter' });
      expect(view.box.open).toBe(false);
    });
  }

  it.each(LANGUAGES)(
    'a click on the centre button answers too, until the map is removed (%s)',
    (language) => {
      const body = recorded('address_points');
      const view = plate(body, language);
      const { target } = middleOf(1, 1);
      const asked = vi.spyOn(target, 'getCenter');
      const overlay = held(body);
      act(() => void overlay.onAdd(target));
      const centre = view.box.querySelector<HTMLButtonElement>(
        'button[data-action="press-centre"]',
      );
      expect(centre, 'the one button of a layer without a list').not.toBeNull();
      centre!.focus();
      fireEvent.click(centre!);
      expect(asked, 'the middle of the map').toHaveBeenCalled();
      expect(view.answer()?.getAttribute('data-layer')).toBe('address_points');
      expect(view.box.open).toBe(true);
      fireEvent.click(
        view.answer()!.querySelector('[data-action="source-chain"]')!,
      );
      expect(view.chain).toHaveBeenLastCalledWith(
        body.payload.layers[0]!.features[0]!.fact_id,
      );
      // A removed map takes its pick with it, and is not asked again.
      view.box.open = false;
      act(() => overlay.onRemove(target));
      asked.mockClear();
      fireEvent.click(centre!);
      expect(view.box.open).toBe(false);
      expect(asked).not.toHaveBeenCalled();
    },
  );

  it.each<[string, 1 | undefined, number]>([
    ['in the middle', undefined, 0],
    ['23 pixels up on a leaning map', 1, -23],
    ['24 pixels down on a leaning map', 1, 24],
  ])('every line on one course is reached by key: %s', (_, turned, down) => {
    const { target } = middleOf(0.5, 0.5, turned);
    const { lng } = target.unproject([320, 240 + down]);
    const body = places(101);
    const layer = body.payload.layers[0]!;
    layer.key = 'rail_plan';
    layer.features = layer.features.map((row) => ({
      feature_id: row.feature_id.replace('public_places', 'rail_plan'),
      metric_key: 'rail_feature',
      provenance: 'public' as const,
      subject: 'gis_feature' as const,
      geometry_kind: 'line' as const,
      name_segments: row.name_segments!,
      path: [
        [lng, 0.4],
        [lng, 0.6],
      ] as [number, number][],
    }));
    const view = plate(body, 'en', sceneRegistry());
    const overlay = overlayFor(body.payload, null, sceneRegistry());
    act(() => void overlay.onAdd(target));
    const centre = view.box.querySelector('[data-action="press-centre"]')!;
    const names = Array.from({ length: 102 }, () => {
      fireEvent.keyDown(centre, { key: 'Enter' });
      return view.answer()!.querySelector('[data-label="name"]')!.textContent;
    });
    const expected = Array.from({ length: 101 }, (_, at) => letters(at));
    expect(names).toEqual([...expected, expected[0]]);
  });

  it('every row of a list that is too long is reached from the keyboard, all on one point', () => {
    const body = places(101);
    const view = plate(body, 'en', sceneRegistry());
    expect(view.box.querySelector('button[data-feature]')).toBeNull();
    const { target } = middleOf(0.5, 0.5);
    const overlay = overlayFor(body.payload, null, sceneRegistry());
    act(() => void overlay.onAdd(target));
    const centre = view.box.querySelector('[data-action="press-centre"]')!;
    const names = Array.from({ length: 101 }, () => {
      fireEvent.keyDown(centre, { key: 'Enter' });
      return view.answer()!.querySelector('[data-label="name"]')!.textContent;
    });
    expect(names).toEqual(Array.from({ length: 101 }, (_, at) => letters(at)));
  });

  it('a building over a feature gives the press to the open layer and keeps its own answer', () => {
    const body = recorded('address_points');
    const feature = body.payload.layers[0]!.features[0]!;
    const view = plate(body, 'en');
    const overlay = held(body);
    expect(PRESS_RADIUS_PX, 'the reach of a press').toBeTypeOf('number');
    expect(PRESS_RADIUS_PX).toBeGreaterThan(0);
    expect(overlay._props.pickingRadius).toBe(PRESS_RADIUS_PX);
    const below = vi.fn(() => ({ object: { featureId: feature.feature_id } }));
    overlay.pickObject = below;
    const read = readBuildingHeights(heightsBody());
    if (!read.ok) throw new Error(read.reason);
    const picked = vi.fn();
    const [building] = buildingLayers(
      read.read.buildings.filter((row) => row.height_m !== null),
      NO_SHADOWS,
      picked,
    );
    const part = (building!.props.data as BuildingPart[])[0]!;
    deckClick(overlay, {
      x: 40,
      y: 50,
      layer: building as unknown as PressInfo['layer'],
      object: part,
    });
    // The building's own answer keeps working.
    expect(picked).toHaveBeenCalledWith(part.row);
    // The second pick at the same point, limited to the open layers.
    expect(below).toHaveBeenCalledWith({
      x: 40,
      y: 50,
      radius: PRESS_RADIUS_PX,
      layerIds: overlay._props.layers.map((layer) => layer.id),
    });
    expect(view.answer()?.getAttribute('data-layer')).toBe('address_points');
    expect(view.box.open).toBe(true);
  });

  it('a press on a feature of the open layer is taken once, without a second pick', () => {
    const body = recorded('address_points');
    const feature = body.payload.layers[0]!.features[0]!;
    const view = plate(body, 'en');
    const overlay = held(body);
    overlay.pickObject = vi.fn(() => null);
    const layer = overlay._props.layers.find((row) => row.props.onClick)!;
    deckClick(overlay, {
      x: 12,
      y: 14,
      layer,
      object: { featureId: feature.feature_id },
    });
    expect(view.answer()?.getAttribute('data-layer')).toBe('address_points');
    expect(overlay.pickObject).not.toHaveBeenCalled();
    expect(scrolled).toHaveBeenCalledTimes(1);
  });

  it('a press where the layer has nothing leaves the present choice as it is', () => {
    const body = recorded('address_points');
    const feature = body.payload.layers[0]!.features[0]!;
    const view = plate(body, 'en');
    const overlay = held(body);
    const below = vi.fn(() => null);
    overlay.pickObject = below;
    press(feature.feature_id);
    const answer = view.answer();
    expect(answer).not.toBeNull();
    view.box.open = false;
    scrolled.mockClear();
    deckClick(overlay, { x: 300, y: 200, coordinate: [40, 40], layer: null });
    expect(below).toHaveBeenCalledWith({
      x: 300,
      y: 200,
      radius: PRESS_RADIUS_PX,
      layerIds: overlay._props.layers.map((layer) => layer.id),
    });
    expect(view.answer()).toBe(answer);
    expect(view.box.open).toBe(false);
    expect(scrolled).not.toHaveBeenCalled();
  });

  it('while an area is drawn a press belongs to the drawing and chooses nothing', () => {
    const body = recorded('address_points');
    const feature = body.payload.layers[0]!.features[0]!;
    const view = plate(body, 'en');
    const overlay = held(body);
    overlay.pickObject = vi.fn(() => ({
      object: { featureId: feature.feature_id },
    }));
    const layer = overlay._props.layers.find((row) => row.props.onClick)!;
    const onFeature = {
      x: 12,
      y: 14,
      layer,
      object: { featureId: feature.feature_id },
    };
    const token = registerPort(plainPort(320, 320));
    try {
      act(() => dispatch({ type: 'select-tool', tool: 'polygon' }));
      expect(getArea().session.phase).toBe('drawing');
      deckClick(overlay, onFeature);
      deckClick(overlay, { x: 12, y: 14, layer: null });
      expect(view.answer()).toBeNull();
      expect(view.box.open).toBe(false);
      expect(overlay.pickObject).not.toHaveBeenCalled();
      act(() => dispatch({ type: 'escape' }));
      // After the drawing both kinds of a press choose again.
      for (const info of [{ x: 12, y: 14, layer: null }, onFeature]) {
        view.box.open = false;
        deckClick(overlay, info);
        expect(view.answer()?.getAttribute('data-layer')).toBe(
          'address_points',
        );
        expect(view.box.open).toBe(true);
      }
    } finally {
      releasePort(token);
    }
  });

  it('a press inside an outline chooses the parcel that holds the point', () => {
    const body = recorded('parcels');
    const feature = body.payload.layers[0]!.features[0]!;
    const view = plate(body, 'en');
    const overlay = held(body);
    overlay.pickObject = vi.fn(() => null);
    // The recorded ring spans 0 to 3; no line of it lies near its middle.
    deckClick(overlay, { x: 90, y: 90, coordinate: [1.5, 1.5], layer: null });
    expect(view.answer()?.getAttribute('data-layer')).toBe('parcels');
    expect(view.box.open).toBe(true);
    press('');
    deckClick(overlay, { x: 90, y: 90, coordinate: [7, 7], layer: null });
    expect(view.answer()).toBeNull();
    expect(feature.geometry_kind).toBe('outline');
  });
});

describe('two notes of the same box (result 5)', () => {
  for (const language of LANGUAGES) {
    it(`the lock sample stands only for a drawn withheld pattern, and the boundary sentence under the answer (${language})`, () => {
      const body = recorded('address_points');
      const feature = body.payload.layers[0]!.features[0]!;
      const view = plate(body, language);
      expect(
        view.box.querySelector('[data-part="line-samples"]'),
        'no withheld pattern is drawn',
      ).toBeNull();
      press(feature.feature_id);
      const boundaries = view.box.querySelector('[data-part="boundaries"]')!;
      expect(boundaries.textContent).toBe(
        text(language, 'layers.boundaries.absent'),
      );
      expect(
        view.answer()!.compareDocumentPosition(boundaries) &
          Node.DOCUMENT_POSITION_FOLLOWING,
        'under the answer',
      ).toBeTruthy();
      expect(boundaries.closest('details')).toBe(view.box);
    });
  }

  it('the sample is the key of the pattern of a drawn withheld feature only', () => {
    const body = recorded('address_points');
    const accepted = acceptPayload(body.payload, routeRegistry(body));
    if (!accepted.ok) throw new Error(accepted.code);
    const draw = accepted.draw;
    expect(draw.lineSamples).toHaveLength(1);
    expect(drawnSamples, 'the rule of the drawn pattern').toBeTypeOf(
      'function',
    );
    expect(drawnSamples(draw)).toEqual([]);
    const layer = draw.layers[0]!;
    const withheld = {
      ...draw,
      layers: [
        {
          ...layer,
          features: [
            { ...layer.features[0]!, display_rule: 'withheld' as const },
          ],
        },
      ],
    };
    expect(drawnSamples(withheld)).toEqual(draw.lineSamples);
    const kept = {
      ...draw,
      layers: [
        {
          ...layer,
          features: [{ ...layer.features[0]!, display_rule: 'kept' as const }],
        },
      ],
    };
    expect(drawnSamples(kept)).toEqual([]);
  });
});
