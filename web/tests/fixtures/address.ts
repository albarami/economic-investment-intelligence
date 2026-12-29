import type { MapLngLat as Spot } from '../../src/stage/map-boot';

/** One building of the offline address list, with its zeros in front. */
export function building(key: string, spot: Spot, building = '0012') {
  return {
    feature_key: `fea-${key}`,
    zone_number: '07',
    street_number: '045',
    building_number: building,
    building_subtype: '3',
    lon: spot.longitude,
    lat: spot.latitude,
    source_id: 'gis_address',
    source_sha256: 'cd'.repeat(32),
    retrieved_on: '2026-02-03',
    licence_basis: 'owner_decision',
    decision_record: '0026',
    publisher: 'INVENTED-address-publisher',
    terms_words: 'INVENTED address terms',
    terms_read_on: '2026-02-04',
    source_url: 'INVENTED-address-page',
    licence_id: 'INVENTED-address-licence',
  };
}

export function addressAnswer(
  status: 'found' | 'ambiguous' | 'not-found' | 'missing-source',
  candidates: readonly unknown[] = [],
  truncated = false,
) {
  return {
    status,
    candidates,
    truncated,
    method_version: 'structured-address-v1',
    release_table: 'pub_address_point',
  };
}
