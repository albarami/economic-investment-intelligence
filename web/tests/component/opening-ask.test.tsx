// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { AddressCameraContext } from '../../src/controls/AddressSearch';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { PublicOpening } from '../../src/journeys/PublicOpening';
import list from '../../src/journeys/map-questions.generated.json';
import { matchQuestion } from '../../src/journeys/question-match';
import { createRegistry } from '../../src/facts/registry';
import { completeInput } from '../fixtures/facts';
import { getTurns, startOver } from '../../src/journeys/answer/turns';
import { page, renderShell } from '../support/answer-shell';
import atlasEn from '../../src/i18n/parts/atlas.en.json';
import atlasAr from '../../src/i18n/parts/atlas.ar.json';
function label(key: string, language: Language = 'en', kind = 'question') {
  const words: Record<string, string> =
    language === 'en' ? atlasEn.strings : atlasAr.strings;
  return (
    words['atlas.' + kind + '.' + key] ?? question(key)[`text_${language}`]
  );
}
import { text, type Language } from '../../src/i18n';

const examples = ['electricity_growth', 'hotel_season', 'land_prices'];
const served = list.questions.filter((row) => row.state === 'served');
const question = (key: string) =>
  list.questions.find((row) => row.question_key === key)!;
const heading = {
  en: 'What are you planning?',
  ar: 'ما مشروعك القادم؟',
};
const topics = { en: 'Explore', ar: 'استكشاف' };

afterEach(() => {
  cleanup();
  startOver();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
  localStorage.clear();
  sessionStorage.clear();
  document.title = '';
});

function mount(language: Language = 'en') {
  const request = vi.fn(async () => new Response(null, { status: 404 }));
  vi.stubGlobal('fetch', request);
  const select = vi.fn();
  const onAsk = vi.fn(({ key }: { key: string }) =>
    question(key).read.startsWith('tool:'),
  );
  const onStart = vi.fn();
  const onGuided = vi.fn();
  const onPlace = vi.fn();
  const opening = {
    changed: false,
    loading: false,
    missing: [],
    points: [],
    select,
    selected: undefined,
    revision: 0,
    registry: createRegistry(completeInput()),
  };
  const view = render(
    <AddressCameraContext.Provider value={{ flyTo: vi.fn() }}>
      <PublicOpening
        language={language}
        opening={opening}
        onAsk={onAsk}
        onStart={onStart}
        onGuided={onGuided}
        onPlace={onPlace}
        onOpen={vi.fn()}
        onClose={vi.fn()}
        onGazetteer={vi.fn()}
      />
    </AddressCameraContext.Provider>,
  );
  return { ...view, request, select, onAsk, onStart, onGuided, onPlace };
}

function buttons(parent: ParentNode, selector: string) {
  return [...parent.querySelectorAll<HTMLButtonElement>(selector)];
}

it.each(['en', 'ar'] as const)(
  'T1 starts from one decision on a clear map (%s)',
  (language) => {
    const { container, select, onStart, onAsk } = mount(language);
    expect(select).not.toHaveBeenCalled();
    expect(onStart).not.toHaveBeenCalled();
    expect(onAsk).not.toHaveBeenCalled();
    expect(screen.queryAllByRole('heading')).toHaveLength(1);
    expect(
      screen.queryByRole('heading', { name: heading[language] }),
    ).not.toBeNull();
    expect(screen.getAllByRole('searchbox')).toHaveLength(1);
    expect(
      buttons(container, '[data-question]').map((b) => b.textContent),
    ).toEqual(examples.map((key) => label(key, language, 'example')));
    expect(
      screen.queryByRole('button', { name: topics[language] }),
    ).not.toBeNull();
    expect(
      container.querySelector('[data-mark],.opening-legend,[data-more]'),
    ).toBeNull();
  },
);

it('T2 offers only examples with destinations, each one press away', () => {
  const { container, onAsk, onStart } = mount();
  const offered = buttons(container, '[data-question]');
  expect(offered.map((b) => b.dataset.question)).toEqual(examples);
  for (const button of offered) {
    const key = button.dataset.question!;
    const row = question(key);
    expect(row.state).toBe('served');
    fireEvent.click(button);
    expect(onAsk).toHaveBeenCalledExactlyOnceWith({
      key,
      values: {},
      topic: expect.any(String),
    });
    if (row.read.startsWith('tool:')) expect(onStart).not.toHaveBeenCalled();
    else
      expect(onStart).toHaveBeenCalledExactlyOnceWith(
        row.read.slice('layer:'.length),
      );
    onAsk.mockClear();
    onStart.mockClear();
  }
});

function activate(button: HTMLButtonElement | null) {
  expect(button).toBeInstanceOf(HTMLButtonElement);
  expect(button!.type).toBe('button');
  expect(button!.tabIndex).toBe(0);
  button!.focus();
  expect(document.activeElement).toBe(button);
  // jsdom does not synthesize native button activation on Enter. The
  // browser companion exercises the same controls with the keyboard.
  fireEvent.click(button!);
}

function expand(language: Language = 'en') {
  const trigger = screen.queryByRole<HTMLButtonElement>('button', {
    name: topics[language],
  });
  activate(trigger);
  const panel = screen.queryByRole('region', { name: topics[language] });
  expect(panel).not.toBeNull();
  return { panel: panel!, trigger: trigger! };
}

it.each(['en', 'ar'] as const)(
  'T3 exposes every destination and the story last to keyboard users (%s)',
  (language) => {
    const { onAsk, onStart, onGuided } = mount(language);
    for (const row of served) {
      const { panel } = expand(language);
      const target = within(panel).queryAllByRole<HTMLButtonElement>('button', {
        name: label(row.question_key, language),
      })[0];
      activate(target ?? null);
      expect(onAsk).toHaveBeenCalledExactlyOnceWith({
        key: row.question_key,
        values: {},
        topic: expect.any(String),
      });
      if (row.read.startsWith('tool:')) expect(onStart).not.toHaveBeenCalled();
      else
        expect(onStart).toHaveBeenCalledExactlyOnceWith(
          row.read.slice('layer:'.length),
        );
      onAsk.mockClear();
      onStart.mockClear();
    }
    const { panel } = expand(language);
    const last = buttons(panel, 'button').at(-1)!;
    expect(last.dataset.action).toBe('guided-story');
    activate(last);
    expect(onGuided).toHaveBeenCalledOnce();
  },
);

it.each(['en', 'ar'] as const)(
  'T4 groups every published question by decision, served first (%s)',
  (language) => {
    mount(language);
    const { panel } = expand(language);
    const groups = panel.querySelectorAll('[data-group]');
    expect(groups).toHaveLength(15);
    const covered = new Set<string>();
    for (const group of groups) {
      const title = group.querySelector('h3')?.textContent;
      expect(title).toBeTruthy();
      expect(title).not.toMatch(/[?؟\p{N}]|who are you|من أنت/iu);
      const order = [...group.querySelectorAll('button,h4')];
      const split = order.findIndex((el) => el.tagName === 'H4');
      const never = order.findIndex(
        (el, i) => i > split && el.tagName === 'H4',
      );
      const hasLimit = order.some((el) =>
        ['withheld_figure', 'verdict'].includes(
          el.getAttribute('data-topic') ?? '',
        ),
      );
      expect(group.querySelectorAll('h4')).toHaveLength(hasLimit ? 2 : 1);
      if (hasLimit) {
        expect(order[never]?.textContent).toBe(
          language === 'en'
            ? 'What the guide does not do'
            : 'ما لا يقدّمه الدليل',
        );
        expect(never).toBeGreaterThan(split + 1);
        expect(never).toBeLessThan(order.length - 1);
      }
      expect(order[split]?.textContent).toBe(
        language === 'en'
          ? 'Figures not yet available'
          : 'الأرقام غير متاحة بعد',
      );
      expect(split).toBeLessThan(order.length - 1);
      for (const [i, entry] of order.entries()) {
        if (i === split || i === never) continue;
        const row = question(entry.getAttribute('data-topic')!);
        expect(row).toBeDefined();
        expect(entry.textContent).toBe(label(row.question_key, language));
        expect(row.state === 'served').toBe(i < split);
        expect(row.state === 'not_offered').toBe(never !== -1 && i > never);
        expect(entry.hasAttribute('disabled')).toBe(false);
        covered.add(row.question_key);
      }
    }
    expect(covered).toEqual(new Set(list.questions.map((q) => q.question_key)));
  },
);

const single = 'SYN-Orchid health centres in Doha?';
const triple = 'SYN-Orchid health centres planned rail land prices?';
const miss = 'SYN-Orchid where might this happen';
const placeAction = 'Look for a place with these words';
function submit(value: string) {
  const input = screen.getByRole('searchbox');
  fireEvent.change(input, { target: { value } });
  fireEvent.submit(input.closest('form')!);
  return input;
}

it.each([
  [single, ['health_centres']],
  ['health centres land prices', ['health_centres', 'land_prices']],
  [triple, ['health_centres', 'land_prices', 'planned_rail']],
] as const)(
  'T5 keeps matcher cases offline and searches only for a place — %s',
  async (typed, keys) => {
    const { onAsk, onStart, request, select, container } = mount();
    expect(matchQuestion(typed).keys).toEqual(keys);
    await act(async () => submit(typed));
    expect(onAsk).not.toHaveBeenCalled();
    expect(onStart).not.toHaveBeenCalled();
    expect(select).not.toHaveBeenCalled();
    expect(request).toHaveBeenCalledTimes(typed.includes('?') ? 0 : 1);
    expect(buttons(container, '[data-choice]')).toHaveLength(0);
    expect(screen.queryByText('Did you mean this?')).toBeNull();
    expect(screen.queryByText('Which question do you mean?')).toBeNull();
    expect(screen.queryByText(text('en', 'draw.noMatch'))).not.toBeNull();
    const { panel } = expand();
    const key = keys.at(-1)!;
    activate(panel.querySelector('[data-topic="' + key + '"]'));
    expect(onAsk).toHaveBeenCalledExactlyOnceWith({
      key,
      values: {},
      topic: expect.any(String),
    });
    expect(onStart).toHaveBeenCalledExactlyOnceWith(
      question(key).read.slice('layer:'.length),
    );
    expect(request).toHaveBeenCalledTimes(typed.includes('?') ? 0 : 1);
  },
);

it.each([miss, 'SYN-Orchid?', 'غيمة؟', single])(
  'T6 sends only after an explicit place search — %s',
  async (typed) => {
    const { request, onAsk, onStart, select } = mount();
    const field = submit(typed);
    expect(request).not.toHaveBeenCalled();
    expect(onStart).not.toHaveBeenCalled();
    expect(onAsk).not.toHaveBeenCalled();
    expect(select).not.toHaveBeenCalled();
    expect(field).toHaveProperty('value', typed);
    {
      expect(screen.queryByText(text('en', 'draw.noMatch'))).not.toBeNull();
      expect(screen.queryByRole('button', { name: topics.en })).not.toBeNull();
    }
    const search = screen.queryByRole('button', { name: placeAction });
    expect(search).not.toBeNull();
    await act(async () => fireEvent.click(search!));
    expect(request).toHaveBeenCalledExactlyOnceWith(
      '/api/tools/resolve',
      expect.objectContaining({
        body: JSON.stringify({ text: typed, lang: 'en', kind: 'place' }),
      }),
    );
  },
);

it.each([
  ['people_by_hour', 'people_by_hour', 'places_nearby'],
  ['reach_drive', 'residents_in_drive', 'places_nearby'],
  ['route_time', 'drive_time', 'places_nearby'],
  ['trips_by_origin', 'trips_by_origin', 'places_nearby'],
  ['rents', 'not_joined', 'land_prices'],
  ['school_seats', 'not_held', 'planned_rail'],
  ['verdict', 'verdict', 'licences'],
  ['foreign_projects', '', ''],
  ['next_test', 'needs_subject', 'electricity_growth'],
] as const)('T8 follows the reviewed end for %s', (key, reason, next) => {
  const { onAsk, onStart, container } = mount();
  const row = question(key);
  const original = row.next_keys;
  const nearby = question('places_nearby');
  const state = nearby.state;
  // The current catalogue always offers a served follow-up. Remove that one
  // destination to exercise the fallback, then restore the reviewed list.
  try {
    if (key === 'next_test') {
      row.next_keys = ['places_nearby'];
      nearby.state = 'not_yet';
    }
    const { panel } = expand();
    fireEvent.click(panel.querySelector(`[data-topic="${key}"]`)!);
  } finally {
    row.next_keys = original;
    nearby.state = state;
  }
  expect(onAsk).toHaveBeenCalledExactlyOnceWith({
    key,
    values: {},
    topic: expect.any(String),
  });
  if (!reason) {
    expect(onStart).toHaveBeenCalledExactlyOnceWith('fdi_projects');
    return;
  }
  expect(onStart).not.toHaveBeenCalled();
  const sentence = container.querySelector<HTMLElement>('[data-sentence]');
  expect(sentence?.querySelector('p')?.textContent).toBe(
    list.sentences[reason].sentence_en,
  );
  expect(sentence!.textContent).not.toMatch(/\p{N}/u);
  expect(
    sentence!.querySelector('canvas,svg,table,[data-fact-chip]'),
  ).toBeNull();
  if (key === 'school_seats')
    expect(sentence!.querySelector('[data-coverage]')?.textContent).toBe(
      atlasEn.strings['atlas.coverage.school_seats'],
    );
  const actions = buttons(sentence!, 'button');
  expect(actions.map((action) => action.textContent)).toEqual([label(next)]);
  onAsk.mockClear();
  activate(actions[0]!);
  expect(onAsk).toHaveBeenCalledExactlyOnceWith({
    key: next,
    values: {},
    topic: expect.any(String),
  });
  if (question(next).read.startsWith('tool:'))
    expect(onStart).not.toHaveBeenCalled();
  else
    expect(onStart).toHaveBeenCalledExactlyOnceWith(
      question(next).read.slice('layer:'.length),
    );
});

function observeText(request: ReturnType<typeof vi.fn>) {
  const logs = (['debug', 'log', 'info', 'warn', 'error'] as const).map(
    (level) => vi.spyOn(console, level),
  );
  const writes = vi.spyOn(Storage.prototype, 'setItem');
  const push = vi.spyOn(history, 'pushState');
  const replace = vi.spyOn(history, 'replaceState');
  return () => ({
    request: request.mock.calls,
    address: [
      decodeURIComponent(location.href),
      history.state,
      push.mock.calls,
      replace.mock.calls,
    ],
    title: document.title,
    storage: [
      writes.mock.calls,
      { ...localStorage },
      { ...sessionStorage },
      document.cookie,
    ],
    log: logs.flatMap((spy) => spy.mock.calls),
    markup: [...document.querySelectorAll('*')]
      .flatMap((node) =>
        [...node.attributes]
          .filter(
            (a) => !(node instanceof HTMLInputElement && a.name === 'value'),
          )
          .map((a) => a.value),
      )
      .concat(document.body.textContent ?? ''),
  });
}

it.each([single, miss])(
  'T9 keeps SYN-Orchid only in the search value — %s',
  async (typed) => {
    const { request } = mount();
    const read = observeText(request);
    await act(async () => submit(typed));
    const check = () => {
      for (const [name, values] of Object.entries(read()))
        expect(JSON.stringify(values), name).not.toContain('SYN-Orchid');
    };
    check();
    if (typed === single) {
      const choice = document.querySelector(
        'button[data-question=land_prices]',
      );
      expect(choice).not.toBeNull();
      fireEvent.click(choice!);
      check();
    }
  },
);

function shell() {
  vi.stubGlobal('fetch', async () => ({ ok: false }));
  const { container } = render(<MountedPublicShell extractUrl={null} />);
  return (selector: string) => container.querySelector<HTMLElement>(selector)!;
}

it('T10 keeps the draft through language and theme, closes the top first, then starts over', () => {
  const get = shell();
  submit(triple);
  fireEvent.click(get('[data-control="language"]'));
  expect(screen.getByRole('searchbox')).toHaveProperty('value', triple);
  const { panel, trigger } = expand('ar');
  expect(panel.contains(document.activeElement)).toBe(true);
  fireEvent.click(get('[data-control="theme-dark"]'));
  fireEvent.click(get('[data-control="language"]'));
  expect(screen.queryByRole('region', { name: topics.en })).toBe(panel);
  fireEvent.keyDown(panel, { key: 'Escape' });
  expect(panel.isConnected).toBe(false);
  expect(document.activeElement).toBe(trigger);
  expect(buttons(document, 'button[data-question]')).toHaveLength(3);
  submit(triple);
  expect(get('[data-choice]')).toBeNull();
  fireEvent.keyDown(screen.getByRole('searchbox'), { key: 'Escape' });
  expect(get('.place-instead')).toBeNull();
  expect(document.activeElement).toBe(screen.getByRole('searchbox'));
  submit(triple);
  fireEvent.click(get('[data-control="reset"]'));
  expect(get('[data-choice],.place-instead')).toBeNull();
  submit(triple);
  expand();
  fireEvent.click(get('[data-control="reset"]'));
  expect(screen.getByRole('searchbox')).toHaveProperty('value', '');
  expect(get('[data-choice],[data-sentence],[data-group]')).toBeNull();
});

it('T10 keeps a reviewed sentence in both languages until reset', () => {
  const get = shell();
  submit('should we stop?');
  expect(get('[data-choice]')).toBeNull();
  expand();
  expect(get('[data-topic=verdict]')?.textContent).toBe(
    question('verdict').text_en,
  );
  fireEvent.click(get('[data-topic=verdict]'));
  fireEvent.click(get('[data-control="language"]'));
  fireEvent.click(get('[data-control="theme-dark"]'));
  expect(get('[data-sentence] p').textContent).toBe(
    list.sentences.verdict.sentence_ar,
  );
  expect(screen.getByRole('searchbox')).toHaveProperty(
    'value',
    'should we stop?',
  );
  const { panel, trigger } = expand('ar');
  fireEvent.click(within(panel).getByRole('button', { name: 'إغلاق' }));
  expect(document.activeElement).toBe(trigger);
  expect(get('[data-sentence] p').textContent).toBe(
    list.sentences.verdict.sentence_ar,
  );
  fireEvent.click(get('[data-control="reset"]'));
  expect(get('[data-sentence]')).toBeNull();
  expect(screen.getByRole('searchbox')).toHaveProperty('value', '');
});

it('T11 gives mixed text its own direction on the Arabic page', () => {
  const get = shell();
  fireEvent.click(get('[data-control="language"]'));
  const input = submit('SYN-Orchid المراكز الصحية؟');
  expect(document.documentElement.dir).toBe('rtl');
  expect(input.getAttribute('dir')).toBe('auto');
  expect(input).toHaveProperty('value', 'SYN-Orchid المراكز الصحية؟');
  expect(get('[data-choice]')).toBeNull();
  expand('ar');
  expect(get('[data-topic=health_centres]')?.textContent).toBe(
    label('health_centres', 'ar'),
  );
});

it('T2 withholds a configured example that has lost its destination', () => {
  const row = question('hotel_season');
  const original = row.state;
  try {
    row.state = 'not_yet';
    const { container } = mount();
    expect(
      buttons(container, '[data-question]').map((button) => button.textContent),
    ).toEqual([
      label('electricity_growth', 'en', 'example'),
      label('land_prices', 'en', 'example'),
    ]);
  } finally {
    row.state = original;
  }
});

it('T6 holds either question mark even inside a short name', async () => {
  const { request } = mount();
  for (const mark of ['?', '؟']) {
    for (const space of [' ', '\u00a0', '  ']) {
      for (const width of [1, 2, 3, 4, 5]) {
        const words = Array<string>(width).fill('SYN-Orchid');
        words[0] += mark;
        const typed = words.join(space);
        const field = submit(typed);
        expect(request).not.toHaveBeenCalled();
        expect(field).toHaveProperty('value', typed);
        expect(screen.queryByText(text('en', 'draw.noMatch'))).not.toBeNull();
      }
    }
  }
});

it('T2 keeps a served row without a route below the unavailable heading', () => {
  const row = question('people_by_hour');
  const original = row.state;
  try {
    row.state = 'served';
    mount();
    const { panel } = expand();
    expect(
      panel.querySelector('h4 ~ [data-topic="people_by_hour"]')?.textContent,
    ).toBe(label(row.question_key));
  } finally {
    row.state = original;
  }
});

it('T10 lets Escape close topics after moving focus to the language control', () => {
  const get = shell();
  const { panel, trigger } = expand();
  const language = get('[data-control="language"]');
  language.focus();
  fireEvent.click(language);
  expect(panel.isConnected).toBe(true);
  fireEvent.keyDown(language, { key: 'Escape' });
  expect(panel.isConnected).toBe(false);
  expect(document.activeElement).toBe(trigger);
});

it('T10 a pressed sentence ends on editing, Escape or Start over', () => {
  const get = shell();
  submit('should we stop?');
  expect(get('[data-choice]')).toBeNull();
  expand();
  const button = get('[data-topic=verdict]');
  expect(button?.textContent).toBe(question('verdict').text_en);
  fireEvent.click(button);
  expect(get('[data-sentence]')).not.toBeNull();
  fireEvent.keyDown(get('[data-sentence]'), { key: 'Escape' });
  expect(get('[data-sentence]')).toBeNull();
  expect(document.activeElement).toBe(screen.getByRole('searchbox'));
  expand();
  fireEvent.click(get('[data-topic=verdict]'));
  submit('and now?');
  expect(get('[data-sentence],[data-choice]')).toBeNull();
  fireEvent.click(get('[data-control="reset"]'));
  submit('and now?');
  expect(get('[data-choice]')).toBeNull();
  expect(screen.queryByText(text('en', 'draw.noMatch'))).not.toBeNull();
});

it('T6 withdraws the choice as soon as the field changes and on hand-off', async () => {
  const { request, container } = mount();
  const input = submit(single);
  expect(buttons(container, '.place-instead')).toHaveLength(1);
  expect(buttons(container, '[data-choice]')).toHaveLength(0);
  fireEvent.change(input, { target: { value: miss } });
  expect(buttons(container, '[data-choice],.place-instead')).toHaveLength(0);
  expect(request).not.toHaveBeenCalled();
  submit(single);
  const place = screen.queryByRole('button', { name: placeAction });
  expect(place).not.toBeNull();
  await act(async () => fireEvent.click(place!));
  expect(buttons(container, '[data-choice],.place-instead')).toHaveLength(0);
  expect(request).toHaveBeenCalledOnce();
});

it('T8 offers only the served follow-up for a confirmed question', () => {
  const { container } = mount();
  submit('should we stop?');
  expect(container.querySelector('[data-choice]')).toBeNull();
  expand();
  const choice = container.querySelector('[data-topic=verdict]');
  expect(choice).not.toBeNull();
  fireEvent.click(choice!);
  expect(container.querySelector('[data-sentence] p')?.textContent).toBe(
    list.sentences.verdict.sentence_en,
  );
  expect(container.querySelector('.place-instead')).toBeNull();
  expect(buttons(container, '[data-choice]')).toHaveLength(1);
});

it('hands a served question with its own part to the answer page, and Back returns', () => {
  const { container } = renderShell();
  const get = (selector: string) =>
    container.querySelector<HTMLElement>(selector)!;
  fireEvent.click(get('[data-question="land_prices"]'));
  expect(page(container)?.dataset.question).toBe('land_prices');
  expect(get('[data-scene="opening"]')).toBeNull();
  fireEvent.click(get('[data-action="answer-back"]'));
  expect(page(container)).toBeNull();
  expect(get('[data-scene="opening"]')).not.toBeNull();
});

it.each([
  ['a served question without a part', 'land_prices', false],
  [
    'a question that is not served, though it has a part',
    'people_by_hour',
    true,
  ],
] as const)('keeps %s off the answer page', (_name, key, invented) => {
  // The live table now serves land prices. Remove its part alone for this case.
  const { container } = invented
    ? renderShell('en')
    : render(<MountedPublicShell extractUrl={null} answerParts={{}} />);
  fireEvent.click(container.querySelector('[data-topics]')!);
  fireEvent.click(container.querySelector(`[data-topic="${key}"]`)!);
  expect(getTurns().present).toBeNull();
  expect(page(container)).toBeNull();
});

it.each([
  ['en', 'medical'],
  ['en', 'medical equipment'],
  ['en', 'medical devices'],
  ['ar', 'معدات طبية'],
  ['ar', 'المعدات الطبية'],
  ['ar', 'أجهزة طبية'],
] as const)(
  'keeps the importer matcher offline and looks only for the place %s %s',
  async (language, words) => {
    const { container, request } = mount(language);
    await act(async () => {
      submit(words);
    });
    expect(buttons(container, '[data-choice]')).toHaveLength(0);
    expect(matchQuestion(words).keys).toEqual([
      'imports_by_origin',
      'licences',
      'health_centres',
    ]);
    expect(matchQuestion(words).values.business).toBe('medical');
    expect(request).toHaveBeenCalledExactlyOnceWith(
      '/api/tools/resolve',
      expect.objectContaining({
        body: JSON.stringify({ text: words, lang: language, kind: 'place' }),
      }),
    );
  },
);

it.each([
  ['en', 'Doha'],
  ['ar', 'الدوحة'],
] as const)('still looks for a place name in %s', async (language, words) => {
  const { request } = mount(language);
  await act(async () => {
    submit(words);
  });
  expect(request).toHaveBeenCalledTimes(1);
  const address = screen.queryByRole('button', {
    name:
      language === 'en'
        ? 'Zone, street and building numbers'
        : 'أرقام المنطقة والشارع والمبنى',
  });
  expect(address).not.toBeNull();
  await act(async () => fireEvent.click(address!));
  expect(request).toHaveBeenCalledTimes(1);
  const zone = screen.getByRole('textbox', {
    name: language === 'en' ? 'Zone' : 'المنطقة',
  });
  fireEvent.paste(zone, { clipboardData: { getData: () => '07 045 0012' } });
  await act(async () => fireEvent.submit(zone.closest('form')!));
  expect(request.mock.calls).toEqual([
    [
      '/api/tools/resolve',
      expect.objectContaining({
        body: JSON.stringify({ text: words, lang: language, kind: 'place' }),
      }),
    ],
    [
      '/api/address-search/structured',
      expect.objectContaining({
        body: JSON.stringify({ zone: '07', street: '045', building: '0012' }),
      }),
    ],
  ]);
});

it.each([
  'And how many food shops hold a licence in Doha?',
  'وكم من محلات البقالة يحمل رخصة في الدوحة؟',
  'وكم من متاجر البقالة تحمل رخصة في الدوحة؟',
])(
  'hears the shop follow-up as a question about active licences — %s',
  (words) => {
    const former = {
      keys: ['places_nearby'],
      values: { business: 'food_shop' },
      followed: false,
    };
    expect(matchQuestion(words, former)).toEqual({
      keys: ['licences'],
      values: { business: 'food_shop', municipality: 'doha' },
      followed: false,
    });
  },
);

it.each([
  'medical equipment',
  'medical devices',
  'معدات طبية',
  'المعدات الطبية',
  'أجهزة طبية',
])('keeps both word boundaries of %s', (words) => {
  for (const longer of ['x' + words, words + 'x'])
    expect(matchQuestion(longer).keys, longer).toEqual([]);
  if (/\p{Script=Arabic}/u.test(words)) {
    for (const prefix of ['و', 'ف', 'ب', 'ل', 'ك']) {
      expect(matchQuestion(prefix + words).keys).toContain('imports_by_origin');
      expect(matchQuestion(prefix + words + 'س').keys).toEqual([]);
    }
  }
});

it.each([
  'hold a licence',
  'تحمل رخصة في',
  'وتحمل رخصة في',
  'يحمل رخصة في',
  'ويحمل رخصة في',
])('matches the licence phrase only at token boundaries — %s', (phrase) => {
  expect(matchQuestion(phrase).keys).toEqual(['licences']);
  for (const longer of ['x' + phrase, phrase + 'x'])
    expect(matchQuestion(longer).keys, longer).toEqual([]);
});

it('needs the verb: the two words alone name no licence question', () => {
  for (const words of ['رخصة في', 'ورخصة في', 'الرخصة في'])
    expect(matchQuestion(words).keys, words).toEqual([]);
});

it('does not divert another stored wording to active licences', () => {
  for (const row of list.questions) {
    if (row.question_key === 'licences') continue;
    for (const words of [...row.wordings_en, ...row.wordings_ar])
      expect(matchQuestion(words).keys, words).not.toContain('licences');
  }
});

const ordinary = {
  en: [
    'Where can I open a shop?',
    'homes for sale',
    'How high are rents?',
    'How many children live here?',
    'Would a café work here?',
  ],
  ar: [
    'أين أفتح متجرًا؟',
    'بيع المنازل',
    'كم تبلغ الإيجارات؟',
    'كم طفلاً يعيش هنا؟',
    'هل ينجح مقهى هنا؟',
  ],
};

for (const language of ['en', 'ar'] as const) {
  it.each(['Enter', 'Find'])(
    'T1 searches only for places with %s in ' + language,
    async (way) => {
      const get = shell();
      if (language === 'ar') fireEvent.click(get('[data-control=language]'));
      const ready = examples.map((key) => label(key, language, 'example'));
      fireEvent.click(get('[data-topics]'));
      const extra = ['health_centres', 'planned_rail'].map(
        (key) => get('[data-topic="' + key + '"]').textContent!,
      );
      fireEvent.keyDown(document, { key: 'Escape' });
      const field = screen.getByRole('searchbox');
      for (const value of [...ordinary[language], ...ready, ...extra]) {
        field.focus();
        fireEvent.change(field, { target: { value } });
        await act(async () => {
          if (way === 'Find')
            fireEvent.click(get('.public-opening [type=submit]'));
          else {
            fireEvent.keyDown(field, { key: 'Enter' });
            fireEvent.submit(field.closest('form')!);
          }
        });
        expect(
          get(
            '[data-choice],[data-sentence],[data-part=answer-page],[data-recover]',
          ),
          value,
        ).toBeNull();
        for (const key of [
          'atlas.confirm',
          'opening.which',
          'opening.noMatch',
        ] as const)
          expect(document.body.textContent, value).not.toContain(
            text(language, key),
          );
        expect(
          buttons(document, '.public-opening nav button').map(
            (b) => b.textContent,
          ),
        ).toEqual(ready);
        expect(field).toHaveProperty('value', value);
        expect(document.activeElement).toBe(field);
      }
      fireEvent.click(get('button[data-question=electricity_growth]'));
      expect(get('[data-part=answer-page]')?.dataset.question).toBe(
        'electricity_growth',
      );
    },
  );
}

it.each(['en', 'ar'] as const)(
  'T4 restores the three ready questions when a part has no next question (%s)',
  (language) => {
    const { container } = renderShell(language);
    fireEvent.click(
      container.querySelector('button[data-question=land_prices]')!,
    );
    expect(page(container)?.querySelector('[data-next]')).toBeNull();
    expect(
      buttons(page(container)!, 'button[data-question]').map(
        (b) => b.dataset.question,
      ),
    ).toEqual(examples);
  },
);

// jsdom does not supply the default Tab traversal or Enter activation.
// Dispatch the key first, then only the default action it allowed.
function keyPress(target: HTMLElement, key: 'Tab' | 'Enter') {
  expect(document.activeElement).toBe(target);
  expect(fireEvent.keyDown(target, { key })).toBe(true);
  if (key === 'Enter') fireEvent.click(target, { detail: 0 });
  else {
    const nodes = [
      ...document.querySelectorAll<HTMLElement>(
        'input,button,select,a[href],summary,[tabindex]',
      ),
    ];
    const index = nodes.indexOf(target);
    expect(index).toBeGreaterThanOrEqual(0);
    const next = [...nodes.slice(index + 1), ...nodes.slice(0, index)].find(
      (n) =>
        n.tabIndex >= 0 &&
        !n.matches(':disabled') &&
        !n.closest(
          '[hidden],[inert],dialog:not([open]),details:not([open]) > :not(summary)',
        ),
    );
    expect(next).toBeTruthy();
    next!.focus();
  }
  fireEvent.keyUp(document.activeElement!, { key });
}

function tabTo(target: HTMLElement) {
  const visited = new Set<Element>();
  while (document.activeElement !== target) {
    const current = document.activeElement as HTMLElement;
    expect(
      visited.has(current),
      'Tab reached the control without looping',
    ).toBe(false);
    visited.add(current);
    keyPress(current, 'Tab');
  }
}

it.each(['en', 'ar'] as const)(
  'T6 tabs from search to a plan and restores both questions on Back (%s)',
  (language) => {
    const get = shell();
    if (language === 'ar') fireEvent.click(get('[data-control=language]'));
    const field = screen.getByRole('searchbox');
    field.focus();
    fireEvent.change(field, { target: { value: triple } });
    fireEvent.keyDown(field, { key: 'Escape' });
    const clear = screen.getByRole('searchbox');
    expect(clear).toHaveProperty('value', '');
    keyPress(clear, 'Tab');
    keyPress(get('button[data-question=electricity_growth]'), 'Enter');
    expect(get('[data-follow]')).toBeNull();
    const first = get('[data-next]');
    tabTo(first);
    const key = first.dataset.next;
    keyPress(first, 'Enter');
    expect(get('[data-part=answer-page]').dataset.question).toBe(key);
    for (const previous of [
      '[data-next]',
      'button[data-question=electricity_growth]',
    ]) {
      const back = get('[data-action=answer-back]');
      tabTo(back);
      keyPress(back, 'Enter');
      expect(document.activeElement).toBe(get(previous));
    }
  },
);
