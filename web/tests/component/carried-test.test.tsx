// @vitest-environment jsdom
import { cleanup, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { Brief } from '../../src/brief/Brief';
import { catalogue } from '../../src/brief/catalogue';
import { completeInput, factId, registryFrom } from '../fixtures/facts';

afterEach(cleanup);
it.each(['en', 'ar'] as const)(
  'labels a carried still-to-test fact in %s',
  (language) => {
    const input = completeInput();
    input.facts[0]!.fact.evidence_status = 'still_to_test';
    const view = render(
      <Brief
        language={language}
        registry={registryFrom(input)}
        onOpen={() => {}}
        draft={{
          catalogueVersion: catalogue.version,
          accountingPassed: true,
          subject: 'area',
          componentKey: 'foundation_note',
          props: [],
          directive: null,
          slots: [
            { factId: factId(0), provenance: 'public', metric: 'people' },
          ],
        }}
      />,
    );
    expect(
      view.container.querySelector('[data-mark="status"]')?.textContent,
    ).toBe(language === 'ar' ? 'لم يُختبر بعد' : 'Still to test');
    expect(view.container.querySelectorAll('[data-fact-chip]')).toHaveLength(1);
  },
);
