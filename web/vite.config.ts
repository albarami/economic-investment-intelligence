import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import react from '@vitejs/plugin-react';
import { defineConfig, type Plugin } from 'vite';

const HERE = path.dirname(fileURLToPath(import.meta.url));

const FONT_LICENCES = [
  ['mapbox-gl-rtl-text.txt', '@mapbox/mapbox-gl-rtl-text/LICENSE.md'],
  ['ibm-plex-sans.txt', '@fontsource/ibm-plex-sans/LICENSE'],
  ['ibm-plex-sans-arabic.txt', '@fontsource/ibm-plex-sans-arabic/LICENSE'],
] as const;

function fontLicences(): Plugin {
  return {
    name: 'eii-font-licences',
    apply: 'build',
    generateBundle() {
      for (const [name, relative] of FONT_LICENCES) {
        const file = path.join(HERE, 'node_modules', relative);
        const source = fs.readFileSync(file, 'utf8');
        this.emitFile({
          type: 'asset',
          fileName: `licences/${name}`,
          source,
        });
      }
    },
  };
}

export default defineConfig({
  plugins: [react(), fontLicences()],
});
