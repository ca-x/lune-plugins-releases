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
    if len(catalog) != len(IDS) or set(entries) != set(IDS):
        raise ValueError('Review official package identities before changing the set')
    result = {}
    for plugin in IDS:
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
    build, reuse = [], {}
    for plugin, (release, inputs) in new.items():
        prior, original = old[plugin]
        if original != inputs:
            # Use the new catalog number only for plugins that changed. This also
            # prevents reuse of a historical version number after a correction.
            if release != tag or version(release) <= version(base):
                raise ValueError(f'{plugin}: bump this changed package to {tag}')
            build.append(plugin)
        elif prior == release:
            reuse[plugin] = base
        elif (base, tag, prior, release) == ('v0.3.14', 'v0.3.15', 'v0.3.14', 'v0.3.13') and plugin in (
                'parental-control', 'content-source', 'xiaoya'):
            # One-time catalog repair, with unchanged inputs and the exact original
            # signed .13 entry. Installed .14 packages are never downgraded by LUNE.
            reuse[plugin] = release
        else:
            raise ValueError(f'{plugin}: unchanged package must stay at {prior}')
    if tag != base and not build and set(reuse.values()) == {base}:
        raise ValueError('Nothing to release')
    return build, reuse


def carry(reuse, base_dir, built, output=None):
    """Use only catalogs verified by catalog.mjs; preserve the entire signed entry."""
    if output is not None:
        actual = {p['id']: p for p in json.loads((output / 'plugins.json').read_bytes())['plugins']}
    for tag in sorted(set(reuse.values())):
        version(tag)
        directory = base_dir / tag
        if output is None:
            subprocess.run(['node', str(Path(__file__).with_name('catalog.mjs')),
                            'verify', tag, str(directory)], check=True)
        rows = {p['id']: p for p in json.loads((directory / 'plugins.json').read_bytes())['plugins']}
        for plugin, source in reuse.items():
            if source != tag:
                continue
            row = rows[plugin]
            if output is not None:
                if actual[plugin] != row:
                    raise ValueError(f'{plugin}: signed entry changed without a version bump')
                continue
            for platform, asset in row['binaries'].items():
                dest = built / f"lune_{plugin.replace('-', '_')}-{platform}.so"
                if dest.exists():
                    raise ValueError('Unexpected rebuild of an unchanged plugin')
                shutil.copyfile(directory / asset['name'], dest)


if __name__ == '__main__':
    command, *args = sys.argv[1:]
    if command == 'plan':
        changed, retained = plan(Path('previous'), Path('source'), *args)
        print('build=' + ' '.join(changed))
        print('reuse=' + json.dumps(retained, separators=(',', ':')))
        print('origins=' + ' '.join(sorted(set(retained.values()))))
    elif command in ('carry', 'check'):
        carry(json.loads(args[0]), Path('prior'), Path('built'), Path('dist') if command == 'check' else None)
    else:
        raise ValueError('Unknown command')
