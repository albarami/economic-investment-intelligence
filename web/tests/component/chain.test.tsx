// @vitest-environment jsdom
import { useState } from 'react';
import { cleanup, fireEvent, render, within } from '@testing-library/react';
import { afterEach, assert, describe, expect, it, vi } from 'vitest';

afterEach(() => {
  cleanup();
});

import { catalogue, type AnswerDraft } from '../../src/brief/catalogue';
import { FactChip } from '../../src/facts/FactChip';
import { text as catalogueText } from '../../src/i18n';
import type {
  MissingLink,
  SourceCreditFields,
  SourceMetadata,
} from '../../src/facts/types';
import { Pair, SourceCredit, splitSource } from '../../src/facts/SourceCredit';
import {
  EvidenceMark,
  WITHHELD_SHAPE,
  STATUS_SHAPE,
  markIdentified,
  shapesCollide,
} from '../../src/facts/ProvenanceMark';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import { AnswerShell } from '../../src/shell/AnswerShell';
import { readBuildingHeights } from '../../src/stage/buildings3d';
import { heightsBody } from '../fixtures/building-heights';
import { reviewMarks } from '../../src/i18n';
import en from '../../src/i18n/en.json';
import ar from '../../src/i18n/ar.json';
import {
  calendarFact,
  chainCuts,
  completeInput,
  completeRegistry,
  factId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
  registryFrom,
  twoSourceInput,
} from '../fixtures/facts';
import { numeralsOutsideChips } from '../fixtures/numerals';

const DIGIT = /\p{Nd}/u;
const CLASS_WORD =
  /Public|Synthetic|Simulated|Suppressed|عام|العام|عامة|العامة|علني|العلني|علنية|العلنية|اصطناعي|الاصطناعي|اصطناعية|الاصطناعية|محاكاة|المحاكاة|بالمحاكاة|محجوب|المحجوب|محجوبة|المحجوبة/;

function buttonOf(view: { container: HTMLElement }): HTMLElement {
  return within(view.container).getByRole('button');
}

describe('incomplete lineage', () => {
  it('renders no digit when the only source row is missing', () => {
    const input = completeInput();
    const registry = registryFrom({ ...input, sources: [] });
    const view = render(
      <FactChip
        variant="value"
        size="standard"
        factId={factId(0)}
        registry={registry}
        language="en"
        onOpen={() => undefined}
      />,
    );
    expect(DIGIT.test(view.container.textContent ?? '')).toBe(false);
  });

  it.each(chainCuts())('renders no digit when $name is missing', (cut) => {
    const view = render(
      <FactChip
        variant="value"
        size="standard"
        factId={factId(0)}
        registry={registryFrom(cut.input)}
        language="en"
        onOpen={() => undefined}
      />,
    );
    expect(DIGIT.test(view.container.textContent ?? '')).toBe(false);
  });
});

describe('chip family', () => {
  it('renders a real zero and refuses a missing fact without a zero', () => {
    const zero = registryFrom({
      ...completeInput(),
      facts: [makeBinding({ fact: makeFact({ value: 0 }) })],
    });
    const shown = render(
      <FactChip
        variant="value"
        size="standard"
        factId={factId(0)}
        registry={zero}
        language="en"
        onOpen={() => undefined}
      />,
    );
    expect(buttonOf(shown).textContent).toContain('0');
    const empty = render(
      <FactChip
        variant="value"
        size="standard"
        factId={factId(3)}
        registry={zero}
        language="en"
        onOpen={() => undefined}
      />,
    );
    expect(buttonOf(empty).textContent).toContain('No data');
    expect(DIGIT.test(buttonOf(empty).textContent ?? '')).toBe(false);
  });

  it('keeps the same digits in both languages for a count and a date', () => {
    const registry = completeRegistry();
    for (const language of ['en', 'ar'] as const) {
      const view = render(
        <FactChip
          variant="value"
          size="hero"
          factId={factId(0)}
          registry={registry}
          language={language}
          onOpen={() => undefined}
        />,
      );
      expect(buttonOf(view).textContent).toContain('48');
    }
    const dated = calendarFact('calendar_date', '2024-03-14');
    const english = render(
      <FactChip
        variant="value"
        size="standard"
        factId={factId(0)}
        registry={dated}
        language="en"
        onOpen={() => undefined}
      />,
    );
    const arabic = render(
      <FactChip
        variant="value"
        size="standard"
        factId={factId(0)}
        registry={dated}
        language="ar"
        onOpen={() => undefined}
      />,
    );
    expect(buttonOf(english).textContent).toMatch(/March/);
    expect(buttonOf(arabic).textContent).toMatch(/مارس/);
    expect(buttonOf(english).textContent).toContain('2024');
    expect(buttonOf(arabic).textContent).toContain('2024');
  });

  it('opens from a click or Enter on each value size and on compact', () => {
    const registry = completeRegistry();
    const sizes = ['hero', 'large', 'standard', 'inline'] as const;
    for (const size of sizes) {
      const onOpen = vi.fn();
      const view = render(
        <FactChip
          variant="value"
          size={size}
          factId={factId(0)}
          registry={registry}
          language="en"
          onOpen={onOpen}
        />,
      );
      const button = buttonOf(view);
      fireEvent.click(button);
      fireEvent.keyDown(button, { key: 'Enter' });
      expect(onOpen).toHaveBeenCalledTimes(2);
      expect(onOpen).toHaveBeenCalledWith(factId(0));
      expect(CLASS_WORD.test(button.getAttribute('aria-label') ?? '')).toBe(
        false,
      );
      view.unmount();
    }
    const onOpen = vi.fn();
    const compact = render(
      <FactChip
        variant="compact"
        factId={factId(0)}
        registry={registry}
        language="en"
        onOpen={onOpen}
      />,
    );
    fireEvent.keyDown(buttonOf(compact), { key: 'Enter' });
    expect(onOpen).toHaveBeenCalledWith(factId(0));
  });

  it('shows a range under an estimated count and an error when a companion is missing', () => {
    const low = factId(1);
    const high = factId(2);
    const ready = registryFrom({
      ...completeInput(),
      facts: [
        makeBinding({
          fact: makeFact({ value: 48 }),
          presentation: 'estimated_count',
          rangeLowId: low,
          rangeHighId: high,
        }),
        makeBinding({ fact: makeFact({ fact_id: low, value: 40 }) }),
        makeBinding({ fact: makeFact({ fact_id: high, value: 50 }) }),
      ],
    });
    const view = render(
      <FactChip
        variant="value"
        size="large"
        factId={factId(0)}
        registry={ready}
        language="en"
        onOpen={() => undefined}
      />,
    );
    expect(buttonOf(view).textContent).toContain('40\u201350');
    const broken = registryFrom({
      ...completeInput(),
      facts: [
        makeBinding({
          presentation: 'estimated_count',
          rangeLowId: low,
          rangeHighId: high,
        }),
      ],
    });
    const refused = render(
      <FactChip
        variant="compact"
        factId={factId(0)}
        registry={broken}
        language="en"
        onOpen={() => undefined}
      />,
    );
    expect(DIGIT.test(refused.container.textContent ?? '')).toBe(false);
  });

  it('renders no digit when the unit is unknown', () => {
    const registry = registryFrom({
      ...completeInput(),
      facts: [makeBinding({ fact: makeFact({ unit: 'not-a-unit' }) })],
    });
    const view = render(
      <FactChip
        variant="value"
        size="standard"
        factId={factId(0)}
        registry={registry}
        language="en"
        onOpen={() => undefined}
      />,
    );
    expect(view.container.querySelector('[data-state="error"]')).toBeTruthy();
    expect(DIGIT.test(view.container.textContent ?? '')).toBe(false);
  });

  it('leaves a withheld value empty and still opens the chain', () => {
    const registry = registryFrom({
      ...completeInput(),
      facts: [
        makeBinding({
          fact: makeFact({ provenance: 'suppressed', value: 48 }),
        }),
      ],
    });
    const onOpen = vi.fn();
    const view = render(
      <FactChip
        variant="value"
        size="standard"
        factId={factId(0)}
        registry={registry}
        language="en"
        onOpen={onOpen}
      />,
    );
    const button = buttonOf(view);
    expect(DIGIT.test(button.textContent ?? '')).toBe(false);
    expect(button.textContent ?? '').not.toMatch(
      /privacy|protected|suppressed/i,
    );
    fireEvent.click(button);
    expect(onOpen).toHaveBeenCalledWith(factId(0));
  });

  it('tags an input chip and renders a reference without a class mark', () => {
    const input = render(
      <FactChip
        variant="input"
        language="en"
        value=""
        onChange={() => undefined}
        presets={[]}
      />,
    );
    expect(within(input.container).getByLabelText('Your inputs')).toBeTruthy();
    expect(input.container.querySelector('[data-fact-id]')).toBeNull();
    const reference = render(
      <FactChip
        variant="reference"
        language="en"
        kind="published_text"
        value="v1"
        recordId="method-row"
      />,
    );
    expect(reference.container.textContent).toContain('v1');
    expect(reference.container.querySelector('[data-mark]')).toBeNull();
  });
});

describe('source chain', () => {
  it.each(['en', 'ar'] as const)(
    'keeps numerals in returned source metadata inside reference chips (%s)',
    (language) => {
      const input = completeInput();
      input.lineages[0]!.method = 'invented.method2026';
      input.sources[0]!.publisher = 'INVENTED-publisher2026';
      input.sources[0]!.datasetOrPage = 'INVENTED-dataset2026';
      input.sources[0]!.licenceOrTerms = 'INVENTED-terms2026';
      const view = render(
        <SourceChainDrawer
          factId={factId(0)}
          registry={registryFrom(input)}
          language={language}
          onClose={() => undefined}
        />,
      );
      expect(view.container.textContent).toContain('INVENTED-dataset2026');
      expect(numeralsOutsideChips(view.container)).toEqual([]);
    },
  );
  it.each(['en', 'ar'] as const)(
    'titles the drawer in the page language (%s)',
    (language) => {
      const view = render(
        <SourceChainDrawer
          factId={factId(0)}
          registry={completeRegistry()}
          language={language}
          onClose={() => undefined}
        />,
      );
      const title = within(view.container).getByRole('heading', { level: 2 });
      const body = view.container.querySelector('.drawer-body');
      expect(body?.getAttribute('lang')).toBe(language);
      expect(body?.getAttribute('dir')).toBe(language === 'ar' ? 'rtl' : 'ltr');
      expect(title.textContent).toBe(
        language === 'ar' ? 'المصدر والشروط' : 'Source and terms',
      );
      expect(title.getAttribute('lang')).toBe(language);
      expect(title.getAttribute('dir')).toBe(language === 'ar' ? 'rtl' : 'ltr');
      view.unmount();
    },
  );

  it('lists the chain and the receipt only when an address is injected', () => {
    const registry = completeRegistry();
    const open = render(
      <SourceChainDrawer
        factId={factId(0)}
        registry={registry}
        language="en"
        receiptHref="/privacy-receipt"
        onClose={() => undefined}
      />,
    );
    const parts = [...open.container.querySelectorAll('[data-part]')].map(
      (node) => node.getAttribute('data-part'),
    );
    expect(parts).toEqual([
      'label',
      'chip',
      'status',
      'coverage',
      'caveat',
      'method',
      'why',
      'source',
      'receipt',
    ]);
    const ready = registry.resolve(factId(0));
    expect(ready.status).toBe('ready');
    if (ready.status !== 'ready') throw Error('expected complete chain');
    expect(ready.binding.fact.reliability).toBe('standard');
    expect(ready.binding.fact.fact_id).toBe(factId(0));
    expect(ready.table.tableName).toBe('sample_counts');
    expect(ready.lineage.method).toBe('sample_method');
    for (const value of [
      factId(0),
      ready.table.tableName,
      ready.lineage.method,
    ])
      expect(open.container.textContent).not.toContain(value);
    expect(within(open.container).getByRole('link').getAttribute('href')).toBe(
      '/privacy-receipt',
    );
    expect(numeralsOutsideChips(open.container)).toEqual([]);
    open.unmount();
    const closed = render(
      <SourceChainDrawer
        factId={factId(0)}
        registry={registry}
        language="en"
        onClose={() => undefined}
      />,
    );
    expect(closed.container.querySelector('[data-part="receipt"]')).toBeNull();
  });

  it('names a missing link and shows no digit', () => {
    const registry = registryFrom({ ...completeInput(), sources: [] });
    const view = render(
      <SourceChainDrawer
        factId={factId(0)}
        registry={registry}
        language="en"
        onClose={() => undefined}
      />,
    );
    expect(
      view.container.querySelector('[data-missing="source"]'),
    ).toBeTruthy();
    expect(DIGIT.test(view.container.textContent ?? '')).toBe(false);
  });

  it('keeps distinct evidence-status shapes', () => {
    expect(shapesCollide(STATUS_SHAPE)).toBe(false);
    expect(shapesCollide({ ...STATUS_SHAPE, withheld: WITHHELD_SHAPE })).toBe(
      false,
    );
    expect(shapesCollide({ ...STATUS_SHAPE, withheld: 'disc' })).toBe(true);
    expect(shapesCollide({ ...STATUS_SHAPE, inferred: 'disc' })).toBe(true);
  });
});

describe.each(['en', 'ar'] as const)('source credit in %s', (language) => {
  const arabic = language === 'ar';
  function drawer(input: ReturnType<typeof twoSourceInput>) {
    return render(
      <SourceChainDrawer
        factId={factId(0)}
        registry={registryFrom(input)}
        language={language}
        onClose={() => undefined}
      />,
    ).container;
  }

  it('keeps every height credit on its source except the older landmark gaps', () => {
    const body = heightsBody();
    Object.assign(body.sources[3]!, { termsWords: null, termsReadOn: null });
    const heights = readBuildingHeights(body);
    expect(heights.ok).toBe(true);
    if (!heights.ok) throw new Error(heights.reason);
    expect(heights.read.buildings).toEqual(body.buildings);
    expect(heights.read.sources).toEqual(body.sources);
    const view = render(
      <SourceChainDrawer
        factId={body.facts[0]!.fact.fact_id}
        registry={heights.read.registry}
        language={language}
        onClose={() => undefined}
      />,
    );
    const rows = view.container.querySelectorAll('[data-part="source"]');
    expect(rows).toHaveLength(body.sources.length);
    for (const [index, source] of body.sources.entries()) {
      expect(Object.keys(source)).toHaveLength(11);
      const row = rows[index]!;
      expect(row.textContent).toContain(source.publisher);
      const credit = row.querySelector('[data-component="source_credit"]')!;
      const chips = credit.querySelectorAll(
        '[data-fact-chip="reference"], [data-credit-word]',
      );
      const chain = heights.read.registry.resolve(body.facts[0]!.fact.fact_id);
      assert(chain.status === 'ready');
      expect(chain.sources[index]).toMatchObject({
        licenceBasis: source.licenceBasis,
      });
      expect(credit.textContent).not.toContain(source.licenceBasis);
      if (source.sourceId !== 'landmark_heights/SYN-LM-0001') {
        expect(credit.querySelector('[data-missing]')).toBeNull();
        expect(chips[1]?.textContent).toBe(
          source.termsWords === 'terms to be read'
            ? language === 'ar'
              ? 'لم نقرأ شروط الناشر بعد، لذلك لا نستطيع أن نبيّن ما تسمح به من إعادة استخدام.'
              : 'We have not read the publisher’s terms, so we cannot say what reuse they allow.'
            : source.termsWords,
        );
        expect(chips[2]?.getAttribute('data-kind')).toBe(
          source.termsReadOn === 'pending' ? 'catalogue' : 'calendar_date',
        );
        continue;
      }
      expect(chips).toHaveLength(1);
      expect(credit.querySelectorAll('[data-missing]')).toHaveLength(2);
      expect(
        credit.querySelector('[data-missing="terms_words"]')?.textContent,
      ).toBe(arabic ? 'نص الشروط غير متاح' : 'The terms are missing');
      expect(
        credit.querySelector('[data-missing="terms_read_on"]')?.textContent,
      ).toBe(
        arabic
          ? 'تاريخ قراءة الشروط غير متاح'
          : 'The terms-read date is missing',
      );
    }
  });

  it('names all three gaps when only the eight metadata fields reach the renderer', () => {
    const body = heightsBody();
    for (const source of body.sources) {
      for (const key of ['licenceBasis', 'termsWords', 'termsReadOn'])
        Reflect.deleteProperty(source, key);
      expect(Object.keys(source)).toHaveLength(8);
      const metadata: SourceMetadata = {
        ...source,
        kind: 'public_dataset',
        inputClass: 'public',
      };
      const { credit: fields } = splitSource(metadata);
      const { container } = render(
        <SourceCredit
          credit={fields}
          recordId={source.sourceId}
          language={language}
        />,
      );
      expect(container.textContent).toContain(source.publisher);
      const credit = container.querySelector(
        '[data-component="source_credit"]',
      );
      expect(
        credit?.querySelector('[data-missing="licence_basis"]')?.textContent,
      ).toBe(catalogueText(language, 'drawer.link.licence_basis'));
      expect(
        credit?.querySelector('[data-missing="terms_words"]')?.textContent,
      ).toBe(catalogueText(language, 'drawer.link.terms_words'));
      expect(
        credit?.querySelector('[data-missing="terms_read_on"]')?.textContent,
      ).toBe(catalogueText(language, 'drawer.link.terms_read_on'));
    }
    expect(readBuildingHeights(body)).toEqual({
      ok: false,
      reason: 'heights_chain',
    });
  });

  it('binds each publisher, basis and full terms to its own source', () => {
    const input = twoSourceInput();
    const root = drawer(input);
    const rows = root.querySelectorAll('[data-part="source"]');
    expect(rows).toHaveLength(2);
    for (const [index, source] of input.sources.entries()) {
      const row = rows[index]!;
      const chain = registryFrom(input).resolve(factId(0));
      assert(chain.status === 'ready');
      expect(chain.sources[index]).toEqual(source);
      expect(row.textContent).not.toContain(source.licenceBasis);
      for (const [label, value] of [
        [arabic ? 'الناشر' : 'Publisher', source.publisher],

        [arabic ? 'نص الشروط' : 'Terms as published', source.termsWords],
      ] as const) {
        const pair = [...row.querySelectorAll('.chain-pair')].find(
          (node) => node.querySelector('.chain-label')?.textContent === label,
        );
        const chip = pair?.querySelector('[data-fact-chip="reference"]');
        expect(chip?.textContent, label).toBe(value);
        expect(chip?.getAttribute('data-kind')).toBe('published_text');
        expect(chip?.getAttribute('data-record')).toBe(source.sourceId);
      }
    }
    expect(numeralsOutsideChips(root)).toEqual([]);
  });

  it('P2 keeps each terms-read date separate from retrieval', () => {
    const root = drawer(twoSourceInput());
    const dates = [...root.querySelectorAll('[data-part="source"]')].map(
      (row) =>
        [...row.querySelectorAll('[data-kind="calendar_date"]')].map((chip) => [
          chip.closest('.chain-pair')?.querySelector('.chain-label')
            ?.textContent,
          chip.getAttribute('data-record'),
          chip.textContent,
        ]),
    );
    const read = arabic ? 'تاريخ قراءة الشروط' : 'Terms read on';
    const retrieved = arabic ? 'تاريخ الاطلاع' : 'Retrieval date';
    expect(dates).toEqual([
      [
        [read, 'src_alpha', arabic ? '12 يناير 2024' : 'January 12, 2024'],
        [retrieved, 'src_alpha', arabic ? '14 مارس 2024' : 'March 14, 2024'],
      ],
      [
        [read, 'src_beta', arabic ? '6 فبراير 2024' : 'February 6, 2024'],
        [retrieved, 'src_beta', arabic ? '23 أبريل 2024' : 'April 23, 2024'],
      ],
    ]);
  });

  it.each([
    [
      'licenceBasis',
      'licence_basis',
      'معلومات الترخيص غير مكتملة.',
      'Licensing information is incomplete.',
    ],
    [
      'termsWords',
      'terms_words',
      'نص الشروط غير متاح',
      'The terms are missing',
    ],
    [
      'termsReadOn',
      'terms_read_on',
      'تاريخ قراءة الشروط غير متاح',
      'The terms-read date is missing',
    ],
  ] as const)(
    'P2 names an absent %s without substitution',
    (field, link, ar, en) => {
      const source = splitSource(twoSourceInput().sources[1]!);
      const credit: SourceCreditFields = source.credit;
      delete credit[field];
      const row = render(
        <>
          <SourceCredit
            credit={credit}
            language={language}
            recordId={source.sourceId}
          />
          <Pair
            label={catalogueText(language, 'drawer.retrieved')}
            language={language}
            kind="calendar_date"
            value={source.retrievalDate}
            recordId={source.sourceId}
          />
        </>,
      ).container;
      const missing = row.querySelector(`[data-missing="${link}"]`);
      expect(missing?.textContent).toBe(arabic ? ar : en);
      const retrieval = arabic ? '23 أبريل 2024' : 'April 23, 2024';
      expect(row.textContent?.split(retrieval)).toHaveLength(2);
    },
  );

  it('P7 refuses the credit with an extra property', () => {
    const input = twoSourceInput();
    const second = input.sources[1]!;
    Object.assign(second, { extraCredit: 'INVENTED' });
    const root = drawer(input);
    expect(root.querySelector('[data-missing="credit"]')?.textContent).toBe(
      arabic ? 'بيانات الإسناد غير صالحة' : 'Invalid source credit',
    );
    expect(root.textContent).not.toContain(second.publisher);
    expect(root.textContent).not.toContain(second.termsWords);
    expect(root.textContent).not.toContain('INVENTED');
  });

  it('P8 preserves both unread literals in the chain and explains them', () => {
    const input = twoSourceInput();
    const second = input.sources[1]!;
    second.termsWords = 'terms to be read';
    second.termsReadOn = 'pending';
    const row = drawer(input).querySelectorAll('[data-part="source"]')[1]!;
    const published = [
      ...row.querySelectorAll(
        ':is([data-kind="published_text"],[data-credit-word])[data-record="src_beta"]',
      ),
    ].map((chip) => chip.textContent);
    const chain = registryFrom(input).resolve(factId(0));
    assert(chain.status === 'ready');
    expect(chain.sources[1]).toMatchObject({
      termsWords: 'terms to be read',
      termsReadOn: 'pending',
    });
    expect(published).not.toContain('terms to be read');
    expect(published).not.toContain('pending');
    expect(published).toContain(
      language === 'ar'
        ? 'لم نقرأ شروط الناشر بعد، لذلك لا نستطيع أن نبيّن ما تسمح به من إعادة استخدام.'
        : 'We have not read the publisher’s terms, so we cannot say what reuse they allow.',
    );
    expect(published).toContain(
      language === 'ar' ? 'لم تُقرأ بعد' : 'Not yet read',
    );
    expect(row.querySelectorAll('[data-kind="calendar_date"]')).toHaveLength(1);
  });
});

describe('shell', () => {
  function draft(): AnswerDraft {
    return {
      catalogueVersion: catalogue.version,
      accountingPassed: true,
      subject: 'area' as const,
      componentKey: 'foundation_note',
      props: [] as string[],
      directive: null,
      slots: [
        {
          factId: factId(0),
          provenance: 'public' as const,
          metric: 'people',
        },
      ],
    };
  }

  it('P7 opens the selected source credit but refuses assistant-supplied props', () => {
    const selection = { ...draft(), componentKey: 'source_credit' };
    const registry = registryFrom(twoSourceInput());
    const shell = (row: AnswerDraft) => (
      <AnswerShell
        language="en"
        theme="dark"
        extractUrl={null}
        registry={registry}
        draft={row}
      />
    );
    const view = render(shell(selection));
    const brief = view.container.querySelector('.brief')!;
    expect(brief.getAttribute('data-state')).toBe('shown');
    fireEvent.click(brief.querySelector('[data-fact-chip]')!);
    const dialog = within(view.container).getByRole('dialog');
    expect(
      dialog.querySelectorAll('[data-component="source_credit"]'),
    ).toHaveLength(2);
    fireEvent.keyDown(document, { key: 'Escape' });
    view.rerender(shell({ ...selection, props: ['publisher'] }));
    expect(brief.getAttribute('data-state')).toBe('default');
    expect(brief.querySelector('[data-fact-chip]')).toBeNull();
  });

  it('returns focus to the chip and keeps review marks off the page', () => {
    const registry = completeRegistry();
    const row = draft();
    const view = render(
      <AnswerShell
        language="ar"
        theme="dark"
        extractUrl={null}
        registry={registry}
        draft={row}
      />,
    );
    expect(view.container.textContent ?? '').not.toContain(
      'pending-native-review',
    );
    expect(view.container.textContent ?? '').not.toContain('model-review');
    const parts = import.meta.glob<{ strings: Record<string, string> }>(
      '../../src/i18n/parts/*.en.json',
      { eager: true, import: 'default' },
    );
    const partKeys = Object.values(parts).flatMap(({ strings }) =>
      Object.keys(strings),
    );
    expect(partKeys).toContain('opening.unavailable');
    expect(partKeys).not.toContain('opening.hero');
    expect(reviewMarks()).toHaveLength(
      Object.keys(en.strings).length + partKeys.length,
    );
    expect(
      reviewMarks().every(
        (mark) => mark === 'pending-native-review' || mark === 'model-review',
      ),
    ).toBe(true);
    expect(
      reviewMarks().filter((mark) => mark === 'model-review'),
      // Decision 0207 plus the update notice and its button. The credit of
      // the second height source and the changed strings listed below
      // wait for native review again.
      // Eleven structured address strings passed model review.
      // Four image and button labels changed to upper and lower.
      // The publisher link changed and awaits review again.
    ).toHaveLength(237 + 18 + 2 - 1 - 9 - 9 + 11 - 4 - 1);
    for (const key of [
      'chip.open',
      'layers.chain.action',
      'layers.fc.method',
      'layers.name.fdi_projects',
      'drawer.missing',
      'operational.defaultPriceRead',
      'operational.method',
      'operational.price',
      'layers.apportion.method',
      'sheet.expand',
      'draw.noMatch',
      'draw.gazetteerOnly',
      'layers.not_ranked.below_ranking_floor',
      'layers.not_ranked.no_denominator',
      'layers.not_ranked.missing_input',
      'layers.not_ranked.name',
      'layers.fc.zone',
      'layers.fc.district',
      'comparison.history.before',
      'comparison.history.after',
      'comparison.history.showBefore',
      'comparison.history.showAfter',
    ] as const)
      expect(ar.review[key]).toBe('pending-native-review');
    expect(ar.review['credits.wsf3d.copyright']).toBe('pending-native-review');
    expect(ar.review['opening.updated']).toBe('model-review');
    expect(ar.review['opening.reload']).toBe('model-review');
    const chip = view.container.querySelector('.brief [data-fact-chip]');
    if (!(chip instanceof HTMLElement)) throw new Error('missing chip');
    chip.focus();
    fireEvent.click(chip);
    const close = within(view.container).getByRole('button', { name: 'إغلاق' });
    expect(document.activeElement).toBe(close);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(document.activeElement).toBe(chip);
    expect(view.container.querySelector('.brief')?.hasAttribute('inert')).toBe(
      false,
    );
  });

  it('does not start a map when the extract is absent', () => {
    const starter = vi.fn();
    const fetchSpy = vi.spyOn(globalThis, 'fetch');
    const view = render(
      <AnswerShell
        language="en"
        theme="light"
        extractUrl={null}
        mapStarter={starter}
      />,
    );
    expect(
      view.container.querySelector('[data-state="asset-absent"]'),
    ).toBeTruthy();
    expect(starter).not.toHaveBeenCalled();
    expect(
      fetchSpy.mock.calls.every(
        ([path, options]) =>
          path === '/api/map-modes' && options?.cache === 'no-store',
      ),
    ).toBe(true);
    fetchSpy.mockRestore();
  });

  it('withdraws an ungated or wrongly slotted answer', () => {
    const registry = completeRegistry();
    const base = draft();
    const cases = [
      { ...base, accountingPassed: false },
      { ...base, catalogueVersion: 'abc' },
      { ...base, componentKey: 'unknown_card' },
      { ...base, props: ['extra'] },
      {
        ...base,
        directive: { name: 'missing', fields: {} },
      },
      {
        ...base,
        subject: 'place_public' as const,
        slots: [
          {
            factId: factId(0),
            provenance: 'synthetic' as const,
            metric: 'people',
          },
        ],
      },
      {
        ...base,
        subject: 'fdi_project' as const,
        slots: [
          {
            factId: factId(0),
            provenance: 'simulated' as const,
            metric: 'people',
          },
        ],
      },
      {
        ...base,
        subject: 'register_company' as const,
        slots: [
          {
            factId: factId(0),
            provenance: 'synthetic' as const,
            metric: 'wage',
          },
        ],
      },
    ];
    for (const row of cases) {
      const view = render(
        <AnswerShell
          language="en"
          theme="dark"
          extractUrl={null}
          registry={registry}
          draft={row}
        />,
      );
      expect(view.container.querySelector('[data-fact-chip]')).toBeNull();
      expect(
        view.container.querySelector('[data-state="default"]'),
      ).toBeTruthy();
      view.unmount();
    }
    const counted = registryFrom({
      ...completeInput(),
      facts: [
        makeBinding({
          metricKey: 'employee_count',
          fact: makeFact({
            provenance: 'synthetic',
            input_classes: ['synthetic'],
          }),
        }),
      ],
      lineages: [makeLineage({ inputClasses: ['synthetic'] })],
      sources: [
        makeSource({ kind: 'synthetic_feed', inputClass: 'synthetic' }),
      ],
    });
    const allowed = render(
      <AnswerShell
        language="en"
        theme="dark"
        extractUrl={null}
        registry={counted}
        draft={{
          ...base,
          subject: 'register_company',
          slots: [
            {
              factId: factId(0),
              provenance: 'synthetic',
              metric: 'employee_count',
            },
          ],
        }}
      />,
    );
    expect(allowed.container.querySelector('[data-fact-chip]')).toBeTruthy();
  });
});

function DrawerHost({
  registry,
  id,
}: {
  registry: ReturnType<typeof completeRegistry>;
  id: string;
}) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div>
      <FactChip
        variant="value"
        size="standard"
        factId={id}
        registry={registry}
        language="en"
        onOpen={setOpen}
      />
      {open ? (
        <SourceChainDrawer
          factId={open}
          registry={registry}
          language="en"
          onClose={() => setOpen(null)}
        />
      ) : null}
    </div>
  );
}

describe('F10 chip and chain plants', () => {
  it('catches a raw numeral outside a chip', () => {
    const view = render(
      <div>
        <p>4</p>
        <span data-fact-chip="value">4</span>
      </div>,
    );
    expect(numeralsOutsideChips(view.container)).toEqual(['4']);
  });

  it('gives every evidence status a word and a shape', () => {
    const statuses = ['observed', 'inferred', 'still_to_test'] as const;
    for (const status of statuses) {
      const view = render(<EvidenceMark status={status} language="en" />);
      const mark = view.container.querySelector('[data-mark="status"]');
      expect(mark?.getAttribute('data-shape')).toBe(STATUS_SHAPE[status]);
      expect(mark?.querySelector('.mark-word')?.textContent).not.toBe('');
      expect(mark?.querySelector('.mark-glyph')).toBeTruthy();
      view.unmount();
    }
  });

  it('opens the same fact from either range bound', () => {
    const low = factId(1);
    const high = factId(2);
    const registry = registryFrom({
      ...completeInput(),
      facts: [
        makeBinding({
          fact: makeFact({ value: 48 }),
          presentation: 'estimated_count',
          rangeLowId: low,
          rangeHighId: high,
        }),
        makeBinding({ fact: makeFact({ fact_id: low, value: 40 }) }),
        makeBinding({ fact: makeFact({ fact_id: high, value: 50 }) }),
      ],
    });
    const onOpen = vi.fn();
    const view = render(
      <FactChip
        variant="value"
        size="large"
        factId={factId(0)}
        registry={registry}
        language="en"
        onOpen={onOpen}
      />,
    );
    const range = view.container.querySelector('.chip-range');
    expect(range).toBeTruthy();
    if (range) fireEvent.click(range);
    fireEvent.keyDown(buttonOf(view), { key: 'Enter' });
    expect(onOpen).toHaveBeenCalledTimes(2);
    expect(onOpen).toHaveBeenNthCalledWith(1, factId(0));
    expect(onOpen).toHaveBeenNthCalledWith(2, factId(0));
  });

  it('opens the drawer from a refused chip and from an error chip', () => {
    const refused = registryFrom({
      ...completeInput(),
      facts: [makeBinding({ fact: makeFact({ lineage_ref: 'missing' }) })],
    });
    const error = registryFrom({
      ...completeInput(),
      facts: [makeBinding({ fact: makeFact({ unit: 'not-a-unit' }) })],
    });
    for (const registry of [refused, error]) {
      const view = render(<DrawerHost registry={registry} id={factId(0)} />);
      fireEvent.click(buttonOf(view));
      expect(view.container.querySelector('[role="dialog"]')).toBeTruthy();
      view.unmount();
    }
  });

  it('formats month, year and published text in both languages', () => {
    const cases = [
      calendarFact('calendar_month', '2024-03'),
      calendarFact('calendar_year', '2024'),
      calendarFact('published_text', 'code-1'),
    ];
    for (const registry of cases) {
      for (const language of ['en', 'ar'] as const) {
        const view = render(
          <FactChip
            variant="value"
            size="standard"
            factId={factId(0)}
            registry={registry}
            language={language}
            onOpen={() => undefined}
          />,
        );
        expect(
          view.container.querySelector('[data-state="ready"]'),
        ).toBeTruthy();
        expect(buttonOf(view).textContent).not.toBe('');
        view.unmount();
      }
    }
  });
});

function missingCredit(field: keyof SourceCreditFields) {
  const input = twoSourceInput();
  Reflect.deleteProperty(input.sources[1]!, field);
  return input;
}

const LINK_INPUT: Record<MissingLink, () => ReturnType<typeof completeInput>> =
  {
    fact: () => ({
      ...completeInput(),
      facts: [makeBinding({ fact: makeFact({ release_id: '' }) })],
    }),
    release: () => ({ ...completeInput(), releases: [] }),
    table: () => ({ ...completeInput(), tables: [] }),
    lineage: () => ({ ...completeInput(), lineages: [] }),
    method: () => ({
      ...completeInput(),
      lineages: [makeLineage({ method: '' })],
    }),
    method_version: () => ({
      ...completeInput(),
      lineages: [makeLineage({ methodVersion: '' })],
    }),
    source: () => ({ ...completeInput(), sources: [] }),
    publisher: () => ({
      ...completeInput(),
      sources: [makeSource({ publisher: '' })],
    }),
    licence_basis: () => missingCredit('licenceBasis'),
    terms_words: () => missingCredit('termsWords'),
    terms_read_on: () => missingCredit('termsReadOn'),
    dataset_or_page: () => ({
      ...completeInput(),
      sources: [makeSource({ datasetOrPage: '' })],
    }),
    licence_or_terms: () => ({
      ...completeInput(),
      sources: [makeSource({ licenceOrTerms: '' })],
    }),
    retrieval_date: () => ({
      ...completeInput(),
      sources: [makeSource({ retrievalDate: '' })],
    }),
    hash: () => ({
      ...completeInput(),
      sources: [makeSource({ sha256: '' })],
    }),
    release_identity: () => ({
      ...completeInput(),
      releases: [
        {
          releaseId:
            'b1c2d3e4f5a6b7c8b1c2d3e4f5a6b7c8b1c2d3e4f5a6b7c8b1c2d3e4f5a6b7c8',
        },
      ],
    }),
    input_class_source: () => ({
      ...completeInput(),
      lineages: [makeLineage({ inputClasses: ['public', 'synthetic'] })],
    }),
    source_kind: () => ({
      ...completeInput(),
      sources: [makeSource({ kind: 'synthetic_feed', inputClass: 'public' })],
    }),
    companion: () => ({
      ...completeInput(),
      facts: [makeBinding({ presentation: 'forecast' })],
    }),
  };

describe('N6 missing links, colour and range bounds', () => {
  it('takes the missing branch for every refused mounted credit field', () => {
    for (const link of [
      'licence_basis',
      'terms_words',
      'terms_read_on',
    ] as const) {
      const view = render(
        <SourceChainDrawer
          factId={factId(0)}
          registry={registryFrom(LINK_INPUT[link]())}
          language="en"
          onClose={() => undefined}
        />,
      );
      const missing = view.container.querySelector('[data-part="missing"]');
      expect(
        missing?.querySelector('[data-missing]')?.getAttribute('data-missing'),
      ).toBe(link);
      expect(view.container.querySelector('[data-part="source"]')).toBeNull();
      view.unmount();
    }
  });

  it('renders every missing-link sentence in both languages with no digit', () => {
    const links = Object.keys(LINK_INPUT) as MissingLink[];
    for (const link of links) {
      const registry = registryFrom(LINK_INPUT[link]());
      for (const language of ['en', 'ar'] as const) {
        const view = render(
          <SourceChainDrawer
            factId={factId(0)}
            registry={registry}
            language={language}
            onClose={() => undefined}
          />,
        );
        const sentence = catalogueText(language, 'drawer.missing');
        expect(
          view.container
            .querySelector('[data-missing]')
            ?.getAttribute('data-missing'),
        ).toBe(link);
        expect(view.container.textContent).toContain(sentence);
        expect(DIGIT.test(view.container.textContent ?? '')).toBe(false);
        view.unmount();
      }
    }
  });

  it('rejects a colour-only mark and keeps a shaped word', () => {
    const view = render(
      <div>
        <EvidenceMark status="observed" language="en" />
        <span data-mark="status" style={{ color: 'red' }} />
      </div>,
    );
    const marks = [...view.container.querySelectorAll('[data-mark]')];
    const real = marks[0];
    const planted = marks[1];
    expect(
      markIdentified(
        real?.getAttribute('data-shape') ?? null,
        real?.querySelector('.mark-word')?.textContent ?? '',
      ),
    ).toBe(true);
    expect(
      markIdentified(
        planted?.getAttribute('data-shape') ?? null,
        planted?.querySelector('.mark-word')?.textContent ?? '',
      ),
    ).toBe(false);
  });
});
