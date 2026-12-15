// @vitest-environment jsdom
import { execFileSync } from 'node:child_process';
import { cleanup, render } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';

import { createRegistry, type RegistryInput } from '../../src/facts/registry';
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
