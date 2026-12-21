import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
const dir = process.argv[2] ? pathToFileURL(resolve(process.argv[2]) + '/') : new URL('./', import.meta.url);
const json = file => JSON.parse(readFileSync(new URL(file, dir), 'utf8'));
const validId = id => typeof id === 'string' && /^[\w.-]{1,96}$/.test(id);
const text = (s, size) => typeof s === 'string' && s.trim() && Buffer.byteLength(s) <= size && !/\p{Cc}/u.test(s);
function fields(obj, allowed) {
  for (const key of Object.keys(obj)) assert(allowed.includes(key), `Unexpected field ${key}`);
  if ('mature' in obj) assert.equal(typeof obj.mature, 'boolean');
}
let checked = 0;
if (existsSync(new URL('lists.json', dir))) {
  const doc = json('lists.json');
  fields(doc, ['schema','lists']);
  assert.equal(doc.schema, 'lune-lists/v1');
  assert(Array.isArray(doc.lists) && doc.lists.length >= 1 && doc.lists.length <= 8);
  const ids = new Set();
  for (const list of doc.lists) {
    fields(list, ['id','name','mature','items']);
    assert(validId(list.id) && !ids.has(list.id) && text(list.name, 120));
    ids.add(list.id);
    assert(Array.isArray(list.items) && list.items.length >= 1 && list.items.length <= 50);
    for (const item of list.items) {
      fields(item, ['title','year','mature']);
      assert(text(item.title, 240));
      if (item.year != null) assert(Number.isInteger(item.year) && item.year >= 1888 && item.year <= 9999);
    }
  }
  checked++;
  console.log('List schema passed');
}
if (existsSync(new URL('source.json', dir))) {
  const { plugins } = json('source.json');
  assert(Array.isArray(plugins) && plugins.length >= 1 && plugins.length <= 64);
  const ids = new Set();
  for (const entry of plugins) {
    assert(validId(entry.id) && !ids.has(entry.id));
    ids.add(entry.id);
    const file = new URL(entry.url, dir);
    assert(file.href.startsWith(dir.href), 'Use a local script inside the test directory');
    const { default: factory, meta } = await import(file.href);
    assert.equal(entry.id, meta.id);
    assert.equal(entry.version, meta.version);
    assert.equal(meta.protocol, 1);
    assert.equal(meta.kind, 'source');
    assert(text(meta.name, 200));
    if (meta.id === 'org.example.shorts') {
      const source = await factory({});
      const categoryId = (await source.catalog.getCategories({}))[0].id;
      const film = (await source.catalog.list({ categoryId })).items[0];
      assert.equal((await source.search.search({ query: film.title })).items[0].id, film.id);
      const detail = await source.media.getDetail({ id: film.id });
      const pl = detail.playlists[0];
      const args = { mediaId: film.id, playlistId: pl.id, episodeId: pl.episodes[0].id };
      const stream = (await source.media.resolvePlayback(args)).streams[0];
      assert.equal(new URL(stream.url).protocol, 'https:');
      await assert.rejects(async () => source.media.resolvePlayback({ ...args, episodeId: 'unknown' }));
      console.log('Sample catalog, search, detail and stream contract passed');
    }
    console.log('Source metadata passed', meta.id);
  }
  checked++;
}
assert(checked, 'Expected lists.json or source.json');
