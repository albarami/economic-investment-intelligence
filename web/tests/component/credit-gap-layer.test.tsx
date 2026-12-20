// @vitest-environment jsdom
import { execFileSync } from 'node:child_process';
import { cleanup, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';

import { FactChip } from '../../src/facts/FactChip';
import { createRegistry, type RegistryInput } from '../../src/facts/registry';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import { PublicLayers } from '../../src/stage/layers/PublicLayers';
import type { LayerPayload } from '../../src/stage/layers/payload';
import { acceptPayload } from '../../src/stage/layers/refuse';

afterEach(cleanup);

const fixture = execFileSync(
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
    encoding: 'utf8',
    env: {
      ...process.env,
      UV_OFFLINE: '1',
      PYTHONPATH: 'scripts:scripts/tests',
    },
  },
);

it.each(['en', 'ar'] as const)(
  'P1 a missing second credit withholds the mixed layer in %s',
  (language) => {
    const { body, registry: input } = JSON.parse(
      fixture.trim().split('\n').at(-1)!,
    ).mixed as {
      body: { payload: LayerPayload };
      registry: RegistryInput;
    };
    const source = input.sources[1]!;
    const feature = body.payload.layers[0]!.features.find(
      (row) => row.source_id === source.sourceId,
    )!;
    Reflect.deleteProperty(source, 'termsWords');
    const registry = createRegistry(input);
    expect(registry.resolve(feature.fact_id!)).toStrictEqual({
      status: 'refused',
      missing: 'terms_words',
      sourceId: source.sourceId,
    });
    expect(acceptPayload(body.payload, registry)).toStrictEqual({
      ok: false,
      code: 'incomplete_source_chain',
    });
    const { container } = render(
      <PublicLayers
        payload={body.payload}
        registry={registry}
        language={language}
        onOpenChain={() => undefined}
      />,
    );
    expect(container.querySelector('[data-feature]')).toBeNull();
    expect(
      container.querySelectorAll('[data-part="public-layers"] > *'),
    ).toHaveLength(1);
    expect(
      container
        .querySelector('[data-part="layer-refusal"]')
        ?.getAttribute('data-refusal'),
    ).toBe('incomplete_source_chain');
  },
);

function mixedInput() {
  return JSON.parse(fixture.trim().split('\n').at(-1)!).mixed as {
    body: { payload: LayerPayload };
    registry: RegistryInput;
  };
}

function assertRefusedViews(
  payload: LayerPayload,
  input: RegistryInput,
  factId: string,
  missing: 'source_kind' | 'fact',
) {
  const registry = createRegistry(input);
  expect(registry.resolve(factId)).toStrictEqual({
    status: 'refused',
    missing,
  });
  expect(acceptPayload(payload, registry)).toStrictEqual({
    ok: false,
    code: 'incomplete_source_chain',
  });
  const { container } = render(
    <>
      <FactChip
        factId={factId}
        registry={registry}
        variant="value"
        size="standard"
        language="en"
        onOpen={() => undefined}
      />
      <SourceChainDrawer
        factId={factId}
        registry={registry}
        language="en"
        onClose={() => undefined}
      />
      <PublicLayers
        payload={payload}
        registry={registry}
        language="en"
        onOpenChain={() => undefined}
      />
    </>,
  );
  const chip = container.querySelector('[data-fact-chip="value"]');
  expect(chip?.getAttribute('data-state')).toBe('refused');
  expect(chip?.querySelector('.chip-num')).toBeNull();
  expect(chip?.textContent).not.toMatch(/\p{Nd}/u);
  expect(
    container.querySelector('[data-missing]')?.getAttribute('data-missing'),
  ).toBe(missing);
  expect(
    container
      .querySelector('[data-part="layer-refusal"]')
      ?.getAttribute('data-refusal'),
  ).toBe('incomplete_source_chain');
  expect(container.querySelector('[data-feature]')).toBeNull();
}

it('W1 a non-Public source kind refuses its value and dependent geometry', () => {
  const { body, registry: input } = mixedInput();
  const feature = body.payload.layers[0]!.features[0]!;
  const source = input.sources.find(
    (row) => row.sourceId === feature.source_id,
  )!;
  source.kind = 'synthetic_feed';
  assertRefusedViews(body.payload, input, feature.fact_id!, 'source_kind');
});

it('W2 a missing Fact lineage link refuses its value and dependent geometry', () => {
  const { body, registry: input } = mixedInput();
  const feature = body.payload.layers[0]!.features[0]!;
  const binding = input.facts.find(
    (row) => row.fact.fact_id === feature.fact_id,
  )!;
  binding.fact.lineage_ref = '';
  assertRefusedViews(body.payload, input, feature.fact_id!, 'fact');
});
