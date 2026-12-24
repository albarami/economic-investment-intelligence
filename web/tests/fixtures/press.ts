import { act, fireEvent } from '@testing-library/react';
import { expect } from 'vitest';

import { publishSelection } from '../../src/stage/layers/selection';

const ANSWER = '[data-part="feature-panel"], [data-part="places-panel"]';

/**
 * A press on the map: the overlay names the feature under the pointer on
 * this channel. A feature without a published name has no button of its own,
 * so a test chooses it the way a visitor does.
 */
export function pressFeature(id: string): void {
  act(() => {
    publishSelection(id);
  });
}

/**
 * Whether the plate answers for a pressed feature. Only a feature of its
 * drawn layers answers, so this reads the membership of the plate.
 */
export function answersTo(container: ParentNode, id: string): boolean {
  pressFeature(id);
  return container.querySelector(ANSWER) !== null;
}

/** Those of the given points that answer, each pressed on the map in turn. */
export function pressedRows(
  container: ParentNode,
  ids: readonly string[],
): string[] {
  return ids.filter((id) => answersTo(container, id));
}

/** The published name of a planted point: with one, the plate lists it. */
export const plantedName = (id: string) => `INVENTED ${id}`;

/**
 * The planted points that the plate lists, exactly and in its order. Each is
 * chosen, and the answer that opens must be its own.
 */
export function listedRows(container: ParentNode): string[] {
  const rows = [...container.querySelectorAll('[data-feature]')];
  return rows.map((row) => {
    const id = row.getAttribute('data-feature')!;
    fireEvent.click(row);
    expect(
      container.querySelector(ANSWER)?.querySelector('[data-label="name"]')
        ?.textContent,
      `the answer of ${id}`,
    ).toBe(plantedName(id));
    return id;
  });
}
