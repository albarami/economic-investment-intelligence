// @vitest-environment jsdom
/**
 * S3-T10 box 9: drawing an area offers a named-area choice and
 * click-to-place vertices; every drag has a single-pointer alternative and
 * the whole flow runs from the keyboard. Invented fixtures only.
 */
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { FetchLike } from '../../src/api/areas';
import { ARROW_STEP_PX } from '../../src/controls/draw-session';
import { text, type Language } from '../../src/i18n';
import { PublicStory } from '../../src/journeys/PublicStory';
import { AnswerShell } from '../../src/shell/AnswerShell';
import {
  dispatch,
  registerFetch,
  registerPort,
  releaseAreaClient,
  releasePort,
  submitArea,
} from '../../src/state/area-actions';
import { clearArea, getArea } from '../../src/state/store';
import { plainPort } from '../fixtures/plain-port';

const CANDIDATE = {
  kind: 'place',
  key: 'district:INVENTED-plaza',
  label_en: 'INVENTED-Plaza',
  label_ar: 'ساحة مخترعة',
  place_kind: 'district',
  within: null,
  source: 'gazetteer',
  match: 'exact',
  source_id: 'src-invented',
};
const NEXT_CANDIDATE = {
  ...CANDIDATE,
  key: 'district:INVENTED-harbour',
  label_en: 'INVENTED-Harbour',
  label_ar: 'ميناء مخترع',
};
const CREDIT = {
  sourceId: 'src-invented',
  kind: 'public_dataset',
  inputClass: 'public',
  publisher: 'INVENTED-publisher',
  datasetOrPage: 'INVENTED-dataset',
  licenceOrTerms: 'INVENTED-licence',
  licenceBasis: 'dataset',
  termsWords: 'INVENTED terms',
  termsReadOn: '2026-04-05',
  retrievalDate: '2026-01-02',
  sha256: 'ab'.repeat(32),
};

function made(status: string) {
  return {
    tool: 'make_area',
    call_id: 'INVENTED-call',
    engine: 'embedded',
    status,
    blocks: [],
    facts: [],
    caveat_keys: [],
    release_id: 'INVENTED-release',
    payload: {
      area_id: 'INVENTED-area',
      outline: { type: 'Circle', coordinates: [0.5, 0.5], radius_m: 250 },
      units: {},
      snap_report: null,
      point_feature_ids: { public_places: [] },
      record: { anchor_cell: null, traffic: 'free_flow', shape: 'radius' },
    },
  };
}

let token = 0;
let areaCalls: { path: string; body: unknown }[] = [];

beforeEach(() => {
  clearArea();
  token = registerPort(plainPort(320, 320));
  areaCalls = [];
  const client: FetchLike = async (path, init) => {
    areaCalls.push({ path, body: JSON.parse(String(init.body)) });
    return { status: 200, json: async () => made('OK') };
  };
  registerFetch(client);
  vi.stubGlobal('fetch', async (url: string) => {
    if (url === '/api/tools/resolve')
      return new Response(
        JSON.stringify({
          ...made('OK'),
          tool: 'resolve',
          payload: {
            candidates: [CANDIDATE, NEXT_CANDIDATE],
            sources: [CREDIT],
          },
        }),
        { status: 200 },
      );
    return new Response('{}', { status: 404 });
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  clearArea();
  releasePort(token);
  releaseAreaClient();
});

function mount(language: Language) {
  return render(
    <AnswerShell language={language} theme="light" extractUrl={null} />,
  );
}

/** The mounted area scene: the story's selection beside the drawing tools. */
function mountScene(language: Language) {
  return render(
    <AnswerShell
      language={language}
      theme="light"
      extractUrl={null}
      renderBrief={(open) => (
        <PublicStory
          language={language}
          registry={null}
          cards={[]}
          pending={false}
          failed={false}
          onRun={() => undefined}
          onOpen={open}
          onReset={() => undefined}
        />
      )}
    />,
  );
}

function scene(container: HTMLElement): HTMLElement {
  const node = container.querySelector<HTMLElement>('[data-scene="area"]');
  expect(node).not.toBeNull();
  return node!;
}

/** Searches with the real picker and takes the named candidate. */
async function choosePlace(
  group: HTMLElement,
  language: Language,
  candidate: typeof CANDIDATE,
) {
  const input = within(group).getByLabelText(text(language, 'draw.namedPlace'));
  fireEvent.change(input, {
    target: {
      value: language === 'ar' ? candidate.label_ar : candidate.label_en,
    },
  });
  fireEvent.submit(input.closest('form')!);
  await waitFor(() =>
    expect(
      group.querySelector(`[data-candidate="${candidate.key}"]`),
    ).not.toBeNull(),
  );
  fireEvent.click(group.querySelector(`[data-candidate="${candidate.key}"]`)!);
}

describe.each(['en', 'ar'] as const)('drawing an area in %s', (language) => {
  it('offers a named-area choice beside the drawing tools', () => {
    const { container } = mountScene(language);
    const group = scene(container);
    expect(group.querySelector('[data-picker="place"]')).not.toBeNull();
    expect(
      within(group).getByLabelText(text(language, 'draw.namedPlace')),
    ).toBeInstanceOf(HTMLInputElement);
    const drawing = container.querySelector('.drawing-disclosure');
    expect(drawing?.querySelector('summary')?.textContent).toBe(
      text(language, 'draw.tools'),
    );
    expect(
      within(drawing as HTMLElement).getByRole('button', {
        name: text(language, 'draw.polygon'),
      }),
    ).toBeDefined();
  });

  it('chooses a named area from the keyboard alone and posts only its key', async () => {
    const { container } = mountScene(language);
    const group = scene(container);
    const input = within(group).getByLabelText(
      text(language, 'draw.namedPlace'),
    );
    input.focus();
    fireEvent.change(input, {
      target: {
        value: language === 'ar' ? CANDIDATE.label_ar : CANDIDATE.label_en,
      },
    });
    // Enter in a form field submits its form; native buttons take Enter and Space.
    fireEvent.submit(input.closest('form')!);
    const choice = await waitFor(() => {
      const node = group.querySelector<HTMLButtonElement>(
        `[data-candidate="${CANDIDATE.key}"]`,
      );
      expect(node).not.toBeNull();
      return node!;
    });
    expect(choice.tagName).toBe('BUTTON');
    fireEvent.click(choice);
    const selected = group.querySelector('[data-part="place-selected"]');
    expect(selected?.textContent).toContain(
      language === 'ar' ? CANDIDATE.label_ar : CANDIDATE.label_en,
    );
    const preset = group.querySelector<HTMLButtonElement>(
      '[data-place-preset="distance-a"]',
    );
    expect(preset?.tagName).toBe('BUTTON');
    await act(async () => {
      fireEvent.click(preset!);
    });
    expect(areaCalls.map((call) => call.path)).toEqual([
      '/api/tools/make_area',
    ]);
    expect(areaCalls[0]?.body).toEqual({
      place_key: CANDIDATE.key,
      mode: 'distance',
      cutoff: 250,
    });
    expect(getArea().presented).toMatchObject({ namedPlace: true });
  });

  it('drops the area of the first place when another place is chosen', async () => {
    const { container } = mountScene(language);
    const group = scene(container);
    const choose = (candidate: typeof CANDIDATE) =>
      choosePlace(group, language, candidate);
    const next = () =>
      group.querySelector<HTMLButtonElement>('[data-action="story-next"]')!;
    await choose(CANDIDATE);
    await act(async () => {
      fireEvent.click(group.querySelector('[data-place-preset="distance-a"]')!);
    });
    expect(next().disabled).toBe(false);
    // The same place again is no other place.
    await choose(CANDIDATE);
    expect(next().disabled).toBe(false);
    await choose(NEXT_CANDIDATE);
    expect(
      group.querySelector('[data-part="place-selected"]')?.textContent,
    ).toContain(
      language === 'ar' ? NEXT_CANDIDATE.label_ar : NEXT_CANDIDATE.label_en,
    );
    expect(getArea().presented).toBeNull();
    expect(next().disabled).toBe(true);
  });

  it('drops a drawing on its way when a place is chosen', async () => {
    const { container } = mountScene(language);
    let finish!: (reply: Awaited<ReturnType<FetchLike>>) => void;
    registerFetch(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    const drawn = () => [
      container.querySelectorAll('[data-part="progress-ring"]').length,
      container.querySelectorAll('[data-part="knob"]').length,
    ];
    act(() => {
      dispatch({ type: 'select-tool', tool: 'polygon' });
      for (const [x, y] of [
        [20, 20],
        [150, 20],
        [150, 150],
        [20, 20],
      ] as const)
        dispatch({ type: 'pointer', x, y, pointerType: 'mouse' });
    });
    expect(drawn()).toEqual([1, 3]);
    let sent!: Promise<void>;
    act(() => {
      sent = submitArea();
    });
    await choosePlace(scene(container), language, NEXT_CANDIDATE);
    expect(drawn()).toEqual([0, 0]);
    await act(async () => {
      finish({
        status: 201,
        json: async () => ({ shape_id: 'ab'.repeat(32) }),
      });
      await sent;
    });
    expect(drawn()).toEqual([0, 0]);
    expect(getArea().presented).toBeNull();
  });

  it('places vertices by single clicks and moves one by select-then-click', () => {
    mount(language);
    fireEvent.click(
      screen.getByRole('button', { name: text(language, 'draw.polygon') }),
    );
    const overlay = document.querySelector('.area-overlay')!;
    for (const [clientX, clientY] of [
      [40, 40],
      [120, 40],
      [120, 120],
    ] as const)
      fireEvent.pointerDown(overlay, {
        isPrimary: true,
        pointerType: 'mouse',
        button: 0,
        clientX,
        clientY,
      });
    expect(getArea().session.vertices).toHaveLength(3);
    const knobs = () =>
      screen.getAllByRole('button', { name: text(language, 'draw.vertex') });
    fireEvent.click(knobs()[0]!);
    expect(getArea().session.closed).toBe(true);
    const before = getArea().session.vertices[1]!;
    fireEvent.click(knobs()[1]!);
    expect(getArea().session.selectedKnob).toBe(1);
    expect(screen.getByRole('status').textContent).toBe(
      text(language, 'draw.moveVertex'),
    );
    fireEvent.pointerDown(overlay, {
      isPrimary: true,
      pointerType: 'mouse',
      button: 0,
      clientX: 200,
      clientY: 200,
    });
    const after = getArea().session.vertices;
    expect(after).toHaveLength(3);
    expect(after[1]!.id).toBe(before.id);
    expect(after[1]).not.toEqual(before);
    expect(getArea().session.selectedKnob).toBeNull();
  });

  it('draws, closes and moves a vertex from the keyboard alone', () => {
    mount(language);
    fireEvent.click(
      screen.getByRole('button', { name: text(language, 'draw.polygon') }),
    );
    const hair = () =>
      screen.getByRole('button', { name: text(language, 'draw.crosshair') });
    for (const key of ['Enter', 'ArrowRight', 'Enter', 'ArrowDown', 'Enter'])
      fireEvent.keyDown(hair(), { key });
    const knobs = () =>
      screen.getAllByRole('button', { name: text(language, 'draw.vertex') });
    fireEvent.focus(knobs()[0]!);
    fireEvent.keyDown(knobs()[0]!, { key: 'Enter' });
    expect(getArea().session.closed).toBe(true);
    const port = plainPort(320, 320);
    const before = port.project(getArea().session.vertices[1]!);
    fireEvent.focus(knobs()[1]!);
    fireEvent.keyDown(knobs()[1]!, { key: 'ArrowDown' });
    const after = port.project(getArea().session.vertices[1]!);
    expect(after.x).toBeCloseTo(before.x, 6);
    expect(after.y).toBeCloseTo(before.y + ARROW_STEP_PX, 6);
  });
});
