// @vitest-environment jsdom
import { execFileSync } from 'node:child_process';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, assert, expect, it } from 'vitest';

import { numeralsOutsideChips } from '../fixtures/numerals';
import { formatFactValue } from '../../src/facts/formatters';
import { createRegistry } from '../../src/facts/registry';
import type { RegistryInput } from '../../src/facts/types';
import { AnswerShell } from '../../src/shell/AnswerShell';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import { chooseSale } from '../../src/stage/layers/property-sales';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { acceptPayload } from '../../src/stage/layers/refuse';
import { deckLayers } from '../../src/stage/layers/overlay';
import { FDI_WORD_FIELDS } from '../../src/stage/layers/fdi';

type Case = {
  status: number;
  body: { payload: LayerPayload };
  registry: RegistryInput;
};
// An actual API response on every run, not a separately hand-authored payload.
const cases = JSON.parse(
  execFileSync(
    'uv',
    [
      'run',
      '--locked',
      'python',
      '-m',
      'product.tests.public_layer_render_fixture',
    ],
    {
      cwd: '..',
      env: {
        ...process.env,
        UV_OFFLINE: '1',
        PYTHONPATH: 'scripts:scripts/tests',
      },
      encoding: 'utf8',
    },
  )
    .trim()
    .split('\n')
    .at(-1)!,
) as Record<string, Case>;
afterEach(() => {
  cleanup();
  chooseSale({});
});

function mountProjects() {
  const { body, registry } = cases.fdi!;
  const { container } = render(
    <AnswerShell
      language="en"
      theme="light"
      extractUrl={null}
      registry={createRegistry(registry)}
      sourceLayers={body.payload}
    />,
  );
  return { container, project: body.payload.layers[0]!.features[0]! };
}

function factButton(slot: Element, id: string) {
  // The record heading can repeat the fact's text. Only the value slot is a fact.
  const reference = slot.querySelector(':scope > [data-fact-chip="reference"]');
  expect(
    reference?.textContent,
    'fact rendered as a reference',
  ).toBeUndefined();
  const chip = slot.querySelector<HTMLButtonElement>(
    `:scope > button[data-fact-chip="value"][data-fact-id="${id}"]`,
  );
  expect(chip?.dataset.state, id).toBe('ready');
  return chip!;
}

function expectProjectChain(chip: HTMLButtonElement, id: string) {
  const input = cases.fdi!.registry;
  const fact = input.facts.find((row) => row.fact.fact_id === id)!.fact;
  const line = input.lineages.find(
    (row) => row.lineageId === fact.lineage_ref,
  )!;
  expect(line.sourceIds.length).toBeGreaterThan(0);
  for (const action of ['click', 'Enter']) {
    chip.focus();
    if (action === 'click') fireEvent.click(chip);
    else fireEvent.keyDown(chip, { key: action });
    const drawer = screen.getByRole('dialog');
    expect(drawer.dataset.factId).toBe(id);
    expect(drawer.querySelector('[data-part="chip"]')?.textContent).toBe(
      chip.textContent,
    );
    expect(drawer.querySelector('button[data-fact-chip]')).toBeNull();
    const resolved = createRegistry(input).resolve(id);
    assert(resolved.status === 'ready');
    expect(resolved.table.tableName).toBe('fdi_projects');
    expect(resolved.lineage).toEqual(line);
    for (const word of [line.tableName, line.method, line.methodVersion])
      expect(drawer.textContent).not.toContain(word);
    for (const sourceId of line.sourceIds) {
      const source = input.sources.find((row) => row.sourceId === sourceId)!;
      expect(
        resolved.sources.find((s) => s.sourceId === sourceId)?.sha256,
      ).toBe(source.sha256);
      expect(drawer.textContent).not.toContain(source.sha256);
      const date = formatFactValue(source.retrievalDate, 'calendar_date', 'en');
      assert(date.ok);
      const parts = Array.from(
        drawer.querySelectorAll(
          `[data-part="source"] [data-record="${sourceId}"]`,
        ),
        (part) => part.textContent,
      );
      expect(parts).toEqual(
        expect.arrayContaining([
          source.publisher,
          source.datasetOrPage,
          source.licenceOrTerms,
          date.text,
        ]),
      );
    }
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(document.activeElement).toBe(chip);
  }
}

it('guards the selected published fact against metadata and opens it by click and Enter', () => {
  const { container, project } = mountProjects();
  fireEvent.click(
    container.querySelector(`[data-feature="${project.feature_id}"]`)!,
  );
  const panel = container.querySelector('[data-part="feature-panel"]')!;
  const chip = factButton(panel, project.fact_id!);
  expect(chip.textContent).toBe('INVENTED Company 2');
  expectProjectChain(chip, project.fact_id!);
});

it('opens the distinct company and announcement chains on the project card and list', () => {
  const { container, project } = mountProjects();
  const company = project.field_segments!.company![0]!;
  assert(company.kind === 'reference');
  expect(company.recordId).not.toBe(project.fact_id);
  for (const row of ['data-project-card', 'data-project']) {
    const scope = container.querySelector(`[${row}="${project.feature_id}"]`)!;
    for (const [field, id] of [
      ['announced', project.announced!.recordId],
      ['company', company.recordId],
    ] as const) {
      const slot = scope.querySelector(`[data-field="${field}"]`)!;
      expectProjectChain(factButton(slot, id), id);
    }
  }
});

for (const language of ['en', 'ar'] as const) {
  it(`F2 mounts all published FDI fields, typed digits, filters and placement in ${language}`, () => {
    const route = cases.fdi!;
    expect(route.status).toBe(200);
    const payload = route.body.payload;
    const registry = createRegistry(route.registry);
    const view = render(
      <PublicLayers
        payload={payload}
        registry={registry}
        language={language}
        onOpenChain={() => undefined}
      />,
    );
    expect(
      view.container.querySelector('[data-part="layer-refusal"]'),
    ).toBeNull();
    expect(
      view.container
        .querySelector('[data-part="public-layers"]')
        ?.getAttribute('dir'),
    ).toBe(language === 'ar' ? 'rtl' : 'ltr');
    const first = view.container.querySelector(
      '[data-project="fdi_abcdefabcdefabcd"]',
    )!;
    for (const field of FDI_WORD_FIELDS) {
      expect(
        first.querySelector(`[data-field="${field}"]`)?.textContent,
        field,
      ).not.toBe(language === 'en' ? 'Not stated' : 'غير مذكور');
      expect(
        first.querySelector(`[data-field="${field}"]`),
        field,
      ).toBeTruthy();
      const supplied = payload.layers[0]!.features[0]!.field_segments![field]!;
      expect(
        first.querySelector(`[data-field="${field}"]`)?.textContent,
        field,
      ).toBe(
        supplied
          .map((segment) =>
            segment.kind === 'plain' ? segment.text : segment.value,
          )
          .join(''),
      );
      for (const segment of supplied) {
        if (segment.kind === 'plain') continue;
        const slot = first.querySelector(`[data-field="${field}"]`)!;
        const chip = factButton(slot, segment.recordId);
        expect(chip.querySelector('bdi[dir="auto"]')?.textContent).toBe(
          segment.value,
        );
      }
    }
    for (const field of ['capex_value', 'jobs', 'lon', 'lat']) {
      expect(
        first.querySelector(`[data-field="${field}"] [data-fact-chip="value"]`),
        field,
      ).toBeTruthy();
      expect(
        first.querySelector(
          `[data-field="${field}"] [data-fact-chip="reference"]`,
        ),
        field,
      ).toBeTruthy();
    }
    expect(first.querySelector('[data-label="announced"]')).toBeTruthy();
    expect(
      first.querySelector(
        '[data-field="company"] button[data-fact-chip="value"]',
      )?.textContent,
    ).toContain('INVENTED Company 2');
    for (const project of payload.layers[0]!.features) {
      const date = project.announced!;
      const slot = view.container.querySelector(
        `[data-project="${project.feature_id}"] [data-field="announced"]`,
      )!;
      const chip = factButton(slot, date.recordId);
      const expected = formatFactValue(
        date.value,
        date.referenceKind,
        language,
      );
      assert(expected.ok);
      const run = chip.querySelector(`bdi[dir="auto"][lang="${language}"]`);
      expect(run?.textContent).toBe(expected.text);
    }
    const verdict = acceptPayload(payload, registry);
    expect(verdict.ok).toBe(true);
    if (!verdict.ok) throw new Error('route refused');
    expect(verdict.draw.fdiListed).toHaveLength(4);
    expect(verdict.draw.fdiMarks).toEqual([
      'fdi_abcdefabcdefabcd',
      'fdi_cccdefabcdefabcd',
      'fdi_ddcdefabcdefabcd',
    ]);
    expect(
      view.container
        .querySelector('[data-project="fdi_bbcdefabcdefabcd"]')
        ?.getAttribute('data-mark'),
    ).toBe('no');
    const data = deckLayers(verdict.draw.layers, null)[0]!.props
      .data as readonly { featureId: string }[];
    expect(data.map((row) => row.featureId)).toEqual(verdict.draw.fdiMarks);
    for (const key of [
      'sector',
      'source_country',
      'period',
      'stated_location',
    ]) {
      const group = view.container.querySelector(`[data-filter="${key}"]`)!;
      const choice = group.querySelector('button')!;
      expect(choice).toBeTruthy();
      expect(group.querySelector('button button')).toBeNull();
      fireEvent.click(choice);
      const selected = choice.getAttribute('data-choice');
      const expected = payload.layers[0]!.features.filter(
        (feature) =>
          feature.filter?.[key as keyof NonNullable<typeof feature.filter>] ===
          selected,
      ).map((feature) => feature.feature_id);
      expect(
        [
          ...view.container.querySelectorAll(
            '[data-part="fdi-list"] [data-project]',
          ),
        ].map((row) => row.getAttribute('data-project')),
      ).toEqual(expected);
      fireEvent.click(choice);
    }
    for (const scope of view.container.querySelectorAll('[data-fdi-fields]')) {
      const textOnly = scope.cloneNode(true) as Element;
      for (const chip of textOnly.querySelectorAll('[data-fact-chip]'))
        chip.remove();
      expect(textOnly.textContent).not.toMatch(/[0-9]/);
    }
  });

  it(`F3 mounts actual mixed source credits and removes them independently in ${language}`, () => {
    const mount = (key: string) => {
      const route = cases[key]!;
      expect(route.status).toBe(200);
      return render(
        <PublicLayers
          payload={route.body.payload}
          registry={createRegistry(route.registry)}
          language={language}
          onOpenChain={() => undefined}
        />,
      );
    };
    const mixed = cases.mixed!;
    const publicId = mixed.body.payload.sources.find(
      (source) => source.sourceId !== 'INVENTED-fsq-source',
    )!.sourceId;
    const view = mount('mixed');
    expect(
      view.container.querySelector(
        `[data-credit="public_places"][data-source="${publicId}"]`,
      ),
    ).toBeTruthy();
    const fsq = view.container.querySelector(
      '[data-credit="public_places"][data-source="INVENTED-fsq-source"]',
    );
    expect(fsq).toBeTruthy();
    expect(
      fsq?.querySelector('[data-record="INVENTED-fsq-source-release"]')
        ?.textContent,
    ).toContain('2025');
    cleanup();
    const fsqOnly = mount('fsq_only');
    expect(
      fsqOnly.container.querySelector(`[data-source="${publicId}"]`),
    ).toBeNull();
    expect(
      fsqOnly.container.querySelector('[data-source="INVENTED-fsq-source"]'),
    ).toBeTruthy();
    cleanup();
    const publicOnly = mount('public_only');
    expect(
      publicOnly.container.querySelector(`[data-source="${publicId}"]`),
    ).toBeTruthy();
    expect(
      publicOnly.container.querySelector('[data-source="INVENTED-fsq-source"]'),
    ).toBeNull();
  });
}

it('plants a digit in a plain published field and refuses the payload', () => {
  const route = structuredClone(cases.fdi!);
  route.body.payload.layers[0]!.features[0]!.field_segments!.company = [
    { kind: 'plain', text: 'INVENTED Company 2' },
  ];
  expect(
    acceptPayload(route.body.payload, createRegistry(route.registry)),
  ).toMatchObject({ ok: false, code: 'numeral_in_plain_segment' });
});

it('plants a digit in a plain filter label and refuses the payload', () => {
  const route = structuredClone(cases.fdi!);
  route.body.payload.filter_options!.period = [
    { key: '2025', label: [{ kind: 'plain', text: '2025' }] },
  ];
  expect(
    acceptPayload(route.body.payload, createRegistry(route.registry)),
  ).toMatchObject({ ok: false, code: 'numeral_in_plain_segment' });
});

it('refuses a published field whose reference fact has been removed', () => {
  const route = structuredClone(cases.fdi!);
  const segment =
    route.body.payload.layers[0]!.features[0]!.field_segments!.company![0]!;
  if (segment.kind !== 'reference') throw new Error('fixture reference absent');
  route.registry.facts = route.registry.facts.filter(
    (binding) => binding.fact.fact_id !== segment.recordId,
  );
  expect(
    acceptPayload(route.body.payload, createRegistry(route.registry)),
  ).toMatchObject({ ok: false, code: 'incomplete_source_chain' });
});

it('refuses a published field reference changed after validation', () => {
  const route = structuredClone(cases.fdi!);
  const segment =
    route.body.payload.layers[0]!.features[0]!.field_segments!.company![0]!;
  if (segment.kind !== 'reference') throw new Error('fixture reference absent');
  segment.value = 'INVENTED-changed 2';
  expect(
    acceptPayload(route.body.payload, createRegistry(route.registry)),
  ).toMatchObject({ ok: false, code: 'measure_on_named_feature' });
});

it('refuses an announcement whose supplied date differs from its fact', () => {
  const route = structuredClone(cases.fdi!);
  route.body.payload.layers[0]!.features[0]!.announced!.value = '2025-03-05';
  expect(
    acceptPayload(route.body.payload, createRegistry(route.registry)),
  ).toMatchObject({ ok: false, code: 'measure_on_named_feature' });
});

it('refuses a non-public announcement binding', () => {
  const route = structuredClone(cases.fdi!);
  const id = route.body.payload.layers[0]!.features[0]!.announced!.recordId;
  const binding = route.registry.facts.find((row) => row.fact.fact_id === id)!;
  const shared = route.registry.lineages.find(
    (row) => row.lineageId === binding.fact.lineage_ref,
  )!;
  const sharedSource = route.registry.sources.find((row) =>
    shared.sourceIds.includes(row.sourceId),
  )!;
  const sourceId = 'src_fe42_synthetic_announcement';
  route.registry.sources.push({
    ...sharedSource,
    sourceId,
    kind: 'synthetic_feed',
    inputClass: 'synthetic',
  });
  const lineageId = 'lin_fe42_synthetic_announcement';
  route.registry.lineages.push({
    ...shared,
    lineageId,
    inputClasses: ['synthetic'],
    sourceIds: [sourceId],
  });
  binding.fact.provenance = 'synthetic';
  binding.fact.input_classes = ['synthetic'];
  binding.fact.lineage_ref = lineageId;
  expect(
    acceptPayload(route.body.payload, createRegistry(route.registry)),
  ).toMatchObject({ ok: false, code: 'not_public' });
});

it('refuses a field outside the published FDI contract', () => {
  const route = structuredClone(cases.fdi!);
  Object.assign(route.body.payload.layers[0]!.features[0]!.field_segments!, {
    INVENTED_unknown: [{ kind: 'plain', text: 'INVENTED' }],
  });
  expect(
    acceptPayload(route.body.payload, createRegistry(route.registry)),
  ).toMatchObject({ ok: false, code: 'measure_on_named_feature' });
});

it('refuses an unbound filter reference', () => {
  const route = structuredClone(cases.fdi!);
  route.body.payload.filter_options!.period = [
    {
      key: '2025',
      label: [
        {
          kind: 'reference',
          referenceKind: 'calendar_year',
          value: '2025',
          recordId: 'INVENTED-missing-fact',
        },
      ],
    },
  ];
  expect(
    acceptPayload(route.body.payload, createRegistry(route.registry)),
  ).toMatchObject({ ok: false, code: 'incomplete_source_chain' });
});

it('keeps a point with changed coordinates listed but never places it from the old facts', () => {
  const route = structuredClone(cases.fdi!);
  const direct = route.body.payload.layers[0]!.features.find(
    (feature) => feature.feature_id === 'fdi_ddcdefabcdefabcd',
  )!;
  direct.position = [2, 2];
  const verdict = acceptPayload(
    route.body.payload,
    createRegistry(route.registry),
  );
  expect(verdict.ok).toBe(true);
  if (!verdict.ok) throw new Error('route refused');
  expect(verdict.draw.fdiListed).toContain(direct.feature_id);
  expect(verdict.draw.fdiMarks).not.toContain(direct.feature_id);
});

it('shows an undated project and says the source gives no year', () => {
  const route = cases.undated!;
  expect(route.status).toBe(200);
  expect(route.body.payload.layers[0]!.features[0]!.year).toBe('');
  expect(route.body.payload.layers[0]!.features[0]!.announced).toBeUndefined();
  const view = render(
    <PublicLayers
      payload={route.body.payload}
      registry={createRegistry(route.registry)}
      language="en"
      onOpenChain={() => undefined}
    />,
  );
  expect(
    view.container.querySelector('[data-refusal="fdi_year_missing"]'),
  ).toBeNull();
  const panel = view.container.querySelector('[data-part="fdi-panel"]');
  expect(panel).toBeTruthy();
  expect(
    panel?.querySelectorAll('[data-label="year-not-published"]'),
  ).toHaveLength(2);
});

it('accepts the main guide breaks from the layer route', () => {
  const { body, registry } = cases.guide!;
  const result = acceptPayload(body.payload, createRegistry(registry));
  expect(result.ok ? 'ok' : result.code).toBe('ok');
});

function pricePanel(
  language: 'en' | 'ar',
  key: 'guide' | 'guide_metre' | 'sales',
) {
  const { body, registry } = cases[key]!;
  const view = render(
    <AnswerShell
      language={language}
      theme="light"
      extractUrl={null}
      registry={createRegistry(registry)}
      sourceLayers={body.payload}
    />,
  );
  const select = () => {
    fireEvent.click(view.container.querySelector('button[data-feature]')!);
    return view.container.querySelector('[data-part="feature-panel"]')!;
  };
  return { ...view, select, layer: body.payload.layers[0]! };
}

for (const language of ['en', 'ar'] as const) {
  const ar = language === 'ar';
  const metre = ar ? 'ريال قطري لكل متر مربع' : 'QAR per square metre';
  const foot = ar ? 'ريال قطري لكل قدم مربع' : 'QAR per square foot';
  const perMetre = ar
    ? 'نشر المصدر السعر لكل متر مربع.'
    : 'Published per square metre.';
  const guide = ar ? 'سعر استرشادي' : 'Guide price';

  it(`shows the converted guide price first and opens either source in ${language}`, () => {
    const { container, select, layer } = pricePanel(language, 'guide');
    const card = select();
    const chips = [
      ...card.querySelectorAll<HTMLButtonElement>(
        'button[data-fact-chip="value"]',
      ),
    ];
    expect(chips.map((c) => c.textContent)).toEqual(['11' + metre, '1' + foot]);
    expect(chips.map((c) => c.dataset.size)).toEqual(['large', 'standard']);
    expect(card.textContent).toContain(guide);
    expect(card.textContent).not.toContain(
      ar ? 'وسيط سعر البيع' : 'Median sale price',
    );
    expect(card.textContent).toContain(
      ar
        ? 'حوّلنا السعر المنشور لكل قدم مربع.'
        : 'We converted the published price per square foot.',
    );
    const row = layer.features[0]!;
    expect(chips.map((c) => c.dataset.factId)).toEqual([
      row.fact_id,
      row.published_price_fact_id,
    ]);
    for (const chip of chips) {
      expect(chip.querySelector('.chip-num')?.getAttribute('dir')).toBe('ltr');
      chip.focus();
      fireEvent.click(chip);
      const drawer = screen.getByRole('dialog');
      expect(drawer.getAttribute('data-fact-id')).toBe(chip.dataset.factId);
      const published = drawer.querySelectorAll(
        `[data-fact-id="${row.published_price_fact_id}"] .chip-figure`,
      );
      expect([...published].map((p) => p.textContent)).toEqual(['1' + foot]);
      expect(drawer.textContent).toContain(
        ar ? 'السعر الاسترشادي المنشور' : 'Published guide price',
      );
      expect(drawer.textContent).toContain(
        ar
          ? 'مساحة القدم المربعة بالمتر المربع'
          : 'Square metres per square foot',
      );
      expect(
        drawer.querySelector('[data-part="guide-method"] .chip-num')
          ?.textContent,
      ).toBe('0.09290304');
      expect(drawer.textContent).toContain(
        ar
          ? 'نقسم السعر المنشور على هذه المساحة ونقرّب الناتج إلى أقرب ريال، وعند التعادل نقرّب إلى الأعلى.'
          : 'We divide the published price by this area and round to the nearest riyal, rounding ties up.',
      );
      const ready = createRegistry(cases.guide!.registry).resolve(
        chip.dataset.factId!,
      );
      expect(ready.status === 'ready' && ready.table.tableName).toBe(
        'pub_land_price',
      );
      expect(drawer.textContent).not.toContain('pub_land_price');
      expect(drawer.querySelector('[data-part="source"]')).not.toBeNull();
      expect(numeralsOutsideChips(container)).toEqual([]);
      fireEvent.keyDown(document, { key: 'Escape' });
      expect(document.activeElement).toBe(chip);
    }
  });

  it(`shows the single unrounded metre guide price without conversion in ${language}`, () => {
    const card = pricePanel(language, 'guide_metre').select();
    const chips = [...card.querySelectorAll('button[data-fact-chip="value"]')];
    expect(chips.map((c) => c.textContent)).toEqual(['75.25' + metre]);
    expect(card.textContent).toContain(guide);
    expect(card.textContent).toContain(perMetre);
    expect(card.textContent).not.toContain(foot);
    fireEvent.click(chips[0]!);
    const drawer = screen.getByRole('dialog');
    expect(drawer.textContent).toContain('75.25' + metre);
    expect(drawer.querySelector('[data-part="guide-method"]')).toBeNull();
  });

  it(`keeps recorded sale prices and deal counts unchanged with their published basis in ${language}`, () => {
    const { select, getByRole } = pricePanel(language, 'sales');
    const check = (price: string, deals: string, line: string) => {
      const panel = select();
      const chips = panel.querySelectorAll('button[data-fact-chip="value"]');
      expect([...chips].map((c) => c.textContent)).toEqual([
        price,
        deals + (ar ? 'صفقات' : 'deals'),
      ]);
      expect(panel.textContent).toContain(
        ar ? 'وسيط سعر البيع' : 'Median sale price',
      );
      expect(panel.textContent).not.toContain(guide);
      expect(panel.textContent).toContain(line);
      expect(panel.textContent).not.toContain(foot);
    };
    check('43.75' + metre, '5', perMetre);
    fireEvent.click(
      getByRole('button', {
        name: ar ? 'مبيعات الوحدات السكنية' : 'Residential unit sales',
      }),
    );
    check('53.75' + metre, '13', perMetre);
    fireEvent.click(
      getByRole('button', { name: ar ? 'نوفمبر 2025' : 'November 2025' }),
    );
    check('51.25' + metre, '11', perMetre);
    fireEvent.click(
      getByRole('button', { name: ar ? 'أكتوبر 2025' : 'October 2025' }),
    );
    check(
      '610' + (ar ? 'ر.ق' : 'QAR'),
      '19',
      ar ? 'نشر المصدر السعر للوحدة كاملة.' : 'Published for the whole unit.',
    );
  });
}
