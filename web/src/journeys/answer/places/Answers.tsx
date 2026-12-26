import { useCallback, useEffect, useState, type ReactElement } from 'react';
import {
  loadDistrictCompare,
  loadListedNear,
  type PlaceKind,
} from '../../../api/place-reads';
import { direction, text } from '../../../i18n';
import type { AnswerPartProps } from '../contract';
import { DistrictChoices } from './DistrictChoices';
import { Districts } from './Districts';
import { Edition, Limits, NumberOf, Reach, useReach } from './Figures';
import { changeKind, KindChoices, placeKind } from './Kind';
import { Announce, Directory, useLinks, useMap } from './Rows';

type Read<T> = (signal: AbortSignal) => Promise<T>;

/** Discard the old view during render, before the next request starts.
 * An already running lineage request can finish after cancellation. */
function useRead<T>(read: Read<T>) {
  const [previous, setPrevious] = useState(() => read);
  const [result, setResult] = useState<T | 'failed' | null>(null);
  const [attempt, setAttempt] = useState(0);
  if (previous !== read) {
    setPrevious(() => read);
    setResult(null);
  }
  useEffect(() => {
    const controller = new AbortController();
    const settle = (answer: T | 'failed') => {
      if (!controller.signal.aborted) setResult(answer);
    };
    void read(controller.signal).then(settle, () => settle('failed'));
    return () => controller.abort();
  }, [read, attempt]);
  return {
    result,
    retry: () => {
      setResult(null);
      setAttempt((n) => n + 1);
    },
  };
}

function Empty({
  props,
  children,
}: {
  props: AnswerPartProps;
  children: ReactElement;
}) {
  useMap(props.onMap, null);
  return <>{children}</>;
}

function Progress({
  props,
  failed,
  retry,
}: {
  props: AnswerPartProps;
  failed: boolean;
  retry: () => void;
}) {
  return (
    <Empty props={props}>
      {failed ? (
        <div role="alert">
          <p>{text(props.language, 'places.failed')}</p>
          <button type="button" onClick={retry}>
            {text(props.language, 'places.retry')}
          </button>
        </div>
      ) : (
        <p role="status" data-places-state="loading">
          {text(props.language, 'places.loading')}
        </p>
      )}
    </Empty>
  );
}

const noDistricts: string[] = [];
type NearProps = AnswerPartProps & {
  kind: PlaceKind;
  areaId: string;
  point: boolean;
};
function List({
  props,
  data,
}: {
  props: NearProps;
  data: Awaited<ReturnType<typeof loadListedNear>>;
}) {
  const { language, kind, areaId, onAsk, onOpen, asked, point } = props;
  const { count, places, registry, sources } = data;
  const display = {
    language,
    registry,
    onOpen: (id: string) => onOpen(id, registry),
  };
  const links = useLinks(props, places, noDistricts, sources);
  return (
    <>
      <Announce links={links} language={language} />
      <div className="places-lead">
        <NumberOf id={count!.id} kind={kind} display={display} />
        <Reach areaId={areaId} language={language} />
      </div>
      <Edition count={count!} display={display} />
      <Directory places={places} links={links} display={display} />
      <Limits language={language} mode={point ? 'near' : 'drawn'} />
      <div className="places-actions">
        <button type="button" onClick={() => changeKind(props)}>
          {text(language, 'places.change')}
        </button>
        <button
          type="button"
          onClick={() => onAsk({ ...asked, key: 'districts_listed' })}
        >
          {text(language, 'places.compare')}
        </button>
      </div>
    </>
  );
}

function ListRead(props: NearProps) {
  const { kind, areaId, point, language } = props;
  const read = useCallback(
    (signal: AbortSignal) => loadListedNear(areaId, kind, point, signal),
    [areaId, kind, point],
  );
  const { result, retry } = useRead(read);
  if (!result || result === 'failed')
    return <Progress props={props} failed={!!result} retry={retry} />;
  if (!result.count)
    return (
      <Empty props={props}>
        <p role="status">{text(language, 'places.absent')}</p>
      </Empty>
    );
  return <List props={props} data={result} />;
}

export function Nearby(props: AnswerPartProps) {
  const { asked, language } = props;
  const { areaId } = asked;
  const kind = placeKind(asked);
  const area = useReach(areaId);
  return (
    <div className="places" dir={direction(language)} lang={language}>
      {!areaId ? (
        <Empty props={props}>
          <p role="status">{text(language, 'places.point')}</p>
        </Empty>
      ) : kind ? (
        <ListRead
          {...props}
          kind={kind}
          areaId={areaId}
          point={area?.shapeKind !== 'polygon'}
        />
      ) : (
        <Empty props={props}>
          <KindChoices {...props} />
        </Empty>
      )}
    </div>
  );
}

type DistrictProps = AnswerPartProps & { residents: boolean; kind?: PlaceKind };

function DistrictRead(props: DistrictProps) {
  const { kind, asked, language } = props;
  const keys = asked.districts!;
  const read = useCallback(
    (signal: AbortSignal) => loadDistrictCompare(keys, kind, signal),
    [keys, kind],
  );
  const { result, retry } = useRead(read);
  if (!result || result === 'failed')
    return <Progress props={props} failed={!!result} retry={retry} />;
  if (!result.districts.length)
    return (
      <Empty props={props}>
        <p role="status">{text(language, 'places.unavailable')}</p>
      </Empty>
    );
  return <Districts {...props} data={result} />;
}

function Compare(props: AnswerPartProps & { residents: boolean }) {
  const { asked, language, residents } = props;
  const kind = placeKind(asked);
  return (
    <div className="places" dir={direction(language)} lang={language}>
      {!asked.districts?.length ? (
        <Empty props={props}>
          <DistrictChoices {...props} />
        </Empty>
      ) : kind || residents ? (
        <DistrictRead {...props} kind={kind ?? undefined} />
      ) : (
        <Empty props={props}>
          <KindChoices {...props} />
        </Empty>
      )}
    </div>
  );
}

export function CompareListings(props: AnswerPartProps) {
  return <Compare {...props} residents={false} />;
}

export function CompareResidents(props: AnswerPartProps) {
  return <Compare {...props} residents />;
}
