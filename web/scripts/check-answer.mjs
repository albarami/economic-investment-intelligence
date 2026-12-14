/**
 * FE-40 companion checks for the answer surface.
 * Missing inputs fail. A lexicon file that is not scanned fails.
 */
import fs from 'node:fs';
import path from 'node:path';

const OFF_SCREEN = [
  'best',
  'odds',
  'chance',
  'probability',
  'confidence',
  'likely',
  'will',
  'spending power',
  'income present',
  'purchasing power',
];

const CLASS_WORDS = [
  'public',
  'private',
  'protected',
  'suppressed',
  'synthetic',
  'simulated',
  'fictional',
  'invented',
  'fixture',
  'demonstrator',
  'عام',
  'العام',
  'عامة',
  'العامة',
  'علني',
  'العلني',
  'علنية',
  'العلنية',
  'اصطناعي',
  'الاصطناعي',
  'اصطناعية',
  'الاصطناعية',
  'محاكاة',
  'المحاكاة',
  'بالمحاكاة',
  'محجوب',
  'المحجوب',
  'محجوبة',
  'المحجوبة',
];

const CATALOGUE_KEYS = [
  'claims',
  'components',
  'directives',
  'fragments',
  'questions',
  'version',
];

const LICENCE_FILES = [
  'mapbox-gl-rtl-text.txt',
  'ibm-plex-sans.txt',
  'ibm-plex-sans-arabic.txt',
];

const FONT_SOURCES = [
  ['@fontsource/ibm-plex-sans', 'LICENSE'],
  ['@fontsource/ibm-plex-sans-arabic', 'LICENSE'],
];

export function lexiconFiles(root) {
  const dir = path.join(root, 'product', 'assistant', 'lexicons');
  if (!fs.existsSync(dir)) return [];
  return fs
    .readdirSync(dir)
    .filter(
      (name) =>
        name.endsWith('.txt') ||
        name.endsWith('.yaml') ||
        name.endsWith('.yml'),
    )
    .map((name) => path.join(dir, name))
    .sort();
}

export function unscannedLexicons(present, scanned) {
  const seen = new Set(scanned);
  return present.filter((file) => !seen.has(file));
}

function readJson(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

function walkStrings(value, key, visit) {
  if (typeof value === 'string') {
    visit(key, value);
    return;
  }
  if (Array.isArray(value)) {
    for (const item of value) walkStrings(item, key, visit);
    return;
  }
  if (value && typeof value === 'object') {
    for (const [child, item] of Object.entries(value))
      walkStrings(item, child, visit);
  }
}

function word(pattern, value) {
  return new RegExp(
    `(?:^|[^\\p{L}\\p{N}])(?:${pattern})(?=$|[^\\p{L}\\p{N}])`,
    'iu',
  ).test(value);
}

function digitsOutsidePlaceholders(value) {
  const stripped = value.replace(/\{[A-Za-z_]+\}/g, '');
  return /\p{Nd}/u.test(stripped);
}

function catalogueProblems(file) {
  const problems = [];
  if (!fs.existsSync(file)) return ['catalogue-missing'];
  let parsed;
  try {
    parsed = readJson(file);
  } catch {
    return ['catalogue-unreadable'];
  }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed))
    return ['catalogue-shape'];
  const keys = Object.keys(parsed);
  if (
    keys.length !== CATALOGUE_KEYS.length ||
    CATALOGUE_KEYS.some((key) => !(key in parsed))
  )
    problems.push('catalogue-keys');
  if (
    typeof parsed.version !== 'string' ||
    !/^[0-9a-f]{64}$/.test(parsed.version)
  )
    problems.push('catalogue-version');
  return problems;
}

function stringProblems(file) {
  const problems = [];
  if (!fs.existsSync(file)) return ['strings-missing'];
  const parsed = readJson(file);
  const strings = parsed.strings;
  if (!strings || typeof strings !== 'object') return ['strings-shape'];
  walkStrings(strings, '', (key, value) => {
    if (digitsOutsidePlaceholders(value)) problems.push(`numeral:${key}`);
    if (value === 'pending-native-review')
      problems.push(`review-rendered:${key}`);
    const classKey = key.startsWith('drawer.class.');
    if (!classKey) {
      for (const term of CLASS_WORDS) {
        if (word(term, value)) problems.push(`class-word:${key}`);
      }
    }
    for (const term of OFF_SCREEN) {
      if (word(term.replace(' ', '\\s+'), value))
        problems.push(`off-screen:${key}`);
    }
    if (/footfall of\s+\S+/iu.test(value)) problems.push(`footfall:${key}`);
    const forecastAllowed =
      key.includes('series_forecast') || key.includes('denial');
    if (!forecastAllowed && word('forecast', value))
      problems.push(`forecast:${key}`);
  });
  return problems;
}

function lexiconProblems(root, catalogues) {
  const present = lexiconFiles(root);
  const scanned = [];
  const words = [];
  for (const file of present) {
    scanned.push(file);
    const text = fs.readFileSync(file, 'utf8');
    for (const line of text.split('\n')) {
      const trimmed = line.trim();
      if (trimmed.length > 0) words.push(trimmed);
    }
  }
  const missed = unscannedLexicons(present, scanned);
  const problems = missed.map(
    (file) => `lexicon-unscanned:${path.basename(file)}`,
  );
  for (const term of words) {
    for (const file of catalogues) {
      if (!fs.existsSync(file)) continue;
      const raw = fs.readFileSync(file, 'utf8');
      if (raw.includes(term))
        problems.push(`lexicon-hit:${path.basename(file)}`);
    }
  }
  return problems;
}

function disableProblems(web) {
  const problems = [];
  const roots = [path.join(web, 'src'), path.join(web, 'eslint.config.js')];
  const files = [];
  for (const root of roots) {
    if (!fs.existsSync(root)) continue;
    if (fs.statSync(root).isFile()) files.push(root);
    else collect(root, files);
  }
  for (const file of files) {
    if (!/\.(?:ts|tsx|js|mjs)$/.test(file)) continue;
    const text = fs.readFileSync(file, 'utf8');
    if (
      text.includes('eslint-disable') &&
      text.includes('numerals-only-in-fact-chip')
    )
      problems.push(`disable:${path.relative(web, file)}`);
  }
  return problems;
}

function collect(dir, files) {
  for (const name of fs.readdirSync(dir)) {
    const full = path.join(dir, name);
    if (name === 'node_modules' || name === 'dist') continue;
    const info = fs.statSync(full);
    if (info.isDirectory()) collect(full, files);
    else files.push(full);
  }
}

export function physicalAxis(text) {
  if (/(?:^|[^-\w])(?:left|right)\s*:/m.test(text)) return ['physical-axis'];
  if (
    /\b(?:margin|padding|border|inset|scroll-margin|scroll-padding)-(?:left|right)\b/.test(
      text,
    )
  )
    return ['physical-axis'];
  return [];
}

function styleProblems(file) {
  if (!fs.existsSync(file)) return ['style-missing'];
  return physicalAxis(fs.readFileSync(file, 'utf8'));
}

function licenceProblems(web, includeDist) {
  const problems = [];
  for (const [folder, name] of FONT_SOURCES) {
    const file = path.join(web, 'node_modules', folder, name);
    if (!fs.existsSync(file)) problems.push(`font-source:${folder}`);
  }
  if (includeDist) {
    const dist = path.join(web, 'dist');
    if (fs.existsSync(dist)) {
      for (const name of LICENCE_FILES) {
        const file = path.join(dist, 'licences', name);
        if (!fs.existsSync(file)) problems.push(`font-dist:${name}`);
      }
    }
  }
  return problems;
}

export function inspectAnswer({ root, web, includeDist = true }) {
  const problems = [
    ...catalogueProblems(
      path.join(web, 'src', 'brief', 'catalogue.generated.json'),
    ),
    ...stringProblems(path.join(web, 'src', 'i18n', 'en.json')),
    ...stringProblems(path.join(web, 'src', 'i18n', 'ar.json')),
    ...styleProblems(path.join(web, 'src', 'styles', 'answer.css')),
    ...disableProblems(web),
    ...licenceProblems(web, includeDist),
    ...lexiconProblems(root, [
      path.join(web, 'src', 'i18n', 'en.json'),
      path.join(web, 'src', 'i18n', 'ar.json'),
    ]),
  ];
  return problems;
}

function parseArgs(argv) {
  let root = null;
  let web = null;
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    if (arg === '--root' || arg === '--web') {
      const value = argv[index + 1];
      if (value === undefined) throw new Error(`missing value for ${arg}`);
      if (arg === '--root') root = value;
      else web = value;
      index += 1;
      continue;
    }
    throw new Error(`unknown argument ${arg}`);
  }
  const here = process.cwd();
  return {
    web: web ?? here,
    root: root ?? path.resolve(web ?? here, '..'),
  };
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  const problems = inspectAnswer(args);
  if (problems.length > 0) {
    for (const problem of problems) process.stderr.write(`${problem}\n`);
    process.exitCode = 1;
  }
}

const invoked =
  process.argv[1] && path.resolve(process.argv[1]).endsWith('check-answer.mjs');
if (invoked) main();
