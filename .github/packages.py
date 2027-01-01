"""Plan independent plugin updates and carry forward verified release assets."""
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

PLATFORMS = {'linux-x86_64', 'linux-aarch64'}
IDS = ('hls-ad-filter', 'parental-control', 'content-source', 'xiaoya')


SOURCES = {'org.eu.czyt.bilibili': 'lune-bilibili-source', 'org.eu.czyt.rss': 'lune-rss-source'}


def crate(plugin):
    return SOURCES.get(plugin, 'lune-' + plugin)


def version(tag):
    if not re.fullmatch(r'v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}', tag):
        raise ValueError('Expected a stable tag')
    return tuple(map(int, tag[1:].split('.')))


def ids(tag):
    current = version(tag)
    return (IDS + (('tinyasr',) if current >= (0, 3, 19) else ())
            + (tuple(SOURCES) if current >= (0, 3, 26) else ()))


def toml(path):
    return tomllib.loads(path.read_text(encoding='utf-8'))


def dependencies(lock, name, package_tag):
    """Only changes to the transitive lockfile entries used by this crate count."""
    pending = [name]
    result = {}
    while pending:
        spec = pending.pop()
        if spec in result:
            continue
        matches = [row for row in lock if spec in (
            row['name'], f"{row['name']} {row['version']}",
            f"{row['name']} {row['version']} ({row.get('source')})")]
        if len(matches) != 1:
            raise ValueError('Unresolved or ambiguous Cargo.lock dependency')
        row = matches[0].copy()
        if spec == name and 'v' + row.pop('version') != package_tag:
            raise ValueError('Cargo.lock does not match package version')
        result[spec] = row
        pending.extend(row.get('dependencies', []))
    return result


def snapshot(root, tag):
    workspace = toml(root / 'Cargo.toml')
    if 'v' + workspace['workspace']['metadata']['release'].pop('version') != tag:
        raise ValueError('Workspace/tag mismatch')
    lock = toml(root / 'Cargo.lock')['package']
    catalog = json.loads((root / '.github/plugin-catalog.json').read_bytes())
    entries = {entry['id']: entry for entry in catalog}
    if len(catalog) != len(ids(tag)) or set(entries) != set(ids(tag)):
        raise ValueError('Review official package identities before changing the set')
    # Membership is separately checked against the versioned allowlist above.
    members = workspace['workspace'].pop('members', None)
    if members is not None and sorted(members) != sorted('plugins/' + p for p in ids(tag)):
        raise ValueError('Unexpected workspace members')
    result = {}
    for plugin in ids(tag):
        folder = root / 'plugins' / plugin
        manifest = toml(folder / 'Cargo.toml')
        name = manifest['package']['name']
        if name != crate(plugin):
            raise ValueError('Unexpected Cargo package')
        package_tag = 'v' + manifest['package'].pop('version')
        if version(package_tag) > version(tag):
            raise ValueError('Package newer than catalog')
        files = {p.relative_to(folder): p.read_bytes() for p in folder.rglob('*')
                 if p.is_file() and p != folder / 'Cargo.toml'}
        metadata = entries[plugin].copy()
        presentation = {'page': files.pop(Path('index.html'), None)}
        if 'components' in metadata:
            presentation['components'] = metadata.pop('components')
        inputs = workspace, metadata, manifest, files, dependencies(lock, name, package_tag)
        result[plugin] = package_tag, inputs, presentation
    return result


def independent_page(inputs):
    """Fail closed for build scripts, embedded pages and indirect Rust includes."""
    _, _, manifest, files, _ = inputs
    if (Path('build.rs') in files or manifest['package'].get('build')
            or manifest.get('lib', {}).get('path', 'src/lib.rs') != 'src/lib.rs'):
        return False
    for path, source in files.items():
        if path.suffix != '.rs':
            continue
        # The standalone CLI prints its version but is not part of cargo build --lib.
        if b'CARGO_PKG_VERSION' in source and not path.is_relative_to('src/bin'):
            return False
        if b'index.html' in source or b'plugin-catalog.json' in source:
            return False
        for include in re.finditer(rb'\binclude(?:_bytes|_str)?\b', source):
            # Allow literal, separately tracked data (bridge.js, models.json).
            # Dynamic paths, macro aliases and include! source are not provably safe.
            literal = re.match(rb'include_(?:str|bytes)\s*!\s*\(\s*"([a-zA-Z0-9_./-]+)"\s*\)',
                               source[include.start():])
            if not literal:
                return False
            asset = Path(os.path.normpath(path.parent / literal[1].decode()))
            if asset not in files:
                return False
    return True


def plan(previous, current, base, tag):
    """Return rebuilds, all libraries to carry, and the subset to re-version."""
    if version(tag) < version(base):
        raise ValueError('Stale catalog tag')
    old, new = snapshot(previous, base), snapshot(current, tag)
    build, reuse, pages = [], [], []
    for plugin, (release, inputs, presentation) in new.items():
        prior, original, old_presentation = old.get(plugin, (None, None, None))
        if original != inputs or old_presentation != presentation:
            # Only changed plugins adopt the new catalog number. It must exceed
            # *all* past versions, even those superseded by a corrected catalog.
            if release != tag or version(release) <= version(base):
                raise ValueError(f'{plugin}: bump this changed package to {tag}')
            if original == inputs and independent_page(inputs):
                reuse.append(plugin)
                pages.append(plugin)
            else:
                build.append(plugin)
        elif prior == release:
            reuse.append(plugin)
        else:
            raise ValueError(f'{plugin}: unchanged package must stay at {prior}')
    if tag != base and not (build or pages):
        raise ValueError('Nothing to release')
    return build, reuse, pages


def entries(directory):
    rows = json.loads((directory / 'plugins.json').read_bytes())['plugins']
    return {row['id']: row for row in rows}


def carry(reuse, base, prior, built):
    """Every published catalog is complete, even when its package versions differ."""
    if not reuse:
        return
    subprocess.run(['node', str(Path(__file__).with_name('catalog.mjs')),
                    'verify', base, str(prior)], check=True)
    previous = entries(prior)
    for plugin in reuse:
        for platform, asset in previous[plugin]['binaries'].items():
            dest = built / f"{crate(plugin).replace('-', '_')}-{platform}.so"
            if dest.exists():
                raise ValueError('Unexpected rebuild of an unchanged plugin')
            shutil.copyfile(prior / asset['name'], dest)


def binary_hashes(row):
    binaries = row.get('binaries', {})
    if set(binaries) != PLATFORMS:
        raise ValueError('Expected both binary platforms')
    hashes = {platform: asset.get('sha256', '') for platform, asset in binaries.items()}
    if not all(isinstance(digest, str) and re.fullmatch('[0-9a-f]{64}', digest) for digest in hashes.values()):
        raise ValueError('Invalid binary sha256')
    return hashes


def check(reuse, tag, prior, output, pages=()):
    if not set(pages) <= set(reuse) <= set(ids(tag)):
        raise ValueError('Page updates must be reused catalog plugins')
    previous = entries(prior) if reuse else {}
    actual = entries(output)
    for plugin in ids(tag):
        if plugin in pages:
            old, new = previous[plugin], actual[plugin]
            if new['version'] != tag or version(old['version']) >= version(tag):
                raise ValueError(f'{plugin}: page update must bump version to {tag}')
            if binary_hashes(old) != binary_hashes(new):
                raise ValueError(f'{plugin}: reused binary sha256 changed')
            excluded = {'version', 'page', 'components', 'binaries'}
            if ({k: v for k, v in old.items() if k not in excluded} !=
                    {k: v for k, v in new.items() if k not in excluded}):
                raise ValueError(f'{plugin}: unexpected metadata change for page update')
        elif plugin in reuse:
            if actual[plugin] != previous[plugin]:
                raise ValueError(f'{plugin}: signed entry changed without a version bump')
        elif actual[plugin]['version'] != tag:
            raise ValueError(f'{plugin}: built package version must match {tag}')


if __name__ == '__main__':
    command, base, tag, *args = sys.argv[1:]
    if command == 'plan':
        changed, retained, pages = plan(Path('previous'), Path('source'), base, tag)
        print('build=' + ' '.join(changed))
        print('reuse=' + ' '.join(retained))
        print('pages=' + ' '.join(pages))
    elif command == 'carry':
        carry(args[0].split(), base, Path('prior'), Path('built'))
    elif command == 'check':
        check(args[0].split(), tag, Path('prior'), Path('dist'), args[1].split() if len(args) > 1 else ())
    else:
        raise ValueError('Unknown command')
