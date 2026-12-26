// Invented fixtures for the mounted Public story: a resolve picker with the
// real picker's form and search field, and a successful make_area answer.
import type { ResolvePicker } from '../../src/journeys/ResolvePicker';
import { registerFetch } from '../../src/state/area-actions';
import { contextInput } from './public-context';

export function InventedResolvePicker({
  kind,
  onSelect,
}: React.ComponentProps<typeof ResolvePicker>) {
  return (
    <form data-picker={kind}>
      <input aria-label={`INVENTED-${kind}-search`} />
      <button
        type="button"
        onClick={() =>
          onSelect(
            kind === 'activity'
              ? {
                  kind,
                  key: 'INVENTED-activity',
                  commerce_code: 'INVENTED-code',
                  source: 'activity_spine',
                  match: 'exact',
                  isic_class: 'INVENTED-class',
                  place_category: 'INVENTED-category',
                  not_mappable: false,
                  label_en: 'INVENTED-Craft',
                  label_ar: 'حرفة مخترعة',
                  source_id: 'src-invented',
                }
              : {
                  kind,
                  key: 'INVENTED-place',
                  label_en: 'INVENTED-Garden',
                  label_ar: 'حديقة مخترعة',
                  place_kind: 'landmark',
                  within: null,
                  source: 'gazetteer',
                  match: 'exact',
                  source_id: 'src-invented',
                },
          )
        }
      >
        {`INVENTED-${kind}`}
      </button>
    </form>
  );
}

/**
 * Registers a make_area client that answers with one invented outline, for the
 * same release as the invented cards and layers: one server answers for one.
 */
export function registerInventedArea(): void {
  const { releaseId } = contextInput().releases[0]!;
  registerFetch(async (path) =>
    path === '/api/areas/shapes'
      ? {
          status: 201,
          json: async () => ({ shape_id: 'ab'.repeat(32) }),
        }
      : {
          status: 200,
          json: async () => ({
            tool: 'make_area',
            status: 'OK',
            call_id: 'INVENTED-call',
            engine: 'embedded',
            release_id: releaseId,
            blocks: [],
            facts: [],
            caveat_keys: [],
            payload: {
              area_id: 'INVENTED-area',
              units: {},
              snap_report: null,
              record: {
                anchor_cell: null,
                traffic: 'free_flow',
                shape: 'polygon',
              },
              outline: {
                type: 'Polygon',
                coordinates: [
                  [
                    [0, 0],
                    [1, 0],
                    [1, 1],
                    [0, 0],
                  ],
                ],
              },
              point_feature_ids: {},
            },
          }),
        },
  );
}
