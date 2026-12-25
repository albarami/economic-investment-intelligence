/**
 * One panel for a selected tower or district fill.
 */
import { useState, type ReactElement, type Ref } from 'react';

import { FactChip } from '../../facts/FactChip';
import type { FactRegistry } from '../../facts/registry';
import { text, type Language } from '../../i18n';
import { CompanyCard } from '../../views/CompanyCard';
import { FcFirmsLegend } from './FcFirmsLegend';
import type { FcCompanyRow, LayerFeature, LayerPayload } from './payload';

export function FcFirmsTowerPanel({
  ref,
  language,
  registry,
  feature,
  companies,
  onOpenChain,
}: {
  /** The plate brings the answer of a pressed place into view. */
  ref?: Ref<HTMLElement>;
  language: Language;
  registry: FactRegistry;
  feature: LayerFeature;
  companies: readonly FcCompanyRow[];
  onOpenChain: (factId: string) => void;
}): ReactElement {
  const district = feature.geometry_kind === 'fill';
  const rows = district
    ? []
    : companies.filter((row) => row.feature_id === feature.feature_id);
  const [openId, setOpenId] = useState('');
  const open = rows.find((row) => row.row_id === openId);
  return (
    <section
      ref={ref}
      data-part="fc-firms-tower-panel"
      data-form={district ? 'district' : 'tower'}
    >
      {feature.fact_id ? (
        <FactChip
          variant="value"
          size="standard"
          factId={feature.fact_id}
          registry={registry}
          language={language}
          onOpen={onOpenChain}
        />
      ) : null}
      {district ? (
        <p data-note="district-level">{text(language, 'layers.fc.district')}</p>
      ) : (
        <ul>
          {rows.map((row) => (
            <li key={row.row_id}>
              <button
                type="button"
                data-company={row.row_id}
                onClick={() => setOpenId(row.row_id)}
              >
                <bdi>
                  {row.fields.find((field) => field.key === 'trade_name')?.text}
                </bdi>
              </button>
            </li>
          ))}
        </ul>
      )}
      {open ? <CompanyCard row={open} language={language} /> : null}
    </section>
  );
}

/** The key of the firms layer; the chosen tower answers in the plate. */
export function FcFirmsChrome({
  language,
  registry,
  payload,
  hero,
  onOpenChain,
}: {
  language: Language;
  registry: FactRegistry;
  payload: LayerPayload;
  hero: string | null | undefined;
  onOpenChain: (factId: string) => void;
}): ReactElement | null {
  if (hero !== 'fc_firms_per_tower' || !payload.fc_firms) return null;
  return (
    <FcFirmsLegend
      language={language}
      registry={registry}
      section={payload.fc_firms}
      sourceFactId={
        payload.layers.find((layer) => layer.key === 'fc_firms_per_tower')
          ?.source_chain_fact_id ?? ''
      }
      onOpenChain={onOpenChain}
    />
  );
}
