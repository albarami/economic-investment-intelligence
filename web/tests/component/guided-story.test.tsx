// @vitest-environment jsdom
// R1-TOPBAR: the Guided story has its own start (S3-T10, decision 0042 item 7).
// Each step brings forward an existing control of the mounted shell.
import { readFileSync } from 'node:fs';
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from '@testing-library/react';
import { afterEach, beforeEach, expect, it, onTestFinished, vi } from 'vitest';
import * as layers from '../../src/api/public-layer';
import * as opening from '../../src/api/public-opening';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import type { Fact } from '../../src/facts/types';
import { text } from '../../src/i18n';
import { PublicStory } from '../../src/journeys/PublicStory';
import * as picker from '../../src/journeys/ResolvePicker';
import {
  GUIDED_STEPS,
  guidedSteps,
  showGuidedStep,
} from '../../src/journeys/GuidedStory';
import type { LayerPayload } from '../../src/stage/layers/payload';
import {
  dispatch,
  registerPort,
  releaseAreaClient,
  releasePort,
  resetArea,
  submitArea,
  submitPlaceArea,
} from '../../src/state/area-actions';
import { getArea } from '../../src/state/store';
import replies from '../fixtures/public-layer-responses.json';
import {
  InventedResolvePicker,
  registerInventedArea,
} from '../fixtures/mounted-story';
import { plainPort } from '../fixtures/plain-port';
import { answersTo } from '../fixtures/press';
import { contextInput, contextPayloads } from '../fixtures/public-context';
import { routeInput, routeRegistry } from '../fixtures/public-route-registry';

vi.mock('../../src/api/release', () => ({
  loadBasemapUrl: async () => null,
}));

const scrolled = vi.fn();
const picked = vi.fn();
let port = 0;

beforeEach(() => {
  vi.spyOn(picker, 'ResolvePicker').mockImplementation(InventedResolvePicker);
  Element.prototype.scrollIntoView = scrolled;
  HTMLSelectElement.prototype.showPicker = picked;
});

afterEach(() => {
  cleanup();
  resetArea();
  releasePort(port);
  port = 0;
  releaseAreaClient();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  scrolled.mockReset();
  picked.mockReset();
  history.replaceState(null, '', '/');
});

function start(language: 'en' | 'ar' = 'en', map = true) {
  history.replaceState(null, '', '/?lang=' + language);
  vi.stubGlobal('fetch', async () => ({ ok: false }));
  registerInventedArea();
  if (map) port = registerPort(plainPort(320, 320));
  const view = render(<MountedPublicShell extractUrl={null} />);
  fireEvent.click(
    view.container.querySelector('[data-action="guided-story"]')!,
  );
  return view;
}

function current(container: HTMLElement): string | null {
  return container
    .querySelector('[data-part="guided"]')!
    .getAttribute('data-guided-step');
}

function move(name: 'Next' | 'Back' | 'التالي' | 'السابق') {
  fireEvent.click(screen.getByRole('button', { name }));
}

/** The real control each step must bring forward. */
function expectStep(container: HTMLElement, key: string) {
  expect(current(container)).toBe(key);
  const focused = document.activeElement;
  if (key === 'place')
    expect(focused).toBe(screen.getByLabelText('INVENTED-place-search'));
  if (key === 'area') {
    const disclosure = container.querySelector<HTMLDetailsElement>(
      '.drawing-disclosure',
    )!;
    expect(disclosure.open).toBe(true);
    expect(focused).toBe(disclosure.querySelector('[data-tool]'));
  }
  if (key === 'layers') {
    const select = container.querySelector('.layer-chooser select');
    expect(focused).toBe(select);
    expect(picked.mock.contexts.at(-1)).toBe(select);
  }
  if (key === 'answer')
    expect(scrolled.mock.contexts.at(-1)).toBe(
      container.querySelector('[data-action="story-next"]'),
    );
}

it('guides only place, area, layers and answer, in that order', () => {
  expect(GUIDED_STEPS.map((step) => step.key)).toEqual([
    'place',
    'area',
    'layers',
    'answer',
  ]);
});

it('refuses the retired activity step', () => {
  expect(() => guidedSteps([...GUIDED_STEPS, { key: 'activity' }])).toThrow(
    'guided_step_unprovided:activity',
  );
});

it('starts on its own first step, distinct from the question entry', () => {
  const view = start();
  expectStep(view.container, 'place');
  const steps = view.container.querySelectorAll('[data-part="guided"] li');
  expect([...steps].map((li) => li.getAttribute('data-step'))).toEqual(
    GUIDED_STEPS.map((step) => step.key),
  );
  expect(steps[0]!.getAttribute('aria-current')).toBe('step');
  expect(screen.queryByRole('button', { name: 'Back' })).toBeNull();
  // The question entry keeps its own path, with no step header.
  cleanup();
  vi.stubGlobal('fetch', async () => ({ ok: false }));
  const plain = render(<MountedPublicShell extractUrl={null} />);
  const question = screen.queryByRole('button', {
    name: 'I’m planning a factory. Where has power use grown?',
  });
  expect(question).not.toBeNull();
  fireEvent.click(question!);
  expect(plain.container.querySelector('[data-scene="area"]')).not.toBeNull();
  expect(plain.container.querySelector('[data-part="guided"]')).toBeNull();
});

it('brings forward each step’s control with Next, and again with Back', () => {
  const view = start();
  const keys = GUIDED_STEPS.map((step) => step.key);
  for (const key of keys.slice(1)) {
    move('Next');
    expectStep(view.container, key);
  }
  expect(screen.queryByRole('button', { name: 'Next' })).toBeNull();
  for (const key of keys.slice(0, -1).reverse()) {
    move('Back');
    expectStep(view.container, key);
  }
  expect(screen.queryByRole('button', { name: 'Back' })).toBeNull();
});

it('opens and focuses the drawing disclosure when no map offers its tools', () => {
  const view = start('en', false);
  move('Next');
  const disclosure = view.container.querySelector<HTMLDetailsElement>(
    '.drawing-disclosure',
  )!;
  expect(disclosure.querySelector('[data-tool]')).toBeNull();
  expect(disclosure.open).toBe(true);
  expect(document.activeElement).toBe(disclosure.querySelector('summary'));
});

it('leaves the answer action with its own prerequisites: disabled without them', () => {
  const view = start();
  for (let index = 1; index < GUIDED_STEPS.length; index += 1) move('Next');
  const answer = view.container.querySelector<HTMLButtonElement>(
    '[data-action="story-next"]',
  )!;
  expect(answer.disabled).toBe(true);
  expect(document.activeElement).not.toBe(answer);
  expect(view.container.querySelector('[role="alert"]')).toBeNull();
});

it('focuses the answer action once its own prerequisites are met', async () => {
  const view = start();
  await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
  for (let index = 1; index < GUIDED_STEPS.length; index += 1) move('Next');
  const answer = view.container.querySelector<HTMLButtonElement>(
    '[data-action="story-next"]',
  )!;
  expect(answer.disabled).toBe(false);
  expect(document.activeElement).toBe(answer);
});

it('keeps the layer chooser focused when the browser withholds its list', () => {
  picked.mockImplementation(() => {
    throw new DOMException('no gesture', 'NotAllowedError');
  });
  const view = start();
  const layers = GUIDED_STEPS.findIndex((step) => step.key === 'layers');
  for (let index = 1; index <= layers; index += 1) move('Next');
  expect(current(view.container)).toBe('layers');
  expect(document.activeElement).toBe(
    view.container.querySelector('.layer-chooser select'),
  );
});

it('rethrows any other failure of opening the list', () => {
  const root = document.createElement('div');
  root.innerHTML = '<label class="layer-chooser"><select></select></label>';
  document.body.append(root);
  picked.mockImplementation(() => {
    throw new TypeError('INVENTED-failure');
  });
  expect(() => showGuidedStep(root, 'layers')).toThrow('INVENTED-failure');
  root.remove();
});

it('does nothing when the step’s control is absent', () => {
  const root = document.createElement('div');
  document.body.append(root);
  const before = document.activeElement;
  showGuidedStep(root, 'place');
  expect(document.activeElement).toBe(before);
  expect(scrolled).not.toHaveBeenCalled();
  root.remove();
});

it('refuses a planted step for a scene this shell does not provide', () => {
  expect(() => guidedSteps([...GUIDED_STEPS, { key: 'suppliers' }])).toThrow(
    'guided_step_unprovided:suppliers',
  );
  expect(guidedSteps(GUIDED_STEPS)).toEqual(GUIDED_STEPS);
});

it('labels the steps in Arabic and lays them out right to left', () => {
  const view = start('ar');
  const guided = view.container.querySelector('[data-part="guided"]')!;
  expect(guided.closest('[dir="rtl"]')).not.toBeNull();
  expect(screen.getByRole('button', { name: 'التالي' })).not.toBeNull();
  expect(guided.querySelector('[aria-current="step"]')!.textContent).toBe(
    'اختر مكانًا',
  );
  expectStep(view.container, 'place');
});

/** The marker a list item would draw, from the shipped style sheet. */
function drawnMarker(container: HTMLElement): string {
  const list = container.querySelector('[data-part="guided"] ol')!;
  expect(list.getAttribute('role')).toBe('list');
  return getComputedStyle(list).listStyleType;
}

for (const language of ['en', 'ar'] as const)
  it(`draws no list marker, so no numeral, in either direction (${language})`, () => {
    const sheet = document.createElement('style');
    sheet.textContent = readFileSync('src/styles/answer.css', 'utf8');
    document.head.append(sheet);
    const view = start(language);
    expect(drawnMarker(view.container)).toBe('none');
    expect(
      view.container
        .querySelector('[data-part="guided"] [aria-current="step"]')!
        .getAttribute('data-step'),
    ).toBe('place');
    // A planted decimal marker is caught by the same check.
    const planted = document.createElement('style');
    planted.textContent = '.guided-story ol { list-style-type: decimal; }';
    document.head.append(planted);
    expect(drawnMarker(view.container)).toBe('decimal');
    planted.remove();
    sheet.remove();
  });

function guideStyles() {
  const styles = document.createElement('style');
  styles.textContent = readFileSync('src/atlas/guided.css', 'utf8');
  document.head.append(styles);
  onTestFinished(() => styles.remove());
}

function answerButton(container: HTMLElement) {
  return container.querySelector<HTMLButtonElement>(
    '[data-action="story-next"]',
  )!;
}

function marks(container: HTMLElement) {
  return [...container.querySelectorAll('[data-part="guided"] li')].map(
    (item) => item.querySelector('[role="img"]')?.getAttribute('aria-label'),
  );
}

async function drawArea() {
  await act(async () => {
    dispatch({ type: 'select-tool', tool: 'polygon' });
    for (const [x, y] of [
      [40, 40],
      [240, 40],
      [240, 200],
      [40, 40],
    ] as const)
      dispatch({ type: 'pointer', x, y, pointerType: 'mouse' });
    await submitArea();
  });
}

function serveView(
  sameRelease: boolean,
  visible = true,
  key: 'zone_electricity_growth' | 'night_lights' = 'zone_electricity_growth',
) {
  // The zone and the area fixtures come from different invented releases.
  const body = structuredClone(replies[key]) as unknown as {
    facts: Fact[];
    payload: LayerPayload;
  };
  const layer = body.payload.layers[0]!;
  layer.visible = visible;
  if (sameRelease) {
    const { releaseId } = contextInput().releases[0]!;
    for (const fact of body.facts) fact.release_id = releaseId;
  }
  vi.spyOn(layers, 'loadPublicLayer').mockResolvedValue({
    status: 'ok',
    input: routeInput(body),
    registry: routeRegistry(body),
    payload: body.payload,
  });
  return layer.features[0]!.feature_id;
}

const words = {
  en: {
    next: 'Next',
    back: 'Back',
    draw: 'Draw an area on the map',
    first: 'Start with a place',
    missing: 'Reading the map doesn’t choose a place or set the required area.',
    needed: 'An area is required.',
    byName: 'Choose a place and a size',
    pin: 'Choose a spot on the map',
    scope: 'This guide explores a single site through different map views.',
    around: 'Area around INVENTED-Garden',
    name: 'INVENTED-Garden',
    map: 'Explore the map',
    done: 'Done',
    open: 'Not done',
  },
  ar: {
    next: 'التالي',
    back: 'السابق',
    draw: 'ارسم منطقة على الخريطة',
    first: 'البدء باختيار مكان',
    missing: 'مجرّد تصفّح الخريطة لا يختار مكانًا ولا يحدّد المنطقة المطلوبة.',
    needed: 'يلزم تحديد المنطقة.',
    byName: 'اختر مكانًا وحدّد نطاقه',
    pin: 'اختيار نقطة على الخريطة',
    scope: 'في هذه الجولة نستكشف موقعًا واحدًا وما تعرضه الخريطة عنه.',
    around: 'المنطقة حول حديقة مخترعة',
    name: 'حديقة مخترعة',
    map: 'استكشف الخريطة',
    done: 'اكتملت',
    open: 'لم تكتمل',
  },
} as const;

for (const language of ['en', 'ar'] as const) {
  const copy = words[language];
  const { open, done } = copy;

  it(`explains the empty area step and disabled action (${language})`, () => {
    const { container } = start(language);
    move(copy.next);
    expectStep(container, 'area');
    const heading = container.querySelector('[data-step="area"]')!;
    expect(heading.textContent).toBe(copy.draw);
    expect(
      screen.queryByRole('button', {
        name: copy.back,
        description: copy.first,
      }),
    ).not.toBeNull();
    const answer = answerButton(container);
    expect(answer.disabled).toBe(true);
    expect(answer.nextElementSibling?.textContent).toBe(copy.missing);
    expect(
      screen.queryByRole('button', {
        name: text(language, 'story.next'),
        description: copy.missing,
      }),
    ).toBe(answer);
  });

  it(`names the chosen place only until a drawing replaces it (${language})`, async () => {
    const { container } = start(language);
    fireEvent.click(screen.getByRole('button', { name: 'INVENTED-place' }));
    move(copy.next);
    const step = container.querySelector('[data-step="area"]')!;
    expect(step.querySelector('bdi')?.textContent).toBe(copy.name);
    expect(step.textContent).toBe(copy.around);
    guideStyles();
    const repeated = container.querySelector('[data-part="place-selected"]')!;
    expect(getComputedStyle(repeated).display).toBe('none');
    expect(getComputedStyle(step).display).not.toBe('none');
    expect(screen.queryByText(copy.first)).toBeNull();
    expect(marks(container)).toEqual([done, open, open, open]);
    expect(answerButton(container).nextElementSibling?.textContent).toBe(
      copy.needed,
    );
    expect(screen.queryByText(copy.missing)).toBeNull();
    await drawArea();
    expect(step.textContent).not.toContain(copy.name);
    expect(container.querySelector('[data-part="place-selected"]')).toBeNull();
    expect(marks(container)).toEqual([open, done, open, open]);
  });

  it(`allows an area without a place and withdraws the reason (${language})`, async () => {
    const { container } = start(language);
    expect(
      screen
        .queryByRole('button', { name: copy.next })
        ?.hasAttribute('disabled'),
    ).toBe(false);
    move(copy.next);
    expect(current(container)).toBe('area');
    await drawArea();
    expect(getArea().presented?.showLayers).toBe(true);
    const answer = answerButton(container);
    expect(answer.disabled).toBe(false);
    expect(answer.hasAttribute('aria-describedby')).toBe(false);
    expect(screen.queryByText(copy.missing)).toBeNull();
    expect(screen.queryByText(copy.needed)).toBeNull();
    expect(marks(container)).toEqual([open, done, open, open]);
    move(copy.next);
    expectStep(container, 'layers');
    move(copy.next);
    expect(document.activeElement).toBe(answer);
  });

  it(`offers a pin after a search miss without replacing the miss (${language})`, async () => {
    vi.mocked(picker.ResolvePicker).mockRestore();
    const { container } = start(language);
    vi.stubGlobal('fetch', async () =>
      Response.json({
        tool: 'resolve',
        status: 'NO_DATA',
        engine: 'embedded',
        call_id: 'INVENTED-call',
        release_id: 'INVENTED-release',
        facts: [],
        blocks: [],
        caveat_keys: [],
        payload: null,
      }),
    );
    const field = screen.getByLabelText(text(language, 'draw.namedPlace'));
    fireEvent.change(field, { target: { value: 'INVENTED-Cloud' } });
    await act(async () => fireEvent.submit(field.closest('form')!));
    expect(screen.queryByText(text(language, 'draw.noMatch'))).not.toBeNull();
    expect(current(container)).toBe('place');
    const next = screen.queryByRole('button', {
      name: copy.next,
      description: copy.pin,
    });
    expect(next).not.toBeNull();
    fireEvent.click(next!);
    expectStep(container, 'area');
  });

  it.each([true, false])(
    `reads a zone without completing a step (${language}, same release %s)`,
    async (sameRelease) => {
      const zone = serveView(sameRelease);
      const { container } = start(language);
      await act(async () => undefined);
      expect(answersTo(container, zone)).toBe(true);
      expect(getArea().presented).toBeNull();
      expect(current(container)).toBe('place');
      expect(marks(container)).toEqual([open, open, open, open]);
      expect(screen.queryAllByText(copy.missing)).toHaveLength(1);
      move(copy.next);
      expect(marks(container)).toEqual([open, open, open, open]);
      expect(screen.queryAllByText(copy.missing)).toHaveLength(1);
      await drawArea();
      expect(!!getArea().filtered).toBe(sameRelease);
      expect(marks(container)).toEqual([
        open,
        done,
        sameRelease ? done : open,
        open,
      ]);
      fireEvent.click(
        screen.getByRole('button', {
          name: text(language, 'atlas.layer.hide'),
        }),
      );
      expect(marks(container)).toEqual([open, done, open, open]);
    },
  );

  it(`leaves the map step open when the supplied view is invisible (${language})`, async () => {
    serveView(true, false);
    const { container } = start(language);
    await drawArea();
    expect(getArea().filtered?.layers[0]?.visible).toBe(false);
    expect(marks(container)).toEqual([open, done, open, open]);
    expect(
      container.querySelector('[data-done="true"]')?.closest('li')?.dataset
        .step,
    ).toBe('area');
  });

  it(`leaves a hidden view incomplete while the clock retains it (${language})`, async () => {
    const { container } = start(language);
    serveView(true, true, 'night_lights');
    await act(async () =>
      fireEvent.change(container.querySelector('.layer-chooser select')!, {
        target: { value: 'night_lights' },
      }),
    );
    await drawArea();
    expect(marks(container)).toEqual([open, done, done, open]);
    fireEvent.click(
      screen.getByRole('button', {
        name: text(language, 'atlas.layer.hide'),
      }),
    );
    expect(getArea().filtered?.layers[0]?.key).toBe('night_lights');
    expect(marks(container)).toEqual([open, done, open, open]);
  });

  it(`returns to the search in one press with the scope at entry (${language})`, () => {
    const { container } = start(language);
    move(copy.next);
    expect(screen.queryByText(copy.scope)).toBeNull();
    move(copy.back);
    expectStep(container, 'place');
    const guide = container.querySelector('[data-part="guided"]')!;
    expect(guide.textContent).toContain(copy.scope);
    expect(guide.querySelector('[data-step="layers"]')?.textContent).toBe(
      copy.map,
    );
    expect(guide.textContent).not.toMatch(/\p{Nd}/u);
    expect(
      guide.closest(language === 'ar' ? '[dir="rtl"]' : '[dir="ltr"]'),
    ).not.toBeNull();
  });

  it(`offers the available route when the map is absent (${language})`, () => {
    const { container } = start(language, false);
    expect(screen.queryByText(copy.pin)).toBeNull();
    move(copy.next);
    expect(container.querySelector('[data-step="area"]')?.textContent).toBe(
      copy.byName,
    );
    expect(answerButton(container).nextElementSibling?.textContent).toBe(
      copy.needed,
    );
    move(copy.back);
    expectStep(container, 'place');
  });

  it(`describes just the missing area beside an existing answer (${language})`, () => {
    port = registerPort(plainPort(320, 320));
    const panel = (pending: boolean) => (
      <div className="atlas">
        <PublicStory
          besideAnswer
          language={language}
          registry={null}
          cards={[]}
          pending={pending}
          failed={false}
          onRun={vi.fn()}
          onReset={vi.fn()}
          onOpen={vi.fn()}
        />
      </div>
    );
    const { container, rerender } = render(panel(false));
    guideStyles();
    const toggle = container.querySelector('.story-selection summary')!;
    fireEvent.click(toggle);
    expect(
      screen.queryByRole('button', {
        name: text(language, 'story.next'),
        description: copy.needed,
      }),
    ).toBe(answerButton(container));
    expect(screen.queryByText(copy.missing)).toBeNull();
    expect(container.querySelector('.guided-story')).toBeNull();
    const reason = answerButton(container).nextElementSibling!;
    expect(getComputedStyle(reason).display).not.toBe('none');
    fireEvent.click(toggle);
    expect(getComputedStyle(reason).display).toBe('none');
    rerender(panel(true));
    expect(screen.queryByText(copy.needed)).toBeNull();
    expect(screen.queryByRole('status')?.textContent).toBe(
      text(language, 'story.loading'),
    );
  });

  it(`keeps the loading words and completes only the displayed answer (${language})`, async () => {
    const result = Promise.withResolvers<opening.StoryEvidence>();
    vi.spyOn(opening, 'runPublicStory').mockReturnValue(result.promise);
    const { container } = start(language);
    await drawArea();
    const answer = answerButton(container);
    fireEvent.click(answer);
    expect(answer.disabled).toBe(true);
    expect(answer.nextElementSibling?.textContent).toBe(
      text(language, 'story.loading'),
    );
    expect(screen.queryByText(copy.missing)).toBeNull();
    expect(marks(container).at(-1)).toBe(copy.open);
    await act(async () =>
      result.resolve({
        chosenArea: 'INVENTED-area',
        input: contextInput(),
        cards: [contextPayloads[0]!],
        accountingPassed: true,
        rings: null,
      }),
    );
    expect(container.querySelector('[data-context-family]')).not.toBeNull();
    expect(marks(container).at(-1)).toBe(copy.done);
    act(() => dispatch({ type: 'escape' }));
    expect(marks(container).at(-1)).toBe(copy.open);
    expect(answer.nextElementSibling?.textContent).toBe(copy.missing);
  });
}
