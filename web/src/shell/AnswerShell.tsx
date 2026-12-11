/**
 * Stage, Brief and the source-chain drawer. No fixture is mounted here.
 */
import { useEffect, useId, useRef, useState } from 'react';

import { Brief } from '../brief/Brief';
import type { AnswerDraft } from '../brief/catalogue';
import { SourceChainDrawer } from '../facts/SourceChainDrawer';
import type { FactRegistry } from '../facts/registry';
import { direction, text, type Language } from '../i18n';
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
  const [expanded, setExpanded] = useState(false);
  const sheetControl = useRef<HTMLButtonElement>(null);
  const controlFocused = useRef(false);
  const briefId = useId();

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = direction(language);
    document.documentElement.dataset.theme = theme;
  }, [language, theme]);

  useEffect(() => {
    const phone = window.matchMedia?.('(max-width: 767px)');
    if (!phone) return;
    const onResize = () => {
      // The phone control disappears on larger screens. Keep focus on the answer.
      if (
        !phone.matches &&
        (document.activeElement === sheetControl.current ||
          controlFocused.current)
      ) {
        controlFocused.current = false;
        document.getElementById(briefId)?.focus();
      }
    };
    phone.addEventListener('change', onResize);
    return () => phone.removeEventListener('change', onResize);
  }, [briefId]);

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
      data-sheet-expanded={expanded}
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
      <div
        className="answer-sheet"
        data-expanded={expanded}
        inert={openId !== null}
        onKeyDown={(event) => {
          if (event.key !== 'Escape' || !expanded || openId !== null) return;
          if (
            window.matchMedia &&
            !window.matchMedia('(max-width: 767px)').matches
          )
            return;
          event.preventDefault();
          setExpanded(false);
          sheetControl.current?.focus();
        }}
      >
        <button
          ref={sheetControl}
          type="button"
          className="sheet-toggle"
          aria-expanded={expanded}
          aria-controls={briefId}
          onFocus={() => {
            controlFocused.current = true;
          }}
          onBlur={() => {
            // CSS can hide and blur the control before the media event. Retain
            // that handoff until onResize; ordinary phone focus moves clear it.
            if (
              !window.matchMedia ||
              window.matchMedia('(max-width: 767px)').matches
            ) {
              controlFocused.current = false;
            }
          }}
          onClick={() => setExpanded((value) => !value)}
        >
          {text(language, expanded ? 'sheet.collapse' : 'sheet.expand')}
        </button>
        <Brief
          id={briefId}
          language={language}
          registry={registry}
          draft={draft}
          onOpen={open}
          inert={openId !== null}
        />
      </div>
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
