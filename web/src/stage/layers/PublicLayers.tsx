import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactElement,
} from 'react';

import { loadPublicLayer } from '../../api/public-layer';
import { FactChip } from '../../facts/FactChip';
import { allocationMethod, datasetName } from '../../facts/source-words';
import {
  CitationFields,
  distinctCredits,
  Pair,
  SourceCredit,
  splitSource,
} from '../../facts/SourceCredit';
import type { FactRegistry } from '../../facts/registry';
import { EvidenceMark, WithheldMark } from '../../facts/ProvenanceMark';
import { direction, text, type Language, type StringKey } from '../../i18n';
import { CompanyCard } from '../../views/CompanyCard';
import { unimplementedReason } from './checks';
import { ClassLegend, GuideUse, guideUseLabel } from './ClassLegend';
import { GuideCase, guideAlternatives, guideState } from './GuideCases';
import { SourceLines } from './SourceLines';
import { useLargeMap } from './large-map';
import { FcFirmsChrome, FcFirmsTowerPanel } from './FcFirmsTowerPanel';
import { FdiBlock } from './FdiPanel';
import type {
  AttributionSource,
  ClassBreakGroup,
  GuideState,
  LayerFeature,
  LayerPayload,
  NotRankedZone,
  TextSegment,
} from './payload';
import { guideSlots } from './payload';
import { permittedUse } from './permitted-use';
import { rampToken } from './ramp';
import { acceptPayload, type DrawModel, type DrawnLayer } from './refuse';
import { bindSelection, pressCentre } from './selection';
import {
  activeUse,
  chooseUse,
  forUse,
  landGroupKeys,
  hasGuideRanges,
  useLandUse,
} from './land-use';
import { periodBinding } from './legend-period';
import { publishedOriginal, recordCode, segmentWords } from './published-name';
import { chooseSale, saleView, useSaleChoice } from './property-sales';
import {
  EnglishName,
  pageName,
  SegmentText,
  type SegmentFacts,
} from './Segments';

const NOT_RANKED_TEXT = {
  below_ranking_floor: 'layers.not_ranked.below_ranking_floor',
  no_denominator: 'layers.not_ranked.no_denominator',
  missing_input: 'layers.not_ranked.missing_input',
  no_single_price_here: 'layers.not_ranked.no_single_price_here',
} as const;

const NIGHT_CLASS = {
  band_low: 'layers.night.class.band_low',
  band_mid_low: 'layers.night.class.band_mid_low',
  band_mid: 'layers.night.class.band_mid',
  band_mid_high: 'layers.night.class.band_mid_high',
  band_high: 'layers.night.class.band_high',
} as const;

const NIGHT_DIRECTION = {
  higher: 'direction.higher',
  lower: 'direction.lower',
  equal: 'direction.equal',
} as const;

/**
 * The most named features of one layer that stand as a list of buttons. A
 * layout choice, never a displayed number: a longer list helps nobody.
 */
export const FEATURE_BUTTON_LIMIT = 100;

const ADDRESS_FIELDS = [
  ['zone', 'layers.company.zone'],
  ['street', 'layers.company.street_number'],
  ['building', 'layers.company.building_number'],
] as const;

/** The key of a line pattern stands only while a drawn feature carries it. */
export function drawnSamples(draw: DrawModel): DrawModel['lineSamples'] {
  return draw.lineSamples.filter((sample) =>
    draw.layers.some((layer) =>
      layer.features.some(
        (feature) => feature.display_rule === sample.stateKey,
      ),
    ),
  );
}

/** The key of the drawn line patterns; nothing where none is drawn. */
export function LineSamples({
  samples,
  language,
}: {
  samples: DrawModel['lineSamples'];
  language: Language;
}) {
  if (!samples.length) return null;
  return (
    <ul data-part="line-samples">
      {samples.map((sample) => (
        <li
          key={sample.stateKey}
          className="layer-sample"
          data-pattern={sample.pattern}
          data-colour={sample.colour}
        >
          <span className="layer-hatch" aria-hidden="true" />
          <WithheldMark language={language} />
        </li>
      ))}
    </ul>
  );
}

/** Enter and Space choose, as a press does (FE-80). */
function onChoiceKey(choose: () => void) {
  return (event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key !== 'Enter' && event.key !== ' ') return;
    event.preventDefault();
    choose();
  };
}

/** Only the mounted shell can change the open layer. */
export const OpenSales = createContext<(() => void) | null>(null);

function districtFact(
  registry: FactRegistry,
  id: string | undefined,
  district: string,
) {
  const row = id && registry.resolve(id);
  return row &&
    row.status === 'ready' &&
    row.binding.fact.geography.public_code === district
    ? row.binding.fact
    : undefined;
}

/** Ask for the existing public layer only while answering a gap. Nothing about
 * the pressed district is sent. A missing or refused answer offers no link. */
function DistrictSales({
  district,
  release,
  language,
  open,
  absent,
}: {
  absent: boolean;
  district: string;
  release: string;
  language: Language;
  open: () => void;
}) {
  const [match, setMatch] = useState<LayerFeature>();
  useEffect(() => {
    let current = true;
    void loadPublicLayer('property_prices')
      .then(({ payload, registry }) => {
        if (!current) return;
        const answer = acceptPayload(payload, registry);
        if (!answer.ok) return;
        const sales = answer.draw.layers.find(
          (layer) => layer.key === 'property_prices',
        );
        setMatch(
          sales?.features.find(
            (row) =>
              districtFact(registry, row.fact_id, district)?.release_id ===
                release &&
              districtFact(registry, row.deal_count_fact_id, district)
                ?.release_id === release,
          ),
        );
      })
      .catch(() => {
        /* The guide answer remains usable without sales. */
      });
    return () => {
      current = false;
    };
  }, [district, release]);
  if (!match) return null;
  function show(row: LayerFeature) {
    chooseSale({
      series: row.series,
      use: row.class_group,
      period: row.month ?? row.year,
    });
    open();
  }
  return (
    <>
      {absent && <p>{text(language, 'layers.guide.seeSales')}</p>}
      <button
        type="button"
        data-action="open-sales"
        onClick={() => show(match)}
        onKeyDown={onChoiceKey(() => show(match))}
      >
        {text(language, 'layers.name.property_prices')}
      </button>
    </>
  );
}

function GuideChoices({
  reason,
  entry,
  layer,
  registry,
  language,
  select,
}: {
  reason: GuideState['reason_key'];
  entry: NotRankedZone;
  layer: DrawnLayer;
  registry: FactRegistry;
  language: Language;
  select: (id: string) => void;
}) {
  const open = useContext(OpenSales);
  const anchor = registry.resolve(layer.sourceChainFactId);
  const district = entry.district_code!;
  if (anchor.status !== 'ready') return null;
  const issue = anchor.binding.fact;
  const choices =
    reason === 'no_price_for_this_use'
      ? guideAlternatives(layer, entry).flatMap(({ key, outline }) => {
          if (outline) return [{ key, id: outline }];
          const price = layer.features.find((row) => {
            if (row.class_group !== key) return false;
            const fact = districtFact(registry, row.fact_id, district);
            return (
              fact?.release_id === issue.release_id &&
              fact.period === issue.period
            );
          });
          return price ? [{ key, id: price.feature_id }] : [];
        })
      : [];
  return (
    <>
      {choices.length > 0 && <p>{text(language, 'layers.guide.switchUse')}</p>}
      {choices.map(({ key, id }) => {
        const show = () => {
          chooseUse(key);
          select(id);
        };
        return (
          <button
            key={key}
            type="button"
            data-use={key}
            onClick={show}
            onKeyDown={onChoiceKey(show)}
          >
            <GuideUse name={key} language={language} />
          </button>
        );
      })}
      {open && reason !== 'range_published' && (
        <DistrictSales
          absent={reason === 'no_price_in_release'}
          key={district + ':' + anchor.binding.fact.release_id}
          district={district}
          release={anchor.binding.fact.release_id}
          language={language}
          open={open}
        />
      )}
    </>
  );
}

export function GuidePrices({
  feature,
  language,
  registry,
  onOpen,
  headline = false,
}: {
  feature: LayerFeature;
  language: Language;
  registry: FactRegistry;
  onOpen: (factId: string) => void;
  headline?: boolean;
}) {
  const prices = [feature.fact_id, feature.published_price_fact_id];
  return (
    <span className="guide-prices">
      {prices.map(
        (id) =>
          id && (
            <FactChip
              key={id}
              variant="value"
              size={headline && id === feature.fact_id ? 'large' : 'standard'}
              factId={id}
              registry={registry}
              language={language}
              onOpen={onOpen}
            />
          ),
      )}
    </span>
  );
}

export function PublicLayers({
  mapHasGuideKey = false,
  payload,
  language,
  registry,
  onOpenChain,
  onOpenLayer,
}: {
  mapHasGuideKey?: boolean;
  onOpenLayer?: (id: string, layer: string) => void;
  payload: LayerPayload;
  language: Language;
  registry: FactRegistry;
  onOpenChain: (factId: string) => void;
}) {
  const accepted = acceptPayload(payload, registry);
  const openLayer = (id: string, key: string) =>
    onOpenLayer ? onOpenLayer(id, key) : onOpenChain(id);
  const useChoice = useLandUse();
  const saleChoice = useSaleChoice();
  const [choice, setChoice] = useState({
    id: payload.selected_feature_id ?? '',
    presses: 0,
  });
  const selected = choice.id;
  const setSelected = useCallback(
    (id: string) => setChoice((held) => ({ id, presses: held.presses + 1 })),
    [],
  );
  const panel = useRef<HTMLElement>(null);
  // Only a press or a choice opens the evidence and brings its answer into
  // view, each time; a layer that arrives, changes or goes opens nothing. The
  // estimate of a drawn area arrives chosen and is shown as before.
  useEffect(() => {
    const answer = panel.current;
    if (
      !answer ||
      (!choice.presses && !answer.querySelector('[data-part="apportion"]'))
    )
      return;
    const inspector = answer.closest('details');
    if (inspector) inspector.open = true;
    answer.scrollIntoView?.({ block: 'nearest' });
  }, [choice.presses]);
  useEffect(() => {
    bindSelection(setSelected);
    return () => bindSelection(null);
  }, [setSelected]);
  if (!accepted.ok) {
    const reason =
      accepted.code === 'not_implemented' && accepted.layerKey
        ? unimplementedReason(accepted.layerKey)
        : 'layers.refused';
    return (
      <LayerPlate language={language}>
        <p data-part="layer-refusal" data-refusal={accepted.code}>
          {text(language, reason)}
        </p>
      </LayerPlate>
    );
  }
  const draw = accepted.draw;
  const permits = payload.layers.find(
    (layer) => layer.key === 'construction_pipeline',
  );
  const outline = permits?.boundaries?.[selected];
  const boundary =
    outline &&
    payload.sources.find((source) => source.sourceId === outline.source_id);
  const boundaryChain =
    boundary && outline && permits?.boundary_method ? (
      <details
        data-part="permit-boundary"
        data-method={permits.boundary_method}
        data-hash={outline.sha256}
      >
        <summary>
          {text(language, 'layers.apportion.geography')} ·{' '}
          {text(language, 'drawer.source')}
        </summary>
        <CitationFields
          source={splitAttribution(boundary)}
          language={language}
        />
      </details>
    ) : null;
  const names = (
    id: string,
    original: LayerFeature['name_segments'],
    own?: LayerFeature['name_ar'],
  ) => pageName(language, original, own ?? permits?.boundaries?.[id]?.name_ar);
  const groups = landGroupKeys(draw.layers);
  // Resolve alternatives against the full district before filtering the map.
  const guide = draw.layers.find((layer) => layer.key === 'land_prices');
  const active = activeUse(groups, useChoice);
  const sales = saleView(forUse(draw.layers, active), saleChoice);
  const shown = sales.layers;
  const chains = shown.map((layer) => visibleChain(layer, language));
  const landGroup = shown.find((layer) => layer.key === 'land_prices')
    ?.classBreaks[0];
  const rows = shown.flatMap((layer) =>
    layer.features.map((supplied) => {
      const feature =
        (permits || supplied.name_ar) && supplied.name_segments
          ? {
              ...supplied,
              name_segments: names(
                supplied.feature_id,
                supplied.name_segments,
                supplied.name_ar,
              )!,
            }
          : supplied;
      return {
        layer,
        feature,
        supplied,
        chainFactId: supplied.fact_id ?? layer.sourceChainFactId,
        name: publishedName(layer.key, feature, language),
      };
    }),
  );
  const notRankedRows = shown.flatMap((layer) =>
    layer.notRanked.map((entry) => ({
      layer,
      entry,
      name: names(entry.feature_id, entry.name_segments, entry.name_ar)!,
    })),
  );
  const selectedNotRanked = notRankedRows.find(
    (row) => row.entry.feature_id === selected,
  );
  const selectedFeature = rows.find(
    (row) => row.feature.feature_id === selected,
  );
  const use = permittedUse(
    selectedFeature?.feature.words?.permitted_use,
    language,
  );
  // A list only of real names, and only of a layer that has few of them.
  const listed = new Map<string, number>();
  const count = (key: string) => listed.set(key, (listed.get(key) ?? 0) + 1);
  // A district without a price never takes the named controls from the priced ones.
  const listKey = ({ layer, entry }: (typeof notRankedRows)[number]) =>
    entry.reason_key === 'no_single_price_here'
      ? layer.key + ':gaps'
      : layer.key;
  for (const row of notRankedRows) count(listKey(row));
  for (const row of rows) if (isNamed(row.name)) count(row.layer.key);
  const lists = (key: string) => (listed.get(key) ?? 0) <= FEATURE_BUTTON_LIMIT;
  const zoneButtons = notRankedRows.filter((row) => lists(listKey(row)));
  const buttons = rows.filter(
    (row) => isNamed(row.name) && lists(row.layer.key),
  );
  const pressOnly =
    buttons.length < rows.length || zoneButtons.length < notRankedRows.length;
  const places =
    selectedFeature?.layer.key === 'public_places' ||
    selectedFeature?.layer.key === 'commercial_points';
  const sale =
    selectedFeature?.layer.key === 'property_prices'
      ? selectedFeature.feature
      : undefined;
  const price = sale?.fact_id ? registry.resolve(sale.fact_id) : undefined;
  const credit =
    price?.status === 'ready'
      ? price.sources.find((source) => source.sourceId === sale?.source_id)
      : undefined;
  const seriesName = (series: NonNullable<LayerFeature['series']>) =>
    text(
      language,
      series === 'property_sales'
        ? 'layers.sales.property'
        : 'layers.sales.residential',
    );
  const saleReference = (value: string, row?: typeof selectedFeature) =>
    row
      ? {
          recordId: row.feature.feature_id,
          factId: row.chainFactId,
          onOpen: onOpenChain,
        }
      : { recordId: value };
  const saleType = (use: string, row?: typeof selectedFeature) => (
    <FactChip
      variant="reference"
      language={language}
      kind="published_text"
      value={
        sales.monthly && use === 'residential_unit'
          ? text(language, 'layers.sales.unit')
          : use
      }
      {...saleReference(use, row)}
    />
  );
  const salePeriod = (period: string, row?: typeof selectedFeature) => (
    <FactChip
      variant="reference"
      language={language}
      kind={sales.monthly ? 'calendar_month' : 'calendar_year'}
      value={period}
      {...saleReference(period, row)}
    />
  );
  function selectSale(next: Parameters<typeof chooseSale>[0]) {
    // A reset can hide a sale while its old selection is still held.
    if (sale || (!selectedFeature && !selectedNotRanked))
      setChoice((held) => ({ ...held, id: '' }));
    chooseSale(next);
  }
  // The fact of a row that publishes no name carries its record code as the
  // value: it stays in the source chain and is no figure of the answer.
  const own = selectedFeature?.feature.fact_id
    ? registry.resolve(selectedFeature.feature.fact_id)
    : undefined;
  const codeOnly =
    own?.status === 'ready' &&
    String(own.binding.fact.value) ===
      recordCode(
        selectedFeature!.layer.key,
        selectedFeature!.feature.feature_id,
      );
  // The chosen place answers first, whatever kind of answer it is.
  const answer = !selectedFeature ? (
    selectedNotRanked ? (
      <section
        ref={panel}
        data-part="not-ranked-panel"
        data-zone={selectedNotRanked.entry.feature_id}
        data-reason={selectedNotRanked.entry.reason_key}
      >
        <SegmentText segments={selectedNotRanked.name} language={language} />
        {selectedNotRanked.entry.reason_key === 'no_single_price_here' ? (
          <>
            <EnglishName
              language={language}
              original={selectedNotRanked.entry.name_segments}
              arabic={selectedNotRanked.entry.name_ar}
            />
            <GuideCase
              zone={selectedNotRanked.entry}
              layer={selectedNotRanked.layer}
              registry={registry}
              language={language}
              onOpen={onOpenChain}
            />
            <GuideChoices
              reason={
                guideState(selectedNotRanked.layer, selectedNotRanked.entry)!
                  .reason_key
              }
              entry={selectedNotRanked.entry}
              layer={guide!}
              language={language}
              registry={registry}
              select={setSelected}
            />
          </>
        ) : (
          <p>
            {text(
              language,
              permits
                ? 'layers.permits.unpublishedDetail'
                : NOT_RANKED_TEXT[selectedNotRanked.entry.reason_key],
            )}
          </p>
        )}
        {permits ? boundaryChain : null}
      </section>
    ) : null
  ) : selectedFeature.layer.key === 'fc_firms_per_tower' ? (
    <FcFirmsTowerPanel
      ref={panel}
      language={language}
      registry={registry}
      feature={selectedFeature.feature}
      companies={payload.fc_firms?.companies ?? []}
      onOpenChain={onOpenChain}
    />
  ) : (
    <section
      ref={panel}
      data-part={places ? 'places-panel' : 'feature-panel'}
      data-layer={selectedFeature.layer.key}
    >
      {places ? (
        <p data-note="listings">
          {text(language, 'layers.listings.incomplete')}
        </p>
      ) : null}
      <p data-label="name">
        <FeatureName
          name={selectedFeature.name}
          layerKey={selectedFeature.layer.key}
          language={language}
        />
      </p>
      <EnglishName
        language={language}
        original={publishedOriginal(
          selectedFeature.layer.key,
          selectedFeature.supplied,
        )}
        arabic={selectedFeature.supplied.name_ar}
      />
      {selectedFeature.layer.key === 'company_points' ? (
        <RegisterCompanyCard
          facts={{ registry, onOpen: onOpenChain }}
          payload={payload}
          featureId={selectedFeature.feature.feature_id}
          language={language}
        />
      ) : null}
      {use ? (
        <p data-label="permitted">
          <bdi lang={use.lang}>{use.value}</bdi>
        </p>
      ) : selectedFeature.layer.key === 'zoning' ? (
        <p data-label="unpublished">
          {text(language, 'layers.zoning.unpublished')}
        </p>
      ) : null}
      {selectedFeature.layer.key === 'rail_plan' &&
      selectedFeature.feature.geometry_kind === 'point' ? (
        <p data-label="station">{text(language, 'layers.station.planned')}</p>
      ) : null}
      {selectedFeature.feature.status_key === 'permitted_empty' ? (
        <p data-label="plot">
          {text(language, 'layers.plot.label')}
          <span data-caveat="plot">{text(language, 'layers.plot.caveat')}</span>
        </p>
      ) : null}
      {selectedFeature.feature.metric_key === 'parcel_area' &&
      selectedFeature.feature.fact_id ? (
        <FactChip
          variant="value"
          size="standard"
          factId={selectedFeature.feature.fact_id}
          registry={registry}
          language={language}
          onOpen={onOpenChain}
        />
      ) : null}
      <AddressNumbers
        language={language}
        address={
          selectedFeature.feature.address ??
          (selectedFeature.layer.key === 'address_points'
            ? payload.address_numbers
            : undefined)
        }
      />
      {selectedFeature.layer.key === 'land_prices' && (
        <div className="guide-price">
          <div className="guide-heading">
            <strong>{text(language, 'layers.guide.name')}</strong>
            {active && <GuideUse name={active} language={language} />}
          </div>
          <GuidePrices
            headline
            feature={selectedFeature.feature}
            language={language}
            registry={registry}
            onOpen={onOpenChain}
          />
          <p className="price-basis">
            {text(
              language,
              selectedFeature.feature.published_price_fact_id
                ? 'layers.guide.converted'
                : 'layers.price.perMetre',
            )}
          </p>
        </div>
      )}
      {sale ? (
        <p>
          {seriesName(sale.series!)}{' '}
          {saleType(sale.class_group!, selectedFeature)}{' '}
          {salePeriod(sales.period!, selectedFeature)}
        </p>
      ) : null}
      {sale ? <span>{text(language, 'layers.sales.price')} </span> : null}
      {permits?.month ? (
        <p data-part="permit-type">
          <FactChip
            variant="reference"
            kind="published_text"
            language={language}
            value={text(language, 'layers.permits.new')}
            {...saleReference(permits.month, selectedFeature)}
          />{' '}
          <FactChip
            variant="reference"
            kind="calendar_month"
            language={language}
            value={permits.month}
            {...saleReference(permits.month, selectedFeature)}
          />
        </p>
      ) : null}
      {selectedFeature.feature.fact_id &&
      selectedFeature.layer.key !== 'land_prices' &&
      selectedFeature.feature.metric_key !== 'parcel_area' &&
      !codeOnly ? (
        <FactChip
          variant="value"
          size="standard"
          factId={selectedFeature.feature.fact_id}
          registry={registry}
          language={language}
          onOpen={onOpenChain}
        />
      ) : null}
      {price?.status === 'ready' &&
        (price.binding.fact.unit === 'qar' ||
          price.binding.fact.unit === 'qar_per_m2') && (
          <p className="price-basis">
            {text(
              language,
              price.binding.fact.unit === 'qar'
                ? 'layers.price.perUnit'
                : 'layers.price.perMetre',
            )}
          </p>
        )}
      {sale ? (
        <p>
          {text(language, 'layers.sales.count')}{' '}
          <FactChip
            variant="value"
            size="standard"
            factId={sale.deal_count_fact_id!}
            registry={registry}
            language={language}
            onOpen={onOpenChain}
          />
        </p>
      ) : null}
      {credit ? (
        <p>
          <SourceCredit
            credit={splitSource(credit).credit}
            recordId={credit.sourceId}
            language={language}
          />
          <Pair
            label={text(language, 'drawer.retrieved')}
            language={language}
            kind="calendar_date"
            value={credit.retrievalDate}
            recordId={credit.sourceId}
          />
        </p>
      ) : null}
      {boundaryChain}
      {selectedFeature.feature.apportioned_from ? (
        <p
          data-part="apportion"
          data-method={selectedFeature.feature.method_id}
          data-geography={selectedFeature.feature.geography_code}
        >
          <EvidenceMark status="inferred" language={language} />
          <span>{text(language, 'layers.apportion.method')}</span>
          <FactChip
            variant="reference"
            factId={selectedFeature.chainFactId}
            onOpen={onOpenChain}
            language={language}
            kind="published_text"
            value={text(
              language,
              allocationMethod(selectedFeature.feature.metric_key),
            )}
            recordId="apportion-method"
          />
          <span>{text(language, 'layers.apportion.geography')}</span>
          <FactChip
            variant="reference"
            factId={selectedFeature.chainFactId}
            onOpen={onOpenChain}
            language={language}
            kind="published_text"
            value={text(
              language,
              permits ? 'drawer.municipalAreas' : 'drawer.districtAreas',
            )}
            recordId="apportion-geography"
          />
        </p>
      ) : null}
      <button
        type="button"
        data-action="source-chain"
        onClick={() => onOpenChain(selectedFeature.chainFactId)}
      >
        {text(language, 'layers.chain.action')}
      </button>
    </section>
  );
  return (
    <LayerPlate language={language} labels={draw.labelsDrawn}>
      {sales.series === 'property_sales' && (
        <p>{text(language, 'layers.sales.scope')}</p>
      )}
      {chains.map((layer) => {
        const openCredit = (id: string) => openLayer(id, layer.key);
        const line = (source: AttributionSource) => (
          <p
            key={`${layer.key}:${source.sourceId}`}
            data-credit={layer.key}
            data-source={source.sourceId}
            data-retrieved={source.retrievalDate}
            className="chain-pair"
          >
            {segmentWords(source.attribution) === source.datasetOrPage &&
            datasetName(language, source) !== source.datasetOrPage ? (
              <FactChip
                variant="reference"
                kind="published_text"
                language={language}
                value={datasetName(language, source)}
                recordId={source.sourceId}
              />
            ) : (
              <SegmentText segments={source.attribution} language={language} />
            )}
            <span data-credit-field="source-publisher">
              <SegmentText segments={source.publisher} language={language} />
            </span>
            <FactChip
              variant="reference"
              language={language}
              factId={layer.factBySource.get(source.sourceId)!}
              onOpen={openCredit}
              kind="calendar_date"
              value={source.retrievalDate}
              recordId={source.sourceId}
            />
            {source.sourceRelease ? (
              <FactChip
                variant="reference"
                factId={layer.factBySource.get(source.sourceId)!}
                onOpen={openCredit}
                language={language}
                kind={source.sourceRelease.referenceKind}
                value={source.sourceRelease.value}
                recordId={source.sourceRelease.recordId}
              />
            ) : null}
          </p>
        );
        return (
          <SourceLines
            key={layer.key}
            language={language}
            lines={distinctCredits(
              layer.sources.map((row) => ({ ...splitAttribution(row), row })),
              language,
              (source) => [
                layer.factBySource.get(source.sourceId),
                segmentWords(source.attribution),
                source.sourceRelease?.value,
              ],
            ).map((source) => ({
              publisher: source.credit.publisher,
              content: line(source.row),
            }))}
          />
        );
      })}
      {guide ? (
        <div aria-live="polite" aria-atomic="true">
          {answer}
        </div>
      ) : (
        answer
      )}
      <LineSamples samples={drawnSamples(draw)} language={language} />
      <p data-part="boundaries">{text(language, 'layers.boundaries.absent')}</p>
      {draw.listingsNote ? (
        <p data-note="listings">
          {text(language, 'layers.listings.incomplete')}
        </p>
      ) : null}
      {draw.night ? (
        <NightLegend
          language={language}
          night={draw.night}
          attribution={draw.nightAttribution}
          group={
            draw.layers.find((layer) => layer.key === 'night_lights')
              ?.classBreaks[0]
          }
          registry={registry}
          onOpenChain={onOpenChain}
        />
      ) : null}
      {groups.length ? (
        <div
          role="group"
          data-part="land-use"
          aria-label={text(language, 'layers.guide.use')}
        >
          {active === null && (
            <p data-commercial-missing="" role="status">
              {text(language, 'atlas.guide.absent')}
            </p>
          )}
          {groups.map((key) => (
            <button
              key={key}
              type="button"
              data-use={key}
              aria-pressed={key === active}
              onClick={() => chooseUse(key)}
              onKeyDown={onChoiceKey(() => chooseUse(key))}
            >
              <GuideUse name={key} language={language} />
            </button>
          ))}
        </div>
      ) : null}
      {((!mapHasGuideKey && landGroup?.breaks.length === 0) ||
        (groups.length > 0 &&
          !guide?.classBreaks.some((group) => !group.breaks.length) &&
          Array.isArray(payload.withheld) &&
          payload.withheld.some(
            (row) => row?.reason_key === 'no_class_for_use',
          ))) && <p>{text(language, 'layers.guide.onlyRanges')}</p>}
      {payload.layers.some((layer) => layer.key === 'property_prices') &&
        payload.withheld?.some(
          (row) => row.reason_key === 'district_outlines_disagree',
        ) && <p>{text(language, 'pick.district.salesMap')}</p>}
      {sales.series && sales.use && sales.period ? (
        <section data-part="property-sales">
          <SaleButtons
            label={text(language, 'layers.sales.series')}
            options={sales.seriesKeys}
            active={sales.series}
            render={seriesName}
            select={(series) => {
              if (series === sales.series) return;
              selectSale({ series });
            }}
          />
          <SaleButtons
            label={text(
              language,
              sales.monthly ? 'layers.sales.type' : 'layers.sales.use',
            )}
            render={saleType}
            options={sales.uses}
            active={sales.use}
            select={(use) => {
              if (use !== sales.use)
                selectSale({ series: sales.series, use, period: sales.period });
            }}
          />
          <SaleButtons
            label={text(
              language,
              sales.monthly ? 'layers.sales.month' : 'layers.sales.year',
            )}
            render={salePeriod}
            options={sales.periods}
            active={sales.period}
            select={(period) => {
              if (period !== sales.period)
                selectSale({ series: sales.series, use: sales.use, period });
            }}
          />
        </section>
      ) : null}
      {!mapHasGuideKey && landGroup ? (
        <section data-part="land-price-legend" data-group={active ?? undefined}>
          <p data-legend="guide">{text(language, 'layers.guide.name')}</p>
          <ClassLegend
            group={landGroup}
            hasRanges={shown.some(hasGuideRanges)}
            language={language}
            registry={registry}
            onOpenChain={onOpenChain}
            sayOneValue
          />
        </section>
      ) : null}
      {draw.visibleHero === 'zone_electricity_growth' ? (
        <section data-part="hero-legend">
          <p>{text(language, 'layers.hero.name')}</p>
          {draw.layers
            .find((layer) => layer.key === 'zone_electricity_growth')
            ?.classBreaks.map((group, index) => (
              <ClassLegend
                key={index}
                group={group}
                language={language}
                registry={registry}
                onOpenChain={onOpenChain}
                sayOneValue
              />
            ))}
          <ul>
            {Object.entries(NOT_RANKED_TEXT)
              .filter(([reason]) =>
                notRankedRows.some((row) => row.entry.reason_key === reason),
              )
              .map(([reason, key]) => (
                <li key={reason}>{text(language, key)}</li>
              ))}
          </ul>
        </section>
      ) : null}
      {zoneButtons.map(({ entry, name }) => (
        <button
          key={entry.feature_id}
          type="button"
          data-not-ranked={entry.feature_id}
          onClick={() => setSelected(entry.feature_id)}
          onKeyDown={onChoiceKey(() => setSelected(entry.feature_id))}
        >
          <SegmentText segments={name} language={language} />
          {entry.reason_key === 'no_single_price_here'
            ? null
            : text(
                language,
                permits
                  ? 'layers.permits.unpublished'
                  : 'layers.not_ranked.name',
              )}
        </button>
      ))}
      <FcFirmsChrome
        language={language}
        registry={registry}
        payload={payload}
        hero={draw.visibleHero}
        onOpenChain={onOpenChain}
      />
      {draw.layers.some(
        (layer) =>
          layer.key === 'rail_plan' &&
          layer.features.some(
            (feature) =>
              feature.geometry_kind === 'point' &&
              feature.status_key === 'planned',
          ),
      ) ? (
        <p data-legend="station">{text(language, 'layers.station.planned')}</p>
      ) : null}
      {buttons.map(({ layer, feature, name }) => (
        <button
          key={feature.feature_id}
          type="button"
          data-feature={feature.feature_id}
          aria-label={accessibleName(name)}
          onClick={() => setSelected(feature.feature_id)}
          onKeyDown={onChoiceKey(() => setSelected(feature.feature_id))}
        >
          <FeatureName name={name} layerKey={layer.key} language={language} />
        </button>
      ))}
      {pressOnly ? (
        <>
          <p data-part="press-hint">{text(language, 'layers.press.hint')}</p>
          <button
            type="button"
            data-action="press-centre"
            onClick={pressCentre}
            onKeyDown={onChoiceKey(pressCentre)}
          >
            {text(language, 'layers.press.centre')}
          </button>
        </>
      ) : null}
      {draw.fdiListed.length > 0 ? (
        <FdiBlock
          language={language}
          registry={registry}
          listed={draw.fdiListed}
          marks={draw.fdiMarks}
          features={
            draw.layers.find((layer) => layer.key === 'fdi_projects')
              ?.features ?? []
          }
          credits={draw.credits}
          countFacts={payload.count_facts ?? []}
          filterOptions={payload.filter_options}
          selectedId={selected}
          onOpenChain={onOpenChain}
        />
      ) : null}
      {payload.visitor_fact_id ? (
        <section data-part="visitor-counts">
          <p>{text(language, 'layers.visitor.title')}</p>
          <FactChip
            variant="compact"
            factId={payload.visitor_fact_id}
            registry={registry}
            language={language}
            onOpen={onOpenChain}
          />
        </section>
      ) : null}
      {payload.estimated_people_fact_id ? (
        <section data-part="estimated-people">
          <FactChip
            variant="compact"
            factId={payload.estimated_people_fact_id}
            registry={registry}
            language={language}
            onOpen={onOpenChain}
          />
        </section>
      ) : null}
      {chains.map((chain) => (
        <LayerChain
          key={chain.key}
          chain={chain}
          language={language}
          onOpenChain={(id) => openLayer(id, chain.key)}
        />
      ))}
      {payload.split_chip && draw.splitCategories ? (
        <section data-part="split-chip">
          <span data-split-source={payload.split_chip.source_id}>
            <SegmentText
              segments={
                payload.sources.find(
                  (row) => row.sourceId === payload.split_chip?.source_id,
                )?.publisher ?? []
              }
              language={language}
            />
          </span>
          <FactChip
            variant="reference"
            language={language}
            kind="calendar_year"
            value={payload.split_chip.year}
            recordId="split-year"
          />
          <ul>
            {draw.splitCategories.map((category, index) => (
              <li key={index}>
                <SegmentText segments={category} language={language} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </LayerPlate>
  );
}

export function SaleButtons<T extends string>({
  label,
  render,
  options,
  active,
  select,
}: {
  label: string;
  render: (key: T) => ReactElement | string;
  options: T[];
  active: T;
  select: (key: T) => void;
}) {
  return (
    <div role="group" aria-label={label}>
      <span>{label}</span>
      <div className="comparison-controls">
        {options.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={key === active}
            onClick={() => select(key)}
            onKeyDown={(event) => {
              if (event.key !== 'Enter' && event.key !== ' ') return;
              event.preventDefault();
              event.currentTarget.click();
            }}
          >
            {render(key)}
          </button>
        ))}
      </div>
    </div>
  );
}

function visibleChain(layer: DrawnLayer, language: Language) {
  let { lineages, sources } = layer;
  if (
    (layer.key === 'land_prices' || layer.key === 'property_prices') &&
    (layer.features.length ||
      (layer.key === 'land_prices' && layer.notRanked.length))
  ) {
    const facts = new Set(
      layer.features.map((f) => f.fact_id ?? layer.sourceChainFactId),
    );
    for (const feature of layer.features) {
      const companion =
        layer.key === 'land_prices'
          ? feature.published_price_fact_id
          : feature.deal_count_fact_id;
      if (companion) facts.add(companion);
    }
    if (layer.key === 'land_prices') {
      for (const zone of layer.notRanked) {
        const state = guideState(layer, zone);
        if (state?.reason_key === 'range_published')
          for (const slot of guideSlots(state)) facts.add(slot.id);
      }
    }
    lineages = lineages.filter(({ factId }) => facts.has(factId));
    const ids = new Set(lineages.flatMap(({ lineage }) => lineage.sourceIds));
    sources = sources.filter((source) => ids.has(source.sourceId));
  }
  const links = new Map<string, (typeof lineages)[number]>();
  const factBySource = new Map<string, string>();
  for (const link of lineages) {
    const { lineageId, sourceIds } = link.lineage;
    const key = JSON.stringify([lineageId, sourceIds]);
    // A legend or field can resolve before the feature sharing its lineage.
    const anchor = link.factId === layer.sourceChainFactId;
    if (links.has(key) && !anchor) continue;
    links.set(key, link);
    for (const id of sourceIds)
      if (anchor || !factBySource.has(id)) factBySource.set(id, link.factId);
  }
  const guideUse =
    layer.key === 'land_prices' && layer.classBreaks[0]?.group_key;
  return {
    key: layer.key,
    guideUse,
    sources,
    factBySource,
    links: choices(layer, [...links.values()], sources, language),
  };
}

/** A distinct name, or the publication(s) behind an unnamed entry. */
function choices(
  layer: DrawnLayer,
  links: DrawnLayer['lineages'],
  sources: AttributionSource[],
  language: Language,
) {
  const byId = new Map(
    sources.map((source) => [source.sourceId, datasetName(language, source)]),
  );
  const names = new Map<string, string>();
  if (links.length > 1)
    for (const feature of layer.features) {
      const original = publishedOriginal(layer.key, feature);
      if (original && feature.fact_id)
        names.set(
          feature.fact_id,
          segmentWords(
            pageName(language, original, feature.name_ar) ?? original,
          ),
        );
    }
  const unique = new Set<string>();
  return links.flatMap((link) => {
    const title = link.lineage.sourceIds
      .map((id) => byId.get(id))
      .reverse()
      .join(' · ');
    const label = names.get(link.factId) ?? title;
    if (unique.has(label)) return [];
    unique.add(label);
    return [{ ...link, label }];
  });
}

export function splitAttribution({
  sourceId,
  attribution,
  retrievalDate,
  publisher,
  datasetOrPage,
  licenceOrTerms,
  sourceRelease,
  year,
  categories,
  geographyCode,
  ...terms
}: AttributionSource) {
  return {
    sourceId,
    attribution,
    retrievalDate,
    datasetOrPage,
    licenceOrTerms,
    sourceRelease,
    year,
    categories,
    geographyCode,
    credit: {
      ...terms,
      publisher: segmentWords(publisher),
    },
  };
}

function LayerChain({
  chain,
  language,
  onOpenChain,
}: {
  chain: ReturnType<typeof visibleChain>;
  language: Language;
  onOpenChain: (factId: string) => void;
}) {
  const LINEAGE_STEP = 50;
  const [page, setPage] = useState<number | null>(null);
  const id = useId();
  const name = text(language, `layers.name.${chain.key}` as StringKey);
  const multiple = chain.links.length > 1;
  const open = multiple && page !== null;
  const action = open ? 'drawer.close' : 'layers.chain.action';
  const last = Math.ceil(chain.links.length / LINEAGE_STEP) - 1;
  const current = Math.min(page ?? 0, last);
  const start = current * LINEAGE_STEP;
  const links = open ? chain.links.slice(start, start + LINEAGE_STEP) : null;
  return (
    <section data-part="layer-chain">
      <button
        type="button"
        className="drawer-close"
        data-action="source-chain"
        data-scope="layer"
        data-layer={chain.key}
        aria-expanded={multiple ? open : undefined}
        aria-controls={multiple ? id : undefined}
        onClick={() =>
          multiple
            ? setPage(open ? null : 0)
            : onOpenChain(chain.links[0]!.factId)
        }
      >
        {text(language, action)} · {name}
      </button>
      <div id={id} hidden={multiple && !open}>
        {chain.guideUse && (
          <span data-guide-use={chain.guideUse}>
            {guideUseLabel(chain.guideUse, language) ??
              text(language, 'layers.guide.use')}
          </span>
        )}
        <ol className="thread">
          {distinctCredits(chain.sources.map(splitAttribution), language).map(
            (source) => (
              <li key={source.sourceId} data-part="source">
                <SourceCredit
                  credit={source.credit}
                  recordId={source.sourceId}
                  language={language}
                />
                <Pair
                  label={text(language, 'drawer.retrieved')}
                  value={source.retrievalDate}
                  kind="calendar_date"
                  recordId={source.sourceId}
                  language={language}
                />
              </li>
            ),
          )}
        </ol>
        {open && last > 0 && (
          <div className="comparison-controls" role="group" aria-label={name}>
            <button
              type="button"
              aria-disabled={current === 0}
              onClick={current > 0 ? () => setPage(current - 1) : undefined}
            >
              {text(language, 'guided.back')}
            </button>
            <button
              type="button"
              aria-disabled={current === last}
              onClick={current < last ? () => setPage(current + 1) : undefined}
            >
              {text(language, 'guided.next')}
            </button>
          </div>
        )}
        {links &&
          links.map(({ factId, lineage, label }) => (
            <button
              key={factId}
              type="button"
              data-scope="lineage"
              className="drawer-close"
              onClick={() => onOpenChain(factId)}
            >
              <FactChip
                variant="reference"
                kind="published_text"
                language={language}
                value={label}
                recordId={lineage.lineageId}
              />
            </button>
          ))}
      </div>
    </section>
  );
}

type PlateChild =
  ReactElement | null | false | undefined | readonly PlateChild[];

export function LayerPlate({
  language,
  labels,
  children,
}: {
  language: Language;
  labels?: boolean;
  children: PlateChild;
}) {
  return (
    <div
      className="layer-plate"
      data-part="public-layers"
      lang={language}
      dir={direction(language)}
      data-labels={
        labels === undefined ? undefined : labels ? 'shown' : 'hidden'
      }
    >
      {children}
    </div>
  );
}

type ShownName = { segments: readonly TextSegment[] } | { words: string };
/** A published name, the mark of a row that sent only its record code, or none. */
type RowName = ShownName | 'record_code' | null;

function isNamed(name: RowName): name is ShownName {
  return name !== null && name !== 'record_code';
}

/**
 * The name a feature publishes. Where a row has none the server sends its
 * record identifier: that is no name, in any layer, and is neither shown nor
 * read out. A published name that holds a digit is still a name.
 */
function publishedName(
  layerKey: string,
  feature: LayerFeature,
  language: Language,
): RowName {
  if (feature.apportioned_from)
    return { words: text(language, 'draw.summary.polygon') };
  const sent: ShownName[] = [];
  if (feature.words?.name) sent.push({ words: feature.words.name });
  if (feature.name_segments && feature.name_segments.length > 0)
    sent.push({ segments: feature.name_segments });
  if (feature.words?.company && feature.words.company.trim() !== '')
    sent.push({ words: feature.words.company });
  const code = recordCode(layerKey, feature.feature_id);
  const real = sent.find(
    (name) =>
      ('words' in name ? name.words : segmentWords(name.segments)) !== code,
  );
  return real ?? (sent.length > 0 ? 'record_code' : null);
}

/** Words need their own accessible name; segments are read as they stand. */
function accessibleName(name: RowName): string | undefined {
  return isNamed(name) && 'words' in name ? name.words : undefined;
}

/** A row without a name of its own is headed by the name of its layer. */
function FeatureName({
  name,
  layerKey,
  language,
}: {
  name: RowName;
  layerKey: string;
  language: Language;
}) {
  if (name === null)
    return <bdi>{text(language, 'layers.feature.unnamed')}</bdi>;
  if (name === 'record_code')
    return <bdi>{text(language, `layers.name.${layerKey}` as StringKey)}</bdi>;
  if ('words' in name) return <bdi>{name.words}</bdi>;
  return <SegmentText segments={name.segments} language={language} />;
}

function NightLegend({
  language,
  night,
  attribution,
  group,
  registry,
  onOpenChain,
}: {
  language: Language;
  night: NonNullable<LayerPayload['night']>;
  attribution: LayerPayload['sources'][number]['attribution'];
  group: ClassBreakGroup | undefined;
  registry: FactRegistry;
  onOpenChain: (id: string) => void;
}) {
  const classKey = NIGHT_CLASS[night.class_id as keyof typeof NIGHT_CLASS];
  const large = useLargeMap();
  const directionKey =
    NIGHT_DIRECTION[night.direction as keyof typeof NIGHT_DIRECTION];
  const token = rampToken(night.class_id) ?? '';
  return (
    <div data-part="night-legend">
      <span data-legend="unit">
        {text(language, 'unit.radiance_nw_cm2_sr')}
      </span>
      <FactChip
        variant="reference"
        language={language}
        kind="calendar_month"
        value={night.month}
        recordId={night.month}
        {...periodBinding(
          registry,
          group?.breaks[0]?.fact_id,
          night.month,
          onOpenChain,
        )}
      />
      {directionKey ? (
        <span data-legend="direction">{text(language, directionKey)}</span>
      ) : null}
      {classKey && group?.breaks.length !== 1 ? (
        <>
          {large && directionKey && (language === 'ar' ? '، ' : ', ')}
          <span data-legend="class" data-ramp={token}>
            {text(language, classKey)}
          </span>
        </>
      ) : null}
      <p data-caveat={night.caveat_key}>
        {text(language, 'layers.night.caveat')}
      </p>
      <p data-note="night-blank">{text(language, 'layers.night.blank')}</p>
      {group ? (
        <ClassLegend
          group={group}
          language={language}
          registry={registry}
          onOpenChain={onOpenChain}
          sayOneValue
        />
      ) : null}
      <p data-credit="night_lights">
        <SegmentText segments={attribution} language={language} />
      </p>
    </div>
  );
}

function AddressNumbers({
  language,
  address,
}: {
  language: Language;
  address: { zone: string; street: string; building: string } | undefined;
}) {
  if (!address) return null;
  return (
    <section data-part="address-panel">
      {ADDRESS_FIELDS.map(([field, label]) => (
        <p key={field}>
          <span data-address-label={field}>{text(language, label)}</span>{' '}
          <FactChip
            variant="reference"
            language={language}
            kind="published_text"
            value={address[field]}
            recordId={`address-${field}`}
          />
        </p>
      ))}
    </section>
  );
}

/** A tap on an establishment point opens that register company's card. */
function RegisterCompanyCard({
  facts,
  payload,
  featureId,
  language,
}: {
  facts: SegmentFacts;
  payload: LayerPayload;
  featureId: string;
  language: Language;
}): ReactElement | null {
  const card = payload.company_cards?.find(
    (row) => row.feature_id === featureId,
  );
  if (!card) return null;
  return (
    <CompanyCard
      facts={facts}
      row={card}
      language={language}
      employeeCount={card.employee_count}
    />
  );
}
