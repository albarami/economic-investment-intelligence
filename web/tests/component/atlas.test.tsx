// @vitest-environment jsdom
import { cleanup, fireEvent, render, act } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { readUseChoice, resetUseChoice } from '../../src/stage/layers/land-use';
import { MountedPublicShell } from '../../src/app/MountedPublicShell';

afterEach(() => {
  cleanup();
  resetUseChoice();
  vi.unstubAllGlobals();
  history.replaceState(null, '', '/');
});

async function atlas() {
  vi.stubGlobal('fetch', async () => new Response(null, { status: 404 }));
  const { container } = render(<MountedPublicShell extractUrl={null} />);
  await act(async () => {});
  return (selector: string) => container.querySelector<HTMLElement>(selector);
}

it('opens the site journey from Explore without picking a place or a size', async () => {
  const get = await atlas();
  expect(get('.atlas-brand')?.textContent ?? '').toContain('Qatar Atlas');
  fireEvent.click(get('[data-topics]')!);
  expect(get('[data-atlas-site]')).not.toBeNull();
  fireEvent.click(get('[data-atlas-site]')!);
  expect(document.activeElement).toBe(get('[data-picker="place"] input'));
  expect(get('[data-part="place-selected"]')).toBeNull();
  expect(get('[data-part="outline"]')).toBeNull();
});
it('keeps Explore and the draft on the language switch and returns to its trigger', async () => {
  const get = await atlas();
  fireEvent.change(get('input')!, { target: { value: 'INVENTED' } });
  fireEvent.click(get('[data-topics]')!);
  fireEvent.click(get('[data-control="language"]')!);
  expect(get('.atlas-brand')?.textContent ?? '').toContain('أطلس قطر');
  expect(get('[data-atlas-site]')?.textContent).toBe('اختيار الموقع');
  fireEvent.keyDown(document, { key: 'Escape' });
  expect(document.activeElement).toBe(get('[data-topics]'));
  expect(get('input')).toHaveProperty('value', 'INVENTED');
});

it('offers shop, hotel and factory first and never prints origin labels', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-topics]')!);
  expect(get('.opening-topics')?.textContent).not.toMatch(/\bpublic\b/i);
  expect(
    [...document.querySelectorAll('[data-group]')]
      .slice(0, 3)
      .map((el) => el.getAttribute('data-group')),
  ).toEqual(['opening.shop', 'opening.hotels', 'opening.factory']);
});

it('keeps a missed question editable and offers working starts with no guessed match', async () => {
  const get = await atlas();
  const input = get('input')!;
  fireEvent.change(input, { target: { value: 'SYN-Orchid?' } });
  fireEvent.submit(input.closest('form')!);
  expect(get('[data-choice]')).toBeNull();
  expect(get('input')).toHaveProperty('value', 'SYN-Orchid?');
  expect(get('[data-recover="land_prices"]')?.textContent).toBe(
    'I need a site for my shop. What are land prices by district?',
  );
  fireEvent.click(get('[data-recover="land_prices"]')!);
  expect(get('[data-scene="area"]')).not.toBeNull();
});

it.each([
  ['shop', 'land_prices', 'sale_prices'],
  ['hotels', 'planned_rail', 'land_prices'],
  ['factory', 'electricity_growth', 'building_permits'],
])(
  'keeps the %s topic beside the map through a second question and Back',
  async (topic, first, next) => {
    const get = await atlas();
    fireEvent.click(get('[data-topics]')!);
    fireEvent.click(
      get('[data-group="opening.' + topic + '"] [data-topic="' + first + '"]')!,
    );
    expect(
      get('[data-part="reading-line"] [data-kind="subject"]')?.textContent,
    ).toBeTruthy();
    const note = get('[data-check]')!;
    expect(note.dataset.check).toBe('atlas.check.' + topic);
    expect(get('[data-next="' + next + '"]')?.textContent).toBeTruthy();
    fireEvent.click(get('[data-next="' + next + '"]')!);
    expect(get('[data-part="answer-page"]')?.dataset.question).toBe(next);
    fireEvent.click(get('[data-action="answer-back"]')!);
    expect(get('[data-part="answer-page"]')?.dataset.question).toBe(first);
    expect(get('[data-check]')?.dataset.check).toBe('atlas.check.' + topic);
    fireEvent.click(get('[data-action="answer-back"]')!);
    expect(get('[data-scene="opening"]')).not.toBeNull();
  },
);

it('retains an accepted place across typed offers and restores its period on Back', async () => {
  const get = await atlas();
  const type = (node: HTMLElement, words: string) => {
    fireEvent.change(node, { target: { value: words } });
    fireEvent.submit(node.closest('form')!);
  };
  type(get('.public-opening input')!, 'health centres in Doha?');
  expect(get('[data-choice="health_centres"]')).not.toBeNull();
  fireEvent.click(get('[data-choice="health_centres"]')!);
  const place = get('[data-kind="municipality"]')?.dataset.value;
  expect(place).toBe('doha');
  type(get('[data-follow] input')!, 'planned rail in the evening?');
  expect(get('[data-part="answer-page"]')?.dataset.question).toBe(
    'health_centres',
  );
  fireEvent.click(get('[data-follow] [data-choice="planned_rail"]')!);
  expect(get('[data-kind="municipality"]')?.dataset.value).toBe(place);
  expect(get('[data-kind="when"]')?.dataset.value).toBe('evening');
  fireEvent.click(get('[data-kind="municipality"] [data-action="remove"]')!);
  expect(get('[data-kind="municipality"]')).toBeNull();
  expect(get('[data-kind="when"]')?.dataset.value).toBe('evening');
  fireEvent.click(get('[data-action="answer-back"]')!);
  expect(get('[data-kind="municipality"]')?.dataset.value).toBe(place);
  expect(get('[data-kind="when"]')?.dataset.value).toBe('evening');
  fireEvent.click(get('[data-action="answer-back"]')!);
  expect(get('[data-kind="when"]')).toBeNull();
  expect(get('[data-kind="municipality"]')?.dataset.value).toBe(place);
  fireEvent.click(get('[data-control="reset"]')!);
  expect(get('.public-opening input')).toHaveProperty('value', '');
});

it('gives people by hour an explicit period preview and a related map', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-topics]')!);
  fireEvent.click(get('[data-topic="people_by_hour"]')!);
  expect(get('[data-preview=hours]')).not.toBeNull();
  expect(get('[data-preview] [data-fact-chip]')).toBeNull();
  fireEvent.click(get('[data-plan="friday"]')!);
  expect(get('[data-plan="friday"]')?.getAttribute('aria-pressed')).toBe(
    'true',
  );
  expect(get('[data-sentence] [data-choice="planned_rail"]')).not.toBeNull();
});
it('chooses commercial prices for the shop, then forgets the use on Start over', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-question="land_prices"]')!);
  expect(readUseChoice()).toEqual({ kind: 'chosen', key: 'CommercialPrices' });
  fireEvent.click(get('[data-control="reset"]')!);
  expect(readUseChoice()).toEqual({ kind: 'initial' });
});

it('takes the hotel to planned transport, leaving project announcements to suppliers', async () => {
  const get = await atlas();
  expect(get('[data-question="planned_rail"]')?.textContent).toBe(
    'I’m planning a hotel. Where does the planned rail line go?',
  );
  fireEvent.click(get('[data-question="planned_rail"]')!);
  expect(get('[data-check]')?.dataset.check).toBe('atlas.check.hotels');
  expect(get('.layer-chooser select')).toHaveProperty('value', 'rail_plan');
});
it('does not display a residential or commercial price as industrial land', async () => {
  const get = await atlas();
  fireEvent.click(get('[data-topics]')!);
  fireEvent.click(
    get('[data-group="opening.factory"] [data-topic="land_prices"]')!,
  );
  expect(get('[data-industrial-gap]')?.textContent).toBe(
    'The guide has no prices for industrial land. Plot uses and building limits can be checked separately.',
  );
  expect(get('.layer-chooser')).toBeNull();
  expect(get('[data-next="electricity_growth"]')).not.toBeNull();
  fireEvent.click(get('[data-next="electricity_growth"]')!);
  expect(get('[data-next="land_prices"]')).toBeNull();
  expect(get('[data-next="foreign_projects"]')).not.toBeNull();
});
