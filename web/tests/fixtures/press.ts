import { act } from '@testing-library/react';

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
