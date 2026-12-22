import { createElement } from 'react';
import { render } from '@testing-library/react';
import { expect } from 'vitest';
import { PublicContextCard } from '../../src/cards/PublicContextCard';
import type { ReferenceKind } from '../../src/facts/FactChip';
import { formatFactValue } from '../../src/facts/formatters';
import { createRegistry, type RegistryInput } from '../../src/facts/registry';
import type { Language } from '../../src/i18n';
import { contextPayloads } from '../fixtures/public-context';

export function card(input: RegistryInput, index: number, language: Language) {
  return render(
    createElement(PublicContextCard, {
      payload: contextPayloads[index]!,
      registry: createRegistry(input),
      language,
      onOpen: () => undefined,
    }),
  ).container;
}

export function reference(
  root: Element,
  record: string,
  kind: ReferenceKind,
  raw: string,
  language: Language,
) {
  const formatted = formatFactValue(raw, kind, language, 'reference');
  expect(formatted.ok).toBe(true);
  const chips = root.querySelectorAll(
    `[data-fact-chip="reference"][data-record="${record}"][data-kind="${kind}"][data-state="ready"]`,
  );
  expect([...chips].map((chip) => chip.textContent)).toContain(
    formatted.ok ? formatted.text : null,
  );
}
