import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
  type ReactElement,
} from 'react';
import { NameOptions, useNameOptions, type NameList } from './NameOptions';
import { postStructuredAddress } from '../api/address-search.mjs';
import { onGlobe } from '../api/areas';
import { Glyph } from '../atlas/Identity';
import { FactChip } from '../facts/FactChip';
import { formatFactValue } from '../facts/formatters';
import { ViewCredit } from '../facts/ViewCredit';
import type { SourceRow } from '../facts/types';
import { isRecord } from '../guards';
import { text, type Language, type StringKey } from '../i18n';
import type { MapLngLat } from '../stage/map-boot';
import {
  AddressFields,
  addressTriple,
  type AddressTriple,
} from './AddressFields';

export interface AddressCamera {
  flyTo(point: MapLngLat): void;
}
export const AddressCameraContext = createContext<AddressCamera | null>(null);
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
  local?:
    | ((query: string, clear: () => void) => ReactElement | null)
    | {
        matches: (query: string, submitted: boolean) => NameList | null;
        stopPreview?: () => void;
      };
  /** Coverage of the local lists for the submitted text, including a hit. */
  notices?: ReactElement[];
  /**
   * The page's own place list, asked for a text that `local` did not find.
   * It resolves to what it offers, or to null. It never rejects.
   */
  listed?: (query: string) => Promise<ReactElement | NameList | null>;
};

/** One building of the offline address list, with the credit of its source. */
interface AddressRow {
  key: string;
  numbers: string;
  point: MapLngLat;
  source: SourceRow;
}
type AddressOutcome =
  | { kind: 'note'; note: StringKey }
  | {
      kind: 'address';
      rows: readonly AddressRow[];
      ambiguous: boolean;
      truncated: boolean;
    };

function word(value: unknown): value is string {
  return typeof value === 'string' && value.trim() !== '';
}

function creditDate(value: unknown): value is string {
  return (
    word(value) && formatFactValue(value, 'calendar_date', 'en', 'reference').ok
  );
}

function addressSource(item: Record<string, unknown>): SourceRow | null {
  if (
    item.source_id !== 'gis_address' ||
    item.licence_basis !== 'owner_decision' ||
    !word(item.publisher) ||
    !word(item.source_url) ||
    !word(item.licence_id) ||
    !word(item.terms_words) ||
    !(item.terms_read_on === 'pending' || creditDate(item.terms_read_on)) ||
    !creditDate(item.retrieved_on) ||
    !word(item.source_sha256) ||
    !/^[a-f0-9]{64}$/.test(item.source_sha256)
  )
    return null;
  return {
    sourceId: item.source_id,
    kind: 'public_dataset',
    inputClass: 'public',
    publisher: item.publisher,
    datasetOrPage: item.source_url,
    licenceOrTerms: item.licence_id,
    licenceBasis: item.licence_basis,
    termsWords: item.terms_words,
    termsReadOn: item.terms_read_on,
    retrievalDate: item.retrieved_on,
    sha256: item.source_sha256,
  };
}

/** Accept a JSON coordinate or the server's decimal text, never coerce a blank to zero. */
function coordinate(value: unknown) {
  if (typeof value === 'number') return value;
  return typeof value === 'string' && /^-?\d+(?:\.\d+)?$/.test(value)
    ? Number(value)
    : NaN;
}

/** Check the whole answer, including the shared credit, before offering one building. */
function readAddressRows(
  value: unknown,
  triple: AddressTriple,
): AddressRow[] | null {
  if (!Array.isArray(value) || value.length > 5) return null;
  const rows: AddressRow[] = [];
  for (const item of value) {
    if (!isRecord(item)) return null;
    const point = {
      longitude: coordinate(item.lon),
      latitude: coordinate(item.lat),
    };
    const numbers = [
      item.zone_number,
      item.street_number,
      item.building_number,
    ];
    const source = addressSource(item);
    if (
      !word(item.feature_key) ||
      rows.some((row) => row.key === item.feature_key) ||
      !numbers.every((part, i) => part === triple[i]) ||
      !onGlobe([point.longitude, point.latitude]) ||
      !source ||
      (rows[0] && JSON.stringify(rows[0].source) !== JSON.stringify(source))
    )
      return null;
    rows.push({
      key: item.feature_key,
      numbers: numbers.join(' '),
      point,
      source,
    });
  }
  return rows;
}

const failed = { kind: 'note', note: 'field.failed' } as const;

function readAddress(value: unknown, triple: AddressTriple): AddressOutcome {
  if (
    !isRecord(value) ||
    value.method_version !== 'structured-address-v1' ||
    value.release_table !== 'pub_address_point' ||
    typeof value.truncated !== 'boolean'
  )
    return failed;
  const rows = readAddressRows(value.candidates, triple);
  if (!rows) return failed;
  if (!rows.length && !value.truncated) {
    if (value.status === 'not-found')
      return { kind: 'note', note: 'field.address.none' };
    if (value.status === 'missing-source')
      return { kind: 'note', note: 'field.address.unavailable' };
  }
  const ambiguous = value.status === 'ambiguous';
  if (
    ambiguous
      ? rows.length < 2
      : value.status !== 'found' || rows.length !== 1 || value.truncated
  )
    return failed;
  return { kind: 'address', rows, ambiguous, truncated: value.truncated };
}

type NameOutcome =
  | 'idle'
  | 'typing'
  | 'drawn'
  | 'searchingList'
  | 'offerPlace'
  | 'gazetteer_only'
  | ReactElement
  | NameList;
type AddressState = AddressOutcome | 'searchingAddress' | null;
type PanelProps = SearchProps & {
  camera: AddressCamera | null;
  query: string;
  setQuery: (value: string) => void;
};

export function AddressSearch(props: SearchProps) {
  const camera = useContext(AddressCameraContext);
  // Only the name draft outlives a language or topic change.
  const [query, setQuery] = useState('');
  if (!props.local && !camera) return props.children;
  return (
    <SearchPanel
      {...props}
      key={`${props.language}:${props.question?.revision}`}
      camera={camera}
      query={query}
      setQuery={setQuery}
    />
  );
}

function useSearch(props: PanelProps) {
  const { local, listed, question, query, setQuery, camera } = props;
  const field = useRef<HTMLInputElement>(null);
  const [names, setNames] = useState<NameOutcome>('idle');
  const [address, setAddress] = useState<AddressState>(null);
  const [open, setOpen] = useState(false);
  const asked = useRef(0);
  const addressRequest = useRef(0);
  const available = Boolean(camera);
  // The opening can temporarily lose its camera while a name stays in use.
  useEffect(() => {
    if (!available) return;
    return () => {
      addressRequest.current += 1;
      setAddress(null);
      setOpen(false);
    };
  }, [available]);
  useEffect(
    () => () => {
      asked.current += 1;
    },
    [],
  );
  const stopPreview = typeof local === 'object' ? local.stopPreview : undefined;
  const clear = useCallback(
    (expand = false) => {
      stopPreview?.();
      asked.current += 1;
      addressRequest.current += 1;
      setNames('idle');
      setAddress(null);
      setOpen(expand);
    },
    [stopPreview],
  );
  function change(value: string) {
    clear();
    question?.clear();
    setQuery(value);
    if (value && typeof local === 'object') setNames('typing');
  }
  function miss(result: 'offerPlace' | 'gazetteer_only' = 'gazetteer_only') {
    setNames(result);
    field.current?.focus();
  }
  async function searchList() {
    if (!listed) return miss();
    const token = ++asked.current;
    setNames('searchingList');
    const places = await listed(query);
    if (token !== asked.current) return;
    if (places) setNames(places);
    else miss();
  }
  async function searchAddress(triple: AddressTriple) {
    const token = ++addressRequest.current;
    setAddress('searchingAddress');
    const value = await postStructuredAddress(...triple).catch(() => null);
    if (token === addressRequest.current)
      setAddress(readAddress(value, triple));
  }
  function find() {
    clear();
    question?.clear();
    const triple = camera && addressTriple(query);
    if (triple) return searchAddress(triple);
    if (typeof local === 'object') {
      if (local.matches(query, true)) return setNames('drawn');
    } else {
      const matches = local?.(query, () => change(''));
      if (matches) return setNames(matches);
    }
    if (/[?؟]/u.test(query) || query.trim().split(/\s+/u).length > 4)
      return miss('offerPlace');
    return searchList();
  }
  function reopen() {
    if (names !== 'idle' || typeof local !== 'object' || open || address)
      return null;
    const list = local.matches(query, false);
    if (list) setNames('typing');
    return list;
  }
  return {
    reopen,
    stopPreview,
    names,
    address,
    field,
    open,
    change,
    clear,
    find,
    searchList,
    searchAddress,
  };
}

function SearchPanel(props: PanelProps) {
  const { language, local, camera, children, notices } = props;
  const search = useSearch(props);
  const { field, names, address, open, clear } = search;
  const toggle = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const details = panel.current?.closest('details');
    function onToggle() {
      if (!details?.open) clear();
    }
    details?.addEventListener('toggle', onToggle);
    return () => details?.removeEventListener('toggle', onToggle);
  }, [clear]);
  const missed = names === 'gazetteer_only' || names === 'offerPlace';
  return (
    <div
      className="address-search"
      ref={panel}
      onKeyDown={(event) => {
        if (event.key !== 'Escape') return;
        event.preventDefault();
        if (open) {
          event.stopPropagation();
          clear();
          toggle.current?.focus();
        } else if (local) {
          if (typeof local === 'object' && props.query) event.stopPropagation();
          clear();
          props.setQuery('');
          field.current?.focus();
        }
      }}
    >
      {local ? <NameForm {...props} search={search} /> : children}
      {missed && <p role="status">{text(language, 'draw.noMatch')}</p>}
      {missed && children}
      {names !== 'idle' && names !== 'typing' && notices}
      {camera && (
        <>
          <button
            type="button"
            ref={toggle}
            className="address-toggle"
            aria-expanded={open}
            onClick={() => clear(!open)}
          >
            {text(language, open ? 'drawer.close' : 'field.label.address')}
          </button>
          {open && (
            <AddressFields
              language={language}
              busy={address === 'searchingAddress'}
              onEdit={() => clear(true)}
              onFind={search.searchAddress}
            />
          )}
          <div className="address-response" aria-live="polite">
            {address && (
              <AddressResults
                language={language}
                camera={camera}
                outcome={address}
              />
            )}
          </div>
        </>
      )}
    </div>
  );
}

function NameForm({
  local,
  language,
  query,
  question,
  search,
}: PanelProps & { search: ReturnType<typeof useSearch> }) {
  const id = useId();
  const scopeId = `${id}-scope`;
  const { names, field, change, find, searchList } = search;
  const busy = names === 'searchingList';
  const combo = typeof local === 'object';
  const list =
    combo && (names === 'typing' || names === 'drawn')
      ? local.matches(query, names === 'drawn')
      : typeof names !== 'string' && 'options' in names
        ? names
        : null;
  const walk = useNameOptions(id, list, search);
  return (
    <form
      className="name-search"
      role="search"
      onBlur={combo ? walk.onBlur : undefined}
      onSubmit={(event) => {
        event.preventDefault();
        if (!walk.isComposing()) void find();
      }}
    >
      <label className={query ? 'visually-hidden' : undefined} htmlFor={id}>
        <Glyph name="search" />
        {text(language, 'opening.search')}
      </label>
      <span id={scopeId} className="search-hint" data-filled={!!query}>
        {text(language, 'atlas.scope')}
      </span>
      <input
        ref={field}
        {...(combo && walk.input)}
        id={id}
        aria-describedby={scopeId}
        type="search"
        dir="auto"
        autoComplete="off"
        spellCheck={false}
        maxLength={200}
        value={query}
        readOnly={busy}
        onChange={(event) => {
          walk.reset();
          change(event.target.value);
        }}
      />
      <button type="submit" disabled={!query.trim() || busy}>
        <span className="visually-hidden">{text(language, 'draw.find')}</span>
        <Glyph name="arrow" />
      </button>
      {busy && (
        <p data-searching="" aria-live="polite">
          {text(language, 'atlas.searching')}
        </p>
      )}
      {question?.reply}
      {names === 'offerPlace' && (
        <button
          type="button"
          className="place-instead"
          onClick={() => void searchList()}
        >
          {text(language, 'opening.placeInstead')}
        </button>
      )}
      {list && <NameOptions list={list} walk={walk} language={language} />}
      {typeof names !== 'string' && !('options' in names) && names}
    </form>
  );
}

function AddressResults({
  language,
  camera,
  outcome,
}: {
  language: Language;
  camera: AddressCamera;
  outcome: NonNullable<AddressState>;
}) {
  if (outcome === 'searchingAddress')
    return <p data-searching="">{text(language, 'atlas.addressSearching')}</p>;
  if (outcome.kind === 'note')
    return <p role="status">{text(language, outcome.note)}</p>;
  return (
    <>
      {outcome.ambiguous && (
        <p data-part="address-ambiguous">
          {text(language, 'field.address.ambiguous')}
        </p>
      )}
      {outcome.truncated && (
        <p data-part="address-truncated">
          {text(language, 'field.address.truncated')}
        </p>
      )}
      <div
        className="picker-results"
        role="group"
        aria-label={text(language, 'field.group.address')}
      >
        {outcome.rows.map((row) => (
          <button
            type="button"
            data-option="address"
            key={row.key}
            onClick={() => camera.flyTo(row.point)}
          >
            <bdi dir="ltr">
              <FactChip
                variant="reference"
                kind="published_text"
                language={language}
                value={row.numbers}
                recordId={row.key}
              />
            </bdi>
          </button>
        ))}
      </div>
      <ViewCredit
        withRetrieval
        source={outcome.rows[0]!.source}
        language={language}
      />
    </>
  );
}
