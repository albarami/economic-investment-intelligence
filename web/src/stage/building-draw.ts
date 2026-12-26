/**
 * PUB-110: one list of the building rows the layers draw, shared by the layer
 * construction and the map credits, so no credit names a source that is not
 * drawn (S3-T16 P1 rv2 F8).
 */
import {
  ownHeight,
  type BuildingHeightsRead,
  type BuildingRow,
} from './buildings3d';
import {
  creditedBuildings,
  drawnHeightSources,
  footprintCredits,
  heightCreditInputs,
  heightCredits,
  type HeightSource,
} from './map-credits';

export interface BuildingDraw {
  /**
   * The rows the layers draw: a footprint credit holds, the row has its own
   * height, and a fallback height's credit holds.
   */
  rows: BuildingRow[];
  /**
   * The footprint credit block: its lines while a row draws, its refusal while
   * it withholds a row that would otherwise draw, else nothing.
   */
  footprints: 'credits' | 'refused' | null;
  /**
   * The fallback sources shown in the credits: each drawn one with its line,
   * and each refused one that withholds a row with its own height, with its
   * refusal in place.
   */
  heights: HeightSource[];
}

export function buildingDraw(
  read: Pick<
    BuildingHeightsRead,
    'buildings' | 'footprint_datasets' | 'sources' | 'height_credits'
  >,
): BuildingDraw {
  const inputs = heightCreditInputs(read.sources, read.height_credits);
  // Credit validity does not depend on the language; English only selects
  // the wording checked.
  const footprintsRefused =
    footprintCredits('en', read.footprint_datasets).kind === 'refused';
  const tall = read.buildings.filter((row) => ownHeight(row) !== null);
  const rows = footprintsRefused ? [] : creditedBuildings(tall, inputs);
  const drawn = new Set(drawnHeightSources(rows));
  const heights = drawnHeightSources(tall).filter(
    (id) =>
      drawn.has(id) || heightCredits('en', [id], inputs).kind === 'refused',
  );
  const footprints =
    rows.length > 0
      ? 'credits'
      : footprintsRefused && tall.length > 0
        ? 'refused'
        : null;
  return { rows, footprints, heights };
}
