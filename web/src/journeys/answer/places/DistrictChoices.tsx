import { useRef, useState } from 'react';
import type { PlaceCandidate } from '../../../api/areas';
import { assemblePlaceBody } from '../../../controls/area-request';
import { direction, text } from '../../../i18n';
import {
  findListed,
  ListedCandidates,
  type Listed,
} from '../../ListedCandidates';
import type { AnswerPartProps } from '../contract';

export function DistrictChoices(props: AnswerPartProps) {
  return <Search {...props} />;
}

export function Search({
  asked,
  language,
  onAsk,
  replace,
  onCancel,
}: AnswerPartProps & { replace?: string; onCancel?: () => void }) {
  const keys = asked.districts ?? [];
  const [query, setQuery] = useState('');
  const [result, setResult] = useState<
    Listed<PlaceCandidate> | 'loading' | 'empty' | null
  >(null);
  const serial = useRef(0);
  function edit(value: string) {
    serial.current++;
    setQuery(value);
    setResult(null);
  }
  async function search() {
    const current = ++serial.current;
    setResult('loading');
    const found = await findListed(query.trim(), language, 'place');
    if (serial.current !== current) return;
    // Gazetteer administrative keys are namespaced. The card takes the raw
    // district_key from the boundary table, never a display name.
    const candidates = found?.candidates.filter(
      (item) =>
        item.place_kind === 'district' &&
        item.key.startsWith('district:') &&
        assemblePlaceBody(item.key, 'distance-a') &&
        !keys.includes(districtKey(item)),
    );
    setResult(found && candidates?.length ? { ...found, candidates } : 'empty');
  }
  function choose(item: PlaceCandidate) {
    const key = districtKey(item);
    const districts = replace
      ? keys.map((old) => (old === replace ? key : old))
      : [...keys, key];
    onAsk({ ...asked, districts });
  }
  if (!replace && keys.length >= 4) return null;
  return (
    <form
      className="places-search"
      dir={direction(language)}
      onSubmit={(event) => {
        event.preventDefault();
        if (query.trim()) void search();
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && onCancel) {
          event.preventDefault();
          event.stopPropagation();
          onCancel();
        }
      }}
    >
      <label>
        {text(language, 'places.find')}
        <input
          type="search"
          autoComplete="off"
          dir="auto"
          value={query}
          onChange={(event) => edit(event.target.value)}
        />
      </label>
      <button type="submit" disabled={!query.trim() || result === 'loading'}>
        {text(language, 'places.search')}
      </button>
      {onCancel && (
        <button type="button" onClick={onCancel}>
          {text(language, 'places.cancel')}
        </button>
      )}
      {typeof result === 'string' ? (
        <p role="status">
          {text(
            language,
            result === 'loading' ? 'places.loading' : 'places.noMatch',
          )}
        </p>
      ) : (
        result && (
          <ListedCandidates {...result} language={language} onSelect={choose} />
        )
      )}
    </form>
  );
}
function districtKey(item: PlaceCandidate) {
  return item.key.slice('district:'.length);
}
