import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';

import {
  REQUIRED_LEXICONS,
  lexiconMatcher,
  lexiconScanner,
  lexiconTerms,
  withoutCompounds,
  inspectAnswer,
  lexiconFiles,
  unscannedLexicons,
} from '../check-answer.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const WEB = path.resolve(HERE, '../..');
const ROOT = path.resolve(WEB, '..');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'eii-answer-check-'));
after(() => fs.rmSync(tmp, { recursive: true, force: true }));

const LEXICONS = path.join(ROOT, 'product', 'assistant', 'lexicons');

function writeTree(name, mutate) {
  const web = path.join(tmp, name, 'web');
  const root = path.join(tmp, name);
  const lexicons = path.join(root, 'product', 'assistant', 'lexicons');
  fs.mkdirSync(lexicons, { recursive: true });
  for (const file of fs.readdirSync(LEXICONS))
    fs.copyFileSync(path.join(LEXICONS, file), path.join(lexicons, file));
  fs.mkdirSync(path.join(web, 'src', 'i18n', 'parts'), { recursive: true });
  fs.mkdirSync(path.join(web, 'scripts'), { recursive: true });
  fs.writeFileSync(path.join(web, 'scripts', 'part-number-words.json'), '[]');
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

  const tree = writeTree('guide-scope', (web) => {
    const parts = path.join('src', 'i18n', 'parts');
    fs.cpSync(path.join(WEB, parts), path.join(web, parts), {
      recursive: true,
    });
    const list = path.join('scripts', 'part-number-words.json');
    const entries = JSON.parse(fs.readFileSync(path.join(WEB, list), 'utf8'));
    const withoutScope = entries.filter(
      (row) =>
        row.key !== 'guide.scope' ||
        row.language !== 'ar' ||
        row.word !== 'واحد',
    );
    fs.writeFileSync(path.join(web, list), JSON.stringify(withoutScope));
  });
  assert.deepEqual(inspectAnswer(tree), [
    'lexicon-hit:guide.ar.json:guide.scope:واحد',
  ]);
});

const partEntry = {
  language: 'en',
  key: 'future.order',
  word: 'first',
  reason: 'Display order',
};

function partCheck(name, file, strings, entries = []) {
  const tree = writeTree(name, (web) => {
    fs.writeFileSync(
      path.join(web, 'src', 'i18n', 'parts', file),
      JSON.stringify({ strings }),
    );
    fs.writeFileSync(
      path.join(web, 'scripts', 'part-number-words.json'),
      JSON.stringify(entries),
    );
  });
  return inspectAnswer(tree);
}

for (const [language, value, word] of [
  ['en', 'Seven places', 'seven'],
  ['ar', 'ألف مكان', 'ألف'],
]) {
  test(`a new ${language} part passes through the number-word scan`, () => {
    const file = `future.${language}.json`;
    assert.deepEqual(partCheck(file, file, { 'future.places': value }), [
      `lexicon-hit:${file}:future.places:${word}`,
    ]);
  });
}

test('a listed part key still refuses another word', () => {
  assert.deepEqual(
    partCheck('extra', 'future.en.json', { 'future.order': 'First seven' }, [
      partEntry,
    ]),
    ['lexicon-hit:future.en.json:future.order:seven'],
  );
});

test('a listed part word stays with its own key', () => {
  assert.deepEqual(
    partCheck(
      'another-key',
      'future.en.json',
      { 'future.total': 'First', 'future.order': 'First' },
      [partEntry],
    ),
    ['lexicon-hit:future.en.json:future.total:first'],
  );
});

test('a part entry without its word in the text fails', () => {
  assert.deepEqual(
    partCheck('stale', 'future.en.json', { 'future.order': 'Nearest' }, [
      partEntry,
    ]),
    ['part-word-unused:en:future.order:first'],
  );
});

test('a part entry cannot cross languages', () => {
  assert.deepEqual(
    partCheck('language', 'future.ar.json', { 'future.order': 'First' }, [
      partEntry,
    ]),
    [
      'lexicon-hit:future.ar.json:future.order:first',
      'part-word-unused:en:future.order:first',
    ],
  );
});

test('a part entry must explain its word', () => {
  assert.deepEqual(
    partCheck('reason', 'future.en.json', { 'future.order': 'First' }, [
      { ...partEntry, reason: ' ' },
    ]),
    ['part-word-reason:en:future.order:first'],
  );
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

for (const [language, word] of [
  ['en', 'Synthetic'],
  ['ar', '\u0628\u0627\u0644\u0645\u062d\u0627\u0643\u0627\u0629'],
]) {
  test(`an origin class word under a drawer class key fails (${language})`, () => {
    const { web, root } = writeTree(`origin-${language}`, (dir) => {
      const file = path.join(dir, 'src', 'i18n', `${language}.json`);
      const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
      parsed.strings['drawer.class.synthetic'] = word;
      fs.writeFileSync(file, JSON.stringify(parsed));
    });
    const problems = inspectAnswer({ root, web });
    assert.ok(problems.includes('class-word:drawer.class.synthetic'));
  });
}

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
  assert.equal(lexiconFiles(root).length, fs.readdirSync(LEXICONS).length + 1);
  assert.deepEqual(
    lexiconFiles(root)
      .map((file) => path.basename(file))
      .filter((file) => !fs.readdirSync(LEXICONS).includes(file)),
    ['planted.yaml'],
  );
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.some((item) => item.startsWith('lexicon-hit:')));
  assert.ok(problems.includes('lexicon-hit:en.json:chip.open:zzplantword'));
});

test('a missing string catalogue fails', () => {
  const { web, root } = writeTree('missing', (dir) => {
    fs.rmSync(path.join(dir, 'src', 'i18n', 'en.json'));
  });
  const problems = inspectAnswer({ root, web });
  assert.ok(problems.includes('strings-missing'));
  assert.ok(problems.includes('refusal-catalogue-missing'));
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

// AI-38 numeral lexicons (S3-T09 decision 0064 item 43). Each plant must be
// refused by the lexicon scan that `npm run check` runs over en.json and ar.json.

function plantString(name, language, key, value) {
  return writeTree(name, (dir) => {
    const file = path.join(dir, 'src', 'i18n', `${language}.json`);
    const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
    parsed.strings[key] = value;
    fs.writeFileSync(file, JSON.stringify(parsed));
  });
}

function lexiconText(name) {
  return fs.readFileSync(path.join(LEXICONS, name), 'utf8');
}

test('the English and Arabic numeral lexicons are present, versioned and scanned', () => {
  const present = lexiconFiles(ROOT).map((file) => path.basename(file));
  for (const name of REQUIRED_LEXICONS) {
    assert.ok(present.includes(name), name);
    assert.match(
      lexiconText(name),
      /^# AI-38 .* Version \d+, \d{4}-\d{2}-\d{2}\./u,
    );
    assert.ok(lexiconTerms(lexiconText(name)).length > 0, name);
  }
  assert.match(
    lexiconText('numerals.ar.txt'),
    /Pending native review \(OI-09/u,
  );
  assert.deepEqual(lexiconScanner(ROOT).problems, []);
});

test('the English lexicon holds every AI-38 group', () => {
  const terms = new Set(lexiconTerms(lexiconText('numerals.en.txt')));
  for (const term of [
    'zero',
    'one',
    'nineteen',
    'ninety',
    'hundred',
    'thousand',
    'million',
    'first',
    'once',
    'twice',
    'thrice',
    'second',
    'nineteenth',
    'twentieth',
    'ninetieth',
    'hundredth',
    'thousandth',
    'half',
    'quarter',
    'tenths',
    'double',
    'triple',
    'tenfold',
    'percent',
    'per cent',
    'percentage',
    '%',
  ])
    assert.ok(terms.has(term), term);
});

test('every English lexicon term planted in a sentence is refused', () => {
  const scanner = lexiconScanner(ROOT);
  for (const term of lexiconTerms(lexiconText('numerals.en.txt'))) {
    for (const form of [
      term,
      term.toUpperCase(),
      `${term[0]?.toUpperCase()}${term.slice(1)}`,
    ])
      assert.ok(
        scanner.hits('chip.open', `A ${form} note`).includes(term),
        `${form} passed`,
      );
  }
});

test('every Arabic lexicon term is refused bare, with clitics, endings and diacritics', () => {
  const scanner = lexiconScanner(ROOT);
  for (const term of lexiconTerms(lexiconText('numerals.ar.txt'))) {
    const forms = [
      term,
      `\u0648${term}`,
      `\u0627\u0644${term}`,
      `\u0628\u0627\u0644${term}`,
      `\u0644\u0644${term}`,
      `${term}\u0627\u062a`,
      term.split('').join('\u064e'),
      term.replace(/\u0627/gu, '\u0623'),
    ];
    for (const form of forms)
      assert.ok(
        scanner
          .hits('chip.open', `\u0646\u0635 ${form} \u0647\u0646\u0627`)
          .includes(term),
        `${form} passed`,
      );
  }
});

test('every third-language number word is refused in either catalogue', () => {
  const scanner = lexiconScanner(ROOT);
  const terms = lexiconTerms(lexiconText('numerals.third.txt'));
  assert.ok(terms.length >= 20);
  for (const term of terms)
    assert.ok(scanner.hits('chip.open', `A ${term} note`).includes(term), term);
});

test('a number with an attached prefix, dual and diacritics fails', () => {
  const tree = plantString(
    'attached',
    'ar',
    'chip.open',
    'نص وَبِالْأَلْفَيْنِ هنا',
  );
  assert.ok(inspectAnswer(tree).includes('lexicon-hit:ar.json:chip.open:ألف'));
});
for (const language of ['en', 'ar']) {
  for (const fault of ['missing', 'type', 'empty']) {
    test(`refusal catalogue rejects a ${fault} ${language} reason`, () => {
      const tree = writeTree(`parity-${language}-${fault}`, (dir) => {
        const file = path.join(dir, 'src', 'i18n', language + '.json');
        const parsed = JSON.parse(fs.readFileSync(file, 'utf8'));
        const key = 'layers.refused.pending';
        if (fault === 'missing') delete parsed.strings[key];
        else parsed.strings[key] = fault === 'type' ? null : '  ';
        fs.writeFileSync(file, JSON.stringify(parsed));
      });
      assert.ok(
        inspectAnswer(tree).includes(
          'refusal-catalogue:layers.refused.pending',
        ),
      );
    });
  }
}

for (const name of [
  'numerals.en.txt',
  'numerals.ar.txt',
  'numerals.third.txt',
]) {
  test(`a missing ${name} fails`, () => {
    const tree = writeTree(`no-${name}`, (_dir, root) => {
      fs.rmSync(path.join(root, 'product', 'assistant', 'lexicons', name));
    });
    assert.ok(inspectAnswer(tree).includes(`lexicon-missing:${name}`));
  });
}

test('a lexicon with no term fails', () => {
  const tree = writeTree('empty-lexicon', (_dir, root) => {
    fs.writeFileSync(
      path.join(root, 'product', 'assistant', 'lexicons', 'numerals.en.txt'),
      '# AI-38 numeral lexicon, English. Version 1, 2026-11-21.\n',
    );
  });
  assert.ok(inspectAnswer(tree).includes('lexicon-empty:numerals.en.txt'));
  assert.deepEqual(lexiconScanner(tree.root).problems, [
    'lexicon-empty:numerals.en.txt',
  ]);
});

for (const [language, value] of [
  ['en', 'Two areas side by side'],
  ['en', 'The first area'],
  ['en', 'Twice the area'],
  ['en', 'Half the area'],
  ['en', 'Ten percent of the area'],
  [
    'ar',
    '\u0627\u0644\u0645\u0646\u0637\u0642\u0629 \u0627\u0644\u062b\u0627\u0644\u062b\u0629',
  ],
  ['ar', '\u0646\u0635\u0641 \u0633\u0627\u0639\u0629'],
  ['ar', '\u062e\u0645\u0633\u0629 \u0628\u0627\u0644\u0645\u0626\u0629'],
]) {
  test(`a planted lexicon word fails the check (${language}: ${value})`, () => {
    const tree = plantString(
      `lex-${language}-${value.length}-${value.charCodeAt(0)}`,
      language,
      'chip.open',
      value,
    );
    const problems = inspectAnswer(tree);
    assert.ok(
      problems.some((item) =>
        item.startsWith(`lexicon-hit:${language}.json:chip.open:`),
      ),
      problems.join(','),
    );
  });
}

for (const [language, value] of [
  ['en', 'Trois zones'],
  ['en', 'Zwei Gebiete'],
  ['en', 'Dos zonas'],
  ['en', 'iki alan'],
  ['ar', '\u067e\u0646\u062c \u0645\u0646\u0637\u0642\u0629'],
  ['ar', '\u06cc\u06a9 \u0645\u0646\u0637\u0642\u0629'],
  ['en', '\u0924\u0940\u0928 areas'],
]) {
  test(`a planted third-language number word fails (${language}: ${value})`, () => {
    const name = `third-${language}-${value.codePointAt(0)}`;
    const planted = plantString(name, language, 'chip.open', value);
    assert.ok(
      inspectAnswer(planted).some((item) =>
        item.startsWith(`lexicon-hit:${language}.json:chip.open:`),
      ),
    );
    fs.rmSync(
      path.join(
        planted.root,
        'product',
        'assistant',
        'lexicons',
        'numerals.third.txt',
      ),
    );
    assert.equal(
      inspectAnswer(planted).some((item) => item.startsWith('lexicon-hit:')),
      false,
      'the third-language lexicon is the deciding guard',
    );
  });
}

test('a whole word is required: an English number inside a longer word passes', () => {
  const scanner = lexiconScanner(ROOT);
  for (const value of [
    'None of the phone content is often done',
    'Someone tone',
  ])
    assert.deepEqual(scanner.hits('chip.open', value), []);
});

test('the Arabic radius compound passes and the bare half still fails', () => {
  const scanner = lexiconScanner(ROOT);
  const radius = '\u0646\u0635\u0641 \u0642\u0637\u0631';
  assert.deepEqual(scanner.hits('draw.radius', radius), []);
  assert.deepEqual(scanner.hits('draw.radius', `\u0628${radius}`), []);
  assert.ok(
    scanner.hits(
      'draw.radius',
      '\u0646\u0635\u0641 \u0627\u0644\u0645\u0646\u0637\u0642\u0629',
    ).length > 0,
  );
});

test('a unit word holds only its own term, and only under its own key', () => {
  const scanner = lexiconScanner(ROOT);
  assert.deepEqual(scanner.hits('unit.usd_million', 'Million US dollars'), []);
  assert.deepEqual(scanner.hits('unit.percent', '%'), []);
  assert.ok(
    scanner.hits('chip.open', 'Million US dollars').includes('million'),
  );
  assert.ok(scanner.hits('unit.percent', 'percent').includes('percent'));
  assert.ok(scanner.hits('unit.usd_million', 'Two million').includes('two'));
  const planted = plantString(
    'unit-moved',
    'en',
    'chip.open',
    'USD per thousand requests',
  );
  assert.ok(
    inspectAnswer(planted).includes('lexicon-hit:en.json:chip.open:thousand'),
  );
});

const OLD_MATCHER = (raw, term) => raw.includes(term);

// The old guard searched raw JSON, including key names and review metadata.
// These are the exact old-only pairs on the shipped catalogues, grouped by cause.
const OLD_ONLY = [
  ['ar', 'ست', 'part of مستنتج and other longer words'],
  ['ar', 'تسع', 'part of التسعير'],
  ['ar', 'ألف', 'Fact chip price unit'],
  ['ar', 'مليون', 'Fact chip currency unit'],
  ['ar', 'نصف', 'fixed radius compound'],
  ['ar', 'أول', 'part of الأولية, primary health care'],
  ['ar', 'ربع', 'part of مربع'],
  ...['ar', 'en'].flatMap((locale) => [
    [locale, 'one', 'zone and none keys or longer words'],
    [locale, 'two', 'network key'],
    [locale, 'eight', 'height keys or longer words'],
    [locale, 'million', 'currency unit key'],
    [locale, 'millions', 'key name of a method sentence'],
    [locale, 'percent', 'unit key'],
    [locale, '%', 'Fact chip percent unit'],
    [locale, 'cent', 'keys or longer words including centre'],
    [locale, 'tres', 'keys or longer words including metres'],
  ]),
  ['en', 'thousand', 'Fact chip price unit'],
];

test('only the pinned substrings and unit or compound uses leave the old scan', () => {
  const scanner = lexiconScanner(ROOT);
  const lost = [];
  for (const locale of ['ar', 'en']) {
    const raw = fs.readFileSync(
      path.join(WEB, 'src/i18n', locale + '.json'),
      'utf8',
    );
    const hits = new Set(
      Object.entries(JSON.parse(raw).strings).flatMap(([key, value]) =>
        scanner.hits(key, value),
      ),
    );
    for (const term of scanner.terms)
      if (OLD_MATCHER(raw, term) && !hits.has(term)) lost.push([locale, term]);
  }
  assert.deepEqual(
    lost.sort(),
    OLD_ONLY.map(([lang, term]) => [lang, term]).sort(),
  );
});

function* prefixes() {
  for (const conjunction of ['', 'و', 'ف']) {
    for (const preposition of ['', 'ب', 'ك', 'ل']) {
      yield conjunction + preposition;
      yield conjunction + preposition + 'ال';
    }
    yield conjunction + 'لل';
  }
}

function* endings() {
  for (const suffix of ['', 'ة', 'ان', 'ين', 'ات', 'ا', 'ًا', 'اً', 'ٌ', 'ٍ'])
    yield suffix;
  for (const stem of ['', 'ا', 'ي', 'ت', 'تا', 'تي', 'ات'])
    for (const pronoun of [
      'ي',
      'نا',
      'ك',
      'كما',
      'كم',
      'كن',
      'ه',
      'ها',
      'هما',
      'هم',
      'هن',
    ])
      yield stem + pronoun;
}

test('every term has two word boundaries and Arabic forms keep both', () => {
  const scanner = lexiconScanner(ROOT);
  for (const term of scanner.terms) {
    const match = lexiconMatcher(term);
    assert.ok(match(term), term);
    for (const letter of ['x', 'ض', '7']) {
      assert.equal(match(letter + term), false, term);
      assert.equal(match(term + letter), false, term);
    }
    if (!/[\u0600-\u06FF]/u.test(term)) continue;
    for (const prefix of prefixes()) {
      assert.equal(match('ض' + prefix + term), false, term);
      assert.equal(match(prefix + term + 'ض'), false, term);
      for (const suffix of endings()) {
        const form = prefix + term + suffix;
        assert.ok(match('«' + form + '»'), form);
      }
    }
  }
});

test('only a complete radius compound is removed', () => {
  for (const compound of ['نصف قطر', 'نصف القطر']) {
    const strip = (word) => withoutCompounds(word, [compound]).trim();
    assert.equal(strip('وب' + compound), '');
    for (const word of ['ض' + compound, compound + 'ض'])
      assert.equal(strip(word), word);
  }
});
