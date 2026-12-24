/**
 * Invented fixture for the browser measure of the longest credit strip
 * (S3-T10, web/tests/audit/opening.spec.ts): every footprint dataset with a
 * notice of its own and both fallback heights with their credit inputs, the
 * second with its link, drawn by the page's own credit components. The
 * mounted page cannot show this set, because no read holds a year of
 * production. Production never imports this file.
 */
import { renderToStaticMarkup } from 'react-dom/server';

import type { Language } from '../../src/i18n';
import { FootprintCredits, HeightCredits } from '../../src/stage/HeightCredits';
import type { HeightCreditInputs } from '../../src/stage/map-credits';

/** The dataset names of the public attribution table of document 04. */
const DATASETS = [
  'USGS Lidar',
  'OpenStreetMap',
  'Microsoft ML Buildings',
  'unconfirmed',
  'Instituto Geográfico Nacional (España)',
  'Google Open Buildings',
];

/** Invented credit inputs that let both fallback heights show their credit. */
const BOTH_HEIGHTS: HeightCreditInputs = {
  bldg_3dglobfp: { retrievalDate: '2026-11-15', recordId: 'SYN-rec-globfp' },
  bldg_wsf3d: {
    retrievalDate: '2026-11-15',
    recordId: 'SYN-rec-wsf3d',
    productionYear: '2023',
    landingPage: 'https://wsf3d-landing.invalid/',
  },
};

Object.assign(window, {
  /** The credit lines of one language as markup, in the order they are owed. */
  inventedCreditLines: (language: Language): string =>
    renderToStaticMarkup(
      <>
        <FootprintCredits language={language} datasets={DATASETS} />
        <HeightCredits
          language={language}
          drawn={['bldg_3dglobfp', 'bldg_wsf3d']}
          inputs={BOTH_HEIGHTS}
        />
      </>,
    ),
});
