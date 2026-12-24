// @vitest-environment jsdom
// S3-T10: on laptop and wall the open source drawer of the mounted page
// leaves Reset live, by pointer and by keyboard, and keeps the map, the Brief
// and every other control of the bar out of reach; below 1200 px it stays the
// modal sheet. The window is a stand-in for matchMedia over one invented
// width. jsdom draws nothing, does not enforce inert and moves no focus on
// Tab by itself: a browser must still prove that Reset is seen and hit while
// the drawer is open, and that the keys walk the ring
// (web/tests/audit/opening.spec.ts).
import { useRef } from 'react';
import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';
import { TopBar } from '../../src/app/TopBar';
import { createRegistry } from '../../src/facts/registry';
import { SourceChainDrawer } from '../../src/facts/SourceChainDrawer';
import type { Language } from '../../src/i18n';
import {
  registerPort,
  releaseAreaClient,
  releasePort,
  resetArea,
  selectedAreaRequest,
  submitPlaceArea,
} from '../../src/state/area-actions';
import { factId } from '../fixtures/facts';
import { registerInventedArea } from '../fixtures/mounted-story';
import { plainPort } from '../fixtures/plain-port';
import {
  contextInput,
  contextPayloads,
  contextRegistry,
} from '../fixtures/public-context';

const api = vi.hoisted(() => ({ layer: vi.fn(), story: vi.fn() }));
vi.mock('../../src/api/release', () => ({ loadBasemapUrl: async () => null }));
vi.mock('../../src/api/public-layer', async (original) => ({
  ...(await original<typeof import('../../src/api/public-layer')>()),
  loadPublicLayer: api.layer,
}));
vi.mock('../../src/api/public-opening', async (original) => ({
  ...(await original<typeof import('../../src/api/public-opening')>()),
  runPublicStory: api.story,
}));
vi.mock('../../src/journeys/ResolvePicker', async () => ({
  ResolvePicker: (await import('../fixtures/mounted-story'))
    .InventedResolvePicker,
}));

const LANGUAGES = ['en', 'ar'] as const;
/** Invented window widths: two on the laptop side, and the last of the sheet. */
const LAPTOP = 1366;
const WIDER = 1440;
const SHEET = 1199;

let port = 0;
beforeEach(() => {
  Element.prototype.scrollIntoView = vi.fn();
  HTMLSelectElement.prototype.showPicker = vi.fn();
});
afterEach(() => {
  cleanup();
  resetArea();
  releasePort(port);
  port = 0;
  releaseAreaClient();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
  history.replaceState(null, '', '/');
  delete document.documentElement.dataset.theme;
});

/**
 * matchMedia over one invented window width. A width query holds by that
 * width, any other query never holds, and one query is one list, so a
 * listener hears the change that `resize` sends.
 */
function windowOf(width: number): (next: number) => void {
  let current = width;
  const lists = new Map<string, EventTarget>();
  const holds = (query: string): boolean => {
    const edge = /^\((max|min)-width: (\d+)px\)$/.exec(query);
    if (!edge) return false;
    const at = Number(edge[2]);
    return edge[1] === 'max' ? current <= at : current >= at;
  };
  vi.stubGlobal('matchMedia', (query: string) => {
    const known = lists.get(query);
    if (known) return known;
    const list = new EventTarget();
    Object.defineProperty(list, 'media', { value: query });
    Object.defineProperty(list, 'matches', { get: () => holds(query) });
    lists.set(query, list);
    return list;
  });
  return (next) => {
    const before = [...lists.keys()].map(holds);
    current = next;
    [...lists].forEach(([query, list], index) => {
      if (holds(query) !== before[index])
        list.dispatchEvent(new Event('change'));
    });
  };
}

/** The mounted page with an area and an answer, its source drawer open. */
async function openDrawer(language: Language, width: number | null) {
  history.replaceState(null, '', `/?lang=${language}&theme=light`);
  const resize = width === null ? null : windowOf(width);
  vi.stubGlobal('fetch', async () => ({ ok: false }));
  const input = contextInput();
  api.layer.mockResolvedValue({
    input,
    registry: createRegistry(input),
    payload: { layers: [], sources: [] },
  });
  api.story.mockResolvedValue({
    input,
    cards: [contextPayloads[0]],
    accountingPassed: true,
  });
  registerInventedArea();
  const recentre = vi.fn();
  port = registerPort({ ...plainPort(320, 320), recentre });
  const view = render(<MountedPublicShell extractUrl={null} />);
  const find = (selector: string): HTMLElement => {
    const found = view.container.querySelector<HTMLElement>(selector);
    if (!found) throw new Error(`fixture: no ${selector}`);
    return found;
  };
  await act(async () => undefined);
  fireEvent.click(find('[data-action="guided-story"]'));
  fireEvent.click(view.getByRole('button', { name: 'INVENTED-activity' }));
  // The layer first: a new layer under a made area drops that area's answer.
  await act(async () =>
    fireEvent.change(find('.layer-chooser select'), {
      target: { value: 'parcels' },
    }),
  );
  await act(async () => submitPlaceArea('INVENTED-a', 'walk-a'));
  await act(async () => fireEvent.click(find('[data-action="story-next"]')));
  const opener = find(
    '[data-context-family="night_lights"] button[data-fact-chip="value"]',
  );
  opener.focus();
  fireEvent.click(opener);
  return {
    view,
    find,
    recentre,
    resize,
    opener,
    bar: find('[data-part="topbar"]'),
    reset: find('[data-control="reset"]'),
    dialog: find('[role="dialog"]'),
    close: find('.drawer-close'),
    has: (selector: string) => view.container.querySelector(selector) !== null,
  };
}
type Page = Awaited<ReturnType<typeof openDrawer>>;

/** jsdom does not enforce inert, so a press is refused here on a held control. */
async function press(control: HTMLElement) {
  expect(control.closest('[inert]')).toBeNull();
  await act(async () => fireEvent.click(control));
}

/** One Tab on the focused control; false when the page moved the focus itself. */
function tab(back = false): boolean {
  return fireEvent.keyDown(document.activeElement ?? document.body, {
    key: 'Tab',
    shiftKey: back,
  });
}

/** Every control of the page outside the drawer that inert does not hold. */
function reachable(page: Page): Element[] {
  const controls = page.view.container.querySelectorAll(
    'button, input, select, textarea, summary, a[href], [tabindex]',
  );
  return [...controls].filter(
    (node) => !node.closest('[inert]') && !page.dialog.contains(node),
  );
}

/** The page after Reset: no drawer, no area, no answer, the opening again. */
function expectStartedOver(page: Page, language: Language) {
  expect(page.has('[role="dialog"]')).toBe(false);
  expect(page.has('[data-scene="opening"]')).toBe(true);
  expect(page.has('[data-scene="area"]')).toBe(false);
  expect(page.has('[data-part="guided"]')).toBe(false);
  expect(page.has('[data-context-family]')).toBe(false);
  expect(selectedAreaRequest()).toBeNull();
  expect(page.recentre).toHaveBeenCalledTimes(1);
  expect(document.documentElement.lang).toBe(language);
  expect(document.documentElement.dataset.theme).toBe('light');
}

/** The focus is on Reset, and Reset is in the page with nothing holding it. */
function expectFocusOnReset(page: Page) {
  expect(document.activeElement).toBe(page.reset);
  expect(page.reset.isConnected).toBe(true);
  expect(page.reset.closest('[inert], [hidden]')).toBeNull();
  expect(page.bar.querySelector('[inert]')).toBeNull();
}

/** The rule below 1200 px, as before: one inert bar and a modal sheet. */
function expectModalSheet(page: Page) {
  expect(page.bar.hasAttribute('inert')).toBe(true);
  expect(page.bar.querySelector('[inert]')).toBeNull();
  expect(page.reset.closest('[inert]')).toBe(page.bar);
  expect(page.dialog.getAttribute('aria-modal')).toBe('true');
  expect(page.find('.stage-column').hasAttribute('inert')).toBe(true);
  expect(page.find('.answer-sheet').hasAttribute('inert')).toBe(true);
  expect(reachable(page)).toEqual([]);
}

for (const language of LANGUAGES) {
  it(`on a laptop Reset stays live beside the open drawer, and a press closes the drawer and starts over (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    expect(page.recentre).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(page.close);
    expect(page.reset.closest('[inert]')).toBeNull();
    await press(page.reset);
    expectStartedOver(page, language);
    expectFocusOnReset(page);
  });

  it(`on a laptop Reset pressed from the keyboard does the same and keeps the focus (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    tab();
    expect(document.activeElement).toBe(page.reset);
    // A browser turns Enter or Space on the focused button into this press.
    await press(page.reset);
    expectStartedOver(page, language);
    expectFocusOnReset(page);
  });

  it(`on a laptop the open drawer keeps every other control of the bar, the map and the Brief out of reach (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    // The bar itself is live; each of its parts but Reset is held, the
    // wordmark too, so nothing of the bar but Reset can be read or reached.
    expect(page.bar.hasAttribute('inert')).toBe(false);
    expect(
      [...page.bar.children].filter((part) => !part.hasAttribute('inert')),
    ).toEqual([page.reset]);
    const controls = page.bar.querySelectorAll('button, input, select, a');
    expect(controls.length).toBeGreaterThan(1);
    for (const control of controls)
      if (control !== page.reset)
        expect(
          control.closest('[inert]'),
          control.getAttribute('data-control') ?? control.outerHTML,
        ).not.toBeNull();
    expect(page.find('.stage-column').hasAttribute('inert')).toBe(true);
    expect(page.find('.stage-column').contains(page.find('.stage'))).toBe(true);
    expect(page.find('.answer-sheet').hasAttribute('inert')).toBe(true);
    expect(
      page.find('.answer-sheet').contains(page.find('.brief-column')),
    ).toBe(true);
    expect(reachable(page)).toEqual([page.reset]);
  });

  it(`on a laptop Tab leaves the drawer for Reset and comes back to the drawer (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    expect(document.activeElement).toBe(page.close);
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(page.reset);
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(page.close);
  });

  it(`on a laptop Shift+Tab walks the same ring backwards (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    expect(document.activeElement).toBe(page.close);
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(page.reset);
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(page.close);
  });

  it(`on a laptop the drawer does not call itself modal (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    expect(page.dialog.getAttribute('aria-labelledby')).toBe(
      'source-chain-title',
    );
    expect(page.dialog.hasAttribute('aria-modal')).toBe(false);
  });

  it(`on a laptop Escape closes the drawer and gives the focus back to its opener (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    fireEvent.keyDown(page.close, { key: 'Escape' });
    expect(page.has('[role="dialog"]')).toBe(false);
    expect(document.activeElement).toBe(page.opener);
    expect(page.has('[data-scene="area"]')).toBe(true);
    expect(page.has('[data-context-family="night_lights"]')).toBe(true);
  });

  it(`on a laptop Escape from Reset closes the drawer too and gives the focus back to its opener (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    tab();
    expect(document.activeElement).toBe(page.reset);
    fireEvent.keyDown(page.reset, { key: 'Escape' });
    expect(page.has('[role="dialog"]')).toBe(false);
    expect(document.activeElement).toBe(page.opener);
    expect(page.has('[data-scene="area"]')).toBe(true);
  });

  it(`on a laptop Reset keeps the focus when the page renders again under the open drawer (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    page.reset.focus();
    page.view.rerender(<MountedPublicShell extractUrl={null} />);
    expect(page.find('[role="dialog"]')).toBe(page.dialog);
    expect(document.activeElement).toBe(page.reset);
  });

  it(`on a laptop Reset with no drawer open starts over as before and leaves the focus where it was (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    fireEvent.keyDown(page.close, { key: 'Escape' });
    expect(page.has('[role="dialog"]')).toBe(false);
    expect(page.bar.querySelector('[inert]')).toBeNull();
    const other = page.find('[data-control="language"]');
    other.focus();
    await press(page.reset);
    expectStartedOver(page, language);
    expect(other.isConnected).toBe(true);
    expect(document.activeElement).toBe(other);
  });

  it(`below 1200 px the drawer stays a modal sheet and Reset is out of reach (${language})`, async () => {
    const page = await openDrawer(language, SHEET);
    expectModalSheet(page);
    expect(document.activeElement).toBe(page.close);
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(page.close);
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(page.close);
    // A focus outside the sheet is taken back into it, in both directions.
    page.reset.focus();
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(page.close);
    page.reset.focus();
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(page.close);
  });

  it(`with no window size to read the drawer stays a modal sheet (${language})`, async () => {
    const page = await openDrawer(language, null);
    expect(globalThis.matchMedia).toBeUndefined();
    expectModalSheet(page);
  });

  it(`a window resized under the open drawer follows the rule of its new size and keeps the drawer open (${language})`, async () => {
    const page = await openDrawer(language, SHEET);
    const fact = page.dialog.getAttribute('data-fact-id');
    expectModalSheet(page);
    act(() => page.resize!(LAPTOP));
    expect(page.find('[role="dialog"]')).toBe(page.dialog);
    expect(page.dialog.getAttribute('data-fact-id')).toBe(fact);
    expect(page.reset.closest('[inert]')).toBeNull();
    expect(page.dialog.hasAttribute('aria-modal')).toBe(false);
    expect(reachable(page)).toEqual([page.reset]);
    expect(document.activeElement).toBe(page.close);
    tab();
    expect(document.activeElement).toBe(page.reset);
    // Smaller again: the bar is held as a whole, and the focus is in the sheet.
    act(() => page.resize!(SHEET));
    expect(page.find('[role="dialog"]')).toBe(page.dialog);
    expect(page.dialog.getAttribute('data-fact-id')).toBe(fact);
    expectModalSheet(page);
    expect(document.activeElement).toBe(page.close);
    act(() => page.resize!(WIDER));
    expect(page.find('[role="dialog"]')).toBe(page.dialog);
    expect(page.dialog.hasAttribute('aria-modal')).toBe(false);
    expect(reachable(page)).toEqual([page.reset]);
  });
}

/** The drawer with two controls of its own, beside one invented control. */
function Beside({
  language,
  free,
  open = true,
}: {
  language: Language;
  free: boolean;
  open?: boolean;
}) {
  const control = useRef<HTMLButtonElement>(null);
  return (
    <>
      <button type="button" ref={control} data-part="free">
        INVENTED-control
      </button>
      {open && (
        <SourceChainDrawer
          factId={factId(0)}
          registry={contextRegistry()}
          language={language}
          receiptHref="/INVENTED-receipt"
          outside={free ? control : undefined}
          onClose={() => undefined}
        />
      )}
    </>
  );
}

function beside(language: Language, free: boolean) {
  const view = render(<Beside language={language} free={free} />);
  const find = (selector: string) =>
    view.container.querySelector<HTMLElement>(selector)!;
  return {
    dialog: find('[role="dialog"]'),
    close: find('.drawer-close'),
    receipt: find('a[data-part="receipt"]'),
    outside: find('[data-part="free"]'),
  };
}

for (const language of LANGUAGES) {
  it(`walks a drawer of two controls and the free control as one ring, and leaves a Tab in the middle to the browser (${language})`, () => {
    const { dialog, close, receipt, outside } = beside(language, true);
    expect(document.activeElement).toBe(close);
    // Forwards: Close, the receipt, the free control, Close.
    expect(tab()).toBe(true);
    receipt.focus();
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(outside);
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(close);
    // Backwards: Close, the free control, the receipt, Close.
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(outside);
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(receipt);
    expect(tab(true)).toBe(true);
    expect(dialog.hasAttribute('aria-modal')).toBe(false);
  });

  it(`takes the focus when it opens, also when the free control held it (${language})`, () => {
    const view = render(<Beside language={language} free open={false} />);
    const find = (selector: string) =>
      view.container.querySelector<HTMLElement>(selector);
    find('[data-part="free"]')!.focus();
    expect(document.activeElement).toBe(find('[data-part="free"]'));
    view.rerender(<Beside language={language} free />);
    expect(find('.drawer-close')).not.toBeNull();
    expect(document.activeElement).toBe(find('.drawer-close'));
  });

  it(`takes a focus that is on neither the drawer nor the free control back into the ring, forwards and backwards (${language})`, () => {
    const { close, receipt, outside } = beside(language, true);
    // A press on the held page leaves the focus on the page's body.
    close.blur();
    expect(document.activeElement).toBe(document.body);
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(close);
    close.blur();
    expect(document.activeElement).toBe(document.body);
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(receipt);
    // The ring goes on from there: the free control is still its next stop.
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(outside);
  });

  it(`without a free control the drawer keeps Tab inside itself and stays modal, as before (${language})`, () => {
    const { dialog, close, receipt, outside } = beside(language, false);
    expect(dialog.getAttribute('aria-modal')).toBe('true');
    expect(document.activeElement).toBe(close);
    expect(tab()).toBe(true);
    receipt.focus();
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(close);
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(receipt);
    expect(tab(true)).toBe(true);
    outside.focus();
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(close);
    outside.focus();
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(receipt);
  });
}

/** The bar of the opening alone; each part by its name and whether it is held. */
function openingBar(
  language: Language,
  state: { inert?: boolean; resetFree?: boolean },
) {
  const view = render(
    <TopBar
      language={language}
      theme="light"
      paused={false}
      onTheme={() => undefined}
      onMotion={() => undefined}
      onLanguage={() => undefined}
      onReset={() => undefined}
      onGazetteer={() => undefined}
      askKey={0}
      opening
      {...state}
    />,
  );
  const bar = view.container.querySelector<HTMLElement>(
    '[data-part="topbar"]',
  )!;
  return {
    held: bar.hasAttribute('inert'),
    parts: [...bar.children].map((part) => [
      part.getAttribute('data-control') ?? part.className,
      part.hasAttribute('inert'),
    ]),
  };
}

for (const language of LANGUAGES) {
  it(`in the opening the bar holds its display controls and the language button and leaves Reset free (${language})`, () => {
    expect(openingBar(language, { inert: true, resetFree: true })).toEqual({
      held: false,
      parts: [
        ['display-controls', true],
        ['language', true],
        ['reset', false],
      ],
    });
  });

  it(`a bar whose Reset is not free is inert as a whole, and a bar with no open drawer holds nothing (${language})`, () => {
    const untouched = [
      ['display-controls', false],
      ['language', false],
      ['reset', false],
    ];
    expect(openingBar(language, { inert: true })).toEqual({
      held: true,
      parts: untouched,
    });
    cleanup();
    expect(openingBar(language, { resetFree: true })).toEqual({
      held: false,
      parts: untouched,
    });
    cleanup();
    expect(openingBar(language, { inert: false, resetFree: true })).toEqual({
      held: false,
      parts: untouched,
    });
  });
}

/** The least laptop width; the last width of the sheet has its case above. */
const EDGE = 1200;

for (const language of LANGUAGES) {
  it(`at 1200 px, the least laptop width, Reset is free and the drawer is not modal (${language})`, async () => {
    const page = await openDrawer(language, EDGE);
    expect(page.bar.hasAttribute('inert')).toBe(false);
    expect(page.reset.closest('[inert]')).toBeNull();
    expect(page.dialog.hasAttribute('aria-modal')).toBe(false);
    expect(reachable(page)).toEqual([page.reset]);
  });
}

/** A width between two whole numbers, as display scaling and zoom give it. */
const BETWEEN = 1199.5;

/** The rule from 1200 px: Reset alone is live beside a drawer that is not modal. */
function expectFreeReset(page: Page) {
  expect(page.bar.hasAttribute('inert')).toBe(false);
  expect(page.reset.closest('[inert]')).toBeNull();
  expect(page.dialog.hasAttribute('aria-modal')).toBe(false);
  expect(reachable(page)).toEqual([page.reset]);
}

for (const language of LANGUAGES) {
  it(`at 1199.5 px, a fraction below the least laptop width, the drawer is the modal sheet and Tab stays inside it (${language})`, async () => {
    const page = await openDrawer(language, BETWEEN);
    expectModalSheet(page);
    expect(document.activeElement).toBe(page.close);
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(page.close);
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(page.close);
  });

  it(`a window that crosses 1200 px from 1199.5 px and back keeps the same drawer and has the rule of each width (${language})`, async () => {
    const page = await openDrawer(language, BETWEEN);
    const fact = page.dialog.getAttribute('data-fact-id');
    const expectSameDrawer = () => {
      expect(page.find('[role="dialog"]')).toBe(page.dialog);
      expect(page.dialog.getAttribute('data-fact-id')).toBe(fact);
    };
    expectModalSheet(page);
    act(() => page.resize!(EDGE));
    expectSameDrawer();
    expectFreeReset(page);
    // The focus on Reset, then a fraction below 1200 px: the sheet takes it.
    page.reset.focus();
    expect(document.activeElement).toBe(page.reset);
    act(() => page.resize!(BETWEEN));
    expectSameDrawer();
    expectModalSheet(page);
    expect(document.activeElement).toBe(page.close);
    expect(tab()).toBe(false);
    expect(document.activeElement).toBe(page.close);
    expect(tab(true)).toBe(false);
    expect(document.activeElement).toBe(page.close);
    act(() => page.resize!(EDGE));
    expectSameDrawer();
    expectFreeReset(page);
  });

  it(`listens to the sheet's query and to the drawer's own, and stops both when the page goes (${language})`, async () => {
    const add = vi.spyOn(EventTarget.prototype, 'addEventListener');
    const remove = vi.spyOn(EventTarget.prototype, 'removeEventListener');
    /** The media lists that were given, or relieved of, a change listener. */
    const heard = (spy: typeof add) =>
      spy.mock.calls
        .map(([type, listener], index) => ({
          media: (spy.mock.contexts[index] as { media?: string }).media,
          type,
          listener,
        }))
        .filter((call) => call.media !== undefined && call.type === 'change');
    /** One order for both sides: React may stop one listener before another. */
    const byMedia = (calls: ReturnType<typeof heard>) =>
      [...calls].sort((a, b) => (a.media ?? '').localeCompare(b.media ?? ''));
    const page = await openDrawer(language, LAPTOP);
    const added = heard(add);
    expect(added.map((call) => call.media).sort()).toEqual([
      '(max-width: 1199px)',
      '(min-width: 1200px)',
      '(min-width: 768px) and (min-height: 501px)',
    ]);
    expect(heard(remove)).toEqual([]);
    page.view.unmount();
    expect(byMedia(heard(remove))).toEqual(byMedia(added));
  });
}

/** The bar's box by scene and language, in invented pixels from the window's top. */
const BAR_BOTTOM = { opening: 64, area: 56 } as const;
const BAR_EDGE = '--eii-bar-edge';

for (const language of LANGUAGES) {
  it(`gives the stylesheet the bar's measured lower edge, renews it for a new scene, language, bar size and window, and takes it away with the page (${language})`, async () => {
    let taller = 0;
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(
      function (this: Element) {
        if (!this.matches('[data-part="topbar"]')) return new DOMRect();
        const scene = this.closest<HTMLElement>('[data-opening-scene]')?.dataset
          .openingScene as keyof typeof BAR_BOTTOM | undefined;
        // A bar taken off its page keeps a box here, so that a listener left
        // behind would still write an edge.
        const bottom = scene ? BAR_BOTTOM[scene] : 44;
        const height =
          44 + taller + (this.getAttribute('dir') === 'rtl' ? 6 : 0);
        return new DOMRect(0, bottom - 44, 320, height);
      },
    );
    const observed: { target: Element; renew: () => void; ended: boolean }[] =
      [];
    vi.stubGlobal(
      'ResizeObserver',
      class {
        private readonly own: typeof observed = [];
        constructor(private readonly renew: () => void) {}
        observe(target: Element) {
          const entry = { target, renew: this.renew, ended: false };
          this.own.push(entry);
          observed.push(entry);
        }
        disconnect() {
          for (const entry of this.own) entry.ended = true;
        }
      },
    );
    const page = await openDrawer(language, LAPTOP);
    const root = page.find('.mounted-opening');
    const edge = () => root.style.getPropertyValue(BAR_EDGE);
    const turned = language === 'ar' ? 6 : 0;
    // The area page: the bar's own row.
    expect(root.dataset.openingScene).toBe('area');
    expect(edge()).toBe(`${BAR_BOTTOM.area + turned}px`);
    // A new scene: Reset brings the opening and its floating bar.
    await press(page.reset);
    expect(root.dataset.openingScene).toBe('opening');
    expect(edge()).toBe(`${BAR_BOTTOM.opening + turned}px`);
    // The bar changes its size: its observer renews the edge.
    const watching = observed.filter(
      (entry) => entry.target === page.bar && !entry.ended,
    );
    expect(watching).toHaveLength(1);
    taller = 20;
    expect(edge()).toBe(`${BAR_BOTTOM.opening + turned}px`);
    act(() => watching[0]!.renew());
    expect(edge()).toBe(`${BAR_BOTTOM.opening + turned + 20}px`);
    // The window changes.
    taller = 8;
    act(() => {
      window.dispatchEvent(new Event('resize'));
    });
    expect(edge()).toBe(`${BAR_BOTTOM.opening + turned + 8}px`);
    // The other language.
    await press(page.find('[data-control="language"]'));
    const other = language === 'ar' ? 0 : 6;
    expect(page.bar.getAttribute('dir')).toBe(
      language === 'ar' ? 'ltr' : 'rtl',
    );
    expect(edge()).toBe(`${BAR_BOTTOM.opening + other + 8}px`);
    // The page goes: no observer, no listener, no property.
    page.view.unmount();
    expect(observed.filter((entry) => entry.target === page.bar)).not.toEqual(
      [],
    );
    expect(
      observed.filter((entry) => entry.target === page.bar && !entry.ended),
    ).toEqual([]);
    expect(edge()).toBe('');
    taller = 30;
    window.dispatchEvent(new Event('resize'));
    expect(edge()).toBe('');
  });

  it(`writes no edge while the bar has no box to measure, so the stylesheet's own sum stands (${language})`, async () => {
    const page = await openDrawer(language, LAPTOP);
    expect(page.bar.getBoundingClientRect().height).toBe(0);
    expect(page.find('.mounted-opening').style.getPropertyValue(BAR_EDGE)).toBe(
      '',
    );
    expect(page.find('.mounted-opening').hasAttribute('style')).toBe(false);
  });
}
