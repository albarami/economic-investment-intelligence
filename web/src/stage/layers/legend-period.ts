import type { ReferenceBinding } from '../../facts/FactChip';
import type { FactRegistry } from '../../facts/registry';

/**
 * The period of a map legend opens the source chain of the legend's fact only
 * when that fact is ready and its own period is the period shown. Otherwise the
 * chip stays plain text, and no other fact is tried.
 */
export function periodBinding(
  registry: FactRegistry,
  factId: string | undefined,
  shown: string,
  onOpen: (factId: string) => void,
): ReferenceBinding {
  if (!factId) return {};
  const fact = registry.resolve(factId);
  if (fact.status !== 'ready' || fact.binding.fact.period !== shown) return {};
  return { factId, onOpen };
}
