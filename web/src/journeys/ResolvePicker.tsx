import { useId, useRef, useState } from 'react';
import {
  createSameOriginFetch,
  postResolve,
  type ResolveCandidate,
} from '../api/areas';
import { text, type Language } from '../i18n';
import { AddressSearch } from '../controls/AddressSearch';
import { ViewCredit } from '../facts/ViewCredit';
import type { SourceRow } from '../facts/types';
import { CandidateName, shownName } from './CandidateName';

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
        void postResolve(
          { text: query, lang: language, kind },
          createSameOriginFetch(),
        )
          .then((answer) => {
            if (token !== generation.current) return;
            if (answer.kind !== 'envelope' || answer.envelope.status !== 'OK') {
              setState('no_data');
              return;
            }
            // A candidate with no name in either language is not offered.
            const found =
              answer.envelope.payload?.candidates.filter(
                (item) =>
                  item.kind === kind && shownName(language, item) !== null,
              ) ?? [];
            if (!found.length) {
              setState('no_data');
              return;
            }
            setCandidates(found);
            setSources(answer.envelope.payload?.sources ?? []);
            setState('shown');
          })
          .catch(() => {
            if (token === generation.current) setState('no_data');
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
      <div className="picker-results">
        {candidates.map((candidate) => (
          <button
            type="button"
            key={candidate.key}
            data-candidate={candidate.key}
            onClick={() => {
              onSelect(candidate);
              setCandidates([]);
              setSources([]);
              setQuery('');
              setState('idle');
            }}
          >
            <CandidateName language={language} names={candidate} />
          </button>
        ))}
      </div>
      {sources.map((source) => (
        <ViewCredit key={source.sourceId} source={source} language={language} />
      ))}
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
