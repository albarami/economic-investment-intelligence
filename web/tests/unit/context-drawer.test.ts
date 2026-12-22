// @vitest-environment jsdom
import { createElement } from 'react';
import { cleanup, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import { createRegistry } from '../../src/facts/registry';
import { contextInput } from '../fixtures/public-context';
import { reference } from './context-card';

afterEach(cleanup);

it('F12 keeps the radiance month and area with the value, apart from retrieval', () => {
  for (const language of ['en', 'ar'] as const) {
    const input = contextInput();
    const fact = input.facts[0]!.fact;
    fact.period = '2022-11';
    const source = input.sources[0]!;
    const open = () =>
      render(
        createElement(SourceChainDrawer, {
          factId: fact.fact_id,
          registry: createRegistry(input),
          language,
          onClose: () => undefined,
        }),
      ).container;
    const root = open();
    const chip = root.querySelector('[data-part="chip"]')!;
    expect(chip.querySelector('[data-kind="calendar_month"]')).not.toBeNull();
    reference(chip, fact.fact_id, 'calendar_month', fact.period, language);
    reference(
      chip,
      fact.fact_id,
      'published_text',
      language === 'ar' ? 'المنطقة المحددة' : 'Selected area',
      language,
    );
    expect(chip.querySelector('[data-kind="calendar_date"]')).toBeNull();
    reference(
      root.querySelector('[data-part="source"]')!,
      source.sourceId,
      'calendar_date',
      source.retrievalDate,
      language,
    );
    fact.geography = { kind: 'national' };
    const caption = '[data-part="chip"] [data-fact-chip="reference"]';
    expect(open().querySelector(caption)).toBeNull();
    fact.geography = input.facts[2]!.fact.geography;
    input.facts[0]!.metricKey = input.facts[2]!.metricKey;
    expect(open().querySelector(caption)).toBeNull();
  }
});
