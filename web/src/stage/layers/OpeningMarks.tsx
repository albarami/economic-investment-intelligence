import { useLayoutEffect, useRef, useState } from 'react';
import { OpeningSign } from './OpeningCredit';
import { FactChip } from '../../facts/FactChip';
import { text, direction, type Language } from '../../i18n';
import type { MapHandle } from '../map-boot';
import type { OpeningPoint, OpeningView } from './opening';
import { EnglishName, nameMark, pageName, SegmentText } from './Segments';
import { bindSelection, publishSelection } from './selection';

type Props = {
  view: OpeningView;
  language: Language;
  handle: MapHandle;
  onOpen: (id: string) => void;
};

function locationOf({ position: [longitude, latitude] }: OpeningPoint) {
  return { longitude, latitude };
}

function overlaps(a: DOMRect, b: DOMRect) {
  return (
    a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top
  );
}

function positionMarks(
  root: HTMLElement,
  points: OpeningPoint[],
  handle: MapHandle,
) {
  const marks = [...root.querySelectorAll<HTMLElement>('[data-mark]')];
  const frame = root.getBoundingClientRect();
  for (const [index, mark] of marks.entries()) {
    const { x, y } = handle.project(locationOf(points[index]!));
    mark.style.transform = `translate(${x}px,${y}px) translate(-50%,-50%)`;
  }
  const occupied = [
    ...document.querySelectorAll(
      '.answer-sheet,.opening-legend,.opening-camera,.topbar',
    ),
  ].map((node) => node.getBoundingClientRect());
  const icons = marks.map((mark) =>
    mark.firstElementChild!.getBoundingClientRect(),
  );
  occupied.push(...icons);
  const labels = marks.map((mark) =>
    mark.querySelector<HTMLElement>('.mark-name'),
  );
  const boxes = labels.map((node) => node?.getBoundingClientRect());
  for (const [index, label] of labels.entries()) {
    const box = boxes[index];
    if (!label || !box) continue;
    const show =
      box.left >= Math.max(frame.left, 0) &&
      box.right <= Math.min(frame.right, window.innerWidth) &&
      box.top >= frame.top &&
      box.bottom <= frame.bottom &&
      !occupied.some((r) => overlaps(box, r));
    label.style.opacity = show ? '1' : '0';
    if (show) occupied.push(box);
  }
}

function MarkName({
  point,
  language,
}: {
  point: OpeningPoint;
  language: Language;
}) {
  const { name_segments, name_ar } = point.feature;
  return (
    <SegmentText
      language={language}
      segments={pageName(language, name_segments, name_ar) ?? []}
    />
  );
}

export function OpeningMarks({ view, language, handle, onOpen }: Props) {
  const root = useRef<HTMLDivElement>(null);
  const [selected, select] = useState<string | null>(null);
  const point = view.points.find((row) => row.feature.feature_id === selected);
  useLayoutEffect(() => {
    const element = root.current!;
    const update = () => positionMarks(element, view.points, handle);
    update();
    const observer =
      typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(update);
    for (const surface of document.querySelectorAll(
      '.answer-sheet,.opening-legend',
    )) {
      observer?.observe(surface);
    }
    handle.bindView(update);
    bindSelection((id, move) => {
      const row = view.points.find((item) => item.feature.feature_id === id);
      if (!row) return;
      if (move) handle.camera?.(locationOf(row));
      select(id);
    });
    return () => {
      observer?.disconnect();
      handle.unbindView(update);
      bindSelection(null);
    };
  }, [handle, view, language]);
  function close() {
    select(null);
    const marks = root.current?.querySelectorAll<HTMLElement>('[data-mark]');
    marks?.[view.points.indexOf(point!)]?.focus({ preventScroll: true });
  }
  return (
    <>
      <div className="opening-marks" dir={direction(language)} ref={root}>
        {view.points.map((row) => {
          const health = row.key === 'health_centres';
          return (
            <button
              key={row.feature.feature_id}
              type="button"
              dir="ltr"
              data-mark={row.key}
              onClick={() => publishSelection(row.feature.feature_id)}
            >
              <OpeningSign health={health} />
              <span className="visually-hidden">
                {text(language, health ? 'opening.health' : 'opening.station')}
              </span>
              <bdi
                className={health ? 'mark-name' : 'visually-hidden'}
                {...nameMark(language, row.feature.name_ar)}
              >
                <MarkName point={row} language={language} />
              </bdi>
            </button>
          );
        })}
      </div>
      {point && (
        <section
          key={point.feature.feature_id}
          className="opening-feature"
          dir={direction(language)}
          onKeyDown={(event) => {
            if (event.key === 'Escape') {
              event.preventDefault();
              close();
            }
          }}
        >
          <button type="button" data-close="" autoFocus onClick={close}>
            {text(language, 'drawer.close')}
          </button>
          <h2 {...nameMark(language, point.feature.name_ar)}>
            <MarkName point={point} language={language} />
          </h2>
          <EnglishName
            language={language}
            original={point.feature.name_segments}
            arabic={point.feature.name_ar}
          />
          <strong>
            {text(
              language,
              point.key === 'rail_plan' ? 'opening.station' : 'opening.health',
            )}
          </strong>
          <div data-publisher="">
            <SegmentText
              language={language}
              segments={point.source.publisher}
            />
          </div>
          <FactChip
            variant="reference"
            kind="published_text"
            value={point.source.datasetOrPage}
            recordId={point.source.sourceId}
            language={language}
          />
          <div>
            {text(language, 'drawer.retrieved')}{' '}
            <FactChip
              variant="reference"
              kind="calendar_date"
              value={point.source.retrievalDate}
              recordId={point.source.sourceId}
              language={language}
            />
          </div>
          <button
            type="button"
            data-action="source-chain"
            onClick={() => onOpen(point.factId)}
          >
            {text(language, 'layers.chain.action')}
          </button>
        </section>
      )}
    </>
  );
}
