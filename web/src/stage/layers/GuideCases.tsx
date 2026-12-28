import { Fragment } from 'react';
import { FactChip } from '../../facts/FactChip';
import type { FactRegistry } from '../../facts/registry';
import { direction, text, type Language } from '../../i18n';
import { GuideUse } from './ClassLegend';
import {
  guideLimits,
  type GuideRange,
  type GuideState,
  type NotRankedZone,
} from './payload';
import type { DrawnLayer } from './refuse';

type Case = GuideState['reason_key'];
const cases = {
  range_published: [
    'layers.guide.range',
    'layers.guide.rangeDetail',
    'M4 8H20 M4 4V12 M20 4V12',
  ],
  no_price_for_this_use: [
    'layers.guide.other',
    'layers.guide.otherDetail',
    'M12 14V9 L5 3 M12 9L19 3',
  ],
  no_price_in_release: [
    'layers.guide.absent',
    'layers.guide.absentDetail',
    'M3 5L15 2L21 8L16 14H5Z',
  ],
  price_withheld: [
    'layers.guide.unverified',
    'layers.guide.withheld',
    'M5 8H19',
  ],
} as const;

function CaseName({ reason, language }: { reason: Case; language: Language }) {
  const [label, , path] = cases[reason];
  return (
    <span className="guide-case-name">
      <svg aria-hidden="true" viewBox="0 0 24 16" width="24" height="16">
        <path d={path} stroke="currentColor" fill="none" />
      </svg>
      {text(language, label)}
    </span>
  );
}

export function guideState(layer: DrawnLayer, zone: NotRankedZone) {
  return zone.use_states?.find(
    (s) => s.use_category === layer.classBreaks[0]?.group_key,
  );
}

export function GuideKey({
  layer,
  language,
}: {
  layer: DrawnLayer;
  language: Language;
}) {
  const present = new Set(
    layer.notRanked.map((zone) => guideState(layer, zone)?.reason_key),
  );
  return (Object.keys(cases) as Case[])
    .filter((reason) => present.has(reason))
    .map((reason) => (
      <span
        key={reason}
        data-excluded="no_single_price_here"
        data-case={reason}
      >
        <CaseName language={language} reason={reason} />
      </span>
    ));
}

export function guideAlternatives(layer: DrawnLayer, zone: NotRankedZone) {
  const choices: { key: string; outline?: string }[] = (
    zone.available_uses ?? []
  ).map((key) => ({ key }));
  for (const entry of layer.guideOutlines ?? layer.notRanked) {
    if (entry.district_code !== zone.district_code) continue;
    for (const state of entry.use_states!)
      if (state.reason_key === 'range_published')
        choices.push({ key: state.use_category, outline: entry.feature_id });
  }
  return choices;
}

interface GuideProps {
  language: Language;
  registry: FactRegistry;
  onOpen: (id: string) => void;
  table?: boolean;
}

/** DES-33 isolates the pair. Labels and units inside each end follow the page. */
function GuideLimits({
  state,
  language,
  registry,
  onOpen,
  table,
}: GuideProps & { state: GuideRange }) {
  return (
    <bdi className="guide-range" dir="ltr">
      {guideLimits(state).map(({ id, published, end }) => (
        <Fragment key={id}>
          {end === 'high' && <span className="guide-separator">–</span>}
          <span className="guide-limit" dir={direction(language)}>
            <strong>{text(language, `layers.guide.${end}`)}</strong>
            <FactChip
              variant="value"
              size={table ? 'standard' : 'large'}
              factId={id}
              registry={registry}
              language={language}
              onOpen={onOpen}
            />
            {published && (
              <>
                <span>{text(language, 'layers.guide.publishedLimit')}</span>
                <FactChip
                  variant="value"
                  size={table ? 'inline' : 'standard'}
                  factId={published}
                  registry={registry}
                  language={language}
                  onOpen={onOpen}
                />
              </>
            )}
          </span>
        </Fragment>
      ))}
    </bdi>
  );
}

export function GuideCase({
  zone,
  layer,
  ...props
}: GuideProps & { zone: NotRankedZone; layer: DrawnLayer }) {
  const { registry, language, table } = props;
  const state = guideState(layer, zone);
  if (!state) return null;
  const anchor = registry.resolve(layer.sourceChainFactId);
  const reason = state.reason_key;
  const alternatives =
    table && reason === 'no_price_for_this_use'
      ? guideAlternatives(layer, zone)
      : [];
  return (
    <div className="guide-case" data-case={reason}>
      <div className="guide-heading">
        <GuideUse name={state.use_category} language={language} />
        {anchor.status === 'ready' && (
          <span>
            {text(language, 'layers.guide.issue')}{' '}
            <FactChip
              variant="reference"
              kind="calendar_year"
              language={language}
              value={anchor.binding.fact.period}
              recordId={layer.sourceChainFactId}
            />
          </span>
        )}
      </div>
      <CaseName reason={reason} language={language} />
      {!table && <p>{text(language, cases[reason][1])}</p>}
      {state.reason_key === 'range_published' && (
        <>
          <GuideLimits state={state} {...props} />
          {!table && <p>{text(language, 'layers.guide.checkBounds')}</p>}
        </>
      )}
      {table &&
        reason === 'no_price_for_this_use' &&
        alternatives.length > 0 && (
          <div>
            {text(language, 'layers.guide.available')}
            <ul>
              {alternatives.map(({ key }) => (
                <li key={key}>
                  <GuideUse name={key} language={language} />
                </li>
              ))}
            </ul>
          </div>
        )}
    </div>
  );
}
