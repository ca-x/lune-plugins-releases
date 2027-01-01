// Network preflight runs without the catalog signing key. Verify the exact
// immutable manifests consumed by the client, never a mutable "latest" alias.
import { ok, strictEqual as equal } from 'node:assert';
import { createHash, createPublicKey, verify } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { pagesAlias, pins, slots, sources } from './components.mjs';

const root = readFileSync(new URL('nsh-updates.pub', import.meta.url), 'utf8').trim();
const key = createPublicKey({format: 'jwk', key: {
  kty: 'OKP', crv: 'Ed25519', x: Buffer.from(root, 'base64').toString('base64url'),
}});

async function download(url, limit) {
  const signal = AbortSignal.timeout(20000);
  let r = await fetch(url, {redirect: 'manual', signal});
  if (r.status === 301) {
    // GitHub Pages redirects the organization to its custom domain. Only the
    // exact HTTPS alias of the same immutable file is an acceptable redirect.
    await r.body?.cancel();
    const target = pagesAlias(url, r.headers.get('location'));
    r = await fetch(target, {redirect: 'error', signal});
  }
  equal(r.status, 200, `Missing ${url}`);
  const chunks = [];
  let size = 0;
  for await (const chunk of r.body) {
    size += chunk.byteLength;
    ok(size <= limit, `Oversized ${url}`);
    chunks.push(chunk);
  }
  return Buffer.concat(chunks);
}

async function check({id, pin, url}) {
  const [manifest, signature] = await Promise.all([
    download(`${url}/latest.json`, 64 * 1024), download(`${url}/latest.json.sig`, 128),
  ]);
  const message = Buffer.concat([Buffer.from('nsh-updater-manifest\0'), manifest]);
  ok(verify(null, message, key, Buffer.from(signature.toString().trim(), 'base64')), `Invalid NSH signature: ${pin.id}`);
  const info = JSON.parse(manifest);
  equal(info.id, pin.id);
  equal(info.version, pin.version);
  const pkg = info.package;
  equal(pkg.version, pin.version);
  equal(pkg.build, pin.build);
  equal(pkg.sha256, pin.sha256);
  equal(pkg.url, `${url}/${id}.nshpkg`);
  ok(Number.isInteger(pkg.size) && pkg.size > 0 && pkg.size <= 16 * 1024 * 1024);
  const bytes = await download(pkg.url, pkg.size);
  equal(bytes.length, pkg.size);
  equal(createHash('sha256').update(bytes).digest('hex'), pin.sha256);
  console.log(`${pin.id} ${pin.version} build ${pin.build}: NSH signature and package OK`);
}

const {plugins, tag} = JSON.parse(readFileSync(process.argv[2]));
const [major, minor, patch] = tag.slice(1).split('.').map(Number);
const withSources = major > 0 || minor > 3 || (minor === 3 && patch >= 26);
const required = slots.filter(id => withSources || !sources.has(id));
const feeds = required.flatMap(id => pins(plugins.find(p => p.id === id)));
await Promise.all(feeds.map(check));
