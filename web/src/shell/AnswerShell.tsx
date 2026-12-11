/**
 * Stage, Brief and the source-chain drawer. No fixture is mounted here.
 */
import { useEffect, useRef, useState } from 'react';

import { Brief } from '../brief/Brief';
import type { AnswerDraft } from '../brief/catalogue';
import { SourceChainDrawer } from '../facts/SourceChainDrawer';
import type { FactRegistry } from '../facts/registry';
import { direction, type Language } from '../i18n';
import { Stage, type MapStarter } from '../stage/Stage';

export function AnswerShell({
  language,
  theme,
  extractUrl,
  registry = null,
  draft = null,
  receiptHref,
  paused = false,
  mapStarter,
}: {
  language: Language;
  theme: 'dark' | 'light';
  extractUrl: string | null;
  registry?: FactRegistry | null;
  draft?: AnswerDraft | null;
  receiptHref?: string;
  paused?: boolean;
  mapStarter?: MapStarter;
}) {
  const opener = useRef<HTMLElement | null>(null);
  const returnFocus = useRef(false);
  const [openId, setOpenId] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = direction(language);
    document.documentElement.dataset.theme = theme;
  }, [language, theme]);

  function open(factId: string) {
    opener.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    setOpenId(factId);
  }

  function close() {
    returnFocus.current = true;
    setOpenId(null);
  }

  useEffect(() => {
    if (openId !== null || !returnFocus.current) return;
    returnFocus.current = false;
    opener.current?.focus();
  }, [openId]);

  return (
    <div
      className="shell"
      data-theme={theme}
      lang={language}
      dir={direction(language)}
    >
      <Stage
        language={language}
        theme={theme}
        extractUrl={extractUrl}
        paused={paused}
        directive={draft?.directive ?? null}
        mapStarter={mapStarter}
        inert={openId !== null}
      />
      <Brief
        language={language}
        registry={registry}
        draft={draft}
        onOpen={open}
        inert={openId !== null}
      />
      {openId && registry ? (
        <SourceChainDrawer
          factId={openId}
          registry={registry}
          language={language}
          receiptHref={receiptHref}
          onClose={close}
        />
      ) : null}
    </div>
  );
}
