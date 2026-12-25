import { useId, useRef, useState } from 'react';
import type { ResolveCandidate } from '../api/areas';
import { text, type Language } from '../i18n';
import { AddressSearch } from '../controls/AddressSearch';
import type { SourceRow } from '../facts/types';
import { findListed, ListedCandidates } from './ListedCandidates';

/** Only offline gazetteer/activity candidates can be selected for a story. */
export function ResolvePicker({
  language,
  kind,
  onSelect,
}: {
  language: Language;
  kind: 'place' | 'activity';
  onSelect: (candidate: ResolveCandidate) => void;
}) {
  const id = useId();
  const noteId = useId();
  const [query, setQuery] = useState('');
  const [candidates, setCandidates] = useState<readonly ResolveCandidate[]>([]);
  const [sources, setSources] = useState<readonly SourceRow[]>([]);
  const [state, setState] = useState<'idle' | 'loading' | 'no_data' | 'shown'>(
    'idle',
  );
  const generation = useRef(0);
  const resolver = (
    <form
      className="resolve-picker"
      data-picker={kind === 'activity' ? kind : undefined}
      onSubmit={(event) => {
        event.preventDefault();
        const token = ++generation.current;
        setCandidates([]);
        setSources([]);
        setState('loading');
        void findListed(query, language, kind).then((found) => {
          if (token !== generation.current) return;
          if (!found) {
            setState('no_data');
            return;
          }
          setCandidates(found.candidates);
          setSources(found.sources);
          setState('shown');
        });
      }}
    >
      <label htmlFor={id}>
        {text(language, kind === 'place' ? 'draw.namedPlace' : 'draw.activity')}
      </label>
      <input
        id={id}
        value={query}
        autoComplete="off"
        aria-describedby={kind === 'activity' ? noteId : undefined}
        onChange={(event) => {
          generation.current += 1;
          setQuery(event.target.value);
          setCandidates([]);
          setSources([]);
          setState('idle');
        }}
      />
      {kind === 'activity' ? (
        <p className="story-caption" id={noteId}>
          {text(language, 'draw.activityOptional')}
        </p>
      ) : null}
      <button type="submit" disabled={!query.trim() || state === 'loading'}>
        {text(language, 'draw.find')}
      </button>
      {state === 'no_data' ? (
        <p role="status">{text(language, 'draw.noMatch')}</p>
      ) : null}
      <ListedCandidates
        language={language}
        candidates={candidates}
        sources={sources}
        onSelect={(candidate) => {
          onSelect(candidate);
          setCandidates([]);
          setSources([]);
          setQuery('');
          setState('idle');
        }}
      />
    </form>
  );
  return (
    <div data-picker={kind === 'place' ? kind : undefined}>
      {resolver}
      {kind === 'place' ? (
        <AddressSearch language={language}>
          <p>{text(language, 'draw.gazetteerOnly')}</p>
        </AddressSearch>
      ) : null}
    </div>
  );
}
