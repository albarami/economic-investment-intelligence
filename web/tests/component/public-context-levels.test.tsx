// @vitest-environment jsdom
/** S3-T14 levels. EII_WITHHELD_PLANT=zero or empty corrupts the rendered fixture. */
import { readFileSync } from 'node:fs';
import {
  cleanup,
  fireEvent,
  isInaccessible,
  render,
  within,
} from '@testing-library/react';
import { afterEach, expect, it, onTestFinished, vi } from 'vitest';

import { catalogue, fragmentField } from '../../src/brief/catalogue';
import {
  PublicContextCard,
  contextAccepted,
  type ContextPayload,
} from '../../src/cards/PublicContextCard';
import { createRegistry } from '../../src/facts/registry';
import { formatFactValue } from '../../src/facts/formatters';
import { text, type Language } from '../../src/i18n';
import { exposedCounts } from '../fixtures/audience-origin';
import {
  contextInput,
  contextPayloads,
  contextRegistry,
  creditedContextInput,
} from '../fixtures/public-context';
import { DEFERRED_ENTRIES_FILE } from '../question_lab/deferred';

afterEach(cleanup);

const labels = {
  en: ['Answer', 'Comparison', 'Evidence and method'],
  ar: ['الإجابة', 'المقارنة', 'الأدلة والمنهج'],
} as const;
const comparison = {
  night_lights: {
    en: 'No benchmark is available for this figure in this release.',
    ar: 'لا يتوفر معيار مرجعي لهذه القيمة في هذا الإصدار.',
  },
  venue_busyness: {
    en: 'This relative index is not a level to compare between venues.',
    ar: 'هذا المؤشر النسبي ليس مستوى للمقارنة بين الأماكن.',
  },
  population_age_sex: {
    en: 'This figure is display only and is not used for comparison.',
    ar: 'هذه القيمة للعرض فقط ولا تستخدم للمقارنة.',
  },
};

function toggle(root: HTMLElement, label: string) {
  const control = within(root).getByRole('button', { name: label });
  control.focus();
  expect(document.activeElement).toBe(control);
  fireEvent.click(control);
  const region = document.getElementById(
    control.getAttribute('aria-controls') ?? '',
  );
  expect(region).not.toBeNull();
  expect(control.getAttribute('aria-expanded')).toBe('true');
  return region!;
}

function noLooseNumerals(root: HTMLElement) {
  const clone = root.cloneNode(true) as HTMLElement;
  clone.querySelectorAll('[data-fact-chip]').forEach((chip) => chip.remove());
  expect(clone.textContent).not.toMatch(/\p{N}/u);
}

function enableVenueHeadline() {
  const entries = JSON.parse(
    readFileSync(`../${DEFERRED_ENTRIES_FILE}`, 'utf8'),
  ) as Record<string, string>;
  const fragment = entries['fragments.yaml']!;
  const fields = Array.from(
    fragment.matchAll(/^ {4}(template_en|template_ar): (".*")$/gm),
    ([, field, value]): [string, string] => [field!, JSON.parse(value!)],
  );
  const shipped = catalogue.fragments;
  catalogue.fragments = [
    ...shipped,
    { key: 'venue_busyness', kind: 'headline', fields },
  ];
  onTestFinished(() => {
    catalogue.fragments = shipped;
  });
}

function creditEvidence(
  payload: ContextPayload,
  language: Language,
  input: ReturnType<typeof creditedContextInput>,
) {
  if (payload.family === 'venue_busyness') enableVenueHeadline();
  const { container } = render(
    <PublicContextCard
      payload={payload}
      registry={createRegistry(input)}
      language={language}
      onOpen={() => undefined}
    />,
  );
  if (payload.family === 'venue_busyness')
    expect(container.querySelector('h2')?.textContent).toBe(
      language === 'ar'
        ? 'مؤشر الانشغال النسبي من BestTime'
        : 'BestTime relative busyness',
    );
  return toggle(container, labels[language][2]);
}

for (const language of ['en', 'ar'] as const) {
  for (const [index, payload] of contextPayloads.entries()) {
    if (payload.state !== 'ready') throw new Error('ready fixture required');

    it(`P1 ${payload.family} credits every contributing source in ${language}`, () => {
      const input = creditedContextInput();
      const region = creditEvidence(payload, language, input);
      const credits = [
        ...region.querySelectorAll('[data-component="source_credit"]'),
      ];
      expect(
        credits.map((credit) =>
          credit
            .closest('[data-context-source]')
            ?.getAttribute('data-context-source'),
        ),
      ).toEqual(input.lineages[index]!.sourceIds);
      for (const credit of credits) {
        const names = [...credit.querySelectorAll('.chain-label')];
        const unread =
          credit
            .closest('[data-context-source]')
            ?.getAttribute('data-context-source') === 'fixture_notes';
        expect(names.map((label) => label.textContent)).toEqual(
          language === 'ar'
            ? [
                'الناشر',
                unread ? 'إعادة الاستخدام' : 'نص الشروط',
                unread ? 'تاريخ الشروط' : 'تاريخ قراءة الشروط',
              ]
            : [
                'Publisher',
                unread ? 'Reuse' : 'Terms as published',
                unread ? 'Terms date' : 'Terms read on',
              ],
        );
      }
      noLooseNumerals(region);
    });

    it.each(creditedContextInput().lineages[index]!.sourceIds)(
      `P6 ${payload.family} keeps the full credit for %s visible regardless of terms in ${language}`,
      (id) => {
        const input = creditedContextInput();
        const region = creditEvidence(payload, language, input);
        const source = input.sources.find((row) => row.sourceId === id)!;
        const resolved = createRegistry(input).resolve(payload.factId);
        expect(resolved).toMatchObject({
          status: 'ready',
          sources: expect.arrayContaining([
            expect.objectContaining({
              sourceId: id,
              licenceBasis:
                id === 'busy_besttime' ? 'provider_terms' : source.licenceBasis,
            }),
          ]),
        });
        expect(region.textContent).not.toContain(source.licenceBasis);
        const kind =
          source.termsReadOn === 'pending' ? 'published_text' : 'calendar_date';
        const read = formatFactValue(
          source.termsReadOn!,
          kind,
          language,
          'reference',
        );
        if (!read.ok) throw new Error('valid terms fixture required');
        const chips = region.querySelectorAll(
          `[data-context-source="${id}"] [data-component="source_credit"] :is([data-fact-chip="reference"],[data-credit-word])[data-record="${id}"]`,
        );
        expect(
          [...chips]
            .filter((chip) => !isInaccessible(chip))
            .map((chip) => [chip.getAttribute('data-kind'), chip.textContent]),
          id,
        ).toEqual([
          ['published_text', source.publisher],
          [
            source.termsWords === 'terms to be read'
              ? 'catalogue'
              : 'published_text',
            source.termsWords === 'terms to be read'
              ? language === 'ar'
                ? 'لم نقرأ شروط الناشر بعد، لذلك لا نستطيع أن نبيّن ما تسمح به من إعادة استخدام.'
                : 'We have not read the publisher’s terms, so we cannot say what reuse they allow.'
              : source.termsWords,
          ],
          [
            source.termsReadOn === 'pending' ? 'catalogue' : kind,
            source.termsReadOn === 'pending'
              ? language === 'ar'
                ? 'لم تُقرأ بعد'
                : 'Not yet read'
              : read.text,
          ],
        ]);
      },
    );

    it(`L1 L6 ${payload.family} has ordered named level controls in ${language}`, () => {
      const view = render(
        <PublicContextCard
          payload={payload}
          registry={contextRegistry()}
          language={language}
          onOpen={() => undefined}
        />,
      );
      const controls = view.container.querySelectorAll(
        '[data-context-level] > button',
      );
      expect([...controls].map((node) => node.textContent)).toEqual(
        labels[language],
      );
      const article = view.container.querySelector('article')!;
      expect(article.lang).toBe(language);
      expect(article.dir).toBe(language === 'ar' ? 'rtl' : 'ltr');
      const answer = within(article).getByRole('button', {
        name: labels[language][0],
      });
      expect(answer.getAttribute('aria-expanded')).toBe('true');
      fireEvent.click(answer);
      expect(answer.getAttribute('aria-expanded')).toBe('false');
      const reopened = toggle(article, labels[language][0]);
      expect(
        reopened.querySelector('[data-fact-id]')?.getAttribute('data-fact-id'),
      ).toBe(payload.factId);
      for (const label of labels[language].slice(1)) toggle(article, label);
    });

    it(`L2 ${payload.family} comparison is a closed number-free sentence in ${language}`, () => {
      const view = render(
        <PublicContextCard
          payload={payload}
          registry={contextRegistry()}
          language={language}
          onOpen={() => undefined}
        />,
      );
      const sentence = comparison[payload.family][language];
      expect(
        fragmentField(
          `context_compare_${payload.family}`,
          language === 'ar' ? 'template_ar' : 'template_en',
        ),
      ).toBe(sentence);
      const region = toggle(view.container, labels[language][1]);
      expect(region.textContent).toBe(sentence);
      expect(region.querySelector('[data-fact-chip]')).toBeNull();
      expect(region.textContent).not.toMatch(/\p{N}/u);
    });

    it(`L3 ${payload.family} evidence follows the same fact and dated sources in ${language}`, () => {
      const input = contextInput();
      // Deliberately use numerals in every citation field, including method.
      input.sources[0]!.publisher = 'Sample Publisher 2';
      input.sources[0]!.datasetOrPage = 'Sample dataset 3';
      input.sources[0]!.licenceOrTerms = 'Sample terms 4';
      input.lineages.forEach((lineage) => {
        lineage.method = 'sample_method_v5';
      });
      const registry = createRegistry(input);
      const onOpen = vi.fn();
      const view = render(
        <PublicContextCard
          payload={payload}
          registry={registry}
          language={language}
          onOpen={onOpen}
        />,
      );
      const region = toggle(view.container, labels[language][2]);
      expect(region.getAttribute('data-fact-id')).toBe(payload.factId);
      const resolved = registry.resolve(payload.factId);
      expect(resolved.status).toBe('ready');
      if (resolved.status !== 'ready')
        throw new Error('complete fixture required');
      for (const field of [
        resolved.lineage.method,
        resolved.lineage.methodVersion,
        resolved.table.tableName,
      ]) {
        expect(region.textContent).not.toContain(field);
      }
      expect(resolved.lineage).toMatchObject(input.lineages[index]!);
      expect(resolved.table).toEqual(input.tables[index]);
      expect(resolved.sources).toEqual(input.sources);
      for (const source of resolved.sources) {
        for (const field of [
          source.publisher,
          source.datasetOrPage,
          source.licenceOrTerms,
        ]) {
          expect(region.textContent).toContain(field);
        }
        expect(region.textContent).not.toContain(source.sha256);
        const date = formatFactValue(
          source.retrievalDate,
          'calendar_date',
          language,
          'reference',
        );
        expect(date.ok).toBe(true);
        if (!date.ok) throw new Error('valid fixture date required');
        const row = region.querySelector(
          `[data-context-source="${source.sourceId}"]`,
        )!;
        const credit = row.querySelector('[data-component="source_credit"]')!;
        const dates = [...row.querySelectorAll('[data-kind="calendar_date"]')];
        expect(
          dates
            .filter((chip) => !credit.contains(chip))
            .map((chip) => chip.textContent),
        ).toEqual([date.text]);
        if (!('termsReadOn' in source)) throw new Error('terms date required');
        const read = formatFactValue(
          source.termsReadOn,
          'calendar_date',
          language,
          'reference',
        );
        expect(read.ok).toBe(true);
        if (!read.ok) throw new Error('valid terms date required');
        expect(
          dates
            .filter((chip) => credit.contains(chip))
            .map((chip) => chip.textContent),
        ).toEqual([read.text]);
      }
      fireEvent.click(
        view.container.querySelector('[data-fact-chip="value"]')!,
      );
      expect(onOpen).toHaveBeenCalledWith(payload.factId);
      noLooseNumerals(view.container);
    });

    it(`L4 L5 ${payload.family} withheld reason never becomes zero in ${language}`, () => {
      const input = contextInput();
      const binding = input.facts.find(
        (item) => item.fact.fact_id === payload.factId,
      )!;
      binding.fact.provenance = 'suppressed';
      binding.fact.value = 7391;
      const registry = createRegistry(input);
      const view = render(
        <PublicContextCard
          payload={payload}
          registry={registry}
          language={language}
          onOpen={() => undefined}
        />,
      );
      const withheld = view.container.querySelector('[data-state="withheld"]');
      expect(withheld).not.toBeNull();
      expect(
        view.container.querySelector(
          '[data-mark="withheld"][data-shape="lock"]',
        ),
      ).not.toBeNull();
      expect(
        view.container.querySelector('[data-pattern="hatch-lock"]'),
      ).not.toBeNull();
      expect(view.container.textContent).toContain(
        language === 'ar' ? 'قواعد الإفصاح' : 'disclosure rules',
      );
      if (process.env.EII_WITHHELD_PLANT === 'zero') {
        // Same DOM-corruption pattern as S3-T18, confined to this test fixture.
        withheld!.replaceChildren(
          document.createTextNode(language === 'ar' ? '٠' : '0'),
        );
      } else if (process.env.EII_WITHHELD_PLANT === 'empty') {
        withheld!.replaceChildren();
      }
      expect(withheld!.querySelector('.chip-withheld')).not.toBeNull();
      expect(exposedCounts(view.container, 7391)).toEqual([]);
      toggle(view.container, labels[language][1]);
      toggle(view.container, labels[language][2]);
      expect(exposedCounts(view.container, 7391)).toEqual([]);
      noLooseNumerals(view.container);
    });
  }

  it(`P1 names a missing credit link on the affected contributor in ${language}`, () => {
    const input = creditedContextInput();
    const id = input.lineages[0]!.sourceIds[1]!;
    delete input.sources.find((row) => row.sourceId === id)!.termsWords;
    const region = creditEvidence(contextPayloads[0]!, language, input);
    const missing = region.querySelector(
      `[data-context-source="${id}"] [data-missing="terms_words"]`,
    );
    expect(missing?.textContent).toBe(text(language, 'drawer.missing'));
    expect(region.querySelectorAll('[data-missing]')).toHaveLength(1);
    const rows = region.querySelectorAll('[data-context-source]');
    expect(rows).toHaveLength(1);
    expect(rows[0]!.textContent).toBe(missing!.textContent);
    expect(missing!.tagName).toBe('SPAN');
    const card = region.closest('article')!;
    expect(card.querySelector('[data-kind]')).toBeNull();
    expect(card.querySelector('[data-fact-chip]')).toBeNull();
    noLooseNumerals(card);
    expect(contextAccepted(contextPayloads[0], createRegistry(input))).toBe(
      false,
    );
  });

  function expectEmptyCard(
    registry: ReturnType<typeof contextRegistry>,
    payload = contextPayloads[0]!,
  ) {
    const { container } = render(
      <PublicContextCard
        payload={payload}
        registry={registry}
        language={language}
        onOpen={() => undefined}
      />,
    );
    expect(container.childNodes).toHaveLength(0);
  }

  it.each([
    ['licenceBasis', 'licence_basis'],
    ['termsReadOn', 'terms_read_on'],
    ['unknown', 'source'],
    ['publisher', 'publisher'],
  ] as const)(`P1 hides the card for %s in ${language}`, (field, missing) => {
    const input = creditedContextInput();
    const lineage = input.lineages[0]!;
    const source = input.sources.find(
      (row) => row.sourceId === lineage.sourceIds[1],
    )!;
    if (field === 'unknown') lineage.sourceIds[1] = 'INVENTED-absent';
    else if (field === 'publisher') source.publisher = ' ';
    else Reflect.deleteProperty(source, field);
    const registry = createRegistry(input);
    const payload = contextPayloads[0]!;
    if (payload.state !== 'ready') throw new Error('ready fixture required');
    expect(registry.resolve(payload.factId)).toStrictEqual({
      status: 'refused',
      missing,
    });
    expectEmptyCard(registry, payload);
  });

  it(`P1 hides the card for missing terms without a Public key in ${language}`, () => {
    const registry = contextRegistry();
    vi.spyOn(registry, 'resolve').mockReturnValue({
      status: 'refused',
      missing: 'terms_words',
    });
    expectEmptyCard(registry);
  });

  it(`P1 refuses an extra payload field before resolving missing terms in ${language}`, () => {
    const input = creditedContextInput();
    input.sources[0]!.termsWords = '';
    const registry = createRegistry(input);
    const resolve = vi.spyOn(registry, 'resolve');
    const payload = { ...contextPayloads[0]!, extra: 'INVENTED' };
    expectEmptyCard(registry, payload);
    expect(resolve).not.toHaveBeenCalled();
  });

  for (const payload of contextPayloads.slice(1)) {
    it(`P1 withholds ${payload.family} qualifiers on missing terms in ${language}`, () => {
      const input = creditedContextInput();
      input.sources[0]!.termsWords = '';
      const evidence = creditEvidence(payload, language, input);
      const card = evidence.closest('article')!;
      expect(
        card.querySelector('[data-context-level="answer"] [role="region"]')
          ?.textContent,
      ).toBe('');
      expect(card.querySelector('[data-fact-chip]')).toBeNull();
      expect(
        evidence
          .querySelector('[data-context-source]')
          ?.getAttribute('data-context-source'),
      ).toBe(input.sources[0]!.sourceId);
      expect(toggle(card, labels[language][1]).textContent).toBe(
        comparison[payload.family][language],
      );
      expect(card.querySelector('[data-caveat]')?.textContent).toBeTruthy();
      noLooseNumerals(card);
    });
  }

  for (const family of [
    'night_lights',
    'venue_busyness',
    'population_age_sex',
  ] as const) {
    for (const reason of family === 'venue_busyness'
      ? (['missing_input', 'no_forecast'] as const)
      : (['missing_input'] as const)) {
      it(`L4 ${family} NO_DATA ${reason} keeps template reason across levels in ${language}`, () => {
        const view = render(
          <PublicContextCard
            payload={{ family, state: 'no_data', reason }}
            registry={contextRegistry()}
            language={language}
            onOpen={() => undefined}
          />,
        );
        const expected = fragmentField(
          reason === 'no_forecast' ? 'context_no_forecast' : 'context_no_data',
          language === 'ar' ? 'template_ar' : 'template_en',
        )!;
        expect(view.container.textContent).toContain(expected);
        expect(
          view.container.querySelector('[data-state="NO_DATA"]'),
        ).not.toBeNull();
        toggle(view.container, labels[language][1]);
        const evidence = toggle(view.container, labels[language][2]);
        expect(evidence.textContent).toContain(expected);
        expect(
          view.container.querySelector('[data-fact-chip="value"]'),
        ).toBeNull();
        expect(view.container.querySelector('.chip-num')).toBeNull();
        noLooseNumerals(view.container);
      });
    }
  }
}

it('L6 levels preserve the existing logical layout and Arabic leading tokens', () => {
  const css = readFileSync('src/cards/public-context.css', 'utf8');
  expect(css).toContain('font: var(--eii-type-body)');
  expect(css).toContain('text-align: start');
  expect(css).not.toMatch(
    /(?:margin|padding|border)-(?:left|right)|text-align:\s*(?:left|right)/,
  );
});
