/**
 * Whether the name a row carries is a name. Where the source publishes none,
 * the server sends the record identifier in its place: that is no name, on no
 * page and in no language, and is neither shown nor read out nor searched.
 */
import type { LayerFeature, TextSegment } from './payload';

const PART_MARK = /:part-\d+$/;

/**
 * The record identifier of a feature: its id without the layer key and
 * without the mark of one part of a line.
 */
export function recordCode(layerKey: string, featureId: string): string {
  const own = featureId.startsWith(`${layerKey}:`)
    ? featureId.slice(layerKey.length + 1)
    : featureId;
  return own.replace(PART_MARK, '');
}

export function segmentWords(segments: readonly TextSegment[]): string {
  return segments
    .map((part) => (part.kind === 'plain' ? part.text : part.value))
    .join('');
}

/** The original name of a row, or nothing where it is only its record code. */
export function publishedOriginal(
  layerKey: string,
  { feature_id, name_segments }: LayerFeature,
): readonly TextSegment[] | undefined {
  return name_segments?.length &&
    segmentWords(name_segments) !== recordCode(layerKey, feature_id)
    ? name_segments
    : undefined;
}

/** The same row; a record code in the place of its name is gone. */
export function withPublishedName(
  layerKey: string,
  feature: LayerFeature,
): LayerFeature {
  if (publishedOriginal(layerKey, feature)) return feature;
  const row = { ...feature };
  delete row.name_segments;
  return row;
}

/** What a place of the opening is, in the words of the page. */
export function openingKind(layerKey: string) {
  return layerKey === 'rail_plan' ? 'opening.station' : 'opening.health';
}
