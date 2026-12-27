// @vitest-environment jsdom
/**
 * The answer page holds: the turns, the held area, the credits and the
 * keyboard after the independent read of the page. Every key, area, release,
 * source and point here is invented.
 */
import {
  act,
  cleanup,
  fireEvent,
  render,
  waitFor,
} from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { text, type StringKey } from '../../src/i18n';
import type { Asked, MapSubject } from '../../src/journeys/answer/contract';
import { MapCredits, Stage } from '../../src/stage/Stage';
import type { LayerPayload } from '../../src/stage/layers/payload';
import {
  dispatch,
  registerFetch,
  registerLayers,
  registerPort,
  releaseAreaClient,
  releasePort,
  resetArea,
  selectedAreaRequest,
  submitArea,
} from '../../src/state/area-actions';
import { getArea, subscribeArea } from '../../src/state/store';
import { completeRegistry, factId } from '../fixtures/facts';
import { creditSources, layerSourceRow } from '../fixtures/layer-registry';
import { plainPort } from '../fixtures/plain-port';
import {
  inventedAsked,
  inventedSubject,
  loadTurns,
  pick,
  seeded,
  withoutValue,
  withValue,
  type WalkKind,
} from '../support/answer-page';
import {
  acceptShape,
  failing,
  forgetSeen,
  page,
  renderShell,
  seen,
  SHAPES,
  shownKinds,
  shownNeeds,
  shownValues,
  THROWN,
} from '../support/answer-shell';

const held = vi.hoisted(() => ({
  /** What the map was given for a press on a mark, at its last drawing. */
  pick: undefined as ((id: string) => void) | undefined,
  /** The choice of districts throws while it is drawn. */
  choicesFail: false,
}));

vi.mock('../../src/api/release', () => ({ loadBasemapUrl: async () => null }));
vi.mock('../../src/stage/Stage', async (original) => {
  const actual = await original<typeof import('../../src/stage/Stage')>();
  return {
    ...actual,
    Stage: (props: Parameters<typeof actual.Stage>[0]) => {
      held.pick = props.onPickSubject;
      return <actual.Stage {...props} />;
    },
  };
});
vi.mock('../../src/journeys/answer/parts', async (original) => ({
  ...(await original<typeof import('../../src/journeys/answer/parts')>()),
  DISTRICT_CHOICES: () => {
    if (held.choicesFail) throw new Error('INVENTED-thrown-detail');
    return <p data-invented-choices="" />;
  },
}));

const turns = await loadTurns();

const NO_LAYERS: LayerPayload = {
  layers: [],
  sources: [],
  gazetteer_points: [],
};
const TRIANGLE = [
  [40, 40],
  [120, 48],
  [130, 140],
] as const;
const FAILED = 'answer.failed' as StringKey;

let token = 0;

beforeEach(() => {
  token = registerPort(plainPort(320, 320));
  vi.stubGlobal('fetch', async () => ({ ok: false }));
});

afterEach(() => {
  cleanup();
  act(() => {
    turns.startOver();
    resetArea();
  });
  releasePort(token);
  releaseAreaClient();
  forgetSeen();
  held.pick = undefined;
  held.choicesFail = false;
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  localStorage.clear();
  sessionStorage.clear();
  history.replaceState(null, '', '/');
  document.title = '';
  delete document.documentElement.dataset.theme;
});

function ask(asked: Asked) {
  act(() => turns.ask(asked));
}

/** Asks, and gives back an error that left the page, or null. */
function askSafely(asked: Asked): unknown {
  try {
    ask(asked);
    return null;
  } catch (error) {
    return error;
  }
}

function press(element: Element | null | undefined, detail = 1) {
  expect(element, 'the control to press').toBeTruthy();
  act(() => {
    (element as HTMLElement).focus();
    fireEvent.click(element as HTMLElement, { detail });
  });
}

function backButton(container: HTMLElement) {
  return container.querySelector<HTMLButtonElement>(
    '[data-action="answer-back"]',
  );
}

function scene(container: HTMLElement) {
  return container
    .querySelector('[data-opening-scene]')
    ?.getAttribute('data-opening-scene');
}

function column(container: HTMLElement) {
  return container.querySelector<HTMLElement>('.brief-column') as HTMLElement;
}

function failedText(container: HTMLElement) {
  return (
    container.querySelector('[data-part="answer-failed"]')?.textContent ?? null
  );
}

function nextShown(container: HTMLElement) {
  return [...container.querySelectorAll<HTMLElement>('[data-next]')].map(
    (button) => button.dataset.next,
  );
}

function shownSubject() {
  return turns.getTurns().present?.subject?.listed.map((point) => point.id);
}

/** What the server says of a drawn outline that it accepts. */
function made(areaId: string, release: string) {
  return {
    tool: 'make_area',
    status: 'OK',
    call_id: 'INVENTED-call',
    engine: 'embedded',
    release_id: release,
    blocks: [],
    facts: [],
    caveat_keys: [],
    payload: {
      area_id: areaId,
      units: {},
      snap_report: null,
      record: { anchor_cell: null, traffic: 'free_flow', shape: 'polygon' },
      outline: {
        type: 'Polygon',
        coordinates: [
          [
            [0, 0],
            [1, 0],
            [1, 1],
            [0, 0],
          ],
        ],
      },
      point_feature_ids: {},
    },
  };
}

/** The stand-in for the server: it accepts every drawn outline with this
 * identifier, under this release, once the gate is open. */
function server(areaId: string, release: string, gate?: Promise<void>) {
  registerFetch(async (path) => {
    await gate;
    return path === '/api/areas/shapes'
      ? { status: 201, json: async () => ({ shape_id: 'ab'.repeat(32) }) }
      : { status: 200, json: async () => made(areaId, release) };
  });
}

/** A real drawing of three points. */
function drawTriangle() {
  act(() => {
    dispatch({ type: 'select-tool', tool: 'polygon' });
    for (const [x, y] of TRIANGLE)
      dispatch({ type: 'pointer', x, y, pointerType: 'touch' });
  });
}

/** A press on the first point closes the drawing. */
function closeTriangle() {
  act(() => dispatch({ type: 'pointer', x: 40, y: 40, pointerType: 'touch' }));
}

async function drawAndAccept(areaId: string, release: string) {
  server(areaId, release);
  drawTriangle();
  closeTriangle();
  await act(async () => submitArea());
  expect(getArea().areaId, 'the drawn outline is accepted').toBe(areaId);
}

describe('a shape is a shape', () => {
  it('releases the previous site for a newly named place and restores it on Back', () => {
    const { container } = renderShell();
    ask({ key: 'invented_needs', values: { business: 'hotel' } });
    acceptShape(SHAPES[0]!, 'INVENTED-prior');
    ask({
      key: 'places_nearby',
      values: { business: 'hotel', place: 'west_bay' },
    });
    expect(turns.getTurns().present?.asked.areaId).toBeUndefined();
    expect(getArea().presented).toBeNull();
    press(backButton(container));
    expect(turns.getTurns().present?.asked.areaId).toBe('INVENTED-prior');
    expect(turns.getTurns().present?.asked.values.business).toBe('hotel');
  });
  it.each(SHAPES)(
    'FIX-T1 an accepted %s answers the question for an area; another one is another turn',
    (shape) => {
      const { container } = renderShell();
      ask({
        key: 'invented_needs',
        values: {},
        districts: ['INVENTED-district'],
      });
      expect(shownNeeds(container)).toEqual(['area']);
      acceptShape(shape, 'INVENTED-area-one');
      // The need for an area is met.
      expect(shownNeeds(container)).toEqual([]);
      expect(
        container.querySelector('[data-invented="invented_needs"]'),
      ).not.toBeNull();
      const first = turns.getTurns().present;
      expect(first?.asked.areaId).toBe('INVENTED-area-one');
      const former = seen.props.invented_needs;
      act(() => former?.onMap(inventedSubject(['INVENTED-a'])));
      act(() => turns.setPicked(first?.id ?? -1, 'INVENTED-a'));
      expect(turns.getTurns().present?.picked).toBe('INVENTED-a');
      // Another accepted area begins another turn, without the subject and
      // the pick of the former one.
      acceptShape(shape, 'INVENTED-area-two');
      const second = turns.getTurns().present;
      expect(second?.id).not.toBe(first?.id);
      expect(second?.asked.areaId).toBe('INVENTED-area-two');
      expect(second?.subject).toBeNull();
      expect(second?.picked).toBeNull();
      // A late subject of the former area is dropped.
      act(() => former?.onMap(inventedSubject(['INVENTED-late'])));
      expect(turns.getTurns().present?.subject).toBeNull();
      // Taking the area out asks for it again.
      press(
        container.querySelector('[data-kind="area"] [data-action="remove"]'),
      );
      expect(getArea().presented).toBeNull();
      expect(shownNeeds(container)).toEqual(['area']);
      expect(turns.getTurns().present?.asked.areaId).toBeUndefined();
      // Back brings it again.
      press(backButton(container));
      expect(getArea().areaId).toBe('INVENTED-area-two');
      expect(getArea().presented?.namedPlace ?? false).toBe(shape === 'place');
      expect(turns.getTurns().present?.asked.areaId).toBe('INVENTED-area-two');
      expect(shownNeeds(container)).toEqual([]);
      expect(shownKinds(container)).toContain('area');
    },
  );
});

describe('an area of another release does not come back', () => {
  async function twoReleases(container: HTMLElement, newer: string) {
    await drawAndAccept('INVENTED-area-old', 'INVENTED-release-old');
    ask({
      key: 'invented_needs',
      values: { business: 'cafe' },
      districts: ['INVENTED-district'],
    });
    const first = turns.getTurns().present;
    act(() =>
      seen.props.invented_needs?.onMap(inventedSubject(['INVENTED-a'])),
    );
    act(() => turns.setPicked(first?.id ?? -1, 'INVENTED-a'));
    // Choosing the tool leaves the older area: one turn without an area.
    await drawAndAccept('INVENTED-area-new', newer);
    expect(turns.getTurns().present?.asked.areaId).toBe('INVENTED-area-new');
    expect(page(container)?.dataset.question).toBe('invented_needs');
  }

  it.each([
    ['arrives before Back', 'before'],
    ['arrives after Back', 'after'],
    ['arrives and is withdrawn before Back', 'withdrawn'],
  ] as const)(
    'FIX-T2 Back to the area of the older release asks for the area anew: the layer of the new release %s',
    async (_name, order) => {
      const { container } = renderShell();
      await twoReleases(container, 'INVENTED-release-new');
      if (order !== 'after')
        act(() => registerLayers(NO_LAYERS, 'INVENTED-release-new'));
      if (order === 'withdrawn') act(() => registerLayers(null));
      // Back over the turn of the tool, then to the turn of the older area.
      press(backButton(container));
      press(backButton(container));
      const asksAnew = () => {
        expect(page(container)?.dataset.question).toBe('invented_needs');
        expect(shownValues(container)).toEqual({ business: 'cafe' });
        expect(getArea().presented, 'the area of the older release').toBeNull();
        expect(getArea().areaId).toBeUndefined();
        expect(selectedAreaRequest()).toBeNull();
        const shown = turns.getTurns().present;
        expect(shown?.asked.areaId).toBeUndefined();
        expect(shown?.subject).toBeNull();
        expect(shown?.picked).toBeNull();
        expect(shownNeeds(container)).toEqual(['area']);
        expect(turns.getTurns().past).toEqual([]);
      };
      asksAnew();
      if (order === 'after') {
        act(() => registerLayers(NO_LAYERS, 'INVENTED-release-new'));
        asksAnew();
      }
    },
  );

  it('restores an area with an unnamed release on Back', async () => {
    const { container } = renderShell();
    await drawAndAccept('INVENTED-old', '');
    ask({ key: 'invented_needs', values: {} });
    await drawAndAccept('INVENTED-new', 'INVENTED-other');
    press(backButton(container));
    press(backButton(container));
    expect(getArea().areaId).toBe('INVENTED-old');
    expect(turns.getTurns().present?.asked.areaId).toBe('INVENTED-old');
  });

  it('FIX-T2 brings an area of the same release back (counter-case)', async () => {
    const { container } = renderShell();
    await twoReleases(container, 'INVENTED-release-old');
    act(() => registerLayers(NO_LAYERS, 'INVENTED-release-old'));
    act(() => registerLayers(null));
    press(backButton(container));
    press(backButton(container));
    expect(getArea().areaId).toBe('INVENTED-area-old');
    expect(turns.getTurns().present?.asked.areaId).toBe('INVENTED-area-old');
    expect(shownSubject()).toEqual(['INVENTED-a']);
    expect(turns.getTurns().present?.picked).toBe('INVENTED-a');
    expect(shownNeeds(container)).toEqual([]);
  });
});

describe('a turn that comes back is a new turn', () => {
  it.each(['onMap', 'onOpen', 'onAsk', 'mark'] as const)(
    'FIX-T3 after Back the %s of the first drawing does nothing',
    (late) => {
      const { container } = renderShell();
      ask({ key: 'invented_column', values: {} });
      const first = turns.getTurns().present?.id;
      const drawn = seen.props.invented_column;
      act(() => drawn?.onMap(inventedSubject(['INVENTED-a', 'INVENTED-b'])));
      const mark = held.pick;
      expect(typeof mark).toBe('function');
      ask({ key: 'people_by_hour', values: {} });
      press(backButton(container));
      expect(page(container)?.dataset.question).toBe('invented_column');
      expect(shownSubject()).toEqual(['INVENTED-a', 'INVENTED-b']);
      if (late === 'onMap')
        act(() => drawn?.onMap(inventedSubject(['INVENTED-late'])));
      if (late === 'onOpen')
        act(() => drawn?.onOpen(factId(0), completeRegistry()));
      if (late === 'onAsk')
        act(() => drawn?.onAsk({ key: 'invented_sheet', values: {} }));
      if (late === 'mark') act(() => mark?.('INVENTED-a'));
      const shown = turns.getTurns().present;
      expect(page(container)?.dataset.question).toBe('invented_column');
      expect(shownSubject()).toEqual(['INVENTED-a', 'INVENTED-b']);
      expect(shown?.picked).toBeNull();
      expect(container.querySelector('[role="dialog"]')).toBeNull();
      expect(shown?.id, 'the number of the turn that came back').not.toBe(
        first,
      );
    },
  );

  it('FIX-T3 counts a press on a mark for the turn that drew it, and only for a point that its subject lists', () => {
    renderShell();
    ask({ key: 'invented_column', values: {} });
    act(() =>
      seen.props.invented_column?.onMap(
        inventedSubject(['INVENTED-a', 'INVENTED-b']),
      ),
    );
    act(() => held.pick?.('INVENTED-not-listed'));
    expect(turns.getTurns().present?.picked).toBeNull();
    act(() => held.pick?.('INVENTED-b'));
    expect(turns.getTurns().present?.picked).toBe('INVENTED-b');
  });
});

describe('one failing answer fails alone', () => {
  beforeEach(() => {
    // React reports every caught error itself; the page adds nothing to it.
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
  });

  for (const language of ['en', 'ar'] as const)
    for (const [key, room] of [
      ['people_by_hour', 'column'],
      ['land_prices', 'sheet'],
    ] as const)
      it(`FIX-T4 a part that throws in the ${room} room leaves the line, Back and the next questions (${language})`, () => {
        const { container } = renderShell(language);
        ask({ key, values: { business: 'cafe' } });
        expect(page(container)?.dataset.room).toBe(room);
        const next = nextShown(container);
        failing.add(key);
        expect(
          askSafely({ key, values: { business: 'cafe', when: 'evening' } }),
          'an error left the page',
        ).toBeNull();
        expect(page(container)?.dataset.question).toBe(key);
        expect(page(container)?.dataset.room).toBe(room);
        expect(failedText(container)).toBe(text(language, FAILED));
        expect(failedText(container)).toMatch(/\S/u);
        expect(container.querySelector('[data-invented]')).toBeNull();
        expect(shownValues(container)).toEqual({
          business: 'cafe',
          when: 'evening',
        });
        expect(backButton(container)).not.toBeNull();
        expect(nextShown(container)).toEqual(next);
        expect(document.body.textContent).not.toContain(THROWN);
        // The same question asked again draws normally.
        failing.delete(key);
        ask({ key, values: { business: 'cafe' } });
        expect(failedText(container)).toBeNull();
        expect(
          container.querySelector(`[data-invented="${key}"]`),
        ).not.toBeNull();
      });

  it('FIX-T4 takes the subject and the source of the failed turn away', () => {
    const { container } = renderShell();
    ask({ key: 'invented_column', values: {} });
    const id = turns.getTurns().present?.id ?? -1;
    const drawn = seen.props.invented_column;
    act(() => drawn?.onMap(inventedSubject(['INVENTED-a'])));
    press(container.querySelector('[data-invented-source]'));
    expect(container.querySelector('[role="dialog"]')).not.toBeNull();
    failing.add('invented_column');
    let thrown: unknown = null;
    try {
      act(() => turns.setPicked(id, 'INVENTED-a'));
    } catch (error) {
      thrown = error;
    }
    expect(thrown, 'an error left the page').toBeNull();
    expect(failedText(container)).toBe(text('en', FAILED));
    expect(turns.getTurns().present?.subject).toBeNull();
    expect(turns.getTurns().present?.picked).toBeNull();
    expect(container.querySelector('[role="dialog"]')).toBeNull();
    // What the failed drawing still answers changes nothing.
    act(() => drawn?.onMap(inventedSubject(['INVENTED-late'])));
    expect(turns.getTurns().present?.subject).toBeNull();
    expect(document.body.textContent).not.toContain(THROWN);
  });

  it('FIX-T4 recovers by a next question and by Back', () => {
    const { container } = renderShell();
    ask({ key: 'invented_column', values: {} });
    failing.add('people_by_hour');
    expect(
      askSafely({ key: 'people_by_hour', values: {} }),
      'an error left the page',
    ).toBeNull();
    expect(failedText(container)).toBe(text('en', FAILED));
    // A next question draws normally.
    press(container.querySelector('[data-next="land_prices"]'));
    expect(failedText(container)).toBeNull();
    expect(
      container.querySelector('[data-invented="land_prices"]'),
    ).not.toBeNull();
    // Back over the failing turn: it fails alone once more, and Back leads on.
    press(backButton(container));
    expect(page(container)?.dataset.question).toBe('people_by_hour');
    expect(failedText(container)).toBe(text('en', FAILED));
    press(backButton(container));
    expect(failedText(container)).toBeNull();
    expect(
      container.querySelector('[data-invented="invented_column"]'),
    ).not.toBeNull();
  });

  it('FIX-T4 a choice of districts that throws fails alone', () => {
    const { container } = renderShell();
    acceptShape('outline', 'INVENTED-area-c');
    held.choicesFail = true;
    expect(
      askSafely({ key: 'invented_needs', values: { business: 'cafe' } }),
      'an error left the page',
    ).toBeNull();
    expect(failedText(container)).toBe(text('en', FAILED));
    expect(shownKinds(container)).toEqual(['business', 'area']);
    expect(backButton(container)).not.toBeNull();
    expect(document.body.textContent).not.toContain('INVENTED-thrown-detail');
    held.choicesFail = false;
    ask({ key: 'invented_needs', values: { business: 'cafe' } });
    expect(failedText(container)).toBeNull();
    expect(container.querySelector('[data-invented-choices]')).not.toBeNull();
  });
});

function mapHandle() {
  return {
    remove: vi.fn(),
    mountOverlay: vi.fn(),
    bind: vi.fn(),
    unbind: vi.fn(),
    project: ({
      longitude,
      latitude,
    }: {
      longitude: number;
      latitude: number;
    }) => ({ x: longitude * 10, y: latitude * 10 }),
    unproject: () => ({ longitude: 0, latitude: 0 }),
    suspendGestures: vi.fn(),
    restoreGestures: vi.fn(),
    centre: () => ({ longitude: 0, latitude: 0 }),
    bindView: vi.fn(),
    unbindView: vi.fn(),
  };
}

const SOURCES = creditSources('src-invented-a', 'src-invented-b').map(
  layerSourceRow,
);

const LISTED: MapSubject = {
  districts: [],
  listed: [
    { id: 'INVENTED-one', position: [51.5, 25.3] },
    { id: 'INVENTED-two', position: [51.6, 25.4] },
  ],
  selected: null,
  sources: SOURCES,
};

async function readyStage(subject: MapSubject) {
  const map = mapHandle();
  const view = render(
    <Stage
      language="en"
      theme="light"
      extractUrl="/INVENTED.pmtiles"
      mapStarter={() => map}
      subject={subject}
      onPickSubject={vi.fn()}
      compactControls
    />,
  );
  await waitFor(() =>
    expect(
      view.container.querySelector('.stage')?.getAttribute('data-state'),
    ).toBe('ready'),
  );
  return view;
}

function creditsOf(container: HTMLElement) {
  return [
    ...container.querySelectorAll<HTMLElement>(
      '[data-part="attribution"] [data-source]',
    ),
  ].map((credit) => credit.dataset.source);
}

describe('no mark without its credit', () => {
  it('FIX-T5 draws no listed point of a subject that brings no source', async () => {
    const { container, unmount } = await readyStage({ ...LISTED, sources: [] });
    expect(
      container.querySelectorAll('[data-subject-point]'),
      'marks without a credit',
    ).toHaveLength(0);
    expect(container.querySelector('[data-part="answer-subject"]')).toBeNull();
    expect(creditsOf(container)).toEqual([]);
    unmount();
    // With its sources the same subject stands with every credit.
    const drawn = await readyStage(LISTED);
    expect(
      drawn.container.querySelectorAll('[data-subject-point]'),
    ).toHaveLength(2);
    expect(creditsOf(drawn.container)).toEqual([
      'src-invented-a',
      'src-invented-b',
    ]);
  });

  for (const language of ['en', 'ar'] as const)
    it(`FIX-T5 keeps the credits of the subject beside the credit of the photoreal view (${language})`, () => {
      const { container } = render(
        <MapCredits
          language={language}
          mode="photoreal"
          credit="INVENTED-view-credit"
          subject={LISTED}
        />,
      );
      expect(
        container.querySelector('[data-part="attribution"]')?.textContent,
      ).toContain('INVENTED-view-credit');
      expect(creditsOf(container)).toEqual([
        'src-invented-a',
        'src-invented-b',
      ]);
    });

  it('FIX-T5 names no credit for an empty list of sources, in each view (counter-case)', () => {
    for (const mode of ['open', 'satellite', 'photoreal'] as const) {
      const { container, unmount } = render(
        <MapCredits
          language="en"
          mode={mode}
          credit="INVENTED-view-credit"
          subject={{ ...LISTED, sources: [] }}
        />,
      );
      expect(creditsOf(container)).toEqual([]);
      unmount();
    }
  });
});

describe('Back from the first answer', () => {
  it('FIX-T6 ends the drawing that was sent: its late reply sets no area', async () => {
    const { container } = renderShell();
    ask({ key: 'invented_column', values: {} });
    const gate = Promise.withResolvers<void>();
    server('INVENTED-area-late', 'INVENTED-release', gate.promise);
    drawTriangle();
    closeTriangle();
    let sent: Promise<void> = Promise.resolve();
    act(() => {
      sent = submitArea();
    });
    press(backButton(container));
    expect(page(container)).toBeNull();
    expect(scene(container)).toBe('opening');
    let changes = 0;
    const stop = subscribeArea(() => {
      changes += 1;
    });
    await act(async () => {
      gate.resolve();
      await sent;
    });
    stop();
    expect(getArea().presented, 'the late reply set an area').toBeNull();
    expect(getArea().areaId).toBeUndefined();
    expect(selectedAreaRequest()).toBeNull();
    expect(changes, 'the late reply changed the area state').toBe(0);
    // The opening has no drawing of the answer that was left.
    expect(getArea().session.vertices).toEqual([]);
    expect(turns.getTurns().present).toBeNull();
  });

  it('FIX-T6 gives back the area that was accepted before the first question', async () => {
    const { container } = renderShell();
    await drawAndAccept('INVENTED-area-before', 'INVENTED-release');
    const before = getArea().presented;
    ask({ key: 'invented_column', values: {} });
    expect(turns.getTurns().present?.asked.areaId).toBe('INVENTED-area-before');
    // The same drawing is sent once more, and Back is pressed before the reply.
    const gate = Promise.withResolvers<void>();
    server('INVENTED-area-late', 'INVENTED-release', gate.promise);
    let sent: Promise<void> = Promise.resolve();
    act(() => {
      sent = submitArea();
    });
    press(backButton(container));
    await act(async () => {
      gate.resolve();
      await sent;
    });
    expect(page(container)).toBeNull();
    expect(scene(container)).toBe('opening');
    expect(getArea().areaId, 'the area before the first question').toBe(
      'INVENTED-area-before',
    );
    expect(getArea().presented).toBe(before);
  });

  it('FIX-T6 gives the opening back with the words in its field, its place and the focus', () => {
    const { container } = renderShell();
    const field = () =>
      container.querySelector<HTMLInputElement>(
        '.public-opening input[type="search"]',
      );
    expect(field()).not.toBeNull();
    fireEvent.change(field() as HTMLElement, {
      target: { value: 'health centres land prices' },
    });
    fireEvent.submit((field() as HTMLElement).closest('form') as HTMLElement);
    column(container).scrollTop = 80;
    expect(container.querySelector('[data-choice]')).toBeNull();
    press(container.querySelector('button[data-question=land_prices]'));
    expect(page(container)?.dataset.question).toBe('land_prices');
    press(backButton(container));
    expect(page(container)).toBeNull();
    expect(scene(container)).toBe('opening');
    expect(field()?.value, 'the words in the field of the opening').toBe(
      'health centres land prices',
    );
    expect(column(container).scrollTop).toBe(80);
    expect(document.activeElement).toBe(
      container.querySelector('button[data-question=land_prices]'),
    );
    press(container.querySelector('[data-topics]'));
    press(container.querySelector('[data-topic=land_prices]'));
    press(backButton(container));
    expect(document.activeElement).toBe(field());
  });
});

describe('the offline list of places from an answer', () => {
  function listButton(container: HTMLElement) {
    return [
      ...container.querySelectorAll<HTMLButtonElement>(
        '[data-part="ask-bar"] button',
      ),
    ].find((button) => button.textContent === text('en', 'atlas.list'));
  }

  it.each([
    ['pointer', 1],
    ['keyboard', 0],
  ] as const)(
    'FIX-T7 opens by %s with the focus on it, and Back leads to the answer as it was',
    (_by, detail) => {
      const { container } = renderShell();
      acceptShape('outline', 'INVENTED-area-l');
      ask({ key: 'invented_column', values: { business: 'cafe' } });
      act(() =>
        seen.props.invented_column?.onMap(inventedSubject(['INVENTED-a'])),
      );
      column(container).scrollTop = 150;
      press(listButton(container), detail);
      const list = container.querySelector<HTMLInputElement>(
        '[data-picker="place"] input',
      );
      expect(list, 'the offline list of places').not.toBeNull();
      expect(document.activeElement).toBe(list);
      expect(page(container), 'the answer over the list').toBeNull();
      const back = backButton(container);
      expect(back).not.toBeNull();
      expect(back?.disabled).toBe(false);
      expect(back?.tabIndex).toBe(0);
      expect(back?.closest('[inert]')).toBeNull();
      // Back leads to the answer again as it was.
      press(back, detail);
      expect(page(container)?.dataset.question).toBe('invented_column');
      expect(shownValues(container)).toEqual({ business: 'cafe' });
      expect(shownSubject()).toEqual(['INVENTED-a']);
      expect(getArea().areaId).toBe('INVENTED-area-l');
      expect(column(container).scrollTop).toBe(150);
      expect(container.querySelector('[data-picker="place"]')).toBeNull();
      // And from the first answer Back still leads to the opening.
      press(backButton(container), detail);
      expect(page(container)).toBeNull();
      expect(scene(container)).toBe('opening');
    },
  );
});

describe('Escape does one thing', () => {
  it('FIX-T8 closes the drawer, makes the sheet small and only then gives the drawing up', () => {
    const { container } = renderShell();
    ask({ key: 'invented_column', values: {} });
    drawTriangle();
    const points = () => getArea().session.vertices.length;
    expect(points()).toBe(3);
    expect(getArea().session.phase).toBe('drawing');
    // In the source drawer: the drawer closes, the drawing stays.
    press(container.querySelector('[data-invented-source]'));
    const drawer = container.querySelector<HTMLElement>('[role="dialog"]');
    expect(drawer).not.toBeNull();
    act(() => {
      fireEvent.keyDown(drawer?.querySelector('button') as HTMLElement, {
        key: 'Escape',
      });
    });
    expect(container.querySelector('[role="dialog"]')).toBeNull();
    expect(points(), 'the points after Escape in the drawer').toBe(3);
    expect(getArea().session.phase).toBe('drawing');
    // In the opened sheet: the sheet becomes small, the drawing stays.
    const toggle = container.querySelector<HTMLElement>('.sheet-toggle');
    press(toggle);
    const sheet = () => container.querySelector<HTMLElement>('.answer-sheet');
    expect(sheet()?.dataset.expanded).toBe('true');
    act(() => {
      fireEvent.keyDown(backButton(container) as HTMLElement, {
        key: 'Escape',
      });
    });
    expect(sheet()?.dataset.expanded).toBe('false');
    expect(points(), 'the points after Escape in the sheet').toBe(3);
    expect(getArea().session.phase).toBe('drawing');
    // On the map: the drawing is given up, as today.
    act(() => {
      fireEvent.keyDown(
        container.querySelector('[data-part="area-overlay"]') as HTMLElement,
        { key: 'Escape' },
      );
    });
    expect(points()).toBe(0);
    expect(getArea().session.phase).toBe('idle');
  });
});

type ModelArea = { id: string; release: string | null };
type ModelTurn = { asked: Asked; area: ModelArea | null };
type WalkModel = {
  past: ModelTurn[];
  present: ModelTurn | null;
  /** The area before the first question. */
  entry: ModelArea | null;
  accepted: ModelArea | null;
  newest: string | null;
};

function withArea(asked: Asked, area: ModelArea | null): Asked {
  const next = { ...asked };
  if (area) next.areaId = area.id;
  else delete next.areaId;
  return next;
}

/** The simple model of a walk with areas: a question never names another
 * area than the accepted one, and an area of an older release is left. */
function walkAsk(model: WalkModel, asked: Asked): WalkModel {
  return {
    ...model,
    past: model.present ? [...model.past, model.present] : model.past,
    present: { asked: withArea(asked, model.accepted), area: model.accepted },
    entry: model.present ? model.entry : model.accepted,
  };
}

function walkArea(model: WalkModel, area: ModelArea | null): WalkModel {
  const next = {
    ...model,
    accepted: area,
    newest: area?.release ?? model.newest,
  };
  if (!model.present || (area?.id ?? null) === (model.accepted?.id ?? null))
    return next;
  return walkAsk(next, model.present.asked);
}

function current(model: WalkModel, area: ModelArea | null): boolean {
  return !area?.release || !model.newest || area.release === model.newest;
}

function walkBack(model: WalkModel): WalkModel {
  const former = model.past[model.past.length - 1];
  const area = former ? former.area : model.entry;
  const accepted = current(model, area) ? area : null;
  if (!former)
    return { ...model, past: [], present: null, entry: null, accepted };
  return {
    ...model,
    past: model.past.slice(0, -1),
    present: { asked: withArea(former.asked, accepted), area: accepted },
    accepted,
  };
}

const NOTHING: WalkModel = {
  past: [],
  present: null,
  entry: null,
  accepted: null,
  newest: null,
};

describe('the history with areas of every shape and two releases', () => {
  it.each([5, 1226, 90210])(
    'FIX-T9 shows on a walk with seed %i what the model holds, and uses no number of a turn twice',
    async (seed) => {
      const { container } = renderShell();
      const random = seeded(seed);
      let model = NOTHING;
      const used = new Set<number>();
      let last: number | null = null;
      const counts: Record<string, number> = {};
      const count = (name: string) => {
        counts[name] = (counts[name] ?? 0) + 1;
      };
      for (let step = 0; step < 120; step += 1) {
        const roll = random();
        const present = model.present;
        const kinds = Object.keys(present?.asked.values ?? {}) as WalkKind[];
        const kind = kinds.length ? pick(random, kinds) : null;
        const change = kind
          ? container.querySelector(
              `[data-kind="${kind}"] [data-action="change"]`,
            )
          : null;
        if (!present || roll < 0.2) {
          const next = inventedAsked(random);
          ask(next);
          model = walkAsk(model, next);
          count('ask');
        } else if (roll < 0.3 && kind && change) {
          press(change);
          const choice = pick(random, [
            ...container.querySelectorAll<HTMLElement>(
              `[data-kind="${kind}"] [data-choice]`,
            ),
          ]);
          press(choice);
          model = walkAsk(
            model,
            withValue(present.asked, kind, choice.dataset.choice as string),
          );
          count('change');
        } else if (roll < 0.38 && kind) {
          press(
            container.querySelector(
              `[data-kind="${kind}"] [data-action="remove"]`,
            ),
          );
          model = walkAsk(model, withoutValue(present.asked, kind));
          count('out');
        } else if (roll < 0.52) {
          const shape = pick(random, SHAPES);
          const area = { id: `INVENTED-area-${step}`, release: null };
          acceptShape(shape, area.id);
          model = walkArea(model, area);
          count(shape);
        } else if (roll < 0.62) {
          const release = pick(random, [
            'INVENTED-release-one',
            'INVENTED-release-two',
          ]);
          const area = { id: `INVENTED-area-${step}`, release };
          // Choosing the tool leaves the accepted area first.
          model = walkArea(model, null);
          await drawAndAccept(area.id, release);
          model = walkArea(model, area);
          count(release);
        } else if (roll < 0.68 && present.asked.areaId !== undefined) {
          press(
            container.querySelector(
              '[data-kind="area"] [data-action="remove"]',
            ),
          );
          model = walkArea(model, null);
          count('area out');
        } else if (roll < 0.88) {
          press(backButton(container));
          model = walkBack(model);
          count('back');
        } else if (roll < 0.95) {
          press(container.querySelector('[data-action="language"]'));
          count('language');
        } else {
          press(
            [...container.querySelectorAll('button')].find((button) =>
              [
                text('en', 'opening.reset'),
                text('ar', 'opening.reset'),
              ].includes(button.textContent ?? ''),
            ),
          );
          model = NOTHING;
          count('over');
        }
        const shown = turns.getTurns();
        expect(page(container)?.dataset.question ?? null).toBe(
          model.present?.asked.key ?? null,
        );
        expect(shownValues(container)).toEqual(
          model.present?.asked.values ?? {},
        );
        expect(shown.present?.asked ?? null).toEqual(
          model.present?.asked ?? null,
        );
        expect(shown.past.map((turn) => turn.asked)).toEqual(
          model.past.map((turn) => turn.asked),
        );
        expect(
          getArea().presented?.showLayers ? getArea().areaId : undefined,
        ).toBe(model.accepted?.id);
        const id = shown.present?.id ?? null;
        if (id !== last && id !== null) {
          expect(used.has(id), `the number ${id} of a turn is used twice`).toBe(
            false,
          );
          used.add(id);
        }
        last = id;
      }
      for (const name of [
        'ask',
        'change',
        'out',
        ...SHAPES,
        'INVENTED-release-one',
        'INVENTED-release-two',
        'area out',
        'back',
        'language',
        'over',
      ])
        expect(counts[name] ?? 0, name).toBeGreaterThan(0);
    },
  );
});

/** An identifier of a point holds its coordinates. */
const POINT = 'INVENTED-point:51.53127,25.28641:250';
const POINT_PARTS = [POINT, '51.53127', '25.28641'];

/** Whether a value holds the identifier, objects looked through to their
 * depth. */
function holdsPoint(value: unknown, seenObjects = new Set<object>()): boolean {
  if (typeof value === 'string')
    return POINT_PARTS.some((part) => value.includes(part));
  if (typeof value === 'number') return holdsPoint(String(value));
  if (typeof value !== 'object' || value === null) return false;
  if (seenObjects.has(value)) return false;
  seenObjects.add(value);
  if (value instanceof Error)
    return [value.message, value.stack, value.cause].some((part) =>
      holdsPoint(part, seenObjects),
    );
  const members =
    value instanceof Map || value instanceof Set
      ? [...value.entries()]
      : [...Object.keys(value), ...Object.values(value)];
  return members.some((member) => holdsPoint(member, seenObjects));
}

function watchConsole(): unknown[] {
  const said: unknown[] = [];
  for (const level of ['log', 'info', 'warn', 'error', 'debug'] as const)
    vi.spyOn(console, level).mockImplementation((...parts: unknown[]) => {
      said.push(parts);
    });
  return said;
}

/** The places where the identifier was found, by the name of the place. */
function pointLeaks(said: unknown[]): string[] {
  const elements = [...document.querySelectorAll('*')];
  const stored = (storage: Storage) => Object.entries({ ...storage });
  const places: Record<string, unknown> = {
    attribute: elements.flatMap((element) =>
      [...element.attributes].map((attribute) => attribute.value),
    ),
    text: document.body.textContent,
    address: [location.href, history.state],
    storage: [stored(localStorage), stored(sessionStorage), document.cookie],
    title: document.title,
    console: said,
  };
  return Object.entries(places)
    .filter(([, found]) => holdsPoint(found))
    .map(([name]) => name);
}

function walkWithPoint(container: HTMLElement) {
  acceptShape('radius', POINT);
  ask({
    key: 'invented_needs',
    values: { business: 'cafe', when: 'evening' },
    districts: ['INVENTED-district'],
  });
  expect(turns.getTurns().present?.asked.areaId).toBe(POINT);
  expect(seen.props.invented_needs?.asked.areaId).toBe(POINT);
  act(() => seen.props.invented_needs?.onMap(inventedSubject(['INVENTED-a'])));
  press(container.querySelector('[data-invented-source]'));
  press(container.querySelector('[data-kind="when"] [data-action="remove"]'));
  ask({ key: 'people_by_hour', values: {} });
  press(container.querySelector('[data-action="language"]'));
  press(backButton(container));
  press(container.querySelector('[data-kind="area"] [data-action="remove"]'));
  press(backButton(container));
  expect(getArea().areaId).toBe(POINT);
}

describe('the identifier of a point stays in the memory of the page', () => {
  it('FIX-T10 stands in no attribute, text, address, storage, title or console argument', () => {
    const said = watchConsole();
    const { container } = renderShell();
    walkWithPoint(container);
    expect(pointLeaks(said)).toEqual([]);
  });

  it.each([
    [
      'attribute',
      () =>
        document
          .querySelector('[data-part="answer-page"]')
          ?.setAttribute('data-area', POINT),
    ],
    [
      'text',
      () =>
        document
          .querySelector('[data-part="answer-page"]')
          ?.append(`INVENTED ${POINT}`),
    ],
    ['address', () => history.replaceState(null, '', `/?area=${POINT}`)],
    ['address', () => history.replaceState({ held: [{ area: POINT }] }, '')],
    ['storage', () => sessionStorage.setItem('INVENTED', POINT)],
    ['title', () => (document.title = `INVENTED ${POINT}`)],
    [
      'console',
      () =>
        console.info('INVENTED', { held: [{ area: new Map([[POINT, 1]]) }] }),
    ],
    ['console', () => console.warn(new Error(`INVENTED ${POINT}`))],
    ['console', () => console.debug({ at: [51.53127, 25.28641] })],
  ] as const)('FIX-T10 names a planted leak into the %s', (place, plant) => {
    const said = watchConsole();
    const { container } = renderShell();
    walkWithPoint(container);
    expect(pointLeaks(said)).toEqual([]);
    plant();
    expect(pointLeaks(said)).toEqual([place]);
  });
});
