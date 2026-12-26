import { useId, useRef, useState } from 'react';
import type { PublicLayerKey } from '../api/public-layer';
import { text, type Language } from '../i18n';
import { Glyph } from './Identity';
import { LayerIndex } from './LayerMenu';

export function LayerBrowser({
  language,
  onChoose,
}: {
  language: Language;
  onChoose: (layer: PublicLayerKey) => void;
}) {
  const panel = useRef<HTMLDialogElement>(null);
  const heading = useId();
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        data-action="atlas-layers"
        aria-haspopup="dialog"
        onClick={() => {
          setOpen(true);
          panel.current?.showModal?.();
        }}
      >
        <Glyph name="layers" />
        {text(language, 'atlas.layers')}
      </button>
      <dialog
        ref={panel}
        className="atlas-layers"
        aria-labelledby={heading}
        onClose={() => setOpen(false)}
      >
        {open && (
          <>
            <header>
              <h2 id={heading}>{text(language, 'atlas.layers')}</h2>
              <button
                type="button"
                autoFocus
                onClick={() => panel.current?.close()}
              >
                {text(language, 'drawer.close')}
              </button>
            </header>
            <LayerIndex language={language} onChoose={onChoose} />
          </>
        )}
      </dialog>
    </>
  );
}
