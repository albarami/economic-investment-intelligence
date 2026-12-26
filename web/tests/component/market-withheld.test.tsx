import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';

type Views = typeof import('../../src/journeys/answer/market/Market');
const views = import.meta.glob<Views>(
  '../../src/journeys/answer/market/Market.tsx',
  { eager: true },
);
const Sources = Object.values(views).at(0)?.Sources;

for (const readyRow of [false, true]) {
  it(`T7 an unavailable ${readyRow ? 'chain' : 'row'} leaves no source class or publication`, () => {
    const resolve = vi.fn(() => ({
      status: 'refused' as const,
      missing: 'lineage' as const,
    }));
    const registry = { resolve, directionReferencers: () => [] };
    const row = readyRow
      ? { status: 'OK' as const, fact_id: 'SYN-absent' }
      : { status: 'NO_DATA' as const, reason_key: 'chain_refused' as const };
    let markup: string | undefined;
    expect(() => {
      if (Sources)
        markup = renderToStaticMarkup(
          <Sources
            rows={[row]}
            d={{ language: 'ar', onOpen: vi.fn(), registry }}
            sourceClass="Sample"
          />,
        );
    }).not.toThrow();
    expect(markup).toBe('');
    expect(resolve.mock.calls).toEqual(readyRow ? [['SYN-absent']] : []);
  });
}

it('T8 inherited properties cannot select a question or a business', () => {
  type Routing = typeof import('../../src/journeys/answer/market/choices');
  const modules = import.meta.glob<Routing>(
    '../../src/journeys/answer/market/choices.ts',
    { eager: true },
  );
  const choose = Object.values(modules).at(0)?.marketChoice;
  for (const key of ['constructor', 'missing', 'toString']) {
    const select = () => choose?.({ key, values: { business: 'medical' } });
    expect(select).not.toThrow();
    expect(select()).toBeNull();
    expect(choose?.({ key: 'licences', values: { business: key } })).toBeNull();
  }
});
