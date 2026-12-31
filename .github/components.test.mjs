import { deepStrictEqual, throws } from 'node:assert/strict';
import { test } from 'node:test';
import { pagesAlias, pins, slots } from './components.mjs';

function entry(id = 'hls-ad-filter') {
  const pin = (host, digit) => ({
    id: `${host}.${id}`, api: '1.0', version: '1.0.0', build: 2, sha256: digit.repeat(64),
  });
  return {id, page: '<html></html>', components: {
    schema: 'lune-components/v1', server: 'abi2', web: 'host/v1',
    nsh: {standard: pin('org.eu.czyt.lune', 'a'), tv: pin('org.eu.czyt.lune.tv', 'b')},
  }};
}

test('both host feeds are fixed by official slot and full package digest', () => {
  for (const id of slots) {
    const urls = pins(entry(id)).map(item => item.url);
    const base = 'https://ca-x.github.io/lune-web/updates/extensions';
    deepStrictEqual(urls, [
      `${base}/standard/${id}/by-sha256/${'a'.repeat(64)}`,
      `${base}/tv/${id}/by-sha256/${'b'.repeat(64)}`,
    ]);
  }
});

test('reject undeclared hosts, extra URLs, shared digests or invalid package pins', () => {
  throws(() => pins(entry('other')));
  throws(() => pins({...entry(), page: ''}));
  for (const patch of [
    {id: 'org.eu.czyt.lune.tv.hls-ad-filter'}, {url: 'https://example.invalid'},
    {api: '2.0'}, {version: '1.0.0-beta'}, {build: 0}, {build: 2 ** 32},
    {sha256: 'b'.repeat(64)}, {sha256: 'A'.repeat(64)},
  ]) {
    const item = entry();
    Object.assign(item.components.nsh.standard, patch);
    throws(() => pins(item));
  }
});

test('only follow the GitHub Pages alias to the identical pinned path', () => {
  const url = `${pins(entry())[0].url}/latest.json`;
  const alias = url.replace('ca-x.github.io', 'ca-x.czyt.eu.org');
  deepStrictEqual(pagesAlias(url, alias), alias);
  for (const other of [null, alias.replace('https:', 'http:'), alias.replace('standard', 'tv'),
    alias.replace('ca-x.czyt.eu.org', 'another.invalid'), alias + '?other=1']) {
    throws(() => pagesAlias(url, other));
  }
});
