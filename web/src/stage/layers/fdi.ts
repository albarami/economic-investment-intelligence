/** The FDI list filters are a closed set of four. */

export const FDI_FILTERS = [
  'sector',
  'source_country',
  'period',
  'stated_location',
] as const;

/** Published word fields of document 03 `fdi_projects`, in column order. */
export const FDI_WORD_FIELDS = [
  'project_key',
  'company',
  'source_country',
  'source_country_iso3',
  'sector',
  'sub_sector',
  'business_function',
  'project_type',
  'capex_unit',
  'location_text',
  'municipality_code',
  'place_key',
] as const;

export type FdiFilter = (typeof FDI_FILTERS)[number];

export function fdiFilterAllowed(key: string): key is FdiFilter {
  return (FDI_FILTERS as readonly string[]).includes(key);
}
