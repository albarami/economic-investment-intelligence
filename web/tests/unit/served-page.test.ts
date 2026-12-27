import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { dirname, extname, resolve } from 'node:path';
import ts from 'typescript';

const read = (file: string) => readFileSync(file, 'utf8');

function runtimeImports(file: string) {
  const source = ts.createSourceFile(file, read(file), ts.ScriptTarget.Latest);
  const paths: string[] = [];
  function visit(node: ts.Node) {
    if (ts.isImportDeclaration(node)) {
      const clause = node.importClause;
      const bindings = clause?.namedBindings;
      if (
        clause?.isTypeOnly ||
        (!clause?.name &&
          bindings &&
          ts.isNamedImports(bindings) &&
          bindings.elements.length &&
          bindings.elements.every((e) => e.isTypeOnly))
      )
        return;
      if (ts.isStringLiteral(node.moduleSpecifier))
        paths.push(node.moduleSpecifier.text);
    } else if (ts.isExportDeclaration(node) && node.moduleSpecifier) {
      const exports = node.exportClause;
      if (
        node.isTypeOnly ||
        (exports &&
          ts.isNamedExports(exports) &&
          exports.elements.length &&
          exports.elements.every((e) => e.isTypeOnly))
      )
        return;
      if (ts.isStringLiteral(node.moduleSpecifier))
        paths.push(node.moduleSpecifier.text);
    } else if (
      ts.isCallExpression(node) &&
      node.expression.kind === ts.SyntaxKind.ImportKeyword
    ) {
      const path = node.arguments[0];
      assert.ok(
        path && ts.isStringLiteralLike(path),
        'Unresolved dynamic import in ' + file,
      );
      paths.push(path.text);
    }
    ts.forEachChild(node, visit);
  }
  visit(source);
  return paths;
}

function servedModules() {
  const entry = read('index.html').match(
    /<script\s+type="module"\s+src="([^"]+)"/,
  )?.[1];
  assert.ok(entry, 'Missing page entry');
  const seen = new Set<string>();
  function walk(path: string, from: string) {
    if (!path.startsWith('.') && !path.startsWith('/')) return;
    const base = path.startsWith('/')
      ? resolve('.' + path)
      : resolve(dirname(from), path.split('?')[0]!);
    if (!base.startsWith(resolve('src') + '/') || /\.(css|json)$/.test(base))
      return;
    const file = [
      base,
      ...['.ts', '.tsx', '.js', '.mjs'].flatMap((ext) => [
        base + ext,
        base + '/index' + ext,
      ]),
    ].find((f) => statSync(f, { throwIfNoEntry: false })?.isFile());
    assert.ok(file, 'Missing import ' + path + ' from ' + from);
    if (seen.has(file)) return;
    seen.add(file);
    for (const child of runtimeImports(file)) walk(child, file);
  }
  walk(entry, 'index.html');
  return [...seen].map((file) => file.slice(process.cwd().length + 1));
}

// Run with node --experimental-strip-types after npm run build. A fresh
// checkout can run the source test before any output directory exists.
if (import.meta.main) {
  const { test } = await import('node:test');
  test('T5 built scripts exclude the question matcher', () => {
    // The tokenizer also survives a tree-shaken import of just LayerAnswer.
    const markers = [
      'planning new business company project',
      String.raw`/[^\p{L}\p{N}]+/u`,
    ];
    const source = read('src/journeys/question-match.ts');
    for (const marker of markers) assert.ok(source.includes(marker), marker);
    const files = readdirSync('dist', {
      recursive: true,
      encoding: 'utf8',
    }).filter((file) => ['.js', '.mjs'].includes(extname(file)));
    assert.ok(files.length > 0);
    assert.deepEqual(
      files.filter((file) => {
        const code = read('dist/' + file);
        return markers.some((marker) => code.includes(marker));
      }),
      [],
    );
  });
} else {
  const { expect, it } = await import('vitest');
  it('T5 walks the served page without the matcher or follow-up', () => {
    const modules = servedModules();
    expect(modules).toContain('src/app/MountedPublicShell.tsx');
    expect(modules).toContain('src/journeys/answer/parts.ts');
    expect(
      modules.filter((path) =>
        /\/(question-match\.ts|FollowUp\.tsx)$/.test(path),
      ),
    ).toEqual([]);
  });
}
