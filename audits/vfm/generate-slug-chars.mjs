// Freeze the VFM 2.7.2 dependency's Unicode slug character set.
// No Node.js or external package is needed at runtime.
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync } from 'node:fs';
import { slug } from 'github-slugger';
import { dirname, join } from 'node:path';
const require = createRequire(import.meta.url);
const root = dirname(require.resolve('github-slugger'));
const pkg = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
if (pkg.version !== '2.0.0') throw Error('Expected github-slugger 2.0.0');
const license = readFileSync(join(root, 'LICENSE'), 'utf8').trim();
const bounds = [];
let previous = false;
for (let n = 0; n <= 0x110000; n++) {
  const allowed = n < 0x110000 && slug(String.fromCodePoint(n), true) !== '';
  if (allowed !== previous) bounds.push(n);
  previous = allowed;
}
const lines = [];
for (let i = 0; i < bounds.length; i += 10) {
  lines.push('    ' + bounds.slice(i, i + 10).map(n => '0x' + n.toString(16)).join(', ') + ',');
}
const result = '# ruff: noqa: E501\n"""Generated from github-slugger 2.0.0 (ISC); see audits/vfm/generate-slug-chars.mjs.\n\n'
  + license + '\n"""\n\n# Alternating inclusive starts and exclusive ends of allowed ranges.\n'
  + 'BOUNDS = (\n' + lines.join('\n') + '\n)\n';
const path = new URL('../../src/mal_markdown/parser/vfm/_slug_chars.py', import.meta.url);
if (process.argv.includes('--check')) {
  if (readFileSync(path, 'utf8') !== result) throw Error('Slug character set changed');
} else {
  writeFileSync(path, result);
}
console.log('Verified ' + bounds.length / 2 + ' slug character ranges');
