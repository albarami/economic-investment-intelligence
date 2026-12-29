// @vitest-environment jsdom
import { cleanup, fireEvent, render } from '@testing-library/react';
import { createElement } from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { BusinessPath } from '../../src/atlas/BusinessPath';
import { businessPath } from '../../src/atlas/business-path';
import { text } from '../../src/i18n';
import type { Asked } from '../../src/journeys/answer/contract';
import { Sentence } from '../../src/journeys/answer/SentencePart';
import { questionText } from '../../src/journeys/answer/questions';
import { groups } from '../../src/journeys/opening/groups';
import { hasDestination } from '../../src/journeys/opening/routes';

afterEach(cleanup);

const site: Asked = {
  key: 'site_check',
  values: { business: 'shop', place: 'here', when: 'weekday' },
  areaId: 'INVENTED-area',
  districts: ['INVENTED-district'],
  period: 'INVENTED-period',
};

for (const language of ['en', 'ar'] as const) {
  it(`the shop offers active licences after nearby places in ${language}`, () => {
    const asked = { ...site, key: 'places_nearby' };
    const view = render(
      createElement(BusinessPath, { asked, language, onAsk: vi.fn() }),
    );
    const next = view.container.querySelector('[data-next]');
    expect(next?.getAttribute('data-next')).toBe('licences');
    expect(next?.textContent).toBe(questionText('licences', language));
  });

  it(`Explore includes active licences for a shop in ${language}`, () => {
    const shop = groups.find(([key]) => key === 'opening.shop');
    expect(shop?.[1]).toContain('licences');
    expect(questionText('licences', language)).toBeTruthy();
  });

  it.each(['industrial_site', 'break_even', 'revenue_range'] as const)(
    `%s keeps its own sentence without claiming figures are held in ${language}`,
    (key) => {
      const { container } = render(
        createElement(Sentence, { asked: { key, values: {} }, language }),
      );
      expect(container.querySelector('.answer-lead')?.textContent).toBe(
        text(language, `atlas.later.${key}`),
      );
      expect(container.textContent).not.toContain(
        text(language, 'answer.would.method'),
      );
      expect(container.querySelector('[data-part="answer-would"]')).toBeNull();
    },
  );

  it(`asks what is missing in ${language}`, () => {
    const { container } = render(
      createElement(Sentence, { asked: site, language }),
    );
    expect(container.querySelector('.answer-eyebrow')?.textContent).toBe(
      language === 'en' ? 'What’s missing' : 'ما الذي ينقص',
    );
  });
}

it('every topic and question offers a working alternative in both languages', () => {
  for (const [topic, questions] of groups) {
    for (const key of questions) {
      const { next, check } = businessPath({ key, values: {} }, topic);
      expect(next.length, `${topic}/${key}`).toBeGreaterThan(0);
      if (!hasDestination(key)) expect(next).toHaveLength(1);
      expect(next).not.toContain(key);
      expect(new Set(next).size).toBe(next.length);
      expect(next.every(hasDestination)).toBe(true);
      for (const language of ['en', 'ar'] as const) {
        expect(text(language, check)).toMatch(/\S/);
        for (const link of next)
          expect(questionText(link, language)).toMatch(/\S/);
      }
    }
  }
});

it.each([
  ['shop', 'atlas.check.shop', 'places_nearby', 'places_nearby'],
  ['hotel', 'atlas.check.hotels', 'hotel_season', 'hotel_season'],
  [
    'factory',
    'atlas.check.factory',
    'electricity_growth',
    'electricity_growth',
  ],
] as const)(
  'the same site changes check and next step for a %s',
  (business, check, first, filled) => {
    const asked = { ...site, values: { ...site.values, business } };
    expect(businessPath(asked, 'opening.shop')).toMatchObject({
      check,
      next: [first],
    });
    const available = (key: string) =>
      key === 'places_nearby' || key === 'hotel_season' || hasDestination(key);
    expect(businessPath(asked, 'opening.shop', available).next).toEqual([
      filled,
    ]);
  },
);

it('does not offer the same question again or send the visitor to a missing read', () => {
  const asked = { ...site, key: 'land_prices' };
  expect(businessPath(asked).next).toEqual(['places_nearby', 'sale_prices']);
  expect(
    businessPath(asked, undefined, (key) =>
      ['land_prices', 'sale_prices', 'planned_rail'].includes(key),
    ).next,
  ).toEqual(['sale_prices', 'planned_rail']);
  expect(
    businessPath(asked, undefined, (key) => key === 'planned_rail').next,
  ).toEqual(['planned_rail']);
});

it('takes the accepted area, comparison, time and business to the next read', () => {
  const onAsk = vi.fn();
  const asked = { ...site, subject: 'INVENTED-part-choice' };
  const view = render(
    createElement(BusinessPath, { asked, language: 'en', onAsk }),
  );
  const button = view.queryByRole('button', {
    name: questionText('places_nearby', 'en')!,
  });
  expect(button).toBeTruthy();
  fireEvent.click(button!);
  expect(onAsk).toHaveBeenCalledExactlyOnceWith({
    ...site,
    key: 'places_nearby',
  });
});

for (const language of ['en', 'ar'] as const) {
  it(`allows a later time and a change of day in a plan, with no figures (${language})`, () => {
    const onAsk = vi.fn();
    const page = (asked: Asked) =>
      createElement(BusinessPath, { asked, language, onAsk });
    const asked = { ...site, key: 'people_by_hour' };
    const view = render(page(asked));
    const button = (key: string) =>
      view.container.querySelector(`[data-plan="${key}"]`);
    expect(button('friday')?.getAttribute('aria-pressed')).toBe('false');
    fireEvent.click(button('friday')!);
    expect(onAsk).toHaveBeenLastCalledWith({ ...asked, subject: 'friday' });
    fireEvent.click(button('later')!);
    const later = { ...asked, subject: 'later' };
    expect(onAsk).toHaveBeenLastCalledWith(later);
    view.rerender(page(later));
    expect(button('later')?.getAttribute('aria-pressed')).toBe('true');
    fireEvent.click(button('ramadan')!);
    expect(onAsk).toHaveBeenLastCalledWith({
      ...asked,
      subject: 'ramadanLater',
    });
    view.rerender(page(onAsk.mock.lastCall![0]));
    expect(button('later')?.getAttribute('aria-pressed')).toBe('true');
    expect(button('ramadan')?.getAttribute('aria-pressed')).toBe('true');
    expect(view.container.textContent).not.toMatch(/\p{Nd}/u);
  });
  it.each([
    ['pay_and_homes', 'pay'],
    ['site_choice', 'sites'],
    ['verdict', 'sites'],
    ['next_test', 'lease'],
  ])(
    `shows words for %s in ${language} and never draws missing figures`,
    (key, plan) => {
      const { container } = render(
        createElement(BusinessPath, {
          asked: { ...site, key },
          language,
          onAsk: vi.fn(),
        }),
      );
      expect(
        container.querySelector(`[data-preview="${plan}"]`)?.textContent,
      ).toBeTruthy();
      expect(container.textContent).not.toMatch(/\p{Nd}/u);
      expect(
        container.querySelector('svg, canvas, meter, progress, [data-fact]'),
      ).toBeNull();
      expect(container.querySelectorAll('[data-next]')).toHaveLength(1);
    },
  );
}

it.each([
  ['clinic', true],
  ['pharmacy', true],
  ['shop', false],
  ['hotel', false],
] as const)(
  'T2 offers district populations on the health path (%s)',
  (business, shown) => {
    const asked = { ...site, values: { business } };
    const { container } = render(
      createElement(BusinessPath, { asked, language: 'en', onAsk: vi.fn() }),
    );
    expect(!!container.querySelector('[data-compare=residents]')).toBe(shown);
  },
);
