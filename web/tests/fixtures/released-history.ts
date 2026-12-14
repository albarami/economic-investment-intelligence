/** Invented release adapter input only; no real imagery coverage is asserted. */
import type { HistoryComparison } from '../../src/stage/Swipe';
import type { TextSegment } from '../../src/stage/layers/payload';

const plain = (text: string): TextSegment[] => [{ kind: 'plain', text }];

export function releasedHistory(): HistoryComparison {
  const views = ['a', 'b', 'c', 'd'].map((suffix, index) => ({
    viewId: `SYN-view-${suffix}`,
    capturedOn: ['2019-03-01', '2025-03-01', '2025-06-01', '2025-09-01'][index],
    image: `/imagery-history/SYN-view-${suffix}.webp`,
    sha256: suffix.repeat(64),
    credit: {
      publisher: plain(`SYN publisher ${suffix}`),
      service: plain(`SYN service ${suffix}`),
      terms: plain(`SYN terms ${suffix}`),
      basis: plain(`SYN basis ${suffix}`),
    },
  }));
  return {
    kind: 'imagery-history',
    placeId: 'SYN-place-many',
    beforeViewId: views[0].viewId,
    afterViewId: views[1].viewId,
    views,
    releasedIdentities: Object.fromEntries(
      views.map((v) => [v.viewId, v.sha256]),
    ),
    source: {
      attribution: plain('Source: SYN publisher, SYN imagery service.'),
      retrievalDate: '2026-11-15',
      recordId: 'SYN-rec-gis',
    },
  };
}

export function singleDateHistory(): HistoryComparison {
  const input = releasedHistory();
  return {
    ...input,
    placeId: 'SYN-place-single',
    views: input.views.slice(0, 1),
  };
}
