/** Generate the reference HTML using the pinned, published VFM package. */
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync } from 'node:fs';
import { stringify, readMetadata } from '@vivliostyle/vfm';

const require = createRequire(import.meta.url);
const pkg = require('@vivliostyle/vfm/package.json');
if (pkg.version !== '2.7.2') throw Error('Expected VFM 2.7.2');

const casesPath = new URL('../../tests/fixtures/vfm/cases.json', import.meta.url);
const outputPath = new URL('../../tests/fixtures/vfm/expected.json', import.meta.url);
const cases = JSON.parse(readFileSync(casesPath, 'utf8'));
const results = cases.map(({ id, markdown, options, upstream_html, custom_keys, expected_error }) => {
  const settings = { partial: true, disableFormatHtml: true, ...options };
  let result;
  try {
    result = { html: stringify(markdown, settings), metadata: readMetadata(markdown, custom_keys) };
  } catch (error) {
    if (error.name !== expected_error) throw error;
    result = { error: { name: error.name, message: error.message } };
  }
  if (expected_error && result.error?.name !== expected_error) {
    throw Error('Expected reference error: ' + id);
  }
  if (upstream_html !== undefined && result.html !== upstream_html) {
    throw Error('Published package disagrees with upstream assertion: ' + id);
  }
  return { id, ...result };
});
const data = JSON.stringify({ version: pkg.version, results }, (_key, value) => {
  if (typeof value === 'number' && !Number.isFinite(value)) {
    return { nonFinite: String(value) };
  }
  return value;
}, 2) + '\n';
if (process.argv.includes('--check')) {
  if (readFileSync(outputPath, 'utf8') !== data) throw Error('Reference output changed');
} else {
  writeFileSync(outputPath, data);
}
console.log(`Verified ${results.length} VFM ${pkg.version} cases`);
