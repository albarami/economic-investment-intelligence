import { useMemo, useSyncExternalStore } from 'react';
import { direction, text, type Language, type StringKey } from '../../i18n';
import { subscribeView } from '../../state/area-actions';
import type { MapHandle } from '../map-boot';
import { FdiCredits } from './FdiPanel';
import { GuideKey } from './GuideCases';
import type { InvestmentCredits } from './payload';
import { saleView, useSaleChoice } from './property-sales';
import {
  COMPANY_POINT_RADIUS_PX,
  NEUTRAL_FILL_ALPHA,
  NEUTRAL_FILL_LAYERS,
  OUTLINE_WIDTH_PX,
  PATH_WIDTH_PX,
} from './ramp';
import type { DrawnLayer } from './refuse';
import { SegmentText } from './Segments';

const INK = 'var(--eii-map-boundary)';
/** The edge of a neutral round mark on the map: `landColor` of `ramp.ts`. */
const GROUND = 'var(--eii-map-land)';
const DENSE_LAYERS = new Set([
  'address_points',
  'parcels',
  'zoning',
  'public_places',
]);
const SEPARATE_MARKS_ZOOM = 13;

function ZoomHint({
  handle,
  language,
}: {
  handle: MapHandle;
  language: Language;
}) {
  const read = () => {
    const camera = handle.cameraState?.();
    return !!camera && camera.zoom < SEPARATE_MARKS_ZOOM;
  };
  const far = useSyncExternalStore(subscribeView, read, read);
  return far ? <span>{text(language, 'layers.key.zoomIn')}</span> : null;
}

function sample(layer: DrawnLayer) {
  const projects = layer.key === 'fdi_projects' ? new Set(layer.marks) : null;
  let point = false;
  let line = false;
  let polygon = layer.notRanked.length > 0;
  let fill = false;
  for (const row of layer.features) {
    if (row.geometry_kind === 'point') {
      if (
        (row.position || row.geometry) &&
        (!projects || projects.has(row.feature_id))
      )
        point = true;
    } else if (row.geometry_kind === 'line') {
      if (row.path || row.geometry) line = true;
    } else if (row.ring || row.geometry) {
      polygon = true;
      if (!row.apportioned_from) fill = true;
    }
  }
  return {
    point: point && layer.key !== 'fc_firms_per_tower',
    line,
    polygon,
    fill:
      fill &&
      NEUTRAL_FILL_LAYERS.has(layer.key) &&
      !layer.features.some((row) => row.geometry_kind === 'outline'),
  };
}

/** DES-23 keeps unmeasured areas outside the scale. */
export function MissingKey({
  layer,
  language,
}: {
  layer: DrawnLayer;
  language: Language;
}) {
  if (layer.key === 'land_prices')
    return <GuideKey layer={layer} language={language} />;
  const reasons = new Set(layer.notRanked.map((row) => row.reason_key));
  return [...reasons].map((reason) => (
    <span key={reason} data-excluded={reason}>
      <span aria-hidden="true" />
      {text(
        language,
        layer.key === 'construction_pipeline'
          ? 'layers.permits.unpublishedDetail'
          : `layers.not_ranked.${reason}`,
      )}
    </span>
  ));
}

export function MarkLegend({
  layer,
  compact,
  language,
  credits,
  handle,
  note,
}: {
  layer: DrawnLayer;
  compact: boolean;
  language: Language;
  credits: InvestmentCredits | null;
  handle: MapHandle;
  note: React.ReactElement | null;
}) {
  const sale = useSaleChoice();
  const { point, line, polygon, fill } = useMemo(
    () => sample(saleView([layer], sale).layers[0]!),
    [layer, sale],
  );
  if (!point && !line && !polygon) return note;
  const title = text(language, `layers.name.${layer.key}` as StringKey);
  return (
    <section
      className="mark-legend"
      data-layer={layer.key}
      data-compact={compact || undefined}
      dir={direction(language)}
      aria-label={title}
    >
      <svg width="24" height="16" viewBox="0 0 24 16" aria-hidden="true">
        {polygon && (
          <rect
            x="3"
            y="2"
            width="18"
            height="12"
            stroke={INK}
            strokeWidth={OUTLINE_WIDTH_PX}
            fill={fill ? INK : 'none'}
            fillOpacity={NEUTRAL_FILL_ALPHA / 255}
          />
        )}
        {line && <path d="M0 8H24" stroke={INK} strokeWidth={PATH_WIDTH_PX} />}
        {point && (
          <circle
            cx="12"
            cy="8"
            r={COMPANY_POINT_RADIUS_PX}
            fill={INK}
            stroke={GROUND}
            strokeWidth={OUTLINE_WIDTH_PX}
          />
        )}
      </svg>
      <strong>{title}</strong>
      {fill && (
        <span>
          {text(
            language,
            layer.key === 'property_prices'
              ? 'layers.key.property_prices'
              : 'layers.key.construction_pipeline',
          )}
        </span>
      )}
      {compact && layer.key === 'zoning' && (
        <span data-legend="source">
          {text(language, 'drawer.source')}{' '}
          <SegmentText segments={layer.attribution} language={language} />
        </span>
      )}
      <MissingKey layer={layer} language={language} />
      {note}
      {DENSE_LAYERS.has(layer.key) && (
        <ZoomHint handle={handle} language={language} />
      )}
      {layer.key === 'fdi_projects' && (
        <FdiCredits language={language} credits={credits} surface="legend" />
      )}
    </section>
  );
}
