import { text, type Language } from '../i18n';

const glyphs = {
  hotel_season:
    'M3 20V5m0 12h18v-6H11v6m-8 0h8M21 17v3M6 9a1.5 1.5 0 1 1 3 0 1.5 1.5 0 1 1-3 0Z',
  planned_rail:
    'M6 17V6q0-3 6-3t6 3v11H6Zm0-7h12M9 17l-4 5m10-5 4 5M7 20h10m-8-7v1m6-1v1',
  pin: 'M12 22S4 14 4 9a8 8 0 1 1 16 0c0 5-8 13-8 13ZM15 9a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
  electricity_growth: 'M14 2 4 14h7l-1 8 10-12h-7Z',
  land_prices: 'M2 6 9 3l6 3 7-3v15l-7 3-6-3-7 3ZM9 3v15m6-12v15',
  foreign_projects: 'M3 19h18M5 16V9h5v7m0-4h4V4h5v12M2 22h20',
  explore: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  layers: 'm2 8 10-5 10 5-10 5Zm0 4 10 5 10-5M2 16l10 5 10-5',
  arrow: 'M4 12h16m-7-7 7 7-7 7',
  sun: 'M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0Z',
  search: 'M16 10a6 6 0 1 1-12 0 6 6 0 1 1 12 0Zm-2 4 6 6',
};

export function Glyph({ name }: { name: keyof typeof glyphs }) {
  return (
    <svg
      aria-hidden="true"
      className="atlas-glyph"
      data-icon={name}
      viewBox="0 0 24 24"
    >
      <path d={glyphs[name]} />
    </svg>
  );
}

export function Identity({
  language,
  inert,
}: {
  language: Language;
  inert?: boolean;
}) {
  return (
    <div className="atlas-brand" inert={inert}>
      <svg aria-hidden="true" viewBox="0 0 40 40">
        <path
          fill="currentColor"
          fillRule="evenodd"
          d="M20 0 27 13 40 20 27 27 20 40 13 27 0 20 13 13ZM20 9 17 17 9 20 17 23 20 31 23 23 31 20 23 17Z"
        />
        <circle cx="20" cy="20" r="2" fill="currentColor" />
      </svg>
      <strong className="wordmark">{text(language, 'atlas.brand')}</strong>
      <span>{text(language, 'atlas.subtitle')}</span>
    </div>
  );
}
