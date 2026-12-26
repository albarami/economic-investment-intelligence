import type { ComponentProps } from 'react';
import type { PublicLayerKey } from '../api/public-layer';
import { text, type Language, type StringKey } from '../i18n';
import { Glyph } from './Identity';
import './layers.css';
import './panels.css';

export type LayerKey = PublicLayerKey | 'fc_firms_per_tower';

// The opening and the area view share the same order and words.
const groups = [
  {
    title: 'atlas.layer.places',
    icon: 'pin',
    keys: ['public_places', 'commercial_points', 'landmarks', 'address_points'],
  },
  {
    title: 'atlas.layer.land',
    icon: 'land_prices',
    keys: ['parcels', 'zoning', 'land_prices', 'property_prices'],
  },
  {
    title: 'atlas.layer.services',
    icon: 'foreign_projects',
    keys: [
      'health_centres',
      'rail_plan',
      'construction_pipeline',
      'fdi_projects',
    ],
  },
  {
    title: 'atlas.layer.energy',
    icon: 'electricity_growth',
    keys: ['zone_electricity_growth', 'night_lights'],
  },
] as const satisfies readonly {
  title: StringKey;
  icon: ComponentProps<typeof Glyph>['name'];
  keys: readonly Exclude<PublicLayerKey, 'company_points'>[];
}[];

// Preserve the legacy selection and small-screen routes for the empty layers.
const emptyLayers = ['company_points', 'fc_firms_per_tower'] as const;
export const PUBLIC_LAYERS: readonly LayerKey[] = [
  ...groups.flatMap<PublicLayerKey>((group) => group.keys),
  ...emptyLayers,
];

export function LayerIndex({
  language,
  onChoose,
}: {
  language: Language;
  onChoose: (layer: PublicLayerKey) => void;
}) {
  return (
    <div className="atlas-layer-index">
      {groups.map(({ title, icon, keys }) => (
        <section key={title}>
          <h3>
            <Glyph name={icon} />
            {text(language, title)}
          </h3>
          {keys.map((key) => (
            <button
              key={key}
              type="button"
              data-open-layer={key}
              onClick={() => onChoose(key)}
            >
              {text(language, `layers.name.${key}`)}
            </button>
          ))}
        </section>
      ))}
    </div>
  );
}

export function LayerMenu({
  language,
  layer,
  large,
  compact = false,
  primary = false,
  onChoose,
}: {
  language: Language;
  layer: LayerKey;
  large: boolean;
  compact?: boolean;
  primary?: boolean;
  onChoose: (layer: LayerKey) => void;
}) {
  function option(key: LayerKey, hidden: boolean) {
    return (
      <option key={key} value={key} hidden={hidden}>
        {text(language, `layers.name.${key}`)}
      </option>
    );
  }
  const label = (
    <label className={compact ? undefined : 'layer-chooser'}>
      {text(language, 'layers.select')}
      <select
        value={layer}
        onChange={(event) => onChoose(event.currentTarget.value as LayerKey)}
      >
        {groups.map(({ title, keys }) => (
          <optgroup key={title} label={text(language, title)}>
            {keys.map((key) => option(key, false))}
          </optgroup>
        ))}
        {emptyLayers.map((key) => option(key, large))}
      </select>
    </label>
  );
  const Title = primary ? 'h1' : 'span';
  return compact ? (
    <details className="layer-chooser" data-layer-menu="">
      <summary>
        <Title>
          <Glyph name="layers" />
          {text(language, primary ? `layers.name.${layer}` : 'atlas.layers')}
        </Title>
      </summary>
      {label}
    </details>
  ) : (
    label
  );
}
