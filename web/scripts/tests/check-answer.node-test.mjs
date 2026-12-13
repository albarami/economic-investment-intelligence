import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';

import {
  inspectAnswer,
  lexiconFiles,
  unscannedLexicons,
} from '../check-answer.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const WEB = path.resolve(HERE, '../..');
const ROOT = path.resolve(WEB, '..');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'eii-answer-check-'));
after(() => fs.rmSync(tmp, { recursive: true, force: true }));

function writeTree(name, mutate) {
  const web = path.join(tmp, name, 'web');
  const root = path.join(tmp, name);
  fs.mkdirSync(path.join(web, 'src', 'i18n'), { recursive: true });
  fs.mkdirSync(path.join(web, 'src', 'brief'), { recursive: true });
  fs.mkdirSync(path.join(web, 'src', 'styles'), { recursive: true });
  fs.mkdirSync(path.join(web, 'node_modules', '@fontsource', 'ibm-plex-sans'), {
    recursive: true,
  });
  fs.mkdirSync(
    path.join(web, 'node_modules', '@fontsource', 'ibm-plex-sans-arabic'),
    { recursive: true },
  );
  fs.copyFileSync(
    path.join(WEB, 'src', 'i18n', 'en.json'),
    path.join(web, 'src', 'i18n', 'en.json'),
  );
  fs.copyFileSync(
    path.join(WEB, 'src', 'i18n', 'ar.json'),
    path.join(web, 'src', 'i18n', 'ar.json'),
  );
  fs.copyFileSync(
    path.join(WEB, 'src', 'brief', 'catalogue.generated.json'),
    path.join(web, 'src', 'brief', 'catalogue.generated.json'),
  );
  fs.copyFileSync(
    path.join(WEB, 'src', 'styles', 'answer.css'),
    path.join(web, 'src', 'styles', 'answer.css'),
  );
  fs.writeFileSync(
    path.join(web, 'node_modules', '@fontsource', 'ibm-plex-sans', 'LICENSE'),
    'licence\n',
  );
  fs.writeFileSync(
    path.join(
      web,
      'node_modules',
      '@fontsource',
      'ibm-plex-sans-arabic',
      'LICENSE',
    ),
    'licence\n',
  );
  mutate(web, root);
  return { web, root };
}

test('the answer tree passes', () => {
  const problems = inspectAnswer({
    root: ROOT,
    web: WEB,
    includeDist: false,
  });
  assert.deepEqual(problems, []);
});

test('a numeral in the string catalogue fails', () => {
  const { web, root } = writeTree('numeral', (dir) => {
    const file = path.join(dir, 'src', 'i18n', 'en.json');
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.strings['chip.loading'] = 'Loading 1';
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.some((item) => item.startsWith('numeral:')));
});

test('a disable comment naming the numeral rule fails', () => {
  const { web, root } = writeTree('disable', (dir) => {
    fs.mkdirSync(path.join(dir, 'src', 'app'), { recursive: true });
    fs.writeFileSync(
      path.join(dir, 'src', 'app', 'plant.ts'),
      '/* eslint-disable eii/numerals-only-in-fact-chip */\nexport const view = 1;\n',
    );
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.some((item) => item.startsWith('disable:')));
});

test('an off-screen word fails', () => {
  const { web, root } = writeTree('off', (dir) => {
    const file = path.join(dir, 'src', 'i18n', 'en.json');
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.strings['chip.open'] = 'The best reading';
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.some((item) => item.startsWith('off-screen:')));
});

test('a class word outside the drawer keys fails', () => {
  const { web, root } = writeTree('class', (dir) => {
    const file = path.join(dir, 'src', 'i18n', 'en.json');
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.strings['chip.open'] = 'Public figure';
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.some((item) => item.startsWith('class-word:')));
});

test('a physical axis in the answer style fails', () => {
  const { web, root } = writeTree('axis', (dir) => {
    fs.appendFileSync(
      path.join(dir, 'src', 'styles', 'answer.css'),
      '\n.plant { margin-left: 0; }\n',
    );
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.includes('physical-axis'));
});

test('a catalogue with an unknown key fails', () => {
  const { web, root } = writeTree('catalogue', (dir) => {
    const file = path.join(dir, 'src', 'brief', 'catalogue.generated.json');
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.extra = true;
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.includes('catalogue-keys'));
});

test('a dist without the font licence texts fails', () => {
  const { web, root } = writeTree('licence', (dir) => {
    fs.mkdirSync(path.join(dir, 'dist'), { recursive: true });
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.some((item) => item.startsWith('font-dist:')));
  assert.ok(problems.includes('font-dist:mapbox-gl-rtl-text.txt'));
});

test('the dist option skips only the dist check', () => {
  const { web, root } = writeTree('dist-option', (dir) => {
    fs.mkdirSync(path.join(dir, 'dist'), { recursive: true });
    fs.rmSync(
      path.join(dir, 'node_modules', '@fontsource', 'ibm-plex-sans', 'LICENSE'),
    );
  });
  const skipped = inspectAnswer({ root, web, includeDist: false });
  assert.ok(skipped.some((item) => item.startsWith('font-source:')));
  assert.equal(
    skipped.some((item) => item.startsWith('font-dist:')),
    false,
  );
  const kept = inspectAnswer({ root, web });
  assert.ok(kept.some((item) => item.startsWith('font-source:')));
  assert.ok(kept.some((item) => item.startsWith('font-dist:')));
});

test('the command line keeps the dist check', () => {
  const { web, root } = writeTree('cli-dist', (dir) => {
    fs.mkdirSync(path.join(dir, 'dist'), { recursive: true });
  });
  const ran = spawnSync(
    process.execPath,
    ['scripts/check-answer.mjs', '--root', root, '--web', web],
    {
      cwd: WEB,
      encoding: 'utf8',
      env: { PATH: process.env.PATH },
    },
  );
  assert.equal(ran.status, 1);
  assert.match(ran.stderr, /font-dist:/);
});

test('a lexicon file that is not scanned is a failure', () => {
  const missed = unscannedLexicons(['kept.yaml', 'missed.yaml'], ['kept.yaml']);
  assert.deepEqual(missed, ['missed.yaml']);
  const { web, root } = writeTree('lexicon', (dir, repo) => {
    const folder = path.join(repo, 'product', 'assistant', 'lexicons');
    fs.mkdirSync(folder, { recursive: true });
    fs.writeFileSync(path.join(folder, 'planted.yaml'), 'zzplantword\n');
    const file = path.join(dir, 'src', 'i18n', 'en.json');
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.strings['chip.open'] = 'zzplantword';
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
  assert.equal(lexiconFiles(root).length, 1);
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.some((item) => item.startsWith('lexicon-hit:')));
});

test('a missing string catalogue fails', () => {
  const { web, root } = writeTree('missing', (dir) => {
    fs.rmSync(path.join(dir, 'src', 'i18n', 'en.json'));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.includes('strings-missing'));
});

const ARABIC_CLASS = [
  'العام',
  'عامة',
  'العامة',
  'علني',
  'العلني',
  'علنية',
  'العلنية',
  'الاصطناعي',
  'اصطناعية',
  'الاصطناعية',
  'المحاكاة',
  'بالمحاكاة',
  'المحجوب',
  'محجوبة',
  'المحجوبة',
];

for (const term of ARABIC_CLASS) {
  test(`a closed-face Arabic class form fails: ${term}`, () => {
    const { web, root } = writeTree(`class-${term}`, (dir) => {
      const file = path.join(dir, 'src', 'i18n', 'ar.json');
      const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
      parsed.strings['chip.open'] = term;
      fs.writeFileSync(file, JSON.stringify(parsed));
    });
    const problems = inspectAnswer({ root, web });
    assert.ok(problems.some((item) => item.startsWith('class-word:')));
  });
}

for (const term of [
  'odds',
  'chance',
  'probability',
  'confidence',
  'likely',
  'will',
  'spending power',
  'income present',
  'purchasing power',
]) {
  test(`an off-screen phrase fails: ${term}`, () => {
    const { web, root } = writeTree(`off-${term}`, (dir) => {
      const file = path.join(dir, 'src', 'i18n', 'en.json');
      const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
      parsed.strings['chip.open'] = `A ${term} note`;
      fs.writeFileSync(file, JSON.stringify(parsed));
    });
    const problems = inspectAnswer({ root, web });
    assert.ok(problems.some((item) => item.startsWith('off-screen:')));
  });
}

test('a footfall phrase fails', () => {
  const { web, root } = writeTree('footfall', (dir) => {
    const file = path.join(dir, 'src', 'i18n', 'en.json');
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.strings['chip.open'] = 'footfall of Sample';
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.some((item) => item.startsWith('footfall:')));
});

test('a forecast word on an ordinary key fails and an allowed key does not', () => {
  const denied = writeTree('forecast-denied', (dir) => {
    const file = path.join(dir, 'src', 'i18n', 'en.json');
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.strings['chip.open'] = 'A forecast note';
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
  const deniedProblems = inspectAnswer(denied);
  assert.ok(deniedProblems.some((item) => item.startsWith('forecast:')));
  const allowed = writeTree('forecast-allowed', (dir) => {
    const file = path.join(dir, 'src', 'i18n', 'en.json');
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.strings['series_forecast.note'] = 'A forecast note';
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
  const allowedProblems = inspectAnswer(allowed);
  assert.equal(
    allowedProblems.some((item) => item.startsWith('forecast:')),
    false,
  );
});

test('an Arabic numeral in the Arabic catalogue fails', () => {
  const { web, root } = writeTree('ar-numeral', (dir) => {
    const file = path.join(dir, 'src', 'i18n', 'ar.json');
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.strings['chip.loading'] = 'تحميل \u0661';
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.some((item) => item.startsWith('numeral:')));
});

test('a malformed catalogue fails', () => {
  const { web, root } = writeTree('bad-json', (dir) => {
    fs.writeFileSync(
      path.join(dir, 'src', 'brief', 'catalogue.generated.json'),
      '{',
    );
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.includes('catalogue-unreadable'));
});

test('a catalogue version that is not a hash fails', () => {
  const { web, root } = writeTree('bad-version', (dir) => {
    const file = path.join(dir, 'src', 'brief', 'catalogue.generated.json');
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.version = 'not-a-hash';
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.includes('catalogue-version'));
});

test('a missing generated catalogue fails', () => {
  const { web, root } = writeTree('no-catalogue', (dir) => {
    fs.rmSync(path.join(dir, 'src', 'brief', 'catalogue.generated.json'));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.includes('catalogue-missing'));
});

test('a missing style input fails', () => {
  const { web, root } = writeTree('no-style', (dir) => {
    fs.rmSync(path.join(dir, 'src', 'styles', 'answer.css'));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.includes('style-missing'));
});

test('a missing font source fails', () => {
  const { web, root } = writeTree('no-font', (dir) => {
    fs.rmSync(
      path.join(dir, 'node_modules', '@fontsource', 'ibm-plex-sans', 'LICENSE'),
    );
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.some((item) => item.startsWith('font-source:')));
});
