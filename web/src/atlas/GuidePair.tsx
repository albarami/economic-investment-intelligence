import { useMemo, useState } from 'react';
import { text, type Language } from '../i18n';
import type { FactRegistry } from '../facts/registry';
import { GuideUse } from '../stage/layers/ClassLegend';
import { GuideCase } from '../stage/layers/GuideCases';
import {
  activeUse,
  chooseUse,
  forUse,
  landGroupKeys,
  useLandUse,
} from '../stage/layers/land-use';
import type { LayerPayload, TextSegment } from '../stage/layers/payload';
import { GuidePrices } from '../stage/layers/PublicLayers';
import { publishedOriginal } from '../stage/layers/published-name';
import { acceptPayload, type DrawnLayer } from '../stage/layers/refuse';
import { SegmentText, pageName } from '../stage/layers/Segments';

type Props = {
  language: Language;
  registry: FactRegistry;
  onOpen: (id: string) => void;
};
type Slot = 'first' | 'second';

/** Only districts the reader selects, both for the same published use. */
export function GuidePair({
  payload,
  ...props
}: Props & { payload: LayerPayload }) {
  const { registry, language } = props;
  const choice = useLandUse();
  const result = useMemo(
    () => acceptPayload(payload, registry),
    [payload, registry],
  );
  if (!result.ok)
    return (
      <p data-guide-refusal="" role="alert">
        {text(language, 'atlas.guide.invalid')}
      </p>
    );
  const groups = landGroupKeys(result.draw.layers);
  const active = activeUse(groups, choice);
  const layer = forUse(result.draw.layers, active).find(
    (row) => row.key === 'land_prices',
  );
  return (
    <section className="atlas-guide">
      <h3>{text(language, 'atlas.guide.pair')}</h3>
      {active === null && (
        <p role="status" data-guide-unavailable="">
          {text(
            language,
            groups.length ? 'atlas.guide.absent' : 'draw.reason.noData',
          )}
        </p>
      )}
      <div className="atlas-uses">
        {groups.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={active === key}
            data-guide-use={key}
            onClick={() => chooseUse(key)}
          >
            <GuideUse language={language} name={key} />
          </button>
        ))}
      </div>
      {layer && active && (
        <DistrictPair key={active} layer={layer} {...props} />
      )}
    </section>
  );
}

function DistrictPair({ layer, ...props }: Props & { layer: DrawnLayer }) {
  const { language } = props;
  const [pair, setPair] = useState<Partial<Record<Slot, string>>>({});
  const names = new Map<string, readonly TextSegment[]>();
  for (const feature of layer.features) {
    const name = pageName(
      language,
      publishedOriginal(layer.key, feature),
      feature.name_ar,
    );
    if (name) names.set(feature.feature_id, name);
  }
  for (const zone of layer.notRanked)
    names.set(
      zone.feature_id,
      pageName(language, zone.name_segments, zone.name_ar)!,
    );
  return (
    <div className="atlas-districts">
      {(['first', 'second'] as const).map((slot) => {
        const id = pair[slot];
        const name = id && names.get(id);
        const other = pair[slot === 'first' ? 'second' : 'first'];
        const feature = layer.features.find((row) => row.feature_id === id);
        const zone = layer.notRanked.find((row) => row.feature_id === id);
        return (
          <section key={slot} data-guide-slot={slot}>
            <details>
              <summary>
                {name ? (
                  <SegmentText segments={name} language={language} />
                ) : (
                  text(language, `atlas.guide.${slot}`)
                )}
              </summary>
              <div>
                {Array.from(
                  names,
                  ([key, segments]) =>
                    key !== other && (
                      <button
                        key={key}
                        data-district-id={key}
                        type="button"
                        aria-pressed={id === key}
                        onClick={(event) => {
                          const picker =
                            event.currentTarget.closest('details')!;
                          picker.open = false;
                          picker.querySelector('summary')?.focus();
                          setPair({ ...pair, [slot]: key });
                        }}
                      >
                        <SegmentText language={language} segments={segments} />
                      </button>
                    ),
                )}
              </div>
            </details>
            {feature && <GuidePrices feature={feature} {...props} />}
            {zone && <GuideCase table zone={zone} layer={layer} {...props} />}
          </section>
        );
      })}
    </div>
  );
}
