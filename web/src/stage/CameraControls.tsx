import { useLayoutEffect, useRef, useState } from 'react';
import { direction, text, type Language } from '../i18n';
import type { CameraCommand, MapHandle } from './map-boot';

const PATHS = {
  north: 'M12 20V4m-7 7 7-7 7 7',
  east: 'M4 12h16m-7-7 7 7-7 7',
  south: 'M12 4v16m-7-7 7 7 7-7',
  west: 'M20 12H4m7-7-7 7 7 7',
  recentre: 'M12 2v5m0 10v5M2 12h5m10 0h5M12 5a7 7 0 1 0 0 14 7 7 0 1 0 0-14',
  zoomIn: 'M4 12h16M12 4v16',
  zoomOut: 'M4 12h16',
  country:
    'M12 2a10 10 0 1 0 0 20 10 10 0 1 0 0-20M2 12h20M12 2q-9 10 0 20 9-10 0-20Z',
};

/** The north needle follows the camera without a React render per frame. */
function Needle({ handle }: { handle?: MapHandle }) {
  const icon = useRef<SVGSVGElement>(null);
  useLayoutEffect(() => {
    if (!handle) return;
    const arrow = icon.current!;
    const align = () => {
      const bearing = handle.cameraState?.().bearing ?? 0;
      arrow.style.transform = `rotate(${-bearing}deg)`;
    };
    align();
    handle.bindView(align);
    return () => handle.unbindView(align);
  }, [handle]);
  return (
    <svg ref={icon} viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 1 4 23l8-5Z" fill="var(--atlas-gold)" stroke="none" />
      <path d="M12 1v17l8 5Z" fill="currentColor" stroke="none" />
    </svg>
  );
}

export function PanIcon() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 2v20M2 12h20M8 6l4-4 4 4M8 18l4 4 4-4M6 8l-4 4 4 4M18 8l4 4-4 4" />
    </svg>
  );
}

export function CameraControls({
  language,
  handle,
  move,
  placement,
}: {
  language: Language;
  handle?: MapHandle;
  move: (command: CameraCommand) => void;
  placement: 'opening' | 'rail' | 'panel';
}) {
  const [expanded, setExpanded] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const pan = text(language, 'map.pan');
  function button(command: CameraCommand) {
    const label = text(
      language,
      command === 'country' || command === 'northUp'
        ? `atlas.map.${command}`
        : `map.${command}`,
    );
    return (
      <button
        key={command}
        type="button"
        data-camera={command}
        aria-label={label}
        title={label}
        disabled={!handle}
        onClick={() => move(command)}
      >
        {command === 'northUp' ? (
          <Needle handle={handle} />
        ) : (
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d={PATHS[command]} />
          </svg>
        )}
        {command === 'country' && <span>{label}</span>}
      </button>
    );
  }

  const arrows = (
    <div className="map-directions" dir="ltr" role="group" aria-label={pan}>
      {(['north', 'west', 'east', 'south'] as const).map(button)}
    </div>
  );
  if (placement === 'panel') {
    return <div className="camera-controls">{arrows}</div>;
  }
  const opening = placement === 'opening';
  return (
    <div
      className={opening ? 'opening-camera' : 'camera-controls'}
      role="group"
      aria-label={text(language, 'map.controls')}
      dir={direction(language)}
    >
      {handle?.canFrameCountry && button('country')}
      {button('northUp')}
      {opening && (
        <div
          className="map-move"
          onBlur={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget))
              setExpanded(false);
          }}
          onKeyDown={(event) => {
            if (event.key === 'Escape' && expanded) {
              event.stopPropagation();
              setExpanded(false);
              toggle.current?.focus();
            }
          }}
        >
          <button
            type="button"
            ref={toggle}
            title={pan}
            aria-label={pan}
            aria-expanded={expanded}
            disabled={!handle}
            onClick={() => setExpanded(!expanded)}
          >
            <PanIcon />
          </button>
          {expanded && arrows}
        </div>
      )}
      <div className="map-zoom">
        {button('zoomIn')}
        {button('zoomOut')}
      </div>
      {button('recentre')}
    </div>
  );
}
