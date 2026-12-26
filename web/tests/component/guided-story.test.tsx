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
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import {
  GUIDED_STEPS,
  guidedSteps,
  showGuidedStep,
} from '../../src/journeys/GuidedStory';
import {
  registerPort,
  releaseAreaClient,
  releasePort,
  resetArea,
  submitPlaceArea,
} from '../../src/state/area-actions';
import { registerInventedArea } from '../fixtures/mounted-story';
import { plainPort } from '../fixtures/plain-port';

vi.mock('../../src/api/release', () => ({
  loadBasemapUrl: async () => null,
}));

vi.mock('../../src/journeys/ResolvePicker', async () => ({
  ResolvePicker: (await import('../fixtures/mounted-story'))
    .InventedResolvePicker,
}));

const scrolled = vi.fn();
const picked = vi.fn();
let port = 0;

beforeEach(() => {
  Element.prototype.scrollIntoView = scrolled;
  HTMLSelectElement.prototype.showPicker = picked;
});

afterEach(() => {
  cleanup();
  resetArea();
  releasePort(port);
  port = 0;
  releaseAreaClient();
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

function move(name: 'Next' | 'Back') {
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
