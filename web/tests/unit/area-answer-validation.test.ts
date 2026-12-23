import { describe, expect, it } from 'vitest';

import { postMakeArea, type FetchLike } from '../../src/api/areas';
import { presentAnswer, reasonTextKey } from '../../src/controls/present';

const SHAPE_ID = 'ab'.repeat(32);
const RING = [
  [0, 0],
  [1, 0],
  [1, 1],
  [0, 1],
  [0, 0],
];

function validAnswer() {
  return {
    tool: 'make_area',
    call_id: 'INVENTED-call',
    engine: 'embedded',
    blocks: [],
    facts: [],
    caveat_keys: [],
    status: 'OK',
    release_id: 'rel-draw',
    payload: {
      area_id: 'area-draw',
      outline: {
        type: 'Polygon',
        coordinates: [RING],
      },
      point_feature_ids: { public_places: ['feature-a'] },
      units: { cells: ['unit-a'] },
      snap_report: null,
      record: {
        anchor_cell: null,
        traffic: 'free_flow',
        shape: 'polygon',
      },
      sources: [],
    },
  };
}

function fetchOf(answer: unknown): FetchLike {
  return async () => ({ status: 200, json: async () => answer });
}

async function expectInvalid(answer: unknown) {
  const envelope = await postMakeArea({ shape_id: SHAPE_ID }, fetchOf(answer));
  expect(envelope).toStrictEqual({
    kind: 'refused',
    httpStatus: 200,
    code: 'malformed',
  });
  const presented = presentAnswer(envelope, {
    kind: 'polygon',
    mode: null,
    cutoff: null,
    ownRing: [],
    pin: null,
  });
  expect(reasonTextKey(presented)).toBe('draw.reason.invalid');
  expect(presented.outline).toBeNull();
  expect(presented.showLayers).toBe(false);
}

describe('area answer validation', () => {
  it('accepts a valid answer byte for byte', async () => {
    const answer = validAnswer();
    const envelope = await postMakeArea(
      { shape_id: SHAPE_ID },
      fetchOf(answer),
    );

    expect(envelope.kind).toBe('envelope');
    if (envelope.kind !== 'envelope') throw new Error('invalid test envelope');
    expect(envelope.envelope).toStrictEqual(answer);
    expect(envelope.envelope.payload?.outline.coordinates).toBe(
      answer.payload.outline.coordinates,
    );
  });

  it('refuses an unknown tool with no payload, outline, or layers', async () => {
    const answer = validAnswer();
    answer.tool = 'unknown_tool';

    await expectInvalid(answer);
  });

  it('refuses empty polygon coordinates with no payload, outline, or layers', async () => {
    const answer = validAnswer();
    answer.payload.outline.coordinates = [[]];

    await expectInvalid(answer);
  });

  it('refuses an unclosed ring with no payload, outline, or layers', async () => {
    const answer = validAnswer();
    answer.payload.outline.coordinates = [
      [
        [0, 0],
        [1, 0],
        [1, 1],
        [0, 1],
      ],
    ];

    await expectInvalid(answer);
  });

  it('refuses a non-finite coordinate with no payload, outline, or layers', async () => {
    const answer = validAnswer();
    answer.payload.outline.coordinates = [
      [
        [0, 0],
        [Number.NaN, 0],
        [1, 1],
        [0, 1],
        [0, 0],
      ],
    ];

    await expectInvalid(answer);
  });

  it('refuses a missing release id with no payload, outline, or layers', async () => {
    const answer = validAnswer() as Record<string, unknown>;
    delete answer.release_id;

    await expectInvalid(answer);
  });

  it('refuses an undeclared reason field with no payload, outline, or layers', async () => {
    const answer = { ...validAnswer(), reason: null };

    await expectInvalid(answer);
  });
});
