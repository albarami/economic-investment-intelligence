// @vitest-environment jsdom
import { resolve } from 'node:path';
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { lexiconScanner } from '../../scripts/check-answer.mjs';
import {
  AddressCameraContext,
  AddressSearch,
} from '../../src/controls/AddressSearch';
import { addressTriple, AddressFields } from '../../src/controls/AddressFields';
import { formatFactValue } from '../../src/facts/formatters';
import { ResolvePicker } from '../../src/journeys/ResolvePicker';
import { TopBar } from '../../src/app/TopBar';
import { text, type Language } from '../../src/i18n';
import { getArea } from '../../src/state/store';
import { getTurns } from '../../src/journeys/answer/turns';
import { addressAnswer, building } from '../fixtures/address';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const triple = { zone: '07', street: '045', building: '0012' };
const structured = '/api/address-search/structured';
const request = [
  structured,
  {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(triple),
  },
];
const here = { longitude: 51.45, latitude: 25.25 };
const there = { longitude: 51.55, latitude: 25.35 };
const first = building('first', here);
const second = building('second', there);
const found = addressAnswer('found', [first]);
const labels = {
  en: ['Zone', 'Street', 'Building'],
  ar: ['المنطقة', 'الشارع', 'المبنى'],
};
const title = {
  en: 'Zone, street and building numbers',
  ar: 'أرقام المنطقة والشارع والمبنى',
};
const languages = ['en', 'ar'] as const;
const surfaces = ['opening', 'picker', 'bar'] as const;
type Surface = (typeof surfaces)[number];
const cases = languages.flatMap((lang) =>
  surfaces.map((surface) => [lang, surface] as const),
);

function mount(
  lang: Language,
  surface: Surface,
  reply = async () => Response.json(found),
  enabled = true,
) {
  const camera = { flyTo: vi.fn() };
  const transport = vi.fn(reply);
  vi.stubGlobal('fetch', transport);
  const local = vi.fn(() => null);
  const listed = vi.fn(async () => null);
  const select = vi.fn();
  const draw = (language: Language, key = 0, hasCamera = enabled) => (
    <AddressCameraContext.Provider
      value={hasCamera ? camera : null}
      key={surface === 'bar' ? undefined : key}
    >
      {surface === 'opening' ? (
        <AddressSearch language={language} local={local} listed={listed}>
          <button onClick={select}>INVENTED-list</button>
        </AddressSearch>
      ) : surface === 'picker' ? (
        <ResolvePicker language={language} kind="place" onSelect={select} />
      ) : (
        <TopBar
          language={language}
          theme="light"
          paused={false}
          onTheme={select}
          onMotion={select}
          onLanguage={select}
          onReset={select}
          onGazetteer={select}
          askKey={key}
        />
      )}
    </AddressCameraContext.Provider>
  );
  const view = render(draw(lang));
  const toggle = () => screen.queryByRole('button', { name: title[lang] });
  function open() {
    const button = toggle();
    expect(button, 'structured address button').not.toBeNull();
    fireEvent.click(button!);
    return labels[lang].map((name) =>
      screen.getByRole<HTMLInputElement>('textbox', { name }),
    );
  }
  return {
    ...view,
    camera,
    transport,
    local,
    listed,
    select,
    draw,
    toggle,
    open,
  };
}

function fill(inputs: HTMLInputElement[], values = Object.values(triple)) {
  inputs.forEach((input, i) =>
    fireEvent.change(input, { target: { value: values[i] } }),
  );
}

function submit(input: HTMLInputElement) {
  fireEvent.submit(input.form!);
}

function results() {
  return [
    ...document.querySelectorAll<HTMLButtonElement>(
      'button[data-option="address"]',
    ),
  ];
}

it.each(cases)(
  'keeps the name scope beside a ready address search (%s %s)',
  (lang, surface) => {
    const { toggle, transport } = mount(lang, surface);
    expect(toggle()).not.toBeNull();
    const scope = text(lang, 'atlas.scope');
    if (surface === 'opening') {
      expect(
        screen.queryByRole('searchbox', { description: scope }),
      ).not.toBeNull();
      expect(screen.getByText(scope).hidden).toBe(false);
    } else if (surface === 'picker') {
      const input = screen.getByLabelText(text(lang, 'draw.namedPlace'));
      const picker = input.closest<HTMLElement>('[data-picker="place"]')!;
      expect(
        within(picker).queryByText(text(lang, 'draw.searchScope')),
      ).not.toBeNull();
    } else {
      expect(
        screen.queryByRole('button', {
          name: text(lang, 'atlas.list'),
          description: scope,
        }),
      ).not.toBeNull();
      expect(screen.getByText(scope).hidden).toBe(true);
    }
    expect(transport).not.toHaveBeenCalled();
  },
);

it.each(cases)(
  'T1 submits three digit strings only, with zeros (%s %s)',
  async (lang, surface) => {
    const { open, transport } = mount(lang, surface);
    const inputs = open();
    for (const input of inputs) {
      expect(input.inputMode).toBe('numeric');
      expect(input.maxLength).toBe(7);
      expect(input.dir).toBe('ltr');
      expect(input.autocomplete).toBe('off');
    }
    for (const value of ['x', '0v', '5'.repeat(9)]) {
      fireEvent.change(inputs[0]!, { target: { value } });
      expect(inputs[0]!.value).toBe('');
    }
    for (const missing of inputs) {
      fill(inputs);
      fireEvent.change(missing, { target: { value: '' } });
      submit(inputs[0]!);
      expect(transport).not.toHaveBeenCalled();
      expect(document.activeElement).toBe(missing);
      expect(missing.getAttribute('aria-invalid')).toBe('true');
      expect(
        document.getElementById(missing.getAttribute('aria-describedby')!)
          ?.textContent,
      ).toBe(text(lang, 'field.hint.address'));
      const hint = screen.getByRole('alert').textContent;
      expect(hint).not.toMatch(/space|مسافة/iu);
      expect(hint).toBe(
        lang === 'en'
          ? 'Fill in every number: zone, street and building.'
          : 'أدخل رقم المنطقة ورقم الشارع ورقم المبنى.',
      );
    }
    fill(inputs, lang === 'ar' ? ['٠٧', '٠٤٥', '٠٠١٢'] : Object.values(triple));
    await act(async () => submit(inputs[0]!));
    expect(transport.mock.calls).toEqual([request]);
  },
);
it.each(cases)(
  'T2 pastes a triple into the zone field (%s %s)',
  async (lang, surface) => {
    const { open, transport } = mount(lang, surface);
    const inputs = open();
    const paste = (typed: string) =>
      fireEvent.paste(inputs[0]!, { clipboardData: { getData: () => typed } });
    expect(paste(' ۰۷  ٠٤٥ 0012 ')).toBe(false);
    expect(inputs.map((i) => i.value)).toEqual(Object.values(triple));
    expect(transport).not.toHaveBeenCalled();
    await act(async () => submit(inputs[0]!));
    expect(transport.mock.calls).toEqual([request]);
  },
);

it.each(languages)('T2 only three groups bypass names (%s)', async (lang) => {
  const { transport, local, listed } = mount(lang, 'opening');
  const input = screen.getByRole<HTMLInputElement>('searchbox');
  for (const value of [
    'INVENTED-text',
    '7 45',
    '07 045 0012 9',
    '07 04x 0012',
    '123456789 045 0012',
  ]) {
    fireEvent.change(input, { target: { value } });
    await act(async () => submit(input));
    expect(transport.mock.calls, value).toEqual([]);
    expect(listed).toHaveBeenLastCalledWith(value);
    expect(input.value).toBe(value);
  }
  local.mockClear();
  listed.mockClear();
  for (const value of [' 07  045 0012 ', '٠٧ ٠٤٥ ٠٠١٢']) {
    fireEvent.change(input, { target: { value } });
    await act(async () => submit(input));
    expect(local).not.toHaveBeenCalled();
    expect(listed).not.toHaveBeenCalled();
    expect(results()).toHaveLength(1);
  }
  expect(transport.mock.calls).toEqual([request, request]);
});

it('T2 generates digit strings of every admitted length in all three scripts', async () => {
  const { transport } = mount('en', 'opening');
  const input = screen.getByRole<HTMLInputElement>('searchbox');
  for (const zero of ['0', '٠', '۰']) {
    for (let length = 1; length <= 7; length++) {
      const digits = Array.from({ length }, (_, index) =>
        String.fromCharCode(zero.charCodeAt(0) + index),
      ).join('');
      const value = Array(3).fill(digits).join(' ');
      fireEvent.change(input, { target: { value } });
      await act(async () => submit(input));
      const part = '0123456'.slice(0, length);
      expect(transport.mock.calls).toEqual([
        [
          structured,
          expect.objectContaining({
            body: JSON.stringify({ zone: part, street: part, building: part }),
          }),
        ],
      ]);
      transport.mockClear();
    }
  }
});

it.each(languages)('T3 address hint has no number words (%s)', (lang) => {
  const scanner = lexiconScanner(resolve('..'));
  const key = 'field.hint.address';
  expect(scanner.problems).toEqual([]);
  expect(scanner.hits(key, text(lang, key))).toEqual([]);
});

it.each(cases)(
  'T3 says which outcome and never chooses a building (%s %s)',
  async (lang, surface) => {
    const { open, transport, camera } = mount(lang, surface);
    const inputs = open();
    fill(inputs);
    const search = async (answer: unknown) => {
      transport.mockResolvedValueOnce(Response.json(answer));
      await act(async () => submit(inputs[0]!));
      expect(
        camera.flyTo,
        'no building is picked for the visitor',
      ).not.toHaveBeenCalled();
    };
    await search(found);
    expect(results()).toHaveLength(1);
    expect(results()[0]!.closest('[aria-live="polite"]')).not.toBeNull();
    const ambiguous = () =>
      screen.queryByText(text(lang, 'field.address.ambiguous'));
    const truncated = () =>
      screen.queryByText(text(lang, 'field.address.truncated'));
    expect(ambiguous()).toBeNull();
    expect(truncated()).toBeNull();
    for (const cut of [false, true]) {
      await search(addressAnswer('ambiguous', [first, second], cut));
      expect(results()).toHaveLength(2);
      expect(ambiguous()).not.toBeNull();
      expect(truncated() !== null).toBe(cut);
    }
    for (const [status, key] of [
      ['not-found', 'field.address.none'],
      ['missing-source', 'field.address.unavailable'],
    ] as const) {
      await search(addressAnswer(status));
      expect(screen.queryByText(text(lang, key))).not.toBeNull();
      expect(results()).toHaveLength(0);
    }
    transport.mockRejectedValueOnce(new Error('SYN-private'));
    await act(async () => submit(inputs[0]!));
    expect(screen.queryByText(text(lang, 'field.failed'))).not.toBeNull();
    expect(document.body.textContent).not.toContain('SYN-private');
    for (const answer of [
      {},
      addressAnswer(
        'ambiguous',
        Array.from({ length: 6 }, (_, i) => building(String(i), here)),
      ),
    ]) {
      await search(answer);
      expect(screen.queryByText(text(lang, 'field.failed'))).not.toBeNull();
      expect(results()).toHaveLength(0);
    }
  },
);

it.each(cases)('T4 address is camera only (%s %s)', async (lang, surface) => {
  const { open, transport, camera, select, container } = mount(
    lang,
    surface,
    async () => Response.json(addressAnswer('ambiguous', [first, second])),
  );
  const browser = () => [
    location.href,
    history.state,
    { ...localStorage },
    { ...sessionStorage },
    document.cookie,
  ];
  const before = browser();
  const area = getArea();
  const turns = getTurns();
  const records = [
    vi.spyOn(Storage.prototype, 'setItem'),
    vi.spyOn(history, 'pushState'),
    vi.spyOn(history, 'replaceState'),
    ...(['debug', 'log', 'info', 'warn', 'error'] as const).map((level) =>
      vi.spyOn(console, level),
    ),
  ];
  const inputs = open();
  fill(inputs);
  await act(async () => submit(inputs[0]!));
  expect(camera.flyTo).not.toHaveBeenCalled();
  fireEvent.click(results()[1]!);
  expect(camera.flyTo).toHaveBeenCalledExactlyOnceWith(there);
  expect(select).not.toHaveBeenCalled();
  expect(transport.mock.calls).toEqual([request]);
  expect(getArea()).toBe(area);
  expect(getTurns()).toBe(turns);
  expect(
    container.querySelector('[data-part="pin"], [data-part="chosen-place"]'),
  ).toBeNull();
  expect(browser()).toEqual(before);
  for (const spy of records) expect(spy).not.toHaveBeenCalled();
});

it.each(cases)(
  'T5 reference chips and the exact credit of the list (%s %s)',
  async (lang, surface) => {
    const { open, container } = mount(lang, surface, async () =>
      Response.json(
        addressAnswer('found', [
          { ...first, publisher: 'INVENTED-address-publisher 42' },
        ]),
      ),
    );
    const inputs = open();
    fill(inputs);
    await act(async () => submit(inputs[0]!));
    const choice = results()[0]!;
    expect(
      choice.querySelector(
        '[data-fact-chip="reference"][data-record="fea-first"]',
      )?.textContent,
    ).toBe('07 045 0012');
    expect(
      choice.closest('[dir="ltr"]') ?? choice.querySelector('[dir="ltr"]'),
    ).not.toBeNull();
    const credit = container.querySelector('[data-part="view-credit"]');
    expect(credit?.getAttribute('data-source')).toBe('gis_address');
    expect(credit?.querySelector('[data-credit-publisher]')?.textContent).toBe(
      'INVENTED-address-publisher 42',
    );
    const details = credit!.querySelector('details')!;
    fireEvent.click(details.querySelector('summary')!);
    expect(details.open).toBe(true);
    expect(details.textContent).toContain(first.terms_words);
    const dates = [
      ...details.querySelectorAll(
        '[data-fact-chip][data-kind="calendar_date"][data-state="ready"]',
      ),
    ];
    expect(dates).toHaveLength(2);
    for (const value of [first.retrieved_on, first.terms_read_on]) {
      const date = formatFactValue(value, 'calendar_date', lang, 'reference');
      expect(dates.map((chip) => chip.textContent)).toContain(
        date.ok ? date.text : null,
      );
    }
    const copy = container
      .querySelector('.address-search')!
      .cloneNode(true) as HTMLElement;
    copy.querySelectorAll('[data-fact-chip]').forEach((chip) => chip.remove());
    expect(copy.textContent).not.toMatch(/\p{N}/u);
  },
);

it.each(cases)(
  'T6 ignores late replies after edit, close, language and reset (%s %s)',
  async (lang, surface) => {
    for (const action of ['edit', 'close', 'language', 'reset'] as const) {
      const pending = Promise.withResolvers<Response>();
      const { open, transport, draw, rerender, unmount } = mount(
        lang,
        surface,
        () => pending.promise,
      );
      const inputs = open();
      fill(inputs);
      submit(inputs[0]!);
      expect(transport.mock.calls).toEqual([request]);
      if (action === 'edit')
        fireEvent.change(inputs[1]!, { target: { value: '046' } });
      if (action === 'close') {
        fireEvent.keyDown(inputs[2]!, { key: 'Escape' });
        open();
      }
      if (action === 'language') rerender(draw(lang === 'en' ? 'ar' : 'en'));
      if (action === 'reset') rerender(draw(lang, 1));
      await act(async () => pending.resolve(Response.json(found)));
      expect(results(), action).toHaveLength(0);
      expect(screen.queryByText(first.publisher)).toBeNull();
      unmount();
    }
  },
);

it.each(cases)(
  'T7 has no outside search, even after a miss (%s %s)',
  async (lang, surface) => {
    const { container, transport, toggle } = mount(lang, surface, async () =>
      Response.json(addressAnswer('not-found')),
    );
    const old = lang === 'en' ? 'Search live addresses' : 'بحث مباشر عن عنوان';
    if (surface === 'opening') {
      const input = screen.getByRole<HTMLInputElement>('searchbox');
      fireEvent.change(input, { target: { value: 'INVENTED-miss' } });
      await act(async () => submit(input));
      expect(screen.queryByText(text(lang, 'draw.noMatch'))).not.toBeNull();
    }
    expect(container.textContent).not.toContain(old);
    expect(toggle()).not.toBeNull();
    expect(transport.mock.calls).toEqual([]);
  },
);

it.each(languages)(
  'T8 names, miss and explicit hand-off stay local (%s)',
  async (lang) => {
    const { local, listed, transport, select } = mount(lang, 'opening');
    const input = screen.getByRole<HTMLInputElement>('searchbox');
    for (const value of [
      'INVENTED-Harbour',
      '07 INVENTED 0012',
      'INVENTED-Court?',
    ]) {
      listed.mockClear();
      fireEvent.change(input, { target: { value } });
      await act(async () => submit(input));
      expect(local).toHaveBeenLastCalledWith(value, expect.any(Function));
      if (value.endsWith('?')) {
        expect(listed).not.toHaveBeenCalled();
        await act(async () =>
          fireEvent.click(screen.getByText(text(lang, 'opening.placeInstead'))),
        );
      }
      expect(listed).toHaveBeenCalledExactlyOnceWith(value);
      expect(transport.mock.calls).toEqual([]);
      expect(input.value).toBe(value);
      expect(document.activeElement).toBe(input);
      expect(screen.getByRole('status').textContent).toBe(
        text(lang, 'draw.noMatch'),
      );
    }
    fireEvent.click(screen.getByText('INVENTED-list'));
    expect(select).toHaveBeenCalledOnce();
  },
);

it.each(cases)(
  'T9 keyboard search, escape and no camera (%s %s)',
  async (lang, surface) => {
    const { toggle, open, camera, unmount } = mount(lang, surface);
    const button = toggle();
    expect(button).not.toBeNull();
    button!.focus();
    const inputs = open();
    expect(document.activeElement).toBe(inputs[0]);
    expect(button!.getAttribute('aria-expanded')).toBe('true');
    for (const [index, input] of inputs.entries()) {
      input.focus();
      fireEvent.change(input, {
        target: { value: Object.values(triple)[index] },
      });
    }
    const form = inputs[0]!.form!;
    expect(
      within(form).getByRole('button', { name: text(lang, 'draw.find') }),
    ).toHaveProperty('type', 'submit');
    await act(async () => form.requestSubmit());
    const result = results()[0]!;
    result.focus();
    expect(document.activeElement).toBe(result);
    result.click();
    expect(camera.flyTo).toHaveBeenCalledExactlyOnceWith(here);
    fireEvent.keyDown(result, { key: 'Escape' });
    expect(document.activeElement).toBe(button);
    expect(button!.getAttribute('aria-expanded')).toBe('false');
    expect(results()).toHaveLength(0);
    expect(inputs[0]!.isConnected).toBe(false);
    unmount();
    const disabled = mount(lang, surface, undefined, false);
    expect(disabled.toggle()).toBeNull();
  },
);

it('T3 rejects each malformed envelope or row before showing any choice', async () => {
  const { open, transport, camera } = mount('en', 'opening');
  const inputs = open();
  fill(inputs);
  const damaged = (change: Record<string, unknown>) =>
    addressAnswer('found', [{ ...first, ...change }]);
  const bad = {
    noEnvelope: null,
    nullRow: addressAnswer('found', [null]),
    method_version: { ...found, method_version: 'INVENTED' },
    release_table: { ...found, release_table: 'INVENTED' },
    status: { ...found, status: 'INVENTED' },
    flag: { ...found, truncated: 'true' },
    singleCut: { ...found, truncated: true },
    missingRows: { ...found, candidates: { 0: first, length: 1 } },
    empty: addressAnswer('found'),
    many: addressAnswer('found', [first, second]),
    one: addressAnswer('ambiguous', [first]),
    missingWithRow: addressAnswer('missing-source', [first]),
    noneCut: addressAnswer('not-found', [], true),
    duplicate: addressAnswer('ambiguous', [first, first]),
    noKey: damaged({ feature_key: '' }),
    wrongZone: damaged({ zone_number: '7' }),
    wrongStreet: damaged({ street_number: 45 }),
    wrongBuilding: damaged({ building_number: '0013' }),
    inconsistent: addressAnswer('ambiguous', [
      first,
      { ...second, publisher: 'INVENTED-other' },
    ]),
    noPoint: damaged({ lon: null }),
    lat: damaged({ lat: 91 }),
    badLongitude: damaged({ lon: ' ' }),
    hexLongitude: damaged({ lon: '0x1a' }),
    source: damaged({ source_id: 'INVENTED' }),
    basis: damaged({ licence_basis: 'INVENTED' }),
    digest: damaged({ source_sha256: 'ab' }),
    wrongDigestType: damaged({ source_sha256: [first.source_sha256] }),
    date: damaged({ retrieved_on: '2026-02-30' }),
    termsDate: damaged({ terms_read_on: '2026-14-12' }),
    ...Object.fromEntries(
      ['publisher', 'source_url', 'licence_id', 'terms_words'].map((key) => [
        key,
        damaged({ [key]: ' ' }),
      ]),
    ),
  };
  for (const [key, answer] of Object.entries(bad)) {
    transport.mockResolvedValueOnce(Response.json(answer));
    await act(async () => submit(inputs[0]!));
    expect(screen.queryByText(text('en', 'field.failed')), key).not.toBeNull();
    expect(results(), key).toHaveLength(0);
    expect(camera.flyTo).not.toHaveBeenCalled();
  }
  transport.mockResolvedValueOnce(
    new Response(JSON.stringify(found), { status: 422 }),
  );
  await act(async () => submit(inputs[0]!));
  expect(screen.queryByText(text('en', 'field.failed'))).not.toBeNull();
  transport.mockResolvedValueOnce(
    Response.json(
      addressAnswer('found', [
        {
          ...first,
          lon: String(here.longitude),
          lat: String(here.latitude),
          terms_read_on: 'pending',
        },
      ]),
    ),
  );
  await act(async () => submit(inputs[0]!));
  expect(results()).toHaveLength(1);
  fireEvent.click(results()[0]!);
  expect(camera.flyTo).toHaveBeenCalledExactlyOnceWith(here);
});

it('T2 accepts only complete digit triples, never a prefix', () => {
  for (const value of [
    '',
    '1 2',
    '4 5 6 7',
    '9a 1 2',
    '4 5 6z',
    '0'.repeat(9) + ' 5 6',
  ]) {
    expect(addressTriple(value), value).toBeNull();
  }
  expect(addressTriple('۰۷ ٠٤٥ 0012')).toEqual(Object.values(triple));
});

it('T1 an invalid paste cannot truncate to a different address', () => {
  const onFind = vi.fn();
  render(
    <AddressFields
      language="en"
      busy={false}
      onEdit={vi.fn()}
      onFind={onFind}
    />,
  );
  const zone = screen.getByRole<HTMLInputElement>('textbox', { name: 'Zone' });
  expect(
    fireEvent.paste(zone, { clipboardData: { getData: () => '123456789' } }),
  ).toBe(false);
  expect(zone.value).toBe('');
  submit(zone);
  expect(onFind).not.toHaveBeenCalled();
  expect(zone.getAttribute('aria-invalid')).toBe('true');
});

it('T6 changing a name draft dismisses the address response', async () => {
  const pending = Promise.withResolvers<Response>();
  const { transport } = mount('en', 'opening', () => pending.promise);
  const input = screen.getByRole<HTMLInputElement>('searchbox');
  fireEvent.change(input, { target: { value: '07 045 0012' } });
  submit(input);
  expect(transport.mock.calls).toEqual([request]);
  fireEvent.change(input, { target: { value: 'INVENTED-another' } });
  await act(async () => pending.resolve(Response.json(found)));
  expect(results()).toHaveLength(0);
  expect(input.value).toBe('INVENTED-another');
});

it.each(languages)(
  'T6 closing the display menu discards the bar search (%s)',
  async (lang) => {
    const pending = Promise.withResolvers<Response>();
    const { open, container, transport, toggle } = mount(
      lang,
      'bar',
      () => pending.promise,
    );
    const display = container.querySelector('.display-toggle')!;
    fireEvent.click(display);
    const inputs = open();
    fill(inputs);
    submit(inputs[0]!);
    expect(transport.mock.calls).toEqual([request]);
    fireEvent.click(display);
    await act(async () => pending.resolve(Response.json(found)));
    fireEvent.click(display);
    expect(results()).toHaveLength(0);
    expect(toggle()?.getAttribute('aria-expanded')).toBe('false');
  },
);

it('T6 camera withdrawal closes the opening address search', async () => {
  const pending = Promise.withResolvers<Response>();
  const { open, transport, draw, rerender, toggle } = mount(
    'en',
    'opening',
    () => pending.promise,
  );
  const inputs = open();
  fill(inputs);
  submit(inputs[0]!);
  expect(transport.mock.calls).toEqual([request]);
  rerender(draw('en', 0, false));
  expect(toggle()).toBeNull();
  rerender(draw('en'));
  await act(async () => pending.resolve(Response.json(found)));
  expect(results()).toHaveLength(0);
  expect(toggle()?.getAttribute('aria-expanded')).toBe('false');
});

it.each(['single', 'several'])(
  'T3 refuses a string truncation flag on %s',
  async (kind) => {
    const answer =
      kind === 'single'
        ? found
        : addressAnswer('ambiguous', [first, second], true);
    const { open } = mount('en', 'opening', async () =>
      Response.json({ ...answer, truncated: 'true' }),
    );
    const inputs = open();
    fill(inputs);
    await act(async () => submit(inputs[0]!));
    expect(screen.queryByText(text('en', 'field.failed'))).not.toBeNull();
    expect(results()).toHaveLength(0);
  },
);

it('T3 refuses an uncredited second choice even with a valid first credit', async () => {
  const answer = addressAnswer('ambiguous', [
    first,
    { ...second, publisher: ' ' },
  ]);
  const { open } = mount('en', 'opening', async () => Response.json(answer));
  const inputs = open();
  fill(inputs);
  await act(async () => submit(inputs[0]!));
  expect(screen.queryByText(text('en', 'field.failed'))).not.toBeNull();
  expect(results()).toHaveLength(0);
  expect(screen.queryByText(first.publisher)).toBeNull();
});
