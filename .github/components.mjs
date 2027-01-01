import { ok, strictEqual as equal, deepStrictEqual as same } from 'node:assert';

// No URLs or alternate hosts are accepted from a release artifact.
export const sources = new Map([
  ['org.eu.czyt.bilibili', 'lune-bilibili-source'],
  ['org.eu.czyt.rss', 'lune-rss-source'],
]);
export const slots = ['hls-ad-filter', 'parental-control', 'content-source', 'xiaoya', ...sources.keys()];
const variants = ['standard', 'tv'];
function fields(value, names) {
  same(Object.keys(value).sort(), names);
}

export function pins(plugin) {
  const {id, components: c} = plugin;
  ok(slots.includes(id));
  fields(c, ['nsh', 'schema', 'server', 'web']);
  equal(c.schema, 'lune-components/v1');
  equal(c.server, 'abi2');
  ok(typeof plugin.page === 'string' && plugin.page.length > 0);
  equal(c.web, 'host/v1');
  fields(c.nsh, variants);
  ok(c.nsh.standard.sha256 !== c.nsh.tv.sha256);
  return variants.map(variant => {
    const pin = c.nsh[variant];
    fields(pin, ['api', 'build', 'id', 'sha256', 'version']);
    const host = variant === 'standard' ? 'org.eu.czyt.lune' : 'org.eu.czyt.lune.tv';
    equal(pin.id, `${host}.${id}`);
    equal(pin.api, '1.0');
    ok(typeof pin.version === 'string' && /^(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}$/.test(pin.version));
    ok(Number.isInteger(pin.build) && pin.build > 0 && pin.build <= 0xffffffff);
    ok(typeof pin.sha256 === 'string' && /^[a-f0-9]{64}$/.test(pin.sha256));
    const url = `https://ca-x.github.io/lune-web/updates/extensions/${variant}/${id}/by-sha256/${pin.sha256}`;
    return {id, pin, url};
  });
}

export function pagesAlias(url, location) {
  const prefix = 'https://ca-x.github.io/lune-web/updates/extensions/';
  ok(url.startsWith(prefix));
  const target = 'https://ca-x.czyt.eu.org/lune-web/updates/extensions/' + url.slice(prefix.length);
  equal(location, target);
  return target;
}
