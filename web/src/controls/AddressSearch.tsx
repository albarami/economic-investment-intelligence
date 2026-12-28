import {
  createContext,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
  type ReactElement,
  type Dispatch,
  type SetStateAction,
} from 'react';
import { postAddressSearch } from '../api/address-search.mjs';
import { onGlobe } from '../api/areas';
import { Glyph } from '../atlas/Identity';
import { FactChip } from '../facts/FactChip';
import { text, type Language } from '../i18n';
import type { MapLngLat } from '../stage/map-boot';
import { createPlaceSearch } from './place-search.mjs';

export interface AddressCamera {
  flyTo(point: MapLngLat): void;
}
export const AddressCameraContext = createContext<AddressCamera | null>(null);
type AddressHit = { label: string; point: MapLngLat };
type SearchProps = {
  language: Language;
  children: ReactElement;
  /** A pressed question may leave its reviewed sentence beside the search. */
  question?: {
    /** A chosen question retires pending results even if the field stays. */
    revision: number;
    clear: () => void;
    reply?: ReactElement;
  };
  local?: (query: string, clear: () => void) => ReactElement | null;
  /** Coverage of the local lists for the submitted text, including a hit. */
  notices?: ReactElement[];
  /**
   * The page's own place list, asked for a text that `local` did not find and
   * before the address search. It resolves to what it offers, or to null; it
   * never rejects.
   */
  listed?: (query: string) => Promise<ReactElement | null>;
};

/** Validate the whole BE-136 response before offering any camera target. */
function usableHits(value: unknown): value is AddressHit[] {
  return (
    Array.isArray(value) &&
    value.length > 0 &&
    value.length <= 5 &&
    value.every(
      (hit) =>
        typeof hit?.label === 'string' &&
        /\S/u.test(hit.label) &&
        onGlobe([hit.point?.longitude, hit.point?.latitude]),
    )
  );
}

export function AddressSearch(props: SearchProps) {
  const camera = useContext(AddressCameraContext);
  const [revision, reset] = useState(0);
  // The words outlive a language change. Requests and place results do not.
  const draft = useState('');
  if (props.local)
    return (
      <div
        className="address-search"
        onKeyDown={(event) => {
          if (event.key === 'Escape') {
            event.preventDefault();
            draft[1]('');
            reset((n) => n + 1);
          }
        }}
      >
        <AddressForm
          {...props}
          key={`${props.language}:${revision}:${props.question?.revision}`}
          camera={camera}
          refocus={revision > 0}
          draft={draft}
        />
      </div>
    );
  return camera ? (
    <LiveSearch key={props.language} camera={camera} {...props} />
  ) : (
    props.children
  );
}

function LiveSearch(props: SearchProps & { camera: AddressCamera }) {
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const panel = toggle.current?.closest('details');
    function onToggle() {
      if (!panel?.open) setOpen(false);
    }
    panel?.addEventListener('toggle', onToggle);
    return () => panel?.removeEventListener('toggle', onToggle);
  }, []);
  return (
    <div
      className="address-search"
      onKeyDown={(event) => {
        if (open && event.key === 'Escape') {
          event.preventDefault();
          event.stopPropagation();
          setOpen(false);
          toggle.current?.focus();
        }
      }}
    >
      <button
        type="button"
        ref={toggle}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {text(props.language, open ? 'drawer.close' : 'draw.liveAddress')}
      </button>
      {open ? <AddressForm {...props} /> : null}
    </div>
  );
}

/** Closing unmounts this form. A late reply cannot populate a reopened one. */
function AddressForm({
  language,
  camera,
  children,
  local,
  notices,
  listed,
  refocus,
  draft,
  question,
}: SearchProps & {
  camera: AddressCamera | null;
  refocus?: boolean;
  draft?: [string, Dispatch<SetStateAction<string>>];
}) {
  const id = useId();
  const scopeId = local && !camera ? `${id}-scope` : undefined;
  const field = useRef<HTMLInputElement>(null);
  /** The asking of the place list. Another text, or this form going, leaves it. */
  const asked = useRef(0);
  useEffect(
    () => () => {
      asked.current += 1;
    },
    [],
  );
  const live = useState('');
  const [query, setQuery] = draft ?? live;
  const [outcome, setOutcome] = useState<
    | 'idle'
    | 'searchingList'
    | 'searchingAddress'
    | 'offerPlace'
    | 'offerAddress'
    | 'gazetteer_only'
    | AddressHit[]
    | ReactElement
  >('idle');

  /** The opening keeps its field after a miss, and the next try starts there. */
  function miss(
    result: 'offerPlace' | 'offerAddress' | 'gazetteer_only' = 'gazetteer_only',
  ) {
    setOutcome(result);
    if (local) field.current?.focus();
  }

  const busy = outcome === 'searchingList' || outcome === 'searchingAddress';
  const offerPlace =
    /[?؟]/u.test(query) || query.trim().split(/\s+/u).length > 4;

  function find() {
    if (!local) return searchAddress();
    question?.clear();
    const matches = local(query, () => {
      setQuery('');
      setOutcome('idle');
    });
    if (matches) {
      setOutcome(matches);
      return;
    }
    if (offerPlace) return miss('offerPlace');
    return searchList();
  }

  async function searchList() {
    if (!listed) return miss();
    const token = ++asked.current;
    setOutcome('searchingList');
    const places = await listed(query);
    if (token !== asked.current) return;
    if (places) setOutcome(places);
    // An explicit hand-off authorises the list alone.
    else miss(offerPlace ? 'gazetteer_only' : 'offerAddress');
  }

  async function searchAddress() {
    setOutcome('searchingAddress');
    const token = ++asked.current;
    const search = createPlaceSearch(postAddressSearch);
    try {
      await search.search(query, language);
      if (token !== asked.current) return;
      const hits = search.results;
      if (usableHits(hits)) setOutcome(hits);
      else miss();
    } catch {
      if (token === asked.current) miss();
    } finally {
      search.close();
    }
  }

  const form = (
    <form
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        void find();
      }}
    >
      <label
        className={local && query ? 'visually-hidden' : undefined}
        htmlFor={id}
      >
        {local && <Glyph name="search" />}
        {text(language, local ? 'opening.search' : 'draw.liveAddress')}
      </label>
      {scopeId && (
        <span id={scopeId} className="search-hint" data-filled={!!query}>
          {text(language, 'atlas.scope')}
        </span>
      )}
      <input
        ref={field}
        id={id}
        aria-describedby={scopeId}
        type="search"
        dir="auto"
        autoComplete="off"
        autoFocus={!local || refocus}
        spellCheck={false}
        maxLength={200}
        value={query}
        readOnly={busy}
        onChange={(event) => {
          asked.current += 1;
          question?.clear();
          setQuery(event.target.value);
          setOutcome('idle');
        }}
      />
      <button type="submit" disabled={!query.trim() || busy}>
        {local ? (
          <>
            <span className="visually-hidden">
              {text(language, 'draw.find')}
            </span>
            <Glyph name="arrow" />
          </>
        ) : (
          text(language, 'draw.find')
        )}
      </button>
      {busy && (
        <p data-searching="" aria-live="polite">
          {text(
            language,
            outcome === 'searchingList'
              ? 'atlas.searching'
              : 'atlas.addressSearching',
          )}
        </p>
      )}
      {question?.reply}
      {outcome === 'offerPlace' && (
        <button
          type="button"
          className="place-instead"
          onClick={() => void searchList()}
        >
          {text(language, 'opening.placeInstead')}
        </button>
      )}
      {camera && outcome === 'offerAddress' && (
        <button
          type="button"
          className="place-instead"
          onClick={() => void searchAddress()}
        >
          {text(language, 'draw.liveAddress')}
        </button>
      )}
      {typeof outcome !== 'string' && !Array.isArray(outcome) ? outcome : null}
      {Array.isArray(outcome) ? (
        <div className="picker-results">
          {outcome.map((hit, index) => (
            <button
              key={index}
              type="button"
              onClick={() => camera?.flyTo(hit.point)}
            >
              <FactChip
                variant="reference"
                kind="published_text"
                language={language}
                value={hit.label}
                recordId="address-search"
              />
            </button>
          ))}
        </div>
      ) : null}
    </form>
  );
  const missed =
    outcome === 'gazetteer_only' ||
    outcome === 'offerPlace' ||
    outcome === 'offerAddress';
  return (
    <>
      {missed && !local ? null : form}
      {missed ? <p role="status">{text(language, 'draw.noMatch')}</p> : null}
      {missed ? children : null}
      {outcome !== 'idle' && notices}
    </>
  );
}
