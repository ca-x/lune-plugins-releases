"""Plan independent plugin updates and carry forward verified release assets."""
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

IDS = ('hls-ad-filter', 'parental-control', 'content-source', 'xiaoya')


def version(tag):
    if not re.fullmatch(r'v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}', tag):
        raise ValueError('Expected a stable tag')
    return tuple(map(int, tag[1:].split('.')))


def ids(tag):
    return IDS + (('tinyasr',) if version(tag) >= (0, 3, 19) else ())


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
        if name != 'lune-' + plugin:
            raise ValueError('Unexpected Cargo package')
        package_tag = 'v' + manifest['package'].pop('version')
        if version(package_tag) > version(tag):
            raise ValueError('Package newer than catalog')
        files = {p.relative_to(folder): p.read_bytes() for p in folder.rglob('*')
                 if p.is_file() and p != folder / 'Cargo.toml'}
        result[plugin] = package_tag, (workspace, entries[plugin], manifest, files,
                                       dependencies(lock, name, package_tag))
    return result


def plan(previous, current, base, tag):
    if version(tag) < version(base):
        raise ValueError('Stale catalog tag')
    old, new = snapshot(previous, base), snapshot(current, tag)
    build, reuse = [], []
    for plugin, (release, inputs) in new.items():
        prior, original = old.get(plugin, (None, None))
        if original != inputs:
            # Only changed plugins adopt the new catalog number. It must exceed
            # *all* past versions, even those superseded by a corrected catalog.
            if release != tag or version(release) <= version(base):
                raise ValueError(f'{plugin}: bump this changed package to {tag}')
            build.append(plugin)
        elif prior == release:
            reuse.append(plugin)
        else:
            raise ValueError(f'{plugin}: unchanged package must stay at {prior}')
    if tag != base and not build:
        raise ValueError('Nothing to release')
    return build, reuse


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
            dest = built / f"lune_{plugin.replace('-', '_')}-{platform}.so"
            if dest.exists():
                raise ValueError('Unexpected rebuild of an unchanged plugin')
            shutil.copyfile(prior / asset['name'], dest)


def check(reuse, tag, prior, output):
    previous = entries(prior) if reuse else {}
    actual = entries(output)
    for plugin in ids(tag):
        if plugin in reuse:
            if actual[plugin] != previous[plugin]:
                raise ValueError(f'{plugin}: signed entry changed without a version bump')
        elif actual[plugin]['version'] != tag:
            raise ValueError(f'{plugin}: built package version must match {tag}')


if __name__ == '__main__':
    command, base, tag, *args = sys.argv[1:]
    if command == 'plan':
        changed, retained = plan(Path('previous'), Path('source'), base, tag)
        print('build=' + ' '.join(changed))
        print('reuse=' + ' '.join(retained))
    elif command == 'carry':
        carry(args[0].split(), base, Path('prior'), Path('built'))
    elif command == 'check':
        check(args[0].split(), tag, Path('prior'), Path('dist'))
    else:
        raise ValueError('Unknown command')
