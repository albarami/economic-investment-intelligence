// @vitest-environment jsdom
import {
  act,
  cleanup,
  fireEvent,
  render,
  within,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { AddressCameraContext } from '../../src/controls/AddressSearch';
import { text, type Language } from '../../src/i18n';
import { findListed } from '../../src/journeys/ListedCandidates';
import { ResolvePicker } from '../../src/journeys/ResolvePicker';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function mount(kind: 'place' | 'activity', language: Language) {
  return render(
    <AddressCameraContext.Provider value={{ flyTo: vi.fn() }}>
      <ResolvePicker kind={kind} language={language} onSelect={vi.fn()} />
    </AddressCameraContext.Provider>,
  );
}

const languages = ['en', 'ar'] as const;

it.each(languages)('submits the marked activity form (%s)', async (lang) => {
  const noData = async () =>
    Response.json({
      tool: 'resolve',
      status: 'NO_DATA',
      call_id: 'SYN-call',
      engine: 'embedded',
      release_id: 'SYN-release',
      blocks: [],
      facts: [],
      caveat_keys: [],
      payload: null,
    });
  const transport = vi.fn(noData);
  vi.stubGlobal('fetch', transport);
  const { container } = mount('activity', lang);
  const form = container.querySelector('[data-picker="activity"]')!;
  expect(form).toBeInstanceOf(HTMLFormElement);
  const query = 'SYN-craft';
  fireEvent.change(form.querySelector('input')!, { target: { value: query } });
  await act(async () => {
    fireEvent.submit(form);
  });
  const request = expect.objectContaining({
    method: 'POST',
    body: JSON.stringify({ text: query, lang, kind: 'activity' }),
  });
  expect(transport).toHaveBeenCalledExactlyOnceWith(
    '/api/tools/resolve',
    request,
  );

  // The remote check must ask the same question without mounting a field.
  // Its transport is separate and a NO_DATA reply still yields no selection.
  const direct = vi.fn(noData);
  expect(await findListed(query, lang, 'activity', direct)).toBeNull();
  expect(direct).toHaveBeenCalledExactlyOnceWith('/api/tools/resolve', request);
  expect(transport).toHaveBeenCalledTimes(1);
});

it.each(languages)('keeps the named place input first (%s)', (lang) => {
  const { container, getByLabelText } = mount('place', lang);
  const input = getByLabelText(text(lang, 'draw.namedPlace'));
  expect(container.querySelector('[data-picker="place"] input')).toBe(input);
  const form = container.querySelector('[data-picker="place"] form');
  expect(form).toBeInstanceOf(HTMLFormElement);
  expect(input.closest('form')).toBe(form);
});

it.each(languages)(
  'keeps address search beside the place form (%s)',
  (lang) => {
    const { container } = mount('place', lang);
    const place = within(
      container.querySelector<HTMLElement>('[data-picker="place"]')!,
    );
    const name =
      lang === 'en'
        ? 'Zone, street and building numbers'
        : 'أرقام المنطقة والشارع والمبنى';
    const toggle = place.queryByRole('button', { name });
    expect(toggle).not.toBeNull();
    if (!toggle) throw new Error('missing address control');
    expect(toggle.closest('form')).toBeNull();
    fireEvent.click(toggle);
    const search = place.getByRole('search');
    expect(search.parentElement!.closest('form')).toBeNull();
    expect(
      place
        .getByRole('textbox', { name: lang === 'en' ? 'Zone' : 'المنطقة' })
        .closest('form'),
    ).toBe(search);
    expect(search.querySelectorAll('input')).toHaveLength(3);
    expect(container.querySelector('[data-picker="place"] input')).toBe(
      place.getByLabelText(text(lang, 'draw.namedPlace')),
    );
  },
);

it.each(languages)('omits address search from activity (%s)', (lang) => {
  const { queryByText } = mount('activity', lang);
  expect(
    queryByText(
      lang === 'en'
        ? 'Zone, street and building numbers'
        : 'أرقام المنطقة والشارع والمبنى',
    ),
  ).toBeNull();
});
