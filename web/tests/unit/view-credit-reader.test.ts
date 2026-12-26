import { describe, expect, it } from 'vitest';

import { readEnvelope, readResolveEnvelope } from '../../src/api/areas';
import { sourceRow } from '../../src/api/release';

const gazetteer = {
  sourceId: 'gis_landmarks',
  kind: 'public_dataset',
  inputClass: 'public',
  publisher: 'INVENTED gazetteer publisher',
  datasetOrPage: 'INVENTED gazetteer dataset',
  licenceOrTerms: 'INVENTED-licence',
  licenceBasis: 'portal_terms',
  termsWords: 'INVENTED gazetteer terms',
  termsReadOn: '2025-03-11',
  retrievalDate: '2026-01-02',
  sha256: 'ab'.repeat(32),
};

const spine = {
  ...gazetteer,
  sourceId: 'src-activity-spine',
  publisher: 'INVENTED spine publisher',
  datasetOrPage: 'INVENTED spine dataset',
  licenceBasis: 'owner_decision',
  termsWords: 'INVENTED spine terms',
  termsReadOn: 'pending',
};

const roads = {
  ...gazetteer,
  sourceId: 'roads_osm',
  publisher: 'INVENTED roads publisher',
  datasetOrPage: 'INVENTED roads dataset',
  licenceBasis: 'dataset',
  termsWords: 'INVENTED roads terms',
  termsReadOn: '2024-08-19',
};

const place = {
  kind: 'place',
  key: 'INVENTED-landmark-a',
  label_en: 'INVENTED-Garden',
  label_ar: 'حديقة مخترعة',
  place_kind: 'landmark',
  within: null,
  source: 'gazetteer',
  match: 'exact',
  source_id: 'gis_landmarks',
};

const activity = {
  kind: 'activity',
  key: 'activity:INVENTED-craft',
  label_en: 'INVENTED-Craft',
  label_ar: 'حرفة مخترعة',
  source: 'activity_spine',
  match: 'exact',
  commerce_code: 'INVENTED-code',
  isic_class: 'INVENTED-class',
  place_category: 'INVENTED-category',
  not_mappable: false,
  source_id: 'src-activity-spine',
};

function resolved(payload: unknown) {
  return {
    tool: 'resolve',
    call_id: 'INVENTED-call',
    release_id: 'rel-draw',
    engine: 'embedded',
    status: 'OK',
    payload,
    facts: [],
    blocks: [],
    caveat_keys: [],
  };
}

function area(payload: unknown) {
  return {
    tool: 'make_area',
    call_id: 'INVENTED-call',
    release_id: 'rel-draw',
    engine: 'embedded',
    status: 'OK',
    payload,
    facts: [],
    blocks: [],
    caveat_keys: [],
  };
}

const outline = {
  type: 'Polygon' as const,
  coordinates: [
    [
      [1, 1],
      [1.1, 1],
      [1.1, 1.1],
      [1, 1.1],
      [1, 1],
    ],
  ],
};

describe('view credit readers', () => {
  it('accepts a resolve answer whose sources match every candidate', () => {
    const answer = readResolveEnvelope(
      resolved({ candidates: [place, activity], sources: [gazetteer, spine] }),
    );
    expect(answer.kind).toBe('envelope');
    expect(sourceRow(gazetteer).termsReadOn).toBe('2025-03-11');
  });

  it('refuses a candidate whose source is not in the list', () => {
    expect(
      readResolveEnvelope(
        resolved({ candidates: [place], sources: [gazetteer] }),
      ).kind,
    ).toBe('envelope');
    expect(
      readResolveEnvelope(resolved({ candidates: [place], sources: [spine] })),
    ).toMatchObject({ kind: 'refused', code: 'malformed' });
  });

  it('refuses a source record that no candidate names', () => {
    expect(
      readResolveEnvelope(
        resolved({ candidates: [place], sources: [gazetteer] }),
      ).kind,
    ).toBe('envelope');
    expect(
      readResolveEnvelope(
        resolved({ candidates: [place], sources: [gazetteer, spine] }),
      ),
    ).toMatchObject({ kind: 'refused', code: 'malformed' });
  });

  it('keeps a drive outline when the source list is not exactly one record', () => {
    const payload = {
      area_id: 'area-invented',
      outline,
      point_feature_ids: null,
      units: {},
      snap_report: null,
      record: {
        anchor_cell: '1',
        traffic: 'free_flow',
        shape: 'drive',
      },
      sources: [],
    };
    const answer = readEnvelope(area(payload));
    expect(answer.kind).toBe('envelope');
    expect(
      answer.kind === 'envelope' ? answer.envelope.payload?.outline : null,
    ).toEqual(outline);
    expect(
      answer.kind === 'envelope' ? answer.envelope.payload?.sources : null,
    ).toEqual([]);
  });

  it('keeps a drive outline when a source record is malformed', () => {
    const payload = {
      area_id: 'area-invented',
      outline,
      point_feature_ids: null,
      units: {},
      snap_report: null,
      record: {
        anchor_cell: '1',
        traffic: 'free_flow',
        shape: 'drive',
      },
      sources: [{ sourceId: 'roads_osm' }],
    };
    const answer = readEnvelope(area(payload));
    expect(answer.kind).toBe('envelope');
    expect(
      answer.kind === 'envelope' ? answer.envelope.payload?.outline : null,
    ).toEqual(outline);
    expect(
      answer.kind === 'envelope' ? answer.envelope.payload?.sources : null,
    ).toEqual([]);
  });

  it('reads the one roads_osm record of a drive area', () => {
    const payload = {
      area_id: 'area-invented',
      outline,
      point_feature_ids: null,
      units: {},
      snap_report: null,
      record: {
        anchor_cell: '1',
        traffic: 'free_flow',
        shape: 'drive',
      },
      sources: [roads],
    };
    const answer = readEnvelope(area(payload));
    expect(
      answer.kind === 'envelope'
        ? answer.envelope.payload?.sources?.[0]?.publisher
        : null,
    ).toBe('INVENTED roads publisher');
  });
});
