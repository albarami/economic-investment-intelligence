import { useLayoutEffect, useRef } from 'react';
import { OpeningSign } from './OpeningCredit';
import { datasetName } from '../../facts/source-words';
import { FactChip } from '../../facts/FactChip';
import { text, direction, type Language } from '../../i18n';
import type { MapHandle } from '../map-boot';
import type { OpeningPoint } from './opening';
import { PointName } from './PointName';
import { openingKind } from './published-name';
import { EnglishName, nameMark, pageName, SegmentText } from './Segments';

type Props = { point: OpeningPoint; language: Language };

function overlaps(a: DOMRect, b: DOMRect) {
  return (
    a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top
  );
}

function positionMark(
  root: HTMLElement,
  point: OpeningPoint,
  handle: MapHandle,
) {
  const mark = root.querySelector<HTMLElement>('[data-mark]')!;
  const [longitude, latitude] = point.position;
  const { x, y } = handle.project({ longitude, latitude });
  mark.style.transform = `translate(${x}px,${y}px) translate(-50%,-50%)`;
  const label = mark.querySelector<HTMLElement>('.mark-name')!;
  label.style.opacity = visible(root, label.getBoundingClientRect())
    ? '1'
    : '0';
}

const controls = '.answer-sheet,.opening-legend,.opening-camera,.topbar';

function visible(root: HTMLElement, box: DOMRect) {
  const frame = root.getBoundingClientRect();
  return (
    box.left >= Math.max(frame.left, 0) &&
    box.right <= Math.min(frame.right, window.innerWidth) &&
    box.top >= Math.max(frame.top, 0) &&
    box.bottom <= Math.min(frame.bottom, window.innerHeight) &&
    ![...root.ownerDocument.querySelectorAll(controls)].some((node) =>
      overlaps(box, node.getBoundingClientRect()),
    )
  );
}

/** Projection is local to this frame. A point behind the sheet is out of sight. */
function inSight(root: HTMLElement, handle: MapHandle, point: OpeningPoint) {
  const frame = root.getBoundingClientRect();
  const [longitude, latitude] = point.position;
  const { x, y } = handle.project({ longitude, latitude });
  const mark = root.querySelector<HTMLElement>('[data-mark]')!;
  const box = new DOMRect(
    frame.left + x - mark.offsetWidth / 2,
    frame.top + y - mark.offsetHeight / 2,
    mark.offsetWidth,
    mark.offsetHeight,
  );
  return visible(root, box);
}

export function OpeningMarks({
  point,
  language,
  handle,
  onPreviewPress,
}: Props & { handle: MapHandle; onPreviewPress?: () => void }) {
  const root = useRef<HTMLDivElement>(null);
  const [longitude, latitude] = point.position;
  const preview = !!onPreviewPress;
  const selected = useRef<OpeningPoint>(undefined);
  useLayoutEffect(() => {
    if (preview) {
      if (inSight(root.current!, handle, point)) return;
    } else {
      if (selected.current === point) return;
      selected.current = point;
    }
    handle.camera?.({ longitude, latitude });
  }, [handle, longitude, latitude, point, preview]);
  useLayoutEffect(() => {
    const element = root.current!;
    const update = () => positionMark(element, point, handle);
    update();
    const observer =
      typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(update);
    for (const surface of element.ownerDocument.querySelectorAll(controls)) {
      observer?.observe(surface);
    }
    observer?.observe(element.querySelector('.mark-name')!);
    handle.bindView(update);
    return () => {
      observer?.disconnect();
      handle.unbindView(update);
    };
  }, [handle, point, language]);
  const { name_segments, name_ar } = point.feature;
  return (
    <div className="opening-marks" dir={direction(language)} ref={root}>
      <button
        type="button"
        dir="ltr"
        data-mark={point.key}
        onMouseDown={(event) => {
          if (preview) event.preventDefault();
        }}
        onClick={
          onPreviewPress ??
          ((event) =>
            event.currentTarget
              .closest('.shell')
              ?.querySelector<HTMLButtonElement>(
                '.opening-feature [data-close]',
              )
              ?.focus())
        }
      >
        <OpeningSign health={point.key === 'health_centres'} />
        <span className="visually-hidden">
          {text(language, openingKind(point.key))}
        </span>
        <bdi className="mark-name" {...nameMark(language, name_ar)}>
          <SegmentText
            language={language}
            segments={pageName(language, name_segments, name_ar) ?? []}
          />
        </bdi>
      </button>
    </div>
  );
}

export function OpeningFeature({
  point,
  language,
  onOpen,
  onClose,
  onUse,
}: Props & {
  onOpen: (id: string) => void;
  onClose: () => void;
  /** Chooses the published position of this mark as the place. */
  onUse?: (point: OpeningPoint) => void;
}) {
  const named = pageName(
    language,
    point.feature.name_segments,
    point.feature.name_ar,
  );
  // The compact marker names the service. The source view gives its plain title.
  const mapService =
    (point.key === 'rail_plan' && point.source.sourceId === 'gis_rail') ||
    (point.key === 'health_centres' && point.source.sourceId === 'gis_phcc');
  return (
    <section className="opening-feature" dir={direction(language)}>
      <button type="button" data-close="" autoFocus onClick={onClose}>
        {text(language, 'drawer.close')}
      </button>
      <PointName as="h2" point={point} language={language} />
      <EnglishName
        language={language}
        original={point.feature.name_segments}
        arabic={point.feature.name_ar}
      />
      {named && <strong>{text(language, openingKind(point.key))}</strong>}
      <div data-publisher="">
        <SegmentText language={language} segments={point.source.publisher} />
      </div>
      {mapService ? (
        <div>{text(language, 'atlas.map.service')}</div>
      ) : (
        <FactChip
          variant="reference"
          kind="published_text"
          value={datasetName(language, point.source)}
          recordId={point.source.sourceId}
          language={language}
        />
      )}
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
      {onUse && (
        <button
          type="button"
          data-action="use-place"
          onClick={() => onUse(point)}
        >
          {text(language, 'pick.use')}
        </button>
      )}
    </section>
  );
}
