import { describe, expect, it } from 'vitest';

import { createRegistry, type SourceRow } from '../../src/facts/registry';
import type { InputClass, Provenance } from '../../src/facts/types';
import {
  completeInput,
  factId,
  hashId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
} from '../fixtures/facts';

function sourceFor(
  inputClass: 'public' | 'synthetic' | 'simulated',
  index: number,
): SourceRow {
  const kind =
    inputClass === 'public'
      ? 'public_dataset'
      : inputClass === 'synthetic'
        ? 'synthetic_feed'
        : 'simulation_output';
  return makeSource({
    sourceId: `src_${inputClass}`,
    kind,
    inputClass,
    publisher: `Sample ${inputClass}`,
    datasetOrPage: `Sample ${inputClass} page`,
    sha256: hashId(index),
  });
}

function resolveChain(provenance: Provenance, inputClasses: InputClass[]) {
  const release = inputClasses.filter(
    (item): item is 'public' | 'synthetic' | 'simulated' =>
      item !== 'user_input',
  );
  const sourced = release.length > 0 ? release : (['public'] as const);
  const registry = createRegistry({
    ...completeInput(),
    facts: [
      makeBinding({
        fact: makeFact({ provenance, input_classes: [...inputClasses] }),
      }),
    ],
    lineages: [
      makeLineage({
        inputClasses: [...inputClasses],
        sourceIds: sourced.map((inputClass) => `src_${inputClass}`),
      }),
    ],
    sources: sourced.map((inputClass, index) => sourceFor(inputClass, index)),
  });
  return registry.resolve(factId(0));
}

describe('FE-42 least-real class on the fact', () => {
  it('refuses public provenance when the classes include synthetic', () => {
    expect(resolveChain('public', ['public', 'synthetic'])).toEqual({
      status: 'refused',
      missing: 'input_class_source',
    });
  });

  it('refuses synthetic provenance when the classes include simulated', () => {
    expect(resolveChain('synthetic', ['public', 'simulated'])).toEqual({
      status: 'refused',
      missing: 'input_class_source',
    });
  });

  it('refuses public provenance when the only class is user_input', () => {
    expect(resolveChain('public', ['user_input'])).toEqual({
      status: 'refused',
      missing: 'input_class_source',
    });
  });

  it('resolves synthetic provenance over public and synthetic', () => {
    const resolved = resolveChain('synthetic', ['public', 'synthetic']);
    expect(resolved.status).toBe('ready');
    if (resolved.status === 'ready') expect(resolved.display).toBe('value');
  });

  it('resolves simulated provenance over synthetic, simulated and user_input', () => {
    const resolved = resolveChain('simulated', [
      'synthetic',
      'simulated',
      'user_input',
    ]);
    expect(resolved.status).toBe('ready');
    if (resolved.status === 'ready') expect(resolved.display).toBe('value');
  });

  it('resolves public provenance over public alone', () => {
    const resolved = resolveChain('public', ['public']);
    expect(resolved.status).toBe('ready');
    if (resolved.status === 'ready') expect(resolved.display).toBe('value');
  });

  it('keeps a suppressed fact with public and synthetic ready and withheld', () => {
    const resolved = resolveChain('suppressed', ['public', 'synthetic']);
    expect(resolved.status).toBe('ready');
    if (resolved.status === 'ready') expect(resolved.display).toBe('withheld');
  });
});
