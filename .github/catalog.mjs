// The release job runs only this public, reviewed code. Never load a built .so,
// a script from the source tag, or a dependency from the downloaded artifact.
import { ok, strictEqual as equal, deepStrictEqual as same } from 'node:assert';
import { createHash, createPrivateKey, createPublicKey, sign, verify } from 'node:crypto';
import { lstatSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { pins, sources } from './components.mjs';
import { join } from 'node:path';

const repository = 'ca-x/lune-plugins-releases';
const packages = new Map([
  ['hls-ad-filter', ['org.cax.lune.hlsfilter', 'hls', 'professional']],
  ['parental-control', ['org.cax.lune.parental', 'parental', 'professional']],
  ['content-source', ['org.cax.lune.content', 'content', 'professional']],
  ['xiaoya', ['xiaoya', 'library', 'free']],
]);
const platforms = new Map([['linux-x86_64', 62], ['linux-aarch64', 183]]);
const version = /^v(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}$/;

function keyBytes(text) {
  ok(typeof text === 'string' && /^[A-Za-z0-9+/]{43}$/.test(text), 'Expected a 32-byte unpadded key');
  const bytes = Buffer.from(text, 'base64');
  ok(bytes.toString('base64') === text + '=', 'Invalid key encoding');
  return bytes.toString('base64url');
}

function publicKey(text) {
  return createPublicKey({format: 'jwk', key: {kty: 'OKP', crv: 'Ed25519', x: keyBytes(text)}});
}

function check(mode, tag, dir) {
  ok(['verify', 'sign', 'rehearse'].includes(mode) && version.test(tag));
  const files = new Set(readdirSync(dir));
  function read(name, limit) {
    ok(files.delete(name), `Missing or duplicate ${name}`);
    const path = join(dir, name);
    const info = lstatSync(path);
    ok(info.isFile() && info.size > 0 && info.size <= limit, `Invalid ${name}`);
    return readFileSync(path);
  }
  const author = readFileSync(new URL('lune.pub', import.meta.url), 'utf8').trim();
  ok(author.startsWith('1:'));
  const cert = read('plugin-key.json', 4096);
  const authorization = Buffer.concat([Buffer.from('LUNE plugin repository signing key v1\0'), cert]);
  ok(verify(null, authorization, publicKey(author.slice(2)), read('plugin-key.json.sig', 64)), 'Invalid certificate');
  const identity = JSON.parse(cert);
  equal(identity.repository, repository);
  const certified = publicKey(identity.key);
  const catalog = read('plugins.json', 256 * 1024);
  const data = JSON.parse(catalog);
  equal(data.api, 2);
  equal(data.repository, repository);
  equal(data.tag, tag);
  ok(Array.isArray(data.plugins));
  const unseen = new Map(packages);
  const [major, minor, patch] = tag.slice(1).split('.').map(Number);
  if (major > 0 || minor > 3 || (minor === 3 && patch >= 19)) {
    unseen.set('tinyasr', ['tinyasr', 'speech', 'free']);
  }
  if (major > 0 || minor > 3 || (minor === 3 && patch >= 26)) {
    for (const id of sources.keys()) unseen.set(id, [id, 'source', 'professional']);
  }
  for (const plugin of data.plugins) {
    same([plugin.package, plugin.capability, plugin.license], unseen.get(plugin.id));
    unseen.delete(plugin.id);
    ok(version.test(plugin.version));
    if (plugin.id !== 'tinyasr' && (major > 0 || minor > 3 || (minor === 3 && patch >= 22))) {
      pins(plugin);
    } else {
      equal(plugin.components, undefined);
    }
    same(new Set(Object.keys(plugin.binaries)), new Set(platforms.keys()));
    for (const [platform, machine] of platforms) {
      const {name, sha256} = plugin.binaries[platform];
      const crate = sources.get(plugin.id) ?? `lune-${plugin.id}`;
      equal(name, `${crate}-${plugin.version}-${platform}.so`);
      const bytes = read(name, 16 * 1024 * 1024);
      // ELF64, little endian, shared object, expected CPU.
      equal(bytes.subarray(0, 6).toString('hex'), '7f454c460201');
      equal(bytes.readUInt16LE(16), 3);
      equal(bytes.readUInt16LE(18), machine);
      equal(createHash('sha256').update(bytes).digest('hex'), sha256);
    }
  }
  equal(unseen.size, 0);
  const message = Buffer.concat([Buffer.from('LUNE plugin release catalog v1\0'), catalog]);
  const signature = mode === 'verify' ? read('plugins.json.sig', 64) : null;
  equal(files.size, 0, 'Unexpected release file');
  let result = signature;
  if (!result) {
    const seed = process.env.LUNE_PLUGIN_SIGNING_KEY?.trim();
    ok(seed, 'Missing LUNE_PLUGIN_SIGNING_KEY');
    const key = createPrivateKey({format: 'jwk', key: {
      kty: 'OKP', crv: 'Ed25519', x: keyBytes(identity.key), d: keyBytes(seed),
    }});
    ok(createPublicKey(key).equals(certified), 'Key does not match the certified repository key');
    result = sign(null, message, key);
  }
  ok(verify(null, message, certified, result), 'Invalid catalog signature');
  // Verification runs never write/export a second signature for an existing tag.
  if (mode === 'sign') writeFileSync(join(dir, 'plugins.json.sig'), result, {flag: 'wx'});
  console.log(`${tag}: certificate, ${data.plugins.length} plugin identities, ${data.plugins.length * platforms.size} ELF binaries, SHA-256 and Ed25519 OK (${mode})`);
}

check(...process.argv.slice(2));
