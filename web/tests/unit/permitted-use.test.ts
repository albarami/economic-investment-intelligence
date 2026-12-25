import { describe, expect, it } from 'vitest';

import { permittedUse } from '../../src/stage/layers/permitted-use';

const published = (fields: Record<string, string | null>) =>
  JSON.stringify({
    LU_ARB: ' ',
    LU_ENG: ' ',
    P_COM_OFF: ' ',
    P_COM_SHOP: null,
    P_RES_APA: '',
    ...fields,
  });

describe('the permitted use of a zone', () => {
  it('is the published words of the language of the page', () => {
    const both = published({
      LU_ENG: ' INVENTED low houses ',
      LU_ARB: 'بيوت مخترعة',
    });
    expect(permittedUse(both, 'en')).toEqual({
      value: 'INVENTED low houses',
      lang: 'en',
    });
    expect(permittedUse(both, 'ar')).toEqual({
      value: 'بيوت مخترعة',
      lang: 'ar',
    });
  });

  it('falls back to the other language and says which one it is', () => {
    const english = published({ LU_ENG: 'INVENTED low houses' });
    expect(permittedUse(english, 'ar')).toEqual({
      value: 'INVENTED low houses',
      lang: 'en',
    });
    const arabic = published({ LU_ARB: 'بيوت مخترعة' });
    expect(permittedUse(arabic, 'en')).toEqual({
      value: 'بيوت مخترعة',
      lang: 'ar',
    });
  });

  it('is nothing where every published field is blank or null', () => {
    expect(permittedUse(published({}), 'en')).toBeNull();
    expect(permittedUse('{}', 'ar')).toBeNull();
    expect(permittedUse(undefined, 'en')).toBeNull();
    expect(permittedUse('  ', 'en')).toBeNull();
  });

  it('keeps what else is published, without a field name', () => {
    const other = published({ P_COM_OFF: 'SYN-a', P_RES_VIL: 'SYN-b' });
    expect(permittedUse(other, 'en')).toEqual({ value: 'SYN-a · SYN-b' });
    expect(permittedUse('{"use":"INVENTED-use"}', 'en')).toEqual({
      value: 'INVENTED-use',
    });
  });

  it('shows a text that is no record as it is published', () => {
    for (const text of ['INVENTED use', '["INVENTED"]', '7'])
      expect(permittedUse(text, 'en')).toEqual({ value: text });
  });
});
