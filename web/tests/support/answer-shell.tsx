/**
 * The mounted page with an invented table of parts, for the tests of the
 * answer page. Every key, area and source here is invented.
 */
import { act, render } from '@testing-library/react';
import { useLayoutEffect, useState } from 'react';

import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import type { Presented } from '../../src/controls/present';
import type {
  AnswerPart,
  AnswerPartProps,
} from '../../src/journeys/answer/contract';
import { getArea, replaceArea } from '../../src/state/store';
import { completeRegistry, factId } from '../fixtures/facts';

/** What the invented parts saw, for the test to read and to answer late. */
export const seen: {
  props: Record<string, AnswerPartProps>;
  mounts: Record<string, number>;
  /** What stood on the page when a part was first laid out. */
  firstLayout: Record<string, { points: number; drawer: boolean }>;
} = { props: {}, mounts: {}, firstLayout: {} };

export function forgetSeen(): void {
  seen.props = {};
  seen.mounts = {};
  seen.firstLayout = {};
  failing.clear();
}

/** What a failing part throws while it is drawn. The page shows none of it. */
export const THROWN = 'INVENTED-thrown-detail';

/** The keys whose part throws while it is drawn. */
export const failing = new Set<string>();

function InventedPart(props: AnswerPartProps) {
  const { key } = props.asked;
  if (failing.has(key)) throw new Error(THROWN);
  const [loading] = useState(true);
  useLayoutEffect(() => {
    seen.props[key] = props;
  });
  useLayoutEffect(() => {
    seen.mounts[key] = (seen.mounts[key] ?? 0) + 1;
    seen.firstLayout[key] = {
      points: document.querySelectorAll('[data-subject-point]').length,
      drawer: document.querySelector('[role="dialog"]') !== null,
    };
  }, [key]);
  return (
    <div data-invented={key} data-loading={loading}>
      <p>INVENTED-answer</p>
      <button
        type="button"
        data-invented-source=""
        data-focus-key="invented-source"
        onClick={() => props.onOpen(factId(0), completeRegistry())}
      >
        INVENTED-source
      </button>
      <div style={{ blockSize: '2000px' }} />
    </div>
  );
}

export const INVENTED_TABLE: Readonly<Record<string, AnswerPart>> = {
  invented_column: { room: 'column', needs: [], Part: InventedPart },
  invented_sheet: { room: 'sheet', needs: [], Part: InventedPart },
  invented_needs: {
    room: 'column',
    needs: ['area', 'districts'],
    Part: InventedPart,
  },
  people_by_hour: { room: 'column', needs: [], Part: InventedPart },
  land_prices: { room: 'sheet', needs: [], Part: InventedPart },
};

/** With `invented` false the page holds its own table. */
export function renderShell(language: 'en' | 'ar' = 'en', invented = true) {
  history.replaceState(null, '', `/?lang=${language}&theme=light`);
  return render(
    <MountedPublicShell
      extractUrl={null}
      {...(invented ? { answerParts: INVENTED_TABLE } : {})}
    />,
  );
}

const ACCEPTED: Presented = {
  status: 'OK',
  caveatKeys: [],
  line: 'none',
  outline: null,
  ownRing: [],
  showPin: false,
  showRefusal: false,
  showSummary: false,
  showLayers: true,
  anchorCell: null,
  shapeKind: 'polygon',
  mode: null,
  cutoff: null,
  freeFlow: false,
  sources: [],
};

/** The area state accepts an invented area with this id. */
export function acceptArea(areaId: string): void {
  act(() => {
    replaceArea({ ...getArea(), presented: { ...ACCEPTED }, areaId });
  });
}

/** The shapes of an accepted area: a drawn outline, a point with a radius,
 * a walk, a drive and a named place. */
export const SHAPES = ['outline', 'radius', 'walk', 'drive', 'place'] as const;
export type Shape = (typeof SHAPES)[number];

const SHAPE: Record<Shape, Partial<Presented>> = {
  outline: { shapeKind: 'polygon' },
  radius: { shapeKind: 'radius', mode: 'distance', cutoff: 250, showPin: true },
  walk: { shapeKind: 'walk', mode: 'walk', cutoff: 5, showPin: true },
  drive: { shapeKind: 'drive', mode: 'drive', cutoff: 5, showPin: true },
  place: {
    shapeKind: 'radius',
    mode: 'distance',
    cutoff: 250,
    namedPlace: true,
  },
};

/** The area state accepts an invented area of one shape, with the identifier
 * that the server gave it. */
export function acceptShape(shape: Shape, areaId: string): void {
  act(() => {
    replaceArea({
      ...getArea(),
      presented: { ...ACCEPTED, ...SHAPE[shape] },
      areaId,
    });
  });
}

/** What the page asks for before it can answer, in its order. */
export function shownNeeds(container: HTMLElement): string[] {
  return [
    ...container.querySelectorAll<HTMLElement>('[data-part="answer-need"]'),
  ].map((need) => need.dataset.need as string);
}

export function page(container: HTMLElement): HTMLElement | null {
  return container.querySelector<HTMLElement>('[data-part="answer-page"]');
}

/** The closed values that the reading line shows, by their kind. */
export function shownValues(container: HTMLElement): Record<string, string> {
  const shown: Record<string, string> = {};
  for (const part of container.querySelectorAll<HTMLElement>(
    '[data-part="reading-line"] [data-kind][data-value]',
  ))
    shown[part.dataset.kind as string] = part.dataset.value as string;
  return shown;
}

export function shownKinds(container: HTMLElement): string[] {
  return [
    ...container.querySelectorAll<HTMLElement>(
      '[data-part="reading-line"] [data-kind]',
    ),
  ].map((part) => part.dataset.kind as string);
}
