// @vitest-environment jsdom
import {
  cleanup,
  fireEvent,
  getRoles,
  render,
  within,
} from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';

import { catalogue } from '../../src/brief/catalogue';
import {
  subjectAllowsFact,
  subjectFactFromMetric,
} from '../../src/brief/subject';
import { FactChip } from '../../src/facts/FactChip';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import type { Provenance, RegistryInput } from '../../src/facts/types';
import { text, type Language } from '../../src/i18n';
import { AnswerShell } from '../../src/shell/AnswerShell';
import { FdiBlock } from '../../src/stage/layers/FdiPanel';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { SOURCE_KIND_CLASS } from '../../src/facts/registry';
import {
  completeInput,
  factId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
  registryFrom,
} from '../fixtures/facts';
import { basePayload, plain } from '../fixtures/layers';
import { sceneRegistry } from '../fixtures/layer-registry';

afterEach(cleanup);

const CLASSES = ['public', 'synthetic', 'simulated', 'suppressed'] as const;
const ORIGIN_TERMS = [
  'Public',
  'Synthetic',
  'Simulated',
  'Generated',
  'Sample',
  'Demo',
  'علني',
  'اصطناعي',
  'بالمحاكاة',
  'مولّد',
  'عينة',
  'تجريبي',
];
const ORIGIN = new RegExp(
  `(?:^|[^\\p{L}\\p{N}_])(?:${ORIGIN_TERMS.join('|')})(?=$|[^\\p{L}\\p{N}_])`,
  'iu',
);

function assertNoOrigin(root: HTMLElement) {
  expect(root.textContent).not.toMatch(ORIGIN);
  const textNodes = root.ownerDocument.createTreeWalker(
    root,
    NodeFilter.SHOW_TEXT,
  );
  for (let node = textNodes.nextNode(); node; node = textNodes.nextNode()) {
    expect(node.textContent).not.toMatch(ORIGIN);
  }
  for (const element of root.querySelectorAll('*')) {
    expect(element.textContent).not.toMatch(ORIGIN);
  }
  for (const node of root.querySelectorAll(
    '[aria-label], [title], svg title',
  )) {
    expect(node.getAttribute('aria-label') ?? '').not.toMatch(ORIGIN);
    expect(node.getAttribute('title') ?? '').not.toMatch(ORIGIN);
  }
  for (const role of Object.keys(getRoles(root))) {
    expect(within(root).queryAllByRole(role, { name: ORIGIN })).toEqual([]);
  }
  expect(
    root.querySelector(
      '[data-mark="class"], [data-shape="square"], [data-shape="triangle"], [data-shape="hexagon"]',
    ),
  ).toBeNull();
}

function inputFor(provenance: Provenance): RegistryInput {
  const inputClass = provenance === 'suppressed' ? 'public' : provenance;
  const kind = Object.entries(SOURCE_KIND_CLASS).find(
    ([, value]) => value === inputClass,
  )![0] as ReturnType<typeof makeSource>['kind'];
  return {
    ...completeInput(),
    facts: [
      makeBinding({
        fact: makeFact({
          provenance,
          input_classes: [inputClass],
          value: provenance === 'suppressed' ? null : 48,
        }),
      }),
    ],
    tables: [{ releaseId: makeFact().release_id, tableName: 'area_counts' }],
    lineages: [
      makeLineage({
        tableName: 'area_counts',
        method: 'area method',
        inputClasses: [inputClass],
      }),
    ],
    sources: [
      makeSource({
        kind,
        inputClass,
        publisher: 'Cedar pipeline',
        datasetOrPage: 'Area counts',
        licenceOrTerms: 'Recorded terms',
      }),
    ],
  };
}

function drawer(provenance: Provenance, language: Language) {
  return render(
    <SourceChainDrawer
      factId={factId(0)}
      registry={registryFrom(inputFor(provenance))}
      language={language}
      onClose={() => undefined}
    />,
  );
}

function surface(name: string, provenance: Provenance, language: Language) {
  const registry = registryFrom(inputFor(provenance));
  const onOpenChain = () => undefined;
  if (name === 'drawer') return drawer(provenance, language);
  if (name === 'chip')
    return render(
      <FactChip
        variant="value"
        size="standard"
        factId={factId(0)}
        registry={registry}
        language={language}
        onOpen={onOpenChain}
      />,
    );
  if (name === 'FDI')
    return render(
      <FdiBlock
        language={language}
        registry={registry}
        listed={['announcement']}
        marks={[]}
        features={[
          {
            feature_id: 'announcement',
            metric_key: 'fdi_capex',
            capex_fact_id: factId(0),
          },
        ]}
        credits={null}
        countFacts={[{ fact_id: factId(0), year: '2024' }]}
        selectedId="announcement"
        onOpenChain={onOpenChain}
      />,
    );
  if (name === 'layers') {
    const payload = basePayload({ visitor_fact_id: factId(5) });
    const visitorInput = inputFor(provenance);
    visitorInput.facts = [
      makeBinding({
        fact: { ...visitorInput.facts[0]!.fact, fact_id: factId(5) },
      }),
    ];
    const visitors = registryFrom(visitorInput);
    const places = sceneRegistry();
    const layerFacts = {
      resolve: (id: string) =>
        id === factId(5) ? visitors.resolve(id) : places.resolve(id),
      directionReferencers: (id: string) => places.directionReferencers(id),
    };
    payload.sources = payload.sources.map((source) => ({
      ...source,
      attribution: [plain('Map credit')],
      publisher: [plain('Cedar publisher')],
    }));
    return render(
      <PublicLayers
        payload={payload}
        registry={layerFacts}
        language={language}
        onOpenChain={onOpenChain}
      />,
    );
  }
  const view = render(
    <AnswerShell
      language={language}
      theme="dark"
      extractUrl={null}
      registry={registry}
      draft={{
        catalogueVersion: catalogue.version,
        accountingPassed: true,
        subject: 'area',
        componentKey: 'foundation_note',
        props: [],
        directive: null,
        slots: [{ factId: factId(0), provenance, metric: 'people' }],
      }}
    />,
  );
  fireEvent.click(view.container.querySelector('.brief [data-fact-chip]')!);
  expect(within(view.container).getByRole('dialog')).toBeTruthy();
  return view;
}

describe('audience origin absence', () => {
  for (const name of ['drawer', 'FDI', 'layers', 'chip', 'shell']) {
    for (const language of ['en', 'ar'] as const) {
      it(`${name} omits origin words, accessible names and class shapes in ${language}`, () => {
        for (const provenance of CLASSES) {
          const view = surface(name, provenance, language);
          assertNoOrigin(view.container);
          view.unmount();
        }
      });
    }
  }
});

describe('kept method honesty', () => {
  for (const language of ['en', 'ar'] as const) {
    it(`keeps withholding and its reason in ${language}`, () => {
      const view = drawer('suppressed', language);
      expect(
        view.container.querySelector('[data-state="withheld"]'),
      ).toBeTruthy();
      expect(
        view.container.querySelector('[data-part="caveat"]')?.textContent,
      ).toBe(text(language, 'caveat.limits_named'));
      expect(
        view.container.querySelector('[data-part="coverage"]')?.textContent,
      ).toBe(text(language, 'coverage.rows_kept'));
      expect(
        registryFrom(inputFor('suppressed')).resolve(factId(0)),
      ).toMatchObject({ binding: { fact: { reliability: 'standard' } } });
      expect(view.container.textContent).not.toContain(
        text(language, 'drawer.reliability.standard'),
      );
      expect(view.container.querySelector('.chip-withheld')).toBeTruthy();
    });
    it(`keeps evidence status and publisher while hiding method and version in ${language}`, () => {
      for (const provenance of CLASSES) {
        const view = drawer(provenance, language);
        expect(
          view.container
            .querySelector('[data-mark="status"]')
            ?.getAttribute('data-shape'),
        ).toBe('disc');
        expect(
          view.container.querySelector('[data-mark="status"]')?.textContent,
        ).toBe(text(language, 'drawer.status.observed'));
        expect(
          Boolean(view.container.querySelector('[data-mark="withheld"]')),
        ).toBe(provenance === 'suppressed');
        expect(
          registryFrom(inputFor(provenance)).resolve(factId(0)),
        ).toMatchObject({
          status: 'ready',
          lineage: { method: 'area method', methodVersion: 'v1' },
        });
        expect(view.container.textContent).not.toContain('area method');
        expect(view.container.textContent).not.toContain('v1');
        expect(
          view.container.querySelector('[data-part="source"]')?.textContent,
        ).toContain('Cedar pipeline');
        view.unmount();
      }
    });
  }
});

describe('backend provenance kept', () => {
  it('keeps each payload provenance through parsing and registry resolution', () => {
    for (const provenance of CLASSES) {
      const payload: RegistryInput = JSON.parse(
        JSON.stringify(inputFor(provenance)),
      );
      const resolved = registryFrom(payload).resolve(factId(0));
      expect(resolved.status).toBe('ready');
      if (resolved.status !== 'ready')
        throw new Error('complete chain refused');
      expect(resolved.binding.fact.provenance).toBe(provenance);
    }
  });
  it('keeps named-subject refusal for simulated facts', () => {
    const fact = subjectFactFromMetric('simulated', 'people');
    expect(subjectAllowsFact('area', fact)).toBe(true);
    for (const subject of ['place_public', 'fdi_project', 'register_company']) {
      expect(subjectAllowsFact(subject, fact)).toBe(false);
    }
    expect(
      subjectAllowsFact('place_public', { ...fact, provenance: 'public' }),
    ).toBe(true);
  });
});

describe('absence assertion plants', () => {
  for (const term of ORIGIN_TERMS) {
    it(`rejects the isolated element origin token ${term} between labels`, () => {
      const view = render(
        <div>
          Before<span>{term}</span>After
        </div>,
      );
      expect(() => assertNoOrigin(view.container)).toThrow(/not to match/);
    });
    it(`rejects the isolated text-node origin token ${term} between labels`, () => {
      const view = render(
        <div>
          {'Before'}
          {term}
          {'After'}
        </div>,
      );
      expect(() => assertNoOrigin(view.container)).toThrow(/not to match/);
    });
    it(`accepts containing words for ${term} in their own element`, () => {
      const words = [`pre${term}post`];
      if (/\p{Script=Arabic}/u.test(term)) words.push(`و${term}`);
      for (const word of words) {
        const view = render(
          <div>
            Before<span>{word}</span>After
          </div>,
        );
        expect(() => assertNoOrigin(view.container)).not.toThrow();
        view.unmount();
      }
    });
    it(`matches the whole origin token ${term} only`, () => {
      expect(ORIGIN.test(` ${term} `)).toBe(true);
      expect(ORIGIN.test(`pre${term}post`)).toBe(false);
      if (/\p{Script=Arabic}/u.test(term))
        expect(ORIGIN.test(`و${term}`)).toBe(false);
    });
    for (const attribute of ['title', 'aria-label']) {
      it(`rejects ${term} in ${attribute}`, () => {
        const view = render(<button {...{ [attribute]: term }}>Open</button>);
        expect(() => assertNoOrigin(view.container)).toThrow(/not to match/);
      });
    }
  }
});
