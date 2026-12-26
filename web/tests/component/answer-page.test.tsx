// @vitest-environment jsdom
import { act, cleanup, fireEvent } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { text } from '../../src/i18n';
import { completeRegistry, factId } from '../fixtures/facts';
import { resetArea } from '../../src/state/area-actions';
import { getArea } from '../../src/state/store';
import {
  inventedAsked,
  inventedSubject,
  loadTurns,
  modelAsk,
  modelBack,
  pick,
  seeded,
  WALK_KINDS,
  withoutValue,
  withValue,
  type Model,
  type WalkKind,
} from '../support/answer-page';
import {
  acceptArea,
  forgetSeen,
  page,
  renderShell,
  seen,
  shownKinds,
  shownValues,
} from '../support/answer-shell';

vi.mock('../../src/api/release', () => ({ loadBasemapUrl: async () => null }));

const turns = await loadTurns();

function ask(asked: Parameters<typeof turns.ask>[0]) {
  act(() => turns.ask(asked));
}

function press(element: Element | null | undefined) {
  expect(element, 'the control to press').toBeTruthy();
  act(() => {
    (element as HTMLElement).focus();
    fireEvent.click(element as HTMLElement);
  });
}

function shell(container: HTMLElement) {
  return container.querySelector<HTMLElement>('.shell');
}

function column(container: HTMLElement) {
  return container.querySelector<HTMLElement>('.brief-column') as HTMLElement;
}

afterEach(() => {
  cleanup();
  act(() => {
    turns.startOver();
    resetArea();
  });
  forgetSeen();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
  delete document.documentElement.dataset.theme;
});

describe('the answer page', () => {
  for (const language of ['en', 'ar'] as const)
    it(`T1 opens a part in its room and keeps the one map (${language})`, () => {
      vi.stubGlobal('fetch', async () => ({ ok: false }));
      const { container } = renderShell(language);
      const map = container.querySelector('.stage');
      expect(map).not.toBeNull();
      ask({ key: 'invented_column', values: {} });
      expect(shell(container)?.dataset.answerRoom).toBe('column');
      expect(page(container)?.dataset.room).toBe('column');
      expect(page(container)?.getAttribute('dir')).toBe(
        language === 'ar' ? 'rtl' : 'ltr',
      );
      expect(
        container.querySelector('[data-invented="invented_column"]'),
      ).not.toBeNull();
      expect(container.querySelector('.stage')).toBe(map);
      ask({ key: 'invented_sheet', values: {} });
      expect(shell(container)?.dataset.answerRoom).toBe('sheet');
      expect(
        container.querySelector('[data-invented="invented_sheet"]'),
      ).not.toBeNull();
      expect(container.querySelector('.stage')).toBe(map);
      // One press brings the map back as it was, and one more the sheet.
      const room = container.querySelector('[data-action="answer-room"]');
      expect(room?.textContent).toBe(text(language, 'answer.room.map'));
      press(room);
      expect(shell(container)?.dataset.answerRoom).toBe('column');
      expect(container.querySelector('.stage')).toBe(map);
      expect(seen.mounts.invented_sheet).toBe(1);
      act(() => turns.back());
      expect(shell(container)?.dataset.answerRoom).toBe('column');
      expect(container.querySelector('.stage')).toBe(map);
    });

  it('T2 shows the sentence of an unknown key and of a key without a part', () => {
    vi.stubGlobal('fetch', async () => ({ ok: false }));
    const { container } = renderShell();
    for (const [key, sentence] of [
      ['INVENTED_unknown', 'There is no answer on the page yet.'],
      ['planned_rail', 'This page cannot answer with them yet.'],
    ] as const) {
      ask({ key, values: {} });
      const body = container.querySelector('[data-part="answer-body"]');
      expect(body?.textContent).toContain(sentence);
      expect(
        body?.querySelector('[data-part="answer-sentence"]'),
      ).not.toBeNull();
      expect(page(container)?.textContent).not.toMatch(/\p{Nd}/u);
      expect(container.querySelector('[data-invented]')).toBeNull();
    }
  });

  for (const language of ['en', 'ar'] as const)
    it(`shows for a question without figures its sentence, what would answer it and the short count (${language})`, () => {
      vi.stubGlobal('fetch', async () => ({ ok: false }));
      const { container } = renderShell(language, false);
      ask({
        key: 'people_by_hour',
        values: { business: 'cafe', place: 'here', when: 'evening' },
      });
      const body = container.querySelector('[data-part="answer-body"]');
      const words = (selector: string) =>
        [...(body?.querySelectorAll(selector) ?? [])].map(
          (node) => node.textContent,
        );
      expect(words('.answer-lead')).toEqual([
        language === 'ar'
          ? 'لا توجد بعد أرقام لعدد الناس هنا بحسب الساعة.'
          : 'There are no figures yet for the number of people here by hour.',
      ]);
      expect(words('[data-part="answer-would"] p')).toEqual([
        text(language, 'answer.would.figures'),
      ]);
      expect(words('[data-part="answer-test"] p')).toEqual([
        text(language, 'answer.test.lease'),
        text(language, 'answer.test.keep'),
      ]);
      // No cup is drawn, and no next question without an answer is offered.
      expect(container.querySelector('[data-subject-point]')).toBeNull();
      expect(
        [...container.querySelectorAll('[data-part="answer-next"] button')].map(
          (item) => item.getAttribute('data-next'),
        ),
      ).toEqual(['places_nearby']);
      expect(page(container)?.textContent).not.toMatch(/\p{Nd}/u);
      // Without the café the neutral words of the design stand there, and
      // without a place no count is proposed at all.
      ask({ key: 'people_by_hour', values: { place: 'here' } });
      expect(
        [...container.querySelectorAll('[data-part="answer-test"] p')].map(
          (node) => node.textContent,
        ),
      ).toEqual([
        text(language, 'answer.test.count'),
        text(language, 'answer.test.door'),
      ]);
      ask({ key: 'people_by_hour', values: {} });
      expect(container.querySelector('[data-part="answer-test"]')).toBeNull();
      ask({ key: 'verdict', values: {} });
      expect(container.querySelector('.answer-eyebrow')?.textContent).toBe(
        text(language, 'answer.decision'),
      );
      expect(container.querySelector('[data-part="answer-would"]')).toBeNull();
    });

  it('offers only the next questions that have an answer, and a press asks one', () => {
    vi.stubGlobal('fetch', async () => ({ ok: false }));
    const { container } = renderShell();
    ask({ key: 'site_check', values: { business: 'cafe' }, subject: 'x' });
    const next = [
      ...container.querySelectorAll<HTMLElement>('[data-next]'),
    ].map((button) => button.dataset.next);
    expect(next).toEqual(['land_prices']);
    press(container.querySelector('[data-next="land_prices"]'));
    expect(turns.getTurns().present?.asked).toEqual({
      key: 'land_prices',
      values: { business: 'cafe' },
    });
    expect(shell(container)?.dataset.answerRoom).toBe('sheet');
  });

  it('T3 shows exactly the values that are present; each changes and leaves alone', () => {
    vi.stubGlobal('fetch', async () => ({ ok: false }));
    const { container } = renderShell();
    acceptArea('INVENTED-area-a');
    ask({
      key: 'invented_column',
      values: { business: 'cafe', municipality: 'doha', when: 'evening' },
      districts: ['INVENTED-district'],
      period: 'INVENTED-period',
    });
    expect(shownKinds(container)).toEqual([
      'business',
      'municipality',
      'when',
      'area',
      'districts',
      'period',
    ]);
    expect(shownValues(container)).toEqual({
      business: 'cafe',
      municipality: 'doha',
      when: 'evening',
    });
    press(
      container.querySelector('[data-kind="business"] [data-action="change"]'),
    );
    press(
      container.querySelector('[data-kind="business"] [data-choice="hotel"]'),
    );
    expect(shownValues(container)).toEqual({
      business: 'hotel',
      municipality: 'doha',
      when: 'evening',
    });
    press(container.querySelector('[data-kind="when"] [data-action="remove"]'));
    expect(shownValues(container)).toEqual({
      business: 'hotel',
      municipality: 'doha',
    });
    expect(shownKinds(container)).toEqual([
      'business',
      'municipality',
      'area',
      'districts',
      'period',
    ]);
    press(
      container.querySelector('[data-kind="period"] [data-action="remove"]'),
    );
    press(container.querySelector('[data-kind="area"] [data-action="remove"]'));
    expect(shownKinds(container)).toEqual([
      'business',
      'municipality',
      'districts',
    ]);
    expect(getArea().presented).toBeNull();
    expect(turns.getTurns().present?.asked).toEqual({
      key: 'invented_column',
      values: { business: 'hotel', municipality: 'doha' },
      districts: ['INVENTED-district'],
    });
  });

  it('T4 asks for a needed area and needed districts one at a time', () => {
    vi.stubGlobal('fetch', async () => ({ ok: false }));
    const { container } = renderShell();
    const needs = () =>
      [
        ...container.querySelectorAll<HTMLElement>('[data-part="answer-need"]'),
      ].map((need) => need.dataset.need);
    ask({ key: 'invented_needs', values: {} });
    expect(needs()).toEqual(['area']);
    expect(container.querySelector('[data-invented]')).toBeNull();
    acceptArea('INVENTED-area-b');
    expect(needs()).toEqual(['districts']);
    expect(container.querySelector('[data-invented]')).toBeNull();
    const present = turns.getTurns().present;
    expect(present?.asked.areaId).toBe('INVENTED-area-b');
    act(() =>
      turns.askFrom(present?.id ?? -1, {
        ...(present?.asked ?? { key: '', values: {} }),
        districts: ['INVENTED-district'],
      }),
    );
    expect(needs()).toEqual([]);
    expect(
      container.querySelector('[data-invented="invented_needs"]'),
    ).not.toBeNull();
  });

  it('T5 shows only the present turn; subject, source and focus of the former go in the same render', () => {
    vi.stubGlobal('fetch', async () => ({ ok: false }));
    const { container } = renderShell();
    ask({ key: 'invented_column', values: {} });
    const former = seen.props.invented_column;
    act(() => former?.onMap(inventedSubject(['INVENTED-a', 'INVENTED-b'])));
    expect(turns.getTurns().present?.subject?.listed).toHaveLength(2);
    press(container.querySelector('[data-invented-source]'));
    expect(container.querySelector('[role="dialog"]')).not.toBeNull();
    const held = document.activeElement;
    ask({ key: 'people_by_hour', values: {} });
    expect(turns.getTurns().present?.subject ?? null).toBeNull();
    // What the new part saw when it was first laid out: nothing of the former.
    expect(seen.firstLayout.people_by_hour).toEqual({
      points: 0,
      drawer: false,
    });
    expect(container.querySelector('[role="dialog"]')).toBeNull();
    expect(held?.isConnected && document.activeElement === held).toBe(false);
    expect(document.activeElement).toBe(
      container.querySelector('[data-part="answer-title"]'),
    );
    // Two replies in the wrong order: the present one first, the former after.
    act(() =>
      seen.props.people_by_hour?.onMap(inventedSubject(['INVENTED-now'])),
    );
    act(() => former?.onMap(inventedSubject(['INVENTED-late'])));
    act(() => former?.onAsk({ key: 'invented_sheet', values: {} }));
    act(() => former?.onOpen(factId(0), completeRegistry()));
    expect(page(container)?.dataset.question).toBe('people_by_hour');
    expect(
      turns.getTurns().present?.subject?.listed.map((point) => point.id),
    ).toEqual(['INVENTED-now']);
    expect(container.querySelector('[role="dialog"]')).toBeNull();
  });

  it('T6 goes back over three turns with their areas, values, places and focus, then starts over', () => {
    vi.stubGlobal('fetch', async () => ({ ok: false }));
    const { container } = renderShell();
    acceptArea('INVENTED-area-one');
    ask({ key: 'invented_column', values: { business: 'cafe' } });
    act(() =>
      seen.props.invented_column?.onMap(inventedSubject(['INVENTED-a'])),
    );
    column(container).scrollTop = 120;
    press(
      container.querySelector('[data-kind="business"] [data-action="change"]'),
    );
    press(
      container.querySelector('[data-kind="business"] [data-choice="hotel"]'),
    );
    acceptArea('INVENTED-area-two');
    column(container).scrollTop = 340;
    container.querySelector<HTMLElement>('[data-invented-source]')?.focus();
    ask({ key: 'people_by_hour', values: { when: 'evening' } });
    acceptArea('INVENTED-area-three');
    expect(column(container).scrollTop).toBe(0);
    press(container.querySelector('[data-invented-source]'));
    expect(container.querySelector('[role="dialog"]')).not.toBeNull();

    act(() => turns.back());
    expect(container.querySelector('[role="dialog"]')).toBeNull();
    expect(page(container)?.dataset.question).toBe('people_by_hour');
    expect(getArea().areaId).toBe('INVENTED-area-two');
    press(container.querySelector('[data-action="answer-back"]'));
    expect(page(container)?.dataset.question).toBe('invented_column');
    expect(shownValues(container)).toEqual({ business: 'hotel' });
    expect(getArea().areaId).toBe('INVENTED-area-two');
    expect(column(container).scrollTop).toBe(340);
    expect(document.activeElement).toBe(
      container.querySelector('[data-invented-source]'),
    );
    press(container.querySelector('[data-action="answer-back"]'));
    expect(shownValues(container)).toEqual({ business: 'hotel' });
    expect(getArea().areaId).toBe('INVENTED-area-one');
    press(container.querySelector('[data-action="answer-back"]'));
    expect(shownValues(container)).toEqual({ business: 'cafe' });
    expect(getArea().areaId).toBe('INVENTED-area-one');
    expect(turns.getTurns().present?.asked.areaId).toBe('INVENTED-area-one');
    expect(column(container).scrollTop).toBe(120);
    expect(
      turns.getTurns().present?.subject?.listed.map((point) => point.id),
    ).toEqual(['INVENTED-a']);
    expect(document.activeElement).toBe(
      container.querySelector('[data-kind="business"] [data-action="change"]'),
    );

    const reset = [...container.querySelectorAll('button')].find(
      (button) => button.textContent === text('en', 'opening.reset'),
    );
    press(reset);
    expect(page(container)).toBeNull();
    expect(turns.getTurns()).toMatchObject({ past: [], present: null });
    expect(getArea().presented).toBeNull();
    expect(shell(container)?.dataset.answerRoom).toBeUndefined();
  });

  it('T9 keeps the turn over a change of language and theme, with an answer still loading', () => {
    vi.stubGlobal('fetch', async () => ({ ok: false }));
    const { container } = renderShell();
    ask({ key: 'invented_column', values: { business: 'cafe' } });
    const id = turns.getTurns().present?.id;
    column(container).scrollTop = 210;
    press(container.querySelector('[data-invented-source]'));
    expect(container.querySelector('[role="dialog"]')).not.toBeNull();
    const part = container.querySelector('[data-invented]');
    expect(part?.getAttribute('data-loading')).toBe('true');
    act(() => {
      fireEvent.click(
        container.querySelector('[data-action="language"]') as HTMLElement,
      );
    });
    expect(page(container)?.getAttribute('dir')).toBe('rtl');
    expect(
      container.querySelector('[data-kind="business"] bdi')?.textContent,
    ).toBe('مقهى');
    act(() => {
      fireEvent.click(
        container.querySelector('[data-control="theme-dark"]') as HTMLElement,
      );
    });
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(turns.getTurns().present?.id).toBe(id);
    expect(turns.getTurns().past).toEqual([]);
    expect(container.querySelector('[data-invented]')).toBe(part);
    expect(seen.mounts.invented_column).toBe(1);
    expect(shownValues(container)).toEqual({ business: 'cafe' });
    expect(column(container).scrollTop).toBe(210);
    expect(container.querySelector('[role="dialog"]')).not.toBeNull();
  });

  it('T10 closes the top thing first on Escape and gives the focus back; every part is reached and named', () => {
    vi.stubGlobal('fetch', async () => ({ ok: false }));
    const { container } = renderShell();
    acceptArea('INVENTED-area-k');
    ask({
      key: 'invented_column',
      values: { business: 'cafe', when: 'evening', place: 'here' },
    });
    const controls = [
      ...container.querySelectorAll<HTMLButtonElement>(
        '[data-part="reading-line"] button',
      ),
    ];
    const names = controls.map((button) => button.getAttribute('aria-label'));
    expect(names).toEqual([
      'Change · Business: cafe',
      'Remove · Business: cafe',
      'Remove · Place: this pin',
      'Change · Time: evening',
      'Remove · Time: evening',
      'Remove · Chosen area: Chosen area',
    ]);
    for (const button of controls) {
      expect(button.tabIndex).toBe(0);
      expect(button.disabled).toBe(false);
    }
    const change = container.querySelector<HTMLElement>(
      '[data-kind="when"] [data-action="change"]',
    );
    press(change);
    const choices = container.querySelector('[data-part="reading-choices"]');
    expect(choices).not.toBeNull();
    const choice = choices?.querySelector<HTMLElement>('button');
    choice?.focus();
    const escape = vi.fn();
    document.addEventListener('keydown', escape);
    fireEvent.keyDown(choice as HTMLElement, { key: 'Escape' });
    document.removeEventListener('keydown', escape);
    expect(container.querySelector('[data-part="reading-choices"]')).toBeNull();
    expect(document.activeElement).toBe(change);
    // The Escape of the list stops there: the area and the turn stay.
    expect(escape).not.toHaveBeenCalled();
    expect(getArea().areaId).toBe('INVENTED-area-k');
    expect(shownValues(container)).toEqual({
      business: 'cafe',
      when: 'evening',
      place: 'here',
    });
  });

  it.each([7, 1226])(
    'T11 shows on a walk with seed %i what a simple model of the history holds',
    (seed) => {
      vi.stubGlobal('fetch', async () => ({ ok: false }));
      const { container } = renderShell();
      const random = seeded(seed);
      let model: Model = { past: [], present: null };
      const counts = {
        ask: 0,
        change: 0,
        out: 0,
        back: 0,
        language: 0,
        over: 0,
      };
      for (let step = 0; step < 90; step += 1) {
        const roll = random();
        const present = model.present;
        const kinds = Object.keys(present?.values ?? {}) as WalkKind[];
        const kind = kinds.length ? pick(random, kinds) : null;
        const change = kind
          ? container.querySelector(
              `[data-kind="${kind}"] [data-action="change"]`,
            )
          : null;
        if (!present || roll < 0.3) {
          const next = inventedAsked(random);
          ask(next);
          model = modelAsk(model, next);
          counts.ask += 1;
        } else if (roll < 0.5 && kind && change) {
          press(change);
          const choice = pick(random, [
            ...container.querySelectorAll<HTMLElement>(
              `[data-kind="${kind}"] [data-choice]`,
            ),
          ]);
          press(choice);
          model = modelAsk(
            model,
            withValue(present, kind, choice.dataset.choice as string),
          );
          counts.change += 1;
        } else if (roll < 0.65 && kind) {
          press(
            container.querySelector(
              `[data-kind="${kind}"] [data-action="remove"]`,
            ),
          );
          model = modelAsk(model, withoutValue(present, kind));
          counts.out += 1;
        } else if (roll < 0.85) {
          press(container.querySelector('[data-action="answer-back"]'));
          model = modelBack(model);
          counts.back += 1;
        } else if (roll < 0.95) {
          press(container.querySelector('[data-action="language"]'));
          counts.language += 1;
        } else {
          press(
            [...container.querySelectorAll('button')].find((button) =>
              [
                text('en', 'opening.reset'),
                text('ar', 'opening.reset'),
              ].includes(button.textContent ?? ''),
            ),
          );
          model = { past: [], present: null };
          counts.over += 1;
        }
        expect(page(container)?.dataset.question ?? null).toBe(
          model.present?.key ?? null,
        );
        expect(shownValues(container)).toEqual(model.present?.values ?? {});
        expect(turns.getTurns().past.map((turn) => turn.asked)).toEqual(
          model.past,
        );
      }
      for (const count of Object.values(counts))
        expect(count).toBeGreaterThan(0);
      expect(WALK_KINDS.length).toBeGreaterThan(0);
    },
  );

  it('T12 leaves the page as it is while nobody asks (counter-case)', () => {
    vi.stubGlobal('fetch', async () => ({ ok: false }));
    const { container } = renderShell();
    expect(
      container
        .querySelector('[data-opening-scene]')
        ?.getAttribute('data-opening-scene'),
    ).toBe('opening');
    expect(page(container)).toBeNull();
    expect(shell(container)?.hasAttribute('data-answer-room')).toBe(false);
    expect(container.querySelector('[data-part="answer-subject"]')).toBeNull();
    expect(container.querySelector('.public-opening')).not.toBeNull();
  });
});
