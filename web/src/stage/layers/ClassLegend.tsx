import { useId } from 'react';
import { FactChip } from '../../facts/FactChip';
import type { FactRegistry } from '../../facts/registry';
import { direction, text, type Language, type StringKey } from '../../i18n';
import { useLargeMap } from './large-map';
import type { ClassBreakGroup } from './payload';
import { rampToken } from './ramp';

const SWATCH_EDGE = 'var(--eii-space-3)';

const CLASS_TEXT = {
  band_low: 'layers.night.class.band_low',
  band_mid_low: 'layers.night.class.band_mid_low',
  band_mid: 'layers.night.class.band_mid',
  band_mid_high: 'layers.night.class.band_mid_high',
  band_high: 'layers.night.class.band_high',
} as const;

const GUIDE_USES = new Map<string, StringKey>([
  ['ResidentialPrices', 'layers.guide.homes'],
  ['ResidentialCityCenter', 'layers.guide.centre'],
  ['ResidentialPriceFlats', 'layers.guide.flats'],
  ['ResidentialPriceVillas', 'layers.guide.villas'],
  ['CommercialPrices', 'layers.guide.commercial'],
]);

export function guideUseLabel(name: string, language: Language) {
  const key = GUIDE_USES.get(name);
  return key && text(language, key);
}

export function GuideUse({
  name,
  language,
}: {
  name: string;
  language: Language;
}) {
  return (
    guideUseLabel(name, language) ?? (
      <FactChip
        variant="reference"
        kind="published_text"
        value={name}
        recordId={name}
        language={language}
      />
    )
  );
}

export function ClassLegend({
  group,
  language,
  registry,
  onOpenChain,
  sayOneValue = false,
  hasRanges = false,
}: {
  group: ClassBreakGroup;
  language: Language;
  registry: FactRegistry;
  onOpenChain: (id: string) => void;
  /** MTH-126 layers only: one class there means that every value is equal. */
  sayOneValue?: boolean;
  hasRanges?: boolean;
}) {
  const legendId = useId();
  const oneValue = sayOneValue && group.breaks.length === 1;
  const showLimit = useLargeMap() && sayOneValue && !oneValue;
  return (
    <section data-part="class-legend" data-group={group.group_key ?? undefined}>
      {group.group_key ? (
        <GuideUse name={group.group_key} language={language} />
      ) : null}
      <ul>
        {group.breaks.map((band) => {
          const label = `${legendId}-${band.class_id}`;
          const name = text(
            language,
            oneValue
              ? hasRanges
                ? 'range.equal'
                : 'stage.scale.single'
              : CLASS_TEXT[band.class_id],
          );
          return (
            <li
              key={band.class_id}
              data-class={band.class_id}
              aria-labelledby={showLimit ? `${label} ${label}-limit` : label}
              dir={group.group_key ? direction(language) : undefined}
            >
              <span
                aria-hidden="true"
                title={name}
                data-swatch={band.class_id}
                data-ramp={rampToken(band.class_id) ?? ''}
                style={{
                  display: 'inline-block',
                  width: `var(--atlas-swatch-width, ${SWATCH_EDGE})`,
                  height: `var(--atlas-swatch-height, ${SWATCH_EDGE})`,
                  background: `var(${rampToken(band.class_id)})`,
                }}
              />
              <span id={label} data-band-label="">
                {name}
              </span>
              {showLimit && (
                <>
                  {' '}
                  <span id={`${label}-limit`}>
                    {text(language, 'layers.class.upTo')}
                  </span>{' '}
                </>
              )}
              <FactChip
                variant="compact"
                factId={band.fact_id}
                registry={registry}
                language={language}
                onOpen={onOpenChain}
              />
            </li>
          );
        })}
      </ul>
    </section>
  );
}
