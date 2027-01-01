import {
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type ReactElement,
} from 'react';
import { text, type Language, type StringKey } from '../i18n';

export type NameOption = {
  key: string;
  group?: StringKey;
  label: ReactElement;
  choose: () => void;
  preview?: (clear: () => void) => void;
};
export type NameList = {
  options: NameOption[];
  more?: boolean;
  confirmation?: ReactElement;
  credits?: ReactElement;
};

type Actions = {
  clear: () => void;
  change: (value: string) => void;
  stopPreview?: () => void;
  reopen: () => NameList | null;
};

function staysInSearch(event: React.FocusEvent<HTMLFormElement>) {
  const next = event.relatedTarget;
  return (
    event.currentTarget.contains(next) ||
    (next instanceof Element && next.closest('[data-mark]'))
  );
}

/** Focus stays on the field. The space past either end is the text itself. */
export function useNameOptions(
  id: string,
  list: NameList | null,
  actions: Actions,
) {
  const [current, setCurrent] = useState<string>();
  const composing = useRef(false);
  const index =
    list?.options.findIndex((option) => option.key === current) ?? -1;
  const active = list?.options[index];
  const listId = id + '-names';
  const activeId = active ? listId + '-' + index : undefined;
  const { stopPreview } = actions;

  useLayoutEffect(() => () => stopPreview?.(), [stopPreview]);
  useLayoutEffect(() => {
    if (activeId)
      document.getElementById(activeId)?.scrollIntoView?.({ block: 'nearest' });
    else if (current !== undefined) stopPreview?.();
  }, [activeId, current, stopPreview]);

  function reset() {
    setCurrent(undefined);
  }
  function finish() {
    reset();
    actions.change('');
  }
  function move(option?: NameOption) {
    setCurrent(option?.key);
    if (option?.preview) option.preview(finish);
    else stopPreview?.();
  }
  function choose(option: NameOption) {
    finish();
    option.choose();
  }
  function keyDown(event: KeyboardEvent<HTMLInputElement>) {
    const { key, nativeEvent } = event;
    if (
      composing.current ||
      nativeEvent.isComposing ||
      nativeEvent.keyCode === 229
    ) {
      if (key === 'Enter') event.preventDefault();
      event.stopPropagation();
      return;
    }
    if (key === 'Escape' && list) {
      event.preventDefault();
      event.stopPropagation();
      reset();
      actions.clear();
    } else if (key === 'Enter' && active) {
      event.preventDefault();
      choose(active);
    } else if (key === 'ArrowDown' || key === 'ArrowUp') {
      const rows = (list ?? actions.reopen())?.options;
      if (!rows) return;
      event.preventDefault();
      const next =
        key === 'ArrowDown' ? index + 1 : (index < 0 ? rows.length : index) - 1;
      move(rows[next]);
    }
  }

  return {
    listId,
    index,
    choose,
    move,
    reset,
    isComposing: () => composing.current,
    onBlur: (event: React.FocusEvent<HTMLFormElement>) => {
      if (!list || staysInSearch(event)) return;
      reset();
      actions.clear();
    },
    input: {
      role: 'combobox',
      'aria-autocomplete': 'list' as const,
      'aria-expanded': !!list,
      'aria-controls': list ? listId : undefined,
      'aria-activedescendant': activeId,
      onKeyDown: keyDown,
      onCompositionStart: () => {
        composing.current = true;
      },
      onCompositionEnd: () => {
        composing.current = false;
      },
    },
  };
}

/** A phone keyboard can cover part of the layout viewport without resizing it. */
function useListRoom() {
  const list = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const element = list.current!;
    const field = element.closest('form')!.querySelector('input')!;
    const viewport = window.visualViewport;
    const column = element.closest('.brief-column');
    function fit(event?: Event) {
      const top = viewport?.offsetTop ?? 0;
      const bottom = top + (viewport?.height ?? window.innerHeight);
      const paper = column?.getBoundingClientRect();
      const limit = Math.min(bottom, paper?.bottom ?? bottom);

      // A pan changes the available room, but only opening or resizing
      // should move the search. The keyboard walk owns the active option.
      if (event?.type !== 'scroll') {
        const start = Math.max(top, paper?.top ?? top);
        const option = element.querySelector('[role=option]');
        if (
          element.scrollTop &&
          !field.hasAttribute('aria-activedescendant') &&
          option &&
          option.getBoundingClientRect().top <
            element.getBoundingClientRect().top
        )
          element.scrollTop = 0;

        // Reserve the old allowance only until the first row has a size.
        const first = option?.getBoundingClientRect();
        const end = first?.height
          ? first.bottom
          : element.getBoundingClientRect().top + 96;
        if (field.getBoundingClientRect().top < start || end > limit) {
          field.scrollIntoView?.({ block: 'start' });
          // The visible viewport can start inside the scrolled paper.
          const hidden =
            (viewport?.offsetTop ?? 0) - field.getBoundingClientRect().top;
          if (column && hidden > 0) column.scrollTop -= Math.ceil(hidden);
        }
      }
      const room = limit - element.getBoundingClientRect().top;
      element.style.setProperty(
        '--name-room',
        Math.max(44, Math.floor(room)) + 'px',
      );
    }
    fit();
    viewport?.addEventListener('resize', fit);
    viewport?.addEventListener('scroll', fit);
    window.addEventListener('resize', fit);
    return () => {
      viewport?.removeEventListener('resize', fit);
      viewport?.removeEventListener('scroll', fit);
      window.removeEventListener('resize', fit);
    };
  }, []);
  return list;
}

/** Consecutive points of each kind already stand together in map order. */
export function NameOptions({
  list,
  language,
  walk,
}: {
  list: NameList;
  language: Language;
  walk: ReturnType<typeof useNameOptions>;
}) {
  const root = useListRoom();
  const groups: { kind?: StringKey; rows: ReactElement[] }[] = [];
  list.options.forEach((option, index) => {
    const kind = option.group;
    if (!groups.length || groups.at(-1)?.kind !== kind)
      groups.push({ kind, rows: [] });
    const heading = walk.listId + '-group-' + groups.length;
    groups.at(-1)!.rows.push(
      <button
        type="button"
        role="option"
        id={walk.listId + '-' + index}
        key={option.key}
        tabIndex={-1}
        aria-selected={index === walk.index}
        aria-describedby={kind ? heading : undefined}
        data-local-hit={kind ? '' : undefined}
        data-candidate={kind ? undefined : option.key}
        onMouseDown={(event) => event.preventDefault()}
        onPointerMove={() => {
          if (index !== walk.index) walk.move(option);
        }}
        onClick={() => walk.choose(option)}
      >
        {option.label}
      </button>,
    );
  });
  return (
    <>
      {list.confirmation}
      <div
        ref={root}
        role="listbox"
        id={walk.listId}
        className="picker-results"
        aria-label={text(language, 'opening.search')}
      >
        {groups.map(({ kind, rows }, index) => {
          if (!kind) return rows;
          const heading = walk.listId + '-group-' + (index + 1);
          return (
            <div key={heading} role="group" aria-labelledby={heading}>
              <div id={heading}>{text(language, kind)}</div>
              {rows}
            </div>
          );
        })}
      </div>
      {list.more && (
        <p role="status" data-more-names="">
          {text(language, 'atlas.moreNames')}
        </p>
      )}
      {list.credits}
    </>
  );
}
