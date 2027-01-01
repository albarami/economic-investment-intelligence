import type { OpeningView } from '../stage/layers/opening';
/**
 * Stage, Brief and the source-chain drawer. No fixture is mounted here.
 */
import {
  useEffect,
  useId,
  useRef,
  useState,
  type ReactElement,
  type RefObject,
} from 'react';

import { Brief } from '../brief/Brief';
import type { AnswerDraft } from '../brief/catalogue';
import type { FetchLike } from '../api/areas';
import type { StoryRings } from '../api/public-opening';
import { createSameOriginFetch } from '../api/areas';
import type { Presented } from '../controls/present';
import { AreaOutline } from '../controls/AreaOutline';
import { AreaSummary } from '../controls/AreaSummary';
import {
  AddressCameraContext,
  type AddressCamera,
} from '../controls/AddressSearch';
import { DrawTools } from '../controls/DrawTools';
import {
  SourceChainDrawer,
  type PanelDetails,
} from '../facts/SourceChainDrawer';
import type { FactRegistry } from '../facts/registry';
import { direction, text, type Language } from '../i18n';
import {
  adoptAreaClient,
  registerLayers,
  registerPageRelease,
  releaseOwnedClient,
} from '../state/area-actions';
import { useArea } from '../state/store';
import { Stage, type MapStarter } from '../stage/Stage';
import { guideLimits, type LayerPayload } from '../stage/layers/payload';
import type { AnswerRoom, MapSubject } from '../journeys/answer/contract';

/** Laptop and wall, by the very condition of the drawer's rule in answer.css. */
const BESIDE_QUERY = '(min-width: 1200px)';

/** Whether the query holds; false with no window, or one that cannot be read. */
function useMedia(query: string): boolean {
  const [holds, setHolds] = useState(
    () =>
      typeof window !== 'undefined' &&
      window.matchMedia?.(query).matches === true,
  );
  useEffect(() => {
    const list = window.matchMedia?.(query);
    if (!list) return;
    const onChange = () => setHolds(list.matches);
    list.addEventListener('change', onChange);
    return () => list.removeEventListener('change', onChange);
  }, [query]);
  return holds;
}

// Use the exact fact that opened the drawer, including either end of a
// guide range. The first district or the first source may belong to another row.
function panelDetails(
  payload: LayerPayload | null,
  id: string,
  layer?: string,
): PanelDetails {
  if (layer) {
    const drawn = payload?.layers.find((item) => item.key === layer);
    return {
      primary: drawn?.features.find((f) => f.fact_id === id)?.source_id,
    };
  }
  for (const item of payload?.layers ?? []) {
    if (item.key !== 'land_prices' && item.key !== 'property_prices') continue;
    const row = item.features.find(
      (f) =>
        f.fact_id === id ||
        f.published_price_fact_id === id ||
        f.deal_count_fact_id === id,
    );
    if (row)
      return {
        district: {
          name: row.name_segments,
          arabic: row.name_ar,
          use: row.class_group,
          series: row.series,
        },
        guide:
          row.published_price_fact_id && row.price_divisor
            ? {
                publishedId: row.published_price_fact_id,
                divisor: row.price_divisor,
              }
            : undefined,
      };
    for (const zone of item.not_ranked ?? []) {
      for (const state of zone.use_states ?? []) {
        if (state.reason_key !== 'range_published') continue;
        for (const bound of guideLimits(state)) {
          if (id !== bound.id && id !== bound.published) continue;
          return {
            district: {
              name: zone.name_segments,
              arabic: zone.name_ar,
              use: state.use_category,
            },
            guide:
              bound.published && state.price_basis === 'per_ft2'
                ? { publishedId: bound.published, divisor: state.price_divisor }
                : undefined,
          };
        }
      }
    }
  }
  return {};
}

export function AnswerShell({
  language,
  theme,
  extractUrl,
  registry = null,
  draft = null,
  receiptHref,
  paused = false,
  mapStarter,
  sourceLayers = null,
  sourceRelease = null,
  releaseChanged = false,
  areaClient = null,
  renderBrief,
  quiet = false,
  opening,
  rings = null,
  turn = null,
  room = null,
  subject = null,
  onPickSubject,
}: {
  language: Language;
  theme: 'dark' | 'light';
  extractUrl: string | null;
  registry?: FactRegistry | null;
  draft?: AnswerDraft | null;
  receiptHref?: string;
  paused?: boolean;
  mapStarter?: MapStarter;
  /** Layers the Stage already holds. Null when this base has none. */
  sourceLayers?: LayerPayload | null;
  /** The release of those layers, for the area state. Null names none. */
  sourceRelease?: string | null;
  /** A release switch withdrew answers, including their open sources. */
  releaseChanged?: boolean;
  /** Stand-in for a shell test. Production leaves this unset. */
  areaClient?: FetchLike | null;
  renderBrief?: (
    open: (factId: string, from?: FactRegistry) => void,
    resetSheet: () => void,
    inert?: boolean,
    /** The control that stays live beside the open drawer, on laptop and wall. */
    beside?: RefObject<HTMLButtonElement | null>,
  ) => ReactElement;
  quiet?: boolean;
  opening?: OpeningView;
  /** A story's accepted rings directive with its resolved wider outline. */
  rings?: StoryRings | null;
  /** The turn of the answer page; a source of another turn closes. */
  turn?: number | null;
  /** The room of that turn: beside the map, or the page for itself. */
  room?: AnswerRoom | null;
  subject?: MapSubject | null;
  onPickSubject?: (id: string) => void;
}) {
  const area = useArea();
  const [addressCamera, setAddressCamera] = useState<AddressCamera | null>(
    null,
  );
  const [opener, setOpener] = useState<HTMLElement | null>(null);
  const returnFocus = useRef(false);
  // The open fact and the registry it came from: a chip of a read with its
  // own chain (the building heights) opens that chain, never the shell's.
  const [openChain, setOpenChain] = useState<{
    id: string;
    registry: FactRegistry | null;
    page: FactRegistry | null;
    details: PanelDetails;
    layer?: string;
    turn: number | null;
  } | null>(null);
  // Discard the previous drawer before commit, without remounting the map.
  if (releaseChanged && openChain && openChain.page !== registry)
    setOpenChain(null);
  // A source belongs to its turn and leaves in the same step.
  if (openChain && openChain.turn !== turn) setOpenChain(null);
  const openId = openChain?.id ?? null;
  const [expanded, setExpanded] = useState(false);
  const sheetControl = useRef<HTMLButtonElement>(null);
  const controlFocused = useRef(false);
  const briefId = useId();
  const sheetQuery = renderBrief ? '(max-width: 1199px)' : '(max-width: 767px)';
  // Laptop and wall: on the mounted page one control stays live beside the
  // open drawer. No window, or one that cannot be read, keeps the modal sheet.
  const wide = useMedia(BESIDE_QUERY);
  const besideRef = useRef<HTMLButtonElement>(null);
  const beside = renderBrief && wide ? besideRef : undefined;

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = direction(language);
    document.documentElement.dataset.theme = theme;
  }, [language, theme]);

  useEffect(() => {
    const sheet = window.matchMedia?.(sheetQuery);
    if (!sheet) return;
    const onResize = () => {
      // The sheet control disappears on larger screens. Keep focus on the answer.
      if (
        !sheet.matches &&
        (document.activeElement === sheetControl.current ||
          controlFocused.current)
      ) {
        controlFocused.current = false;
        document.getElementById(briefId)?.focus();
      }
    };
    sheet.addEventListener('change', onResize);
    return () => sheet.removeEventListener('change', onResize);
  }, [briefId, sheetQuery]);

  useEffect(() => {
    const adopted = adoptAreaClient(areaClient ?? createSameOriginFetch());
    return () => {
      if (adopted) releaseOwnedClient();
    };
  }, [areaClient]);

  useEffect(() => {
    if (!sourceLayers) return;
    registerLayers(sourceLayers, sourceRelease);
    return () => registerLayers(null);
  }, [sourceLayers, sourceRelease]);

  const pageRelease = opening?.release ?? null;
  useEffect(() => {
    registerPageRelease(pageRelease);
  }, [pageRelease]);

  const displayed = shownLayers(
    area.presented,
    area.filtered,
    sourceLayers,
    releaseChanged,
  );

  function open(factId: string, from?: FactRegistry, layer?: string) {
    setOpener(
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null,
    );
    setOpenChain({
      id: factId,
      registry: from ?? registry,
      page: registry,
      details: panelDetails(displayed, factId, layer),
      layer,
      turn,
    });
  }

  function resetSheet() {
    setOpenChain(null);
    setExpanded(false);
    const column = document.getElementById(briefId);
    if (column) column.scrollTop = 0;
  }

  function close() {
    returnFocus.current = true;
    setOpenChain(null);
  }

  useEffect(() => {
    if (openId !== null || !returnFocus.current) return;
    returnFocus.current = false;
    opener?.focus();
  }, [openId, opener]);

  return (
    <div
      className="shell"
      data-sheet-expanded={expanded}
      data-answer-room={room ?? undefined}
      data-theme={theme}
      lang={language}
      dir={direction(language)}
    >
      <div
        className="stage-column"
        inert={openId !== null || room === 'sheet' ? true : undefined}
      >
        <Stage
          language={language}
          theme={theme}
          extractUrl={extractUrl}
          paused={paused}
          directive={draft?.directive ?? rings?.directive ?? null}
          contextRing={draft?.directive ? null : (rings?.outline ?? null)}
          mapStarter={mapStarter}
          onAddressCamera={setAddressCamera}
          inert={openId !== null}
          layerPayload={displayed}
          registry={registry}
          onOpenChain={open}
          canvas={
            <AreaOutline
              key={opening ? 'choose' : 'draw'}
              language={language}
              choosing={!!opening}
              clearFound={opening?.selected ? opening.select : undefined}
            />
          }
          quiet={quiet}
          opening={opening}
          subject={subject}
          onPickSubject={onPickSubject}
          compactControls={Boolean(renderBrief)}
        />
        {!renderBrief ? <DrawTools language={language} /> : null}
        {renderBrief && !quiet ? (
          <details
            className="drawing-disclosure"
            dir={direction(language)}
            onClick={(event) => {
              if (
                event.target instanceof Element &&
                event.target.closest(
                  '[data-tool],[data-part="preset"],[data-part="use-area"],[data-part="cancel-area"]',
                )
              )
                event.currentTarget.open = false;
            }}
          >
            <summary title={text(language, 'draw.tools')}>
              <span>{text(language, 'draw.tools')}</span>
            </summary>
            <DrawTools language={language} />
          </details>
        ) : null}
      </div>
      <div
        className="answer-sheet"
        data-expanded={expanded}
        inert={openId !== null}
        onKeyDown={(event) => {
          if (event.key !== 'Escape' || !expanded || openId !== null) return;
          if (window.matchMedia && !window.matchMedia(sheetQuery).matches)
            return;
          event.preventDefault();
          setExpanded(false);
          sheetControl.current?.focus();
        }}
      >
        {!opening && (
          <button
            ref={sheetControl}
            type="button"
            className="sheet-toggle"
            aria-expanded={expanded}
            aria-controls={briefId}
            onFocus={() => {
              controlFocused.current = true;
            }}
            onBlur={() => {
              // CSS can hide and blur the control before the media event. Retain
              // that handoff until onResize; ordinary focus moves clear it.
              if (!window.matchMedia || window.matchMedia(sheetQuery).matches) {
                controlFocused.current = false;
              }
            }}
            onClick={() => setExpanded((value) => !value)}
          >
            {text(language, expanded ? 'sheet.collapse' : 'sheet.expand')}
          </button>
        )}
        <div
          className="brief-column"
          id={renderBrief ? briefId : undefined}
          tabIndex={renderBrief ? -1 : undefined}
        >
          {renderBrief ? (
            <AddressCameraContext.Provider value={addressCamera}>
              {renderBrief(open, resetSheet, openId !== null, beside)}
            </AddressCameraContext.Provider>
          ) : (
            <Brief
              id={briefId}
              language={language}
              registry={registry}
              draft={draft}
              onOpen={open}
              inert={openId !== null}
            />
          )}
          {!quiet ? <AreaSummary language={language} /> : null}
        </div>
      </div>
      {openChain?.registry ? (
        <SourceChainDrawer
          factId={openChain.id}
          registry={openChain.registry}
          {...openChain.details}
          layer={openChain.layer}
          language={language}
          receiptHref={receiptHref}
          outside={beside}
          onClose={close}
        />
      ) : null}
    </div>
  );
}

function shownLayers(
  presented: Presented | null,
  filtered: LayerPayload | null,
  sourceLayers: LayerPayload | null,
  releaseChanged: boolean,
): LayerPayload | null {
  // After a release switch the previous filter survives until the source
  // effect cleans up.
  if (releaseChanged && !sourceLayers) return null;
  if (presented?.showLayers) return filtered;
  return sourceLayers;
}
