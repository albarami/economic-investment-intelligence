// @vitest-environment jsdom
/**
 * S3-T16 boxes 5 and 15: the swipe shows two scenario states from tested code
 * or two fixed imagery-history views, every numeral in a Fact chip, and the GIS
 * centre's source line while a history view is on. The history views are an
 * invented fixture: S2-T19's views are not on this base.
 */
import { cleanup, fireEvent, render, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { HeightCredits } from '../../src/stage/HeightCredits';
import {
  Swipe,
  swipeStates,
  type HistoryComparison,
} from '../../src/stage/Swipe';
import type { Fact } from '../../src/facts/types';
import type { TextSegment } from '../../src/stage/layers/payload';
import {
  completeInput,
  factId,
  makeBinding,
  makeFact,
  makeLineage,
  makeSource,
  registryFrom,
} from '../fixtures/facts';

import {
  releasedHistory,
  singleDateHistory,
} from '../fixtures/released-history';

afterEach(cleanup);

const DIGIT = /\p{Nd}/u;

function scenarioRegistry(
  classes: readonly ('public' | 'user_input')[] = ['public', 'user_input'],
  second: Partial<Fact> = {},
) {
  return registryFrom({
    ...completeInput(),
    facts: [0, 1].map((index) =>
      makeBinding({
        fact: makeFact({
          fact_id: factId(index),
          value: index === 0 ? 48 : 52,
          geography: { kind: 'user_scenario', area_id: 'SYN-area' },
          input_classes: [...classes],
          ...(index === 1 ? second : {}),
        }),
      }),
    ),
    lineages: [makeLineage({ inputClasses: [...classes] })],
    sources: [makeSource({ kind: 'reviewed_config' })],
  });
}

const plain = (value: string): TextSegment[] => [
  { kind: 'plain', text: value },
];

function history(): HistoryComparison {
  return releasedHistory();
}

/** Planted-violation detector: a numeral in a text node outside a chip. */
function numeralOutsideChip(root: HTMLElement): boolean {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!DIGIT.test(node.textContent ?? '')) continue;
    if (!node.parentElement?.closest('[data-fact-chip]')) return true;
  }
  return false;
}

function gisLineAbsent(root: HTMLElement): boolean {
  const line = root.querySelector('[data-credit="gis_imagery_history"]');
  return !line || !(line.textContent ?? '').startsWith('Source: SYN publisher');
}

describe('imagery-history swipe', () => {
  it('shows two fixed views with the GIS source line and no loose numeral', () => {
    const view = render(
      <Swipe
        language="en"
        comparison={history()}
        registry={scenarioRegistry()}
        onOpen={() => undefined}
      />,
    );
    expect(view.getByRole('group', { name: 'Upper image' })).toBeTruthy();
    expect(view.getByRole('group', { name: 'Lower image' })).toBeTruthy();
    expect(gisLineAbsent(view.container)).toBe(false);
    expect(numeralOutsideChip(view.container)).toBe(false);
    const images = [...view.container.querySelectorAll('img')].map((img) => [
      img.getAttribute('data-history-image'),
      img.getAttribute('src'),
      img.getAttribute('alt'),
    ]);
    expect(images).toEqual([
      ['SYN-view-a', '/imagery-history/SYN-view-a.webp', 'Upper image'],
      ['SYN-view-b', '/imagery-history/SYN-view-b.webp', 'Lower image'],
    ]);
    for (const name of ['Upper image', 'Lower image']) {
      const group = view.getByRole('group', { name });
      expect(group.querySelector('img')).toBeTruthy();
      expect(group.querySelector('[data-fact-chip]')).toBeTruthy();
    }
    fireEvent.click(view.getByRole('button', { name: 'Show lower image' }));
    expect(
      view
        .getByRole('button', { name: 'Show lower image' })
        .getAttribute('aria-pressed'),
    ).toBe('true');
    fireEvent.click(view.getByRole('button', { name: 'Reset comparison' }));
    expect(
      view
        .getByRole('button', { name: 'Show upper image' })
        .getAttribute('aria-pressed'),
    ).toBe('true');
  });

  it('renders in Arabic right to left with no loose numeral', () => {
    const view = render(
      <Swipe
        language="ar"
        comparison={history()}
        registry={scenarioRegistry()}
        onOpen={() => undefined}
      />,
    );
    const section = view.container.querySelector('section');
    expect(section?.getAttribute('dir')).toBe('rtl');
    expect(numeralOutsideChip(view.container)).toBe(false);
  });

  it('fails a planted numeral outside a chip', () => {
    const view = render(
      <Swipe
        language="en"
        comparison={history()}
        registry={scenarioRegistry()}
        onOpen={() => undefined}
      />,
    );
    const planted = view.container.cloneNode(true) as HTMLElement;
    planted.querySelector('p')?.append(document.createTextNode(' 7'));
    expect(numeralOutsideChip(planted)).toBe(true);
  });

  it('fails a planted view without the GIS source line', () => {
    const view = render(
      <Swipe
        language="en"
        comparison={history()}
        registry={scenarioRegistry()}
        onOpen={() => undefined}
      />,
    );
    const planted = view.container.cloneNode(true) as HTMLElement;
    planted.querySelector('[data-credit="gis_imagery_history"]')?.remove();
    expect(gisLineAbsent(planted)).toBe(true);
  });

  it('draws nothing when the GIS source line is refused', () => {
    const changed = history();
    changed.source = { ...changed.source, attribution: [] };
    const view = render(
      <Swipe
        language="en"
        comparison={changed}
        registry={scenarioRegistry()}
        onOpen={() => undefined}
      />,
    );
    expect(view.container.querySelector('section')).toBeNull();
  });
});

describe('swipe states come only from tested code', () => {
  it('accepts the scenario pair and the fixed history pair', () => {
    const registry = scenarioRegistry();
    expect(
      swipeStates(
        {
          kind: 'scenario',
          baselineFactId: factId(0),
          changedFactId: factId(1),
        },
        registry,
      ).kind,
    ).toBe('scenario');
    expect(swipeStates(history(), registry).kind).toBe('imagery-history');
  });

  const pair = {
    kind: 'scenario',
    baselineFactId: factId(0),
    changedFactId: factId(1),
  } as const;

  it('refuses a ready scenario state that is not a user input', () => {
    const registry = scenarioRegistry(['public']);
    const resolved = registry.resolve(factId(1));
    expect(resolved.status).toBe('ready');
    if (resolved.status !== 'ready') return;
    expect(resolved.display).toBe('value');
    expect(resolved.binding.fact.geography.kind).toBe('user_scenario');
    expect(swipeStates(pair, registry)).toEqual({
      kind: 'refused',
      reason: 'scenario_state_untested',
    });
  });

  it('refuses a scenario state that does not resolve', () => {
    expect(
      swipeStates(
        { ...pair, changedFactId: 'SYN-fact-absent' },
        scenarioRegistry(),
      ),
    ).toEqual({ kind: 'refused', reason: 'scenario_state_untested' });
  });

  it('refuses a ready scenario state whose value is withheld', () => {
    const registry = scenarioRegistry(undefined, { provenance: 'suppressed' });
    const resolved = registry.resolve(factId(1));
    expect(resolved.status === 'ready' && resolved.display).toBe('withheld');
    expect(swipeStates(pair, registry)).toEqual({
      kind: 'refused',
      reason: 'scenario_state_untested',
    });
  });

  it('refuses a ready scenario state outside the user scenario geography', () => {
    const registry = scenarioRegistry(undefined, {
      geography: { kind: 'national' },
    });
    const resolved = registry.resolve(factId(1));
    expect(resolved.status === 'ready' && resolved.display).toBe('value');
    expect(swipeStates(pair, registry)).toEqual({
      kind: 'refused',
      reason: 'scenario_state_untested',
    });
  });

  it('refuses one scenario state shown twice', () => {
    expect(
      swipeStates(
        {
          kind: 'scenario',
          baselineFactId: factId(0),
          changedFactId: factId(0),
        },
        scenarioRegistry(),
      ),
    ).toEqual({ kind: 'refused', reason: 'swipe_states_same' });
  });

  it('refuses a history view outside the fixed list', () => {
    expect(
      swipeStates(
        { ...history(), afterViewId: 'SYN-view-z' },
        scenarioRegistry(),
      ),
    ).toEqual({ kind: 'refused', reason: 'history_view_unknown' });
  });

  it('refuses one history view shown twice', () => {
    expect(
      swipeStates(
        { ...history(), afterViewId: 'SYN-view-a' },
        scenarioRegistry(),
      ),
    ).toEqual({ kind: 'refused', reason: 'swipe_states_same' });
  });

  it('refuses a history view with a malformed capture date', () => {
    const changed = history();
    changed.views = [
      changed.views[0],
      { ...changed.views[1], capturedOn: 'spring' },
    ];
    expect(swipeStates(changed, scenarioRegistry())).toEqual({
      kind: 'refused',
      reason: 'history_view_date_invalid',
    });
  });

  it('refuses an impossible capture date that the pattern alone accepts', () => {
    const changed = history();
    changed.views = [
      changed.views[0],
      { ...changed.views[1], capturedOn: '2025-02-29' },
    ];
    expect(swipeStates(changed, scenarioRegistry())).toEqual({
      kind: 'refused',
      reason: 'history_view_date_invalid',
    });
  });

  it('accepts a valid leap-day capture date', () => {
    const changed = history();
    changed.views = [
      changed.views[0],
      { ...changed.views[1], capturedOn: '2024-02-29' },
    ];
    expect(swipeStates(changed, scenarioRegistry()).kind).toBe(
      'imagery-history',
    );
  });

  it.each([
    ['a remote address', 'https://imagery.invalid/SYN-view-b.webp'],
    ['a protocol-relative address', '//imagery.invalid/SYN-view-b.webp'],
    ['a parent-folder step', '/imagery-history/../SYN-view-b.webp'],
    ['a relative path', 'imagery-history/SYN-view-b.webp'],
    ['a non-picture file', '/imagery-history/SYN-view-b.svg'],
    ['an empty reference', ''],
  ])('refuses a history view image with %s', (_name, image) => {
    const changed = history();
    changed.views = [changed.views[0], { ...changed.views[1], image }];
    expect(swipeStates(changed, scenarioRegistry())).toEqual({
      kind: 'refused',
      reason: 'history_view_image_invalid',
    });
  });

  it('refuses two history views that show the same picture', () => {
    const changed = history();
    changed.views = [
      changed.views[0],
      { ...changed.views[1], image: changed.views[0].image },
    ];
    expect(swipeStates(changed, scenarioRegistry())).toEqual({
      kind: 'refused',
      reason: 'swipe_states_same',
    });
  });

  it('refuses a history pair whose GIS source line is refused', () => {
    const changed = history();
    changed.source = { ...changed.source, retrievalDate: 'later' };
    expect(swipeStates(changed, scenarioRegistry())).toEqual({
      kind: 'refused',
      reason: 'gis_retrieval_date_invalid',
    });
  });
});

describe('height credits on the map', () => {
  function creditMissing(root: HTMLElement, sourceId: string, words: string) {
    const line = root.querySelector(`[data-credit="${sourceId}"]`);
    return !line || !(line.textContent ?? '').includes(words);
  }

  it.each(['en', 'ar'] as const)('shows both height credits (%s)', (lang) => {
    const view = render(
      <HeightCredits
        language={lang}
        drawn={['bldg_3dglobfp', 'bldg_wsf3d']}
        inputs={{
          bldg_3dglobfp: { retrievalDate: '2026-11-15', recordId: 'SYN-g' },
          bldg_wsf3d: {
            retrievalDate: '2026-11-15',
            recordId: 'SYN-w',
            editionYear: '2023',
            landingPage: 'https://wsf3d-landing.invalid/',
          },
        }}
      />,
    );
    expect(
      creditMissing(view.container, 'bldg_3dglobfp', 'Che et al. 2024'),
    ).toBe(false);
    const publisher =
      lang === 'ar'
        ? 'WSF 3D، المركز الألماني للفضاء الجوي (DLR)، CC BY 4.0'
        : 'WSF 3D, German Aerospace Center (DLR), CC BY 4.0';
    expect(creditMissing(view.container, 'bldg_wsf3d', publisher)).toBe(false);
    expect(numeralOutsideChip(view.container)).toBe(false);
    const name =
      lang === 'ar'
        ? 'صفحة الناشر لهذه البيانات'
        : 'Publisher’s page for this data';
    const links = view.queryAllByRole('link', { name });
    expect(links.map((link) => link.textContent)).toEqual([name]);
    expect(links.map((link) => link.getAttribute('href'))).toEqual([
      'https://wsf3d-landing.invalid/',
    ]);
    expect(links[0].closest('[data-credit="bldg_wsf3d"]')).toBeTruthy();
    const noGlobfp = view.container.cloneNode(true) as HTMLElement;
    noGlobfp.querySelector('[data-credit="bldg_3dglobfp"]')?.remove();
    expect(creditMissing(noGlobfp, 'bldg_3dglobfp', 'Che et al. 2024')).toBe(
      true,
    );
    const noWsf = view.container.cloneNode(true) as HTMLElement;
    noWsf.querySelector('[data-credit="bldg_wsf3d"]')?.remove();
    expect(creditMissing(noWsf, 'bldg_wsf3d', publisher)).toBe(true);
  });

  it('names the refusal when a drawn fallback has no credit input', () => {
    const view = render(
      <HeightCredits language="en" drawn={['bldg_wsf3d']} inputs={{}} />,
    );
    expect(
      view.container
        .querySelector('[data-height-credit-refused]')
        ?.getAttribute('data-height-credit-refused'),
    ).toBe('wsf3d_credit_absent');
  });
});

describe('released imagery date choices', () => {
  const mount = (comparison = history(), language: 'en' | 'ar' = 'en') =>
    render(
      <Swipe
        language={language}
        comparison={comparison}
        registry={scenarioRegistry()}
        onOpen={() => undefined}
      />,
    );

  for (const language of ['en', 'ar'] as const) {
    it(`names pictures, buttons and dates from upper to lower in ${language}`, () => {
      const { container } = mount(history(), language);
      const arabic = language === 'ar';
      const pictures = arabic
        ? ['الصورة العليا', 'الصورة السفلى']
        : ['Upper image', 'Lower image'];
      const images = [...container.querySelectorAll('img')];
      expect(images.map((image) => image.alt)).toEqual(pictures);
      expect(
        images.map((image) =>
          image.closest('[role="group"]')?.getAttribute('aria-label'),
        ),
      ).toEqual(pictures);
      expect(
        [...container.querySelectorAll('button[aria-pressed]')].map(
          (button) => button.textContent,
        ),
      ).toEqual(
        arabic
          ? ['عرض الصورة العليا', 'عرض الصورة السفلى']
          : ['Show upper image', 'Show lower image'],
      );
      expect(
        [...container.querySelectorAll('legend')].map(
          (legend) => legend.textContent,
        ),
      ).toEqual(
        arabic
          ? ['تاريخ الصورة العليا', 'تاريخ الصورة السفلى']
          : ['Upper image date', 'Lower image date'],
      );
    });
  }

  it('offers any distinct pair of four dates independently on either side', () => {
    const input = history();
    const view = mount(input);
    const left = within(view.getByRole('group', { name: 'Upper image date' }));
    const right = within(view.getByRole('group', { name: 'Lower image date' }));
    const choices = (group: typeof left) =>
      group.getAllByRole('radio') as HTMLInputElement[];
    expect(choices(left)).toHaveLength(4);
    expect(choices(right)).toHaveLength(4);
    for (const [i, first] of input.views.entries()) {
      for (const [j, second] of input.views.entries()) {
        if (i === j) continue;
        // Move the right away first if it currently holds the desired left.
        if (choices(right)[i].checked) fireEvent.click(choices(right)[j]);
        fireEvent.click(choices(left)[i]);
        expect(choices(left)[i].checked).toBe(true);
        fireEvent.click(choices(right)[j]);
        expect(choices(left)[i].checked).toBe(true);
        expect(choices(right)[j].checked).toBe(true);
        expect(
          [...view.container.querySelectorAll('img')].map((el) =>
            el.getAttribute('data-history-image'),
          ),
        ).toEqual([first.viewId, second.viewId]);
      }
    }
  });

  it('refuses the same date even with distinct view identities', () => {
    const input = history();
    input.views = [
      input.views[0],
      { ...input.views[1], capturedOn: input.views[0].capturedOn },
    ];
    expect(swipeStates(input, scenarioRegistry())).toEqual({
      kind: 'refused',
      reason: 'swipe_states_same',
    });
  });

  it('disables the other side date and preserves both choices on a refused change', () => {
    const view = mount();
    const left = within(
      view.getByRole('group', { name: 'Upper image date' }),
    ).getAllByRole('radio') as HTMLInputElement[];
    const right = within(
      view.getByRole('group', { name: 'Lower image date' }),
    ).getAllByRole('radio') as HTMLInputElement[];
    expect(left[1].disabled).toBe(true);
    expect(right[0].disabled).toBe(true);
    fireEvent.click(left[1]);
    expect(left[0].checked).toBe(true);
    expect(right[1].checked).toBe(true);
  });

  it('refuses an unverified entry in the offered list before showing a picture', () => {
    const input = history();
    input.views = input.views.map((v, i) =>
      i === 3 ? { ...v, sha256: 'e'.repeat(64) } : v,
    );
    expect(swipeStates(input, scenarioRegistry())).toEqual({
      kind: 'refused',
      reason: 'history_view_unverified',
    });
    const view = mount(input);
    expect(view.container.querySelector('img')).toBeNull();
    expect(view.queryAllByRole('radio')).toHaveLength(0);
  });

  it.each([singleDateHistory(), { ...history(), views: [] }])(
    'shows missing coverage without a picture',
    (input) => {
      const view = mount(input);
      expect(view.getByRole('status').textContent).toBe(
        'Imagery comparison unavailable: this release does not contain distinct verified imagery dates for this place.',
      );
      expect(view.container.querySelector('img')).toBeNull();
    },
  );

  it.each(['publisher', 'service', 'terms', 'basis'] as const)(
    'refuses a missing %s credit field',
    (field) => {
      const input = history();
      input.views = input.views.map((v, i) =>
        i === 0 ? { ...v, credit: { ...v.credit, [field]: [] } } : v,
      );
      expect(swipeStates(input, scenarioRegistry())).toEqual({
        kind: 'refused',
        reason: 'history_credit_absent',
      });
    },
  );

  it('refuses a blank credit field through the existing source-line validator', () => {
    const input = history();
    input.views = input.views.map((v, i) =>
      i === 0 ? { ...v, credit: { ...v.credit, terms: plain(' ') } } : v,
    );
    expect(swipeStates(input, scenarioRegistry())).toEqual({
      kind: 'refused',
      reason: 'gis_source_line_absent',
    });
  });

  it('refuses malformed verified identities even if the release map repeats them', () => {
    const input = history();
    input.views = input.views.map((v, i) =>
      i === 0 ? { ...v, sha256: 'not-a-hash' } : v,
    );
    input.releasedIdentities = {
      ...input.releasedIdentities,
      [input.views[0].viewId]: 'not-a-hash',
    };
    expect(swipeStates(input, scenarioRegistry())).toEqual({
      kind: 'refused',
      reason: 'history_view_unverified',
    });
  });

  it('keeps each displayed picture credit visible, including after changing a date', () => {
    const view = mount();
    const credit = (name: string, suffix: string) => {
      const group = within(view.getByRole('group', { name }));
      for (const field of ['publisher', 'service', 'terms', 'basis']) {
        const element = group.getByText(`SYN ${field} ${suffix}`);
        expect(element).toBeTruthy();
        for (
          let ancestor: HTMLElement | null = element;
          ancestor;
          ancestor = ancestor.parentElement
        ) {
          expect(ancestor.hidden).toBe(false);
          expect(ancestor.getAttribute('aria-hidden')).not.toBe('true');
          expect(getComputedStyle(ancestor).display).not.toBe('none');
          if (ancestor === view.container.querySelector('section')) break;
        }
      }
    };
    credit('Upper image', 'a');
    credit('Lower image', 'b');
    const right = within(
      view.getByRole('group', { name: 'Lower image date' }),
    ).getAllByRole('radio');
    fireEvent.click(right[3]);
    credit('Lower image', 'd');
    expect(numeralOutsideChip(view.container)).toBe(false);
  });

  it('leaves the date unchanged when the keyboard has no available target', () => {
    const view = mount();
    const group = view.getByRole('group', { name: 'Lower image date' });
    const radio = within(group).getAllByRole('radio')[2];
    const errors: string[] = [];
    const capture = (event: ErrorEvent) => {
      errors.push(event.message);
      event.preventDefault();
    };
    const inputs = vi.spyOn(group, 'querySelectorAll').mockReturnValue([]);
    window.addEventListener('error', capture);
    try {
      fireEvent.keyDown(radio, { key: 'ArrowDown' });
      expect(errors).toEqual([]);
    } finally {
      window.removeEventListener('error', capture);
      inputs.mockRestore();
    }
    expect(
      (within(group).getAllByRole('radio')[1] as HTMLInputElement).checked,
    ).toBe(true);
  });

  it('provides labelled keyboard controls and RTL Arabic date chips', () => {
    const view = mount(history(), 'ar');
    expect(view.container.querySelector('section')?.dir).toBe('rtl');
    const group = view.getByRole('group', { name: 'تاريخ الصورة السفلى' });
    const radio = within(group).getAllByRole('radio')[2];
    radio.focus();
    expect(document.activeElement).toBe(radio);
    fireEvent.keyDown(radio, { key: 'ArrowDown' });
    expect(
      (within(group).getAllByRole('radio')[3] as HTMLInputElement).checked,
    ).toBe(true);
    expect(numeralOutsideChip(view.container)).toBe(false);
  });
});
