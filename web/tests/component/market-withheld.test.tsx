// @vitest-environment jsdom
import { act, cleanup, render } from '@testing-library/react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, expect, it, vi } from 'vitest';
import { hasText, text } from '../../src/i18n';
import { PARTS } from '../../src/journeys/answer/parts';
import { sheet } from '../support/sheets';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function whole(key: string, reason: string) {
  const survey = key === 'activity_profile';
  const bare = reason === 'missing_input' || reason === 'table_form_unknown';
  const mode = reason === 'not_published' ? 'bus' : null;
  const period = '2024';
  const month = '2024-02';
  const p = survey
    ? sheet(
        'business_size_sheet',
        bare
          ? { table_code: null, activity: null, period: null }
          : {
              table_code: 'sec_hr_size',
              activity: '561',
              period:
                reason === 'period_incomplete' ||
                reason === 'size_class_unknown'
                  ? null
                  : period,
            },
      )
    : sheet('transit_sheet', {
        mode,
        first: bare ? '' : month,
        last: bare ? '' : month,
      });
  p.body.status = 'NO_DATA';
  p.body.caveat_keys = [reason];
  const gap = (fields: object, reason_key = reason) =>
    p.entries.push({ ...fields, status: 'NO_DATA', reason_key });
  if (bare) gap({});
  else if (survey) {
    for (const band of ['under_10', '10_or_more'])
      gap({ kind: 'size', band, period: p.payload.period });
    gap({ kind: 'year', period });
    gap({ kind: 'per_establishment', period: p.payload.period });
  } else {
    if (mode) gap({ kind: 'month', mode, period: month });
    else {
      gap({ kind: 'all_modes', period: month });
      for (const item of ['bus', 'metro', 'tram'])
        gap({ kind: 'mode', mode: item, period: month }, 'chain_refused');
    }
    gap({ kind: 'year', mode, period }, 'period_incomplete');
    gap(
      { kind: 'change', mode, period: month, against: '2023-02' },
      'no_earlier_month',
    );
  }
  return p;
}

function wholeVisits(reason: string, kind = 'museums') {
  const bare = reason === 'missing_input' || reason === 'table_form_unknown';
  const p = sheet(
    'visits_sheet',
    bare
      ? {
          kind,
          venue_key: null,
          first: '',
          last: '',
          period: '',
        }
      : {
          kind,
          venue_key: null,
          first: '2024',
          last: '2024',
          period: '2024',
        },
  );
  p.body.status = 'NO_DATA';
  p.body.caveat_keys = [reason];
  if (bare) p.entries.push({ status: 'NO_DATA', reason_key: reason });
  else
    p.entries.push({
      kind: 'venue',
      venue_key:
        kind === 'museums' ? 'venue:visits_museum:9' : 'venue:visits_phcc:2',
      name_en: 'SYN-venue',
      name_ar: null,
      region: null,
      period: '2024',
      status: 'NO_DATA',
      reason_key: reason,
      note: null,
    });
  return p;
}

for (const language of ['en', 'ar'] as const)
  it.each([
    'missing_input',
    'table_form_unknown',
    'chain_refused',
    'period_incomplete',
    'not_published',
    'no_earlier_year',
  ])(
    'T6 venue_visits explains a whole %s once in ' + language,
    async (reason) => {
      wholeVisits(reason).mount();
      const item = PARTS['venue_visits'];
      expect(item?.room).toBe('sheet');
      const Part = item!.Part;
      await act(async () => {
        render(
          <Part
            asked={{
              key: 'venue_visits',
              values: {},
              subject: 'museums',
            }}
            language={language}
            onOpen={vi.fn()}
            onMap={vi.fn()}
            onAsk={vi.fn()}
            picked={null}
          />,
        );
      });
      const content = document.querySelector('.market');
      const message = 'market.sheet.' + reason;
      expect(hasText(message)).toBe(true);
      if (hasText(message))
        expect(content?.textContent).toBe(text(language, message));
      expect(document.body.textContent).not.toMatch(/_|\p{Nd}/u);
      expect(document.querySelector('[data-fact-chip]')).toBeNull();
    },
  );

for (const key of ['activity_profile', 'transit_users']) {
  const survey = key === 'activity_profile';
  const reasons = [
    'missing_input',
    'table_form_unknown',
    'chain_refused',
    'period_incomplete',
    ...(survey
      ? ['size_class_unknown', 'unit_unconfirmed', 'no_denominator']
      : ['not_published']),
  ];
  for (const language of ['en', 'ar'] as const)
    it.each(reasons)(
      'T5 ' + key + ' explains a whole %s once in ' + language,
      async (reason) => {
        whole(key, reason).mount();
        const item = PARTS[key];
        expect(item?.room).toBe('sheet');
        const Part = item!.Part;
        await act(async () => {
          render(
            <Part
              asked={{
                key,
                values: survey ? { business: 'restaurant' } : {},
                subject: reason === 'not_published' ? 'bus' : undefined,
              }}
              language={language}
              onOpen={vi.fn()}
              onMap={vi.fn()}
              onAsk={vi.fn()}
              picked={null}
            />,
          );
        });
        const content = document.querySelector('.market');
        const message = 'market.sheet.' + reason;
        expect(hasText(message)).toBe(true);
        if (hasText(message))
          expect(content?.textContent).toBe(text(language, message));
        expect(document.body.textContent).not.toMatch(/_|\p{Nd}/u);
        expect(document.querySelector('[data-fact-chip]')).toBeNull();
      },
    );
}

type Views = typeof import('../../src/journeys/answer/market/Market');
const views = import.meta.glob<Views>(
  '../../src/journeys/answer/market/Market.tsx',
  { eager: true },
);
const Sources = Object.values(views).at(0)?.Sources;

for (const readyRow of [false, true]) {
  it(`T7 an unavailable ${readyRow ? 'chain' : 'row'} leaves no source class or publication`, () => {
    const resolve = vi.fn(() => ({
      status: 'refused' as const,
      missing: 'lineage' as const,
    }));
    const registry = { resolve, directionReferencers: () => [] };
    const row = readyRow
      ? { status: 'OK' as const, fact_id: 'SYN-absent' }
      : { status: 'NO_DATA' as const, reason_key: 'chain_refused' as const };
    let markup: string | undefined;
    expect(() => {
      if (Sources)
        markup = renderToStaticMarkup(
          <Sources
            rows={[row]}
            d={{ language: 'ar', onOpen: vi.fn(), registry }}
            sourceClass="Sample"
          />,
        );
    }).not.toThrow();
    expect(markup).toBe('');
    expect(resolve.mock.calls).toEqual(readyRow ? [['SYN-absent']] : []);
  });
}

it('T8 inherited properties cannot select a question or a business', () => {
  type Routing = typeof import('../../src/journeys/answer/market/choices');
  const modules = import.meta.glob<Routing>(
    '../../src/journeys/answer/market/choices.ts',
    { eager: true },
  );
  const choose = Object.values(modules).at(0)?.marketChoice;
  for (const key of ['constructor', 'missing', 'toString']) {
    const select = () => choose?.({ key, values: { business: 'medical' } });
    expect(select).not.toThrow();
    expect(select()).toBeNull();
    expect(choose?.({ key: 'licences', values: { business: key } })).toBeNull();
  }
});
