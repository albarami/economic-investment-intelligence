import { Fragment } from 'react';
import { FactChip } from '../../facts/FactChip';
import type { FactRegistry } from '../../facts/registry';
import { direction, text, type Language } from '../../i18n';
import { GuideUse } from './ClassLegend';
import { guideState } from './land-use';
import { guideColor, rampToken } from './ramp';
import {
  guideLimits,
  type GuideRange,
  type GuideState,
  type NotRankedZone,
} from './payload';
import type { DrawnLayer } from './refuse';

export { guideState };

type Case = GuideState['reason_key'];
const cases = {
  range_published: [
    'layers.guide.range',
    'layers.guide.rangeDetail',
    'M-6 16L10 0 M6 16L22 0 M18 16L34 0',
  ],
  no_price_for_this_use: [
    'layers.guide.other',
    'layers.guide.otherDetail',
    'M2 2H22V14H2Z',
  ],
  no_price_in_release: [
    'layers.guide.absent',
    'layers.guide.absentDetail',
    'M0 4H24 M0 12H24',
  ],
  price_withheld: [
    'layers.guide.unverified',
    'layers.guide.withheld',
    'M4 4h.1 M12 4h.1 M20 4h.1 M4 12h.1 M12 12h.1 M20 12h.1',
  ],
} as const;

function CaseName({ reason, language }: { reason: Case; language: Language }) {
  const [label, , path] = cases[reason];
  return (
    <span className="guide-case-name">
      <svg aria-hidden="true" viewBox="0 0 24 16" width="24" height="16">
        {reason === 'range_published' && (
          <rect width="24" height="16" fill="var(--eii-line-strong)" />
        )}
        <path
          d={path}
          stroke={
            reason === 'range_published'
              ? 'var(--eii-map-land)'
              : 'currentColor'
          }
          strokeWidth={
            reason === 'range_published'
              ? 4
              : reason === 'price_withheld'
                ? 3
                : 1
          }
          strokeLinecap="round"
          fill="none"
        />
      </svg>
      {text(language, label)}
    </span>
  );
}

export function GuideKey({
  layer,
  language,
}: {
  layer: DrawnLayer;
  language: Language;
}) {
  const states = layer.notRanked.map((zone) => guideState(layer, zone));
  const present = new Set(states.map((state) => state?.reason_key));
  const positions = new Set(
    states.flatMap((state) =>
      state?.reason_key === 'range_published'
        ? [state.low_position, state.high_position]
        : [],
    ),
  );
  const first = layer.classBreaks[0]?.breaks[0];
  return (
    <>
      {first && (
        <span className="guide-case-name">
          <svg aria-hidden="true" width="24" height="16">
            <rect
              width="24"
              height="16"
              fill={`var(${rampToken(first.class_id)})`}
            />
          </svg>
          {text(language, 'range.single')}
        </span>
      )}
      {(Object.keys(cases) as Case[])
        .filter((reason) => present.has(reason))
        .map((reason) => (
          <Fragment key={reason}>
            <span data-excluded="no_single_price_here" data-case={reason}>
              <CaseName language={language} reason={reason} />
            </span>
            {reason === 'range_published' && (
              <>
                <span>
                  {text(
                    language,
                    positions.has('unscaled') || positions.has(undefined)
                      ? 'range.read'
                      : 'range.stripes',
                  )}
                </span>
                {(['below', 'above'] as const)
                  .filter((side) => positions.has(side))
                  .map((side) => (
                    <span className="guide-case-name" key={side}>
                      <svg aria-hidden="true" width="24" height="16">
                        <rect
                          width="24"
                          height="16"
                          fill={`rgb(${guideColor(side).slice(0, 3).join(',')})`}
                        />
                      </svg>
                      {text(language, `range.${side}`)}
                    </span>
                  ))}
              </>
            )}
          </Fragment>
        ))}
    </>
  );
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
export function GuideLimits({
  limits,
  state,
  language,
  registry,
  onOpen,
  table,
}: GuideProps & {
  limits: readonly ReturnType<typeof guideLimits>[number][];
  state?: GuideRange;
}) {
  return (
    <bdi
      className="guide-range"
      dir="ltr"
      role="group"
      aria-label={text(language, 'layers.guide.range')}
    >
      {limits.map(({ id, published, end }) => (
        <Fragment key={id}>
          {end === 'high' && <span className="guide-separator">–</span>}
          <span className="guide-limit" dir={direction(language)}>
            <strong>
              {text(language, `layers.guide.${end}`)}
              {state?.[`${end}_position`] === 'above' && (
                <> · {text(language, 'range.above')}</>
              )}
              {state?.[`${end}_position`] === 'below' && (
                <> · {text(language, 'range.below')}</>
              )}
            </strong>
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
          <GuideLimits limits={guideLimits(state)} state={state} {...props} />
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
