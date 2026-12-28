// @vitest-environment jsdom
// S3-T10: the story uses the area alone. The standalone activity picker
// keeps its candidate names, credit and accessible description.
import {
  act,
  cleanup,
  fireEvent,
  render,
  within,
} from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AddressCameraContext } from '../../src/controls/AddressSearch';
import { direction, text, type Language } from '../../src/i18n';
import ar from '../../src/i18n/ar.json';
import en from '../../src/i18n/en.json';
import { CandidateName } from '../../src/journeys/CandidateName';
import { PublicStory } from '../../src/journeys/PublicStory';
import { ResolvePicker } from '../../src/journeys/ResolvePicker';
import {
  releaseAreaClient,
  resetArea,
  submitPlaceArea,
} from '../../src/state/area-actions';
import { makeSource } from '../fixtures/facts';
import { registerInventedArea } from '../fixtures/mounted-story';

afterEach(() => {
  cleanup();
  resetArea();
  releaseAreaClient();
  vi.unstubAllGlobals();
});

type Kind = 'activity' | 'place';
type Labels = { label_en: string; label_ar: string };

const languages = ['en', 'ar'] as const;
const kinds = ['activity', 'place'] as const;
const cases = languages.flatMap((language) =>
  kinds.map((kind): [Language, Kind] => [language, kind]),
);
const otherOf = (language: Language): Language =>
  language === 'ar' ? 'en' : 'ar';

const LINE_KEY = 'draw.activityOptional';
const LINE = {
  en: 'Optional. The activity names are in Arabic; enter the full name.',
  ar: 'هذا الحقل اختياري. أسماء الأنشطة بالعربية. يُرجى إدخال الاسم كاملًا.',
} as const;
/** The only name of the candidate that has none in the other language. */
const ONLY = { en: 'INVENTED-Trade', ar: 'نشاط مخترع' } as const;
const BOTH = { en: 'INVENTED-Craft', ar: 'حرفة مخترعة' } as const;
const ONLY_KEY = {
  en: 'INVENTED-english-only',
  ar: 'INVENTED-arabic-only',
} as const;

function candidate(kind: Kind, key: string, labels: Labels) {
  const shared = {
    kind,
    key,
    ...labels,
    match: 'exact',
    source_id: 'src_alpha',
  };
  return kind === 'place'
    ? { ...shared, source: 'gazetteer', place_kind: 'place', within: null }
    : {
        ...shared,
        source: 'activity_spine',
        commerce_code: key + '-code',
        isic_class: '',
        place_category: '',
        not_mappable: true,
      };
}

/** One name in each language alone, one in both, and two with no name. */
function found(kind: Kind) {
  return [
    candidate(kind, ONLY_KEY.ar, { label_en: '', label_ar: ONLY.ar }),
    candidate(kind, ONLY_KEY.en, { label_en: ONLY.en, label_ar: '' }),
    candidate(kind, 'INVENTED-both', { label_en: BOTH.en, label_ar: BOTH.ar }),
    candidate(kind, 'INVENTED-nameless', { label_en: '', label_ar: '' }),
    candidate(kind, 'INVENTED-blank', { label_en: ' ', label_ar: ' ' }),
  ];
}

function stubResolve(
  pick: (kind: Kind) => unknown[] = found,
  source = makeSource(),
) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (_path: string, init: { body: string }) =>
      Response.json({
        tool: 'resolve',
        status: 'OK',
        call_id: 'INVENTED-call',
        engine: 'embedded',
        release_id: 'INVENTED-release',
        blocks: [],
        facts: [],
        caveat_keys: [],
        payload: {
          candidates: pick((JSON.parse(init.body) as { kind: Kind }).kind),
          sources: [source],
        },
      }),
    ),
  );
}

function mount(language: Language, pending = false) {
  const onRun = vi.fn();
  const view = render(
    <AddressCameraContext.Provider value={{ flyTo: vi.fn() }}>
      <PublicStory
        language={language}
        registry={null}
        cards={[]}
        pending={pending}
        failed={false}
        onRun={onRun}
        onOpen={vi.fn()}
        onReset={vi.fn()}
      />
    </AddressCameraContext.Provider>,
  );
  const answer = () =>
    view.container.querySelector<HTMLButtonElement>(
      '[data-action="story-next"]',
    )!;
  return { ...view, onRun, answer };
}

async function presentArea() {
  registerInventedArea();
  await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
}

/** Only the place picker has a selected name on the page. For an activity
 * check the name component with the candidate the picker handed back. */
function mountPicker(language: Language, kind: Kind) {
  const onSelect =
    vi.fn<React.ComponentProps<typeof ResolvePicker>['onSelect']>();
  const { container } =
    kind === 'place'
      ? mount(language)
      : render(
          <ResolvePicker language={language} kind={kind} onSelect={onSelect} />,
        );
  function chosenName() {
    if (kind === 'place')
      return container.querySelector('[data-part="place-selected"] bdi')!;
    expect(onSelect).toHaveBeenCalledTimes(1);
    const [names] = onSelect.mock.calls[0]!;
    return render(
      <CandidateName language={language} names={names} />,
    ).container.querySelector('bdi')!;
  }
  return { container, onSelect, chosenName };
}

function pickerForm(container: HTMLElement, kind: Kind): HTMLFormElement {
  return container.querySelector<HTMLFormElement>(
    kind === 'activity'
      ? 'form[data-picker="activity"]'
      : '[data-picker="place"] form',
  )!;
}

/** Sends one query through the picker's own form and returns its results. */
async function search(
  container: HTMLElement,
  kind: Kind,
  query = 'INVENTED-query',
) {
  const form = pickerForm(container, kind);
  fireEvent.change(form.querySelector('input')!, {
    target: { value: query },
  });
  await act(async () => {
    fireEvent.submit(form);
  });
  return form.querySelector<HTMLElement>('.picker-results')!;
}

function drawnKeys(results: HTMLElement) {
  return [...results.querySelectorAll('[data-candidate]')].map((node) =>
    node.getAttribute('data-candidate'),
  );
}

describe('the answer action without an activity', () => {
  it.each(languages)(
    'is on with an area and no activity, and one press runs the story once with none (%s)',
    async (language) => {
      const view = mount(language);
      await presentArea();
      expect(view.answer().disabled).toBe(false);
      fireEvent.click(view.answer());
      expect(view.onRun).toHaveBeenCalledExactlyOnceWith();
      expect(
        view.container.querySelector('[data-part="activity-selected"]'),
      ).toBeNull();
    },
  );

  it.each(languages)('stays off without an area (%s)', (language) => {
    const view = mount(language);
    expect(view.answer().disabled).toBe(true);
    fireEvent.click(view.answer());
    expect(view.onRun).not.toHaveBeenCalled();
  });

  it.each(languages)(
    'stays off while an answer is on its way (%s)',
    async (language) => {
      const view = mount(language, true);
      await presentArea();
      expect(view.answer().disabled).toBe(true);
      fireEvent.click(view.answer());
      expect(view.onRun).not.toHaveBeenCalled();
      expect(view.getByRole('status').textContent).toBe(
        text(language, 'story.loading'),
      );
    },
  );
});

it.each(languages)(
  'the standalone activity picker shows the source and returns the chosen code (%s)',
  async (language) => {
    const source = makeSource({
      sourceId: 'src-activity-spine',
      publisher: 'INVENTED spine publisher',
      licenceBasis: 'owner_decision',
      termsWords: 'INVENTED spine terms',
      termsReadOn: 'pending',
    });
    stubResolve(
      (kind) => [{ ...found(kind)[2], source_id: source.sourceId }],
      source,
    );
    const view = mountPicker(language, 'activity');
    const results = await search(view.container, 'activity', BOTH[language]);
    expect(drawnKeys(results)).toEqual(['INVENTED-both']);
    const credits = view.container.querySelectorAll(
      '[data-part="view-credit"][data-source="src-activity-spine"]',
    );
    expect(credits).toHaveLength(1);
    const credit = credits[0]!;
    expect(credit.querySelector('[data-credit-publisher]')?.textContent).toBe(
      source.publisher,
    );
    fireEvent.click(credit.querySelector('summary')!);
    const details = credit.querySelector('details')!;
    expect(details.open).toBe(true);
    expect(
      details.querySelectorAll('[data-component="source_credit"]'),
    ).toHaveLength(1);
    expect(source.licenceBasis).toBe('owner_decision');
    expect(details.textContent).not.toContain(source.licenceBasis);
    expect(details.textContent).not.toContain(source.termsReadOn);
    expect(
      details
        .querySelector('[data-credit-word]')
        ?.getAttribute('data-credit-word'),
    ).toBe('drawer.noReadDate');
    const chips = details.querySelectorAll(
      '[data-fact-chip="reference"],[data-credit-word]',
    );
    expect([...chips].map((chip) => chip.textContent)).toEqual([
      source.publisher,
      source.termsWords,
      language === 'ar' ? 'لم تُقرأ بعد' : 'Not yet read',
    ]);
    fireEvent.click(results.querySelector('[data-candidate="INVENTED-both"]')!);
    expect(view.onSelect).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({
        kind: 'activity',
        commerce_code: 'INVENTED-both-code',
      }),
    );
  },
);

describe('a name held in one language only', () => {
  it.each(cases)(
    'is drawn as its own language on the other page, on the candidate and once chosen (%s, %s)',
    async (language, kind) => {
      stubResolve();
      const view = mountPicker(language, kind);
      const results = await search(view.container, kind);
      const own = otherOf(language);
      const button = results.querySelector<HTMLButtonElement>(
        `[data-candidate="${ONLY_KEY[own]}"]`,
      )!;
      expect(button.textContent).toBe(ONLY[own]);
      expect(within(results).getByRole('button', { name: ONLY[own] })).toBe(
        button,
      );
      const drawn = button.querySelector('bdi')!;
      expect(drawn.getAttribute('lang')).toBe(own);
      expect(drawn.getAttribute('dir')).toBe(direction(own));
      fireEvent.click(button);
      const chosen = view.chosenName();
      expect(chosen.textContent).toBe(ONLY[own]);
      expect(chosen.getAttribute('lang')).toBe(own);
      expect(chosen.getAttribute('dir')).toBe(direction(own));
    },
  );

  it.each(cases)(
    'leaves a name in the page language as it was drawn before (%s, %s)',
    async (language, kind) => {
      stubResolve();
      const view = mountPicker(language, kind);
      const results = await search(view.container, kind);
      for (const [key, name] of [
        ['INVENTED-both', BOTH[language]],
        [ONLY_KEY[language], ONLY[language]],
      ] as const) {
        const drawn = results.querySelector(`[data-candidate="${key}"] bdi`)!;
        expect(drawn.textContent).toBe(name);
        expect(drawn.hasAttribute('lang')).toBe(false);
        expect(drawn.hasAttribute('dir')).toBe(false);
      }
      fireEvent.click(
        results.querySelector('[data-candidate="INVENTED-both"]')!,
      );
      const chosen = view.chosenName();
      expect(chosen.textContent).toBe(BOTH[language]);
      expect(chosen.hasAttribute('lang')).toBe(false);
      expect(chosen.hasAttribute('dir')).toBe(false);
    },
  );

  it.each(cases)(
    'offers no candidate without a name (%s, %s)',
    async (language, kind) => {
      stubResolve();
      const view = mountPicker(language, kind);
      const results = await search(view.container, kind);
      expect(drawnKeys(results)).toEqual([
        ONLY_KEY.ar,
        ONLY_KEY.en,
        'INVENTED-both',
      ]);
      for (const button of within(results).getAllByRole('button'))
        expect(button.textContent!.trim()).not.toBe('');
    },
  );

  it.each(cases)(
    'says that nothing matched when no found candidate has a name (%s, %s)',
    async (language, kind) => {
      stubResolve((asked) => found(asked).slice(3));
      const view = mountPicker(language, kind);
      const results = await search(view.container, kind);
      expect(drawnKeys(results)).toEqual([]);
      expect(
        within(pickerForm(view.container, kind)).getByRole('status')
          .textContent,
      ).toBe(text(language, 'draw.noMatch'));
    },
  );
});

describe('the line under the activity field', () => {
  it.each(languages)(
    'stands under the field, in the caption style, and describes it (%s)',
    (language) => {
      const { container } = mountPicker(language, 'activity');
      const form = pickerForm(container, 'activity');
      const name = text(language, 'draw.activity');
      const field = within(form).getByLabelText(name);
      expect(field).toHaveProperty('value', '');
      const line = field.nextElementSibling!;
      expect(line.textContent).toBe(LINE[language]);
      expect(line.tagName).toBe('P');
      expect(line.className).toBe('story-caption');
      expect(line.id).not.toBe('');
      expect(field.getAttribute('aria-describedby')).toBe(line.id);
      expect(
        within(form).getByRole('textbox', {
          name,
          description: LINE[language],
        }),
      ).toBe(field);
      expect(within(container).getAllByText(LINE[language])).toEqual([line]);
    },
  );

  it.each(languages)('is not given to the place field (%s)', (language) => {
    const { container } = mount(language);
    expect(within(container).queryByText(LINE[language])).toBeNull();
    expect(
      within(container).queryByText(text(language, 'draw.activity')),
    ).toBeNull();
    const place = container.querySelector<HTMLElement>(
      '[data-picker="place"]',
    )!;
    const field = within(place).getByLabelText(
      text(language, 'draw.namedPlace'),
    );
    expect(field.hasAttribute('aria-describedby')).toBe(false);
    expect(within(place).queryByText(LINE[language])).toBeNull();
    expect(
      within(place).getByRole('textbox', {
        name: text(language, 'draw.namedPlace'),
        description: '',
      }),
    ).toBe(field);
  });

  it('is one key in both language files, the Arabic one pending native review', () => {
    expect((en.strings as Record<string, string>)[LINE_KEY]).toBe(LINE.en);
    expect((ar.strings as Record<string, string>)[LINE_KEY]).toBe(LINE.ar);
    expect((ar.review as Record<string, string>)[LINE_KEY]).toBe(
      'pending-native-review',
    );
  });
});
