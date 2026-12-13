import { describe, expect, it } from 'vitest';

import {
  MAKE_AREA_PATH,
  SHAPES_PATH,
  nullAnchorIsOk,
  postMakeArea,
  postShape,
  type FetchLike,
} from '../../src/api/areas';
import { presentAnswer } from '../../src/controls/present';

const SHAPE_ID = 'ab'.repeat(32);

function fetchOf(status: number, body: unknown): FetchLike {
  return async (path) => {
    void path;
    return { status, json: async () => body };
  };
}

describe('area client', () => {
  it('posts a shape to the shapes path and make_area with only a shape id', async () => {
    const seen: { path: string; body: unknown }[] = [];
    const fetchLike: FetchLike = async (path, init) => {
      seen.push({ path, body: JSON.parse(init.body) });
      if (path === SHAPES_PATH) {
        return { status: 201, json: async () => ({ shape_id: SHAPE_ID }) };
      }
      return {
        status: 200,
        json: async () => ({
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
              coordinates: [
                [
                  [0, 0],
                  [1, 0],
                  [1, 1],
                  [0, 1],
                  [0, 0],
                ],
              ],
            },
            units: { cells: ['unit-a', 'unit-b'] },
            snap_report: { opaque: true },
            record: {
              anchor_cell: null,
              traffic: 'free_flow',
              shape: 'polygon',
            },
          },
        }),
      };
    };
    const posted = await postShape(
      {
        geometry: {
          type: 'Polygon',
          coordinates: [
            [
              [0, 0],
              [1, 0],
              [0, 1],
              [0, 0],
            ],
          ],
        },
      },
      fetchLike,
    );
    expect(posted).toEqual({ ok: true, shapeId: SHAPE_ID });
    const envelope = await postMakeArea({ shape_id: SHAPE_ID }, fetchLike);
    expect(seen.map((call) => call.path)).toEqual([
      SHAPES_PATH,
      MAKE_AREA_PATH,
    ]);
    expect(seen[1]?.body).toEqual({ shape_id: SHAPE_ID });
    expect(nullAnchorIsOk(envelope)).toBe(true);
    expect(
      envelope.kind === 'envelope'
        ? envelope.envelope.payload?.units.cells
        : undefined,
    ).toEqual(['unit-a', 'unit-b']);
    const presented = presentAnswer(envelope, {
      kind: 'polygon',
      mode: null,
      cutoff: null,
      ownRing: [],
      pin: null,
    });
    expect(presented.showRefusal).toBe(false);
    expect(presented.line).toBe('accent');
  });

  it('treats a missing payload status as a governed reason with no outline', async () => {
    const envelope = await postMakeArea(
      { shape_id: SHAPE_ID },
      fetchOf(200, {
        tool: 'make_area',
        call_id: 'INVENTED-call',
        engine: 'embedded',
        blocks: [],
        facts: [],
        caveat_keys: [],
        status: 'NO_DATA',
        release_id: 'rel-draw',
        payload: null,
      }),
    );
    expect(
      envelope.kind === 'envelope' && envelope.envelope.payload,
    ).toBeNull();
    const presented = presentAnswer(envelope, {
      kind: 'pin',
      mode: 'distance',
      cutoff: 250,
      ownRing: [],
      pin: { latitude: 0.2, longitude: 0.2 },
    });
    expect(presented.showRefusal).toBe(true);
    expect(presented.outline).toBeNull();
    expect(presented.showLayers).toBe(false);
    expect(presented.line).toBe('none');
  });

  it('refuses a shapes-route rejection and a malformed success', async () => {
    const geometry = {
      geometry: {
        type: 'Polygon' as const,
        coordinates: [
          [
            [0, 0],
            [1, 0],
            [0, 1],
            [0, 0],
          ],
        ] as readonly [readonly (readonly [number, number])[]],
      },
    };
    const rejected = await postShape(
      geometry,
      fetchOf(422, { shape_id: SHAPE_ID }),
    );
    expect(rejected).toEqual({ ok: false, status: 422 });
    const malformed = await postShape(
      geometry,
      fetchOf(201, { shape_id: 12, outline: { type: 'Polygon' } }),
    );
    expect(malformed.ok).toBe(false);
    if (malformed.ok) return;
    expect(malformed.status).toBe(201);
  });
});
