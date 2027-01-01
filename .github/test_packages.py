import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from packages import IDS, crate, carry, check, ids, plan


class PackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.old, self.new = self.path / 'previous', self.path / 'source'

    def source(self, root, tag, versions=None, dependency='1', profile='HLS', components=()):
        (root / '.github').mkdir(parents=True, exist_ok=True)
        (root / 'Cargo.toml').write_text(f'[workspace.metadata.release]\nversion="{tag}"')
        plugins = ids('v' + tag)
        entries = [{'id': name} for name in plugins]
        entries[0]['profile'] = {'name': profile}
        for entry in entries:
            if entry['id'] in components:
                entry['components'] = {'nsh': {'id': entry['id'], 'build': 1, 'sha256': 'a' * 64}}
        (root / '.github/plugin-catalog.json').write_text(json.dumps(entries))
        lock = ['[[package]]\nname="dep"\nversion="1"\ndependencies=["leaf"]',
                f'[[package]]\nname="leaf"\nversion="{dependency}"']
        for name in plugins:
            folder = root / 'plugins' / name
            folder.mkdir(parents=True, exist_ok=True)
            version = (versions or {}).get(name, '0.3.13')
            package = f'name="{crate(name)}"\nversion="{version}"'
            (folder / 'Cargo.toml').write_text(f'[package]\n{package}')
            deps = '["dep 1"]' if name == 'xiaoya' else '[]'
            lock.append(f'[[package]]\n{package}\ndependencies={deps}')
        (root / 'Cargo.lock').write_text('\n'.join(lock))

    def test_sources_added_in_026(self):
        sources = ['org.eu.czyt.bilibili', 'org.eu.czyt.rss']
        self.source(self.old, '0.3.25')
        self.source(self.new, '0.3.26', dict.fromkeys(sources, '0.3.26'))
        self.assertEqual(plan(self.old, self.new, 'v0.3.25', 'v0.3.26'),
                         (sources, list(ids('v0.3.25')), []))
        self.assertEqual([crate(p) for p in sources], ['lune-bilibili-source', 'lune-rss-source'])

    def change(self, **kwargs):
        self.source(self.old, '0.3.15')
        self.source(self.new, '0.3.16', **kwargs)
        return plan(self.old, self.new, 'v0.3.15', 'v0.3.16')

    def test_single_page_change_and_versions_are_independent(self):
        self.source(self.new, '0.3.16')
        (self.new / 'plugins/content-source/index.html').write_text('new page')
        with self.assertRaisesRegex(ValueError, 'content-source: bump'):
            self.change()
        self.assertEqual(self.change(versions={'content-source': '0.3.16'}),
                         ([], list(IDS), ['content-source']))

    def test_dependency_closure_only_affects_users(self):
        build, _, _ = self.change(dependency='2', versions={'xiaoya': '0.3.16'})
        self.assertEqual(build, ['xiaoya'])

    def test_metadata_is_package_input(self):
        with self.assertRaisesRegex(ValueError, 'hls-ad-filter: bump'):
            self.change(profile='New title')
        build, _, _ = self.change(profile='New title', versions={'hls-ad-filter': '0.3.16'})
        self.assertEqual(build, ['hls-ad-filter'])

    def test_rejects_omitted_and_historical_versions(self):
        self.source(self.new, '0.3.16')
        (self.new / 'plugins/parental-control/lib.rs').write_text('new code')
        for version in ('0.3.13', '0.3.14', '0.3.15'):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, 'parental-control: bump'):
                self.change(versions={'parental-control': version})

    def test_rejects_mass_bump_and_empty_release(self):
        with self.assertRaisesRegex(ValueError, 'unchanged package'):
            self.change(profile='New title', versions=dict.fromkeys(IDS, '0.3.16'))
        with self.assertRaisesRegex(ValueError, 'Nothing to release'):
            self.change()

    def test_latest_mixed_release_is_reusable_without_rebuilds(self):
        self.source(self.new, '0.3.15', {'hls-ad-filter': '0.3.14'})
        self.assertEqual(plan(self.new, self.new, 'v0.3.15', 'v0.3.15'),
                         ([], list(IDS), []))

    def test_no_further_catalog_version_reversals(self):
        self.source(self.old, '0.3.15', {'hls-ad-filter': '0.3.14'})
        self.source(self.new, '0.3.16')
        with self.assertRaisesRegex(ValueError, 'must stay at v0.3.14'):
            plan(self.old, self.new, 'v0.3.15', 'v0.3.16')

    def test_no_copy_on_failed_verification(self):
        with patch('packages.subprocess.run', side_effect=subprocess.CalledProcessError(1, 'verify')):
            with self.assertRaises(subprocess.CalledProcessError):
                carry(['xiaoya'], 'v0.3.13', self.path, self.new)
        self.assertFalse(self.new.exists())

    def test_rejects_replaced_entry_even_when_version_is_unchanged(self):
        for folder, page in ((self.old, 'signed'), (self.new, 'different')):
            folder.mkdir()
            rows = [{'id': p, 'version': 'v0.3.13', 'page': page} for p in IDS]
            (folder / 'plugins.json').write_text(json.dumps({'plugins': rows}))
        with self.assertRaisesRegex(ValueError, 'signed entry changed'):
            check(IDS, 'v0.3.16', self.old, self.new)
        with self.assertRaisesRegex(ValueError, 'built package version'):
            check([], 'v0.3.16', self.old, self.new)

    def test_add_speech_without_rebuilding_existing_packages(self):
        self.source(self.old, '0.3.18')
        self.source(self.new, '0.3.19', {'tinyasr': '0.3.19'})
        self.assertEqual(plan(self.old, self.new, 'v0.3.18', 'v0.3.19'), (['tinyasr'], list(IDS), []))

    def test_components_only_requires_bump_but_no_rebuild(self):
        with self.assertRaisesRegex(ValueError, 'xiaoya: bump'):
            self.change(components=['xiaoya'])
        self.assertEqual(self.change(components=['xiaoya'], versions={'xiaoya': '0.3.16'}),
                         ([], list(IDS), ['xiaoya']))

    def test_existing_nsh_build_change_only(self):
        self.source(self.old, '0.3.15', components=IDS)
        self.source(self.new, '0.3.16', {'parental-control': '0.3.16'}, components=IDS)
        path = self.new / '.github/plugin-catalog.json'
        rows = json.loads(path.read_bytes())
        rows[1]['components']['nsh']['build'] += 1
        path.write_text(json.dumps(rows))
        self.assertEqual(plan(self.old, self.new, 'v0.3.15', 'v0.3.16'),
                         ([], list(IDS), ['parental-control']))

    def test_display_changes_do_not_mask_other_inputs(self):
        for kwargs in ({'dependency': '2'}, {'profile': 'new'}):
            plugin = 'xiaoya' if 'dependency' in kwargs else 'hls-ad-filter'
            with self.subTest(plugin=plugin):
                build, reuse, pages = self.change(components=[plugin], versions={plugin: '0.3.16'}, **kwargs)
                self.assertEqual(build, [plugin])
                self.assertNotIn(plugin, reuse)
                self.assertEqual(pages, [])

    def test_page_must_not_be_a_compilation_input(self):
        for source in ('include!("../index.html");', 'include_str!("../index.html")',
                       'include_bytes!(concat!("../index", ".html"))', 'env!("CARGO_PKG_VERSION")'):
            with self.subTest(source=source):
                for root in (self.old, self.new):
                    folder = root / 'plugins/xiaoya/src'
                    folder.mkdir(parents=True, exist_ok=True)
                    (folder / 'lib.rs').write_text(source)
                    (folder.parent / 'index.html').write_text(root.name)
                self.assertEqual(self.change(versions={'xiaoya': '0.3.16'})[0], ['xiaoya'])
        for root in (self.old, self.new):
            (root / 'plugins/xiaoya/src/lib.rs').write_text('')
            (root / 'plugins/xiaoya/build.rs').write_text('fn main() {}')
        self.assertEqual(self.change(versions={'xiaoya': '0.3.16'})[0], ['xiaoya'])

    def cli(self, *args):
        return subprocess.check_output([sys.executable, '-B', str(Path(__file__).with_name('packages.py').resolve()),
                                        *args], cwd=self.path, text=True)

    def test_mixed_components_plan_cli(self):
        self.source(self.old, '0.3.21')
        self.source(self.new, '0.3.22', versions=dict.fromkeys(IDS, '0.3.22'), components=IDS)
        (self.new / 'plugins/hls-ad-filter/lib.rs').write_text('new options code')
        for root in (self.old, self.new):
            folder = root / 'plugins/content-source/src'
            folder.mkdir()
            (folder / 'lib.rs').write_text('include_str!("bridge.js")')
            (folder / 'bridge.js').write_text('unchanged')
        self.assertEqual(self.cli('plan', 'v0.3.21', 'v0.3.22').splitlines(), [
            'build=hls-ad-filter', 'reuse=parental-control content-source xiaoya tinyasr',
            'pages=parental-control content-source xiaoya'])

    def test_page_reuse_checks_version_and_both_hashes(self):
        def catalog(folder, version):
            folder.mkdir()
            rows = [{'id': p, 'version': 'v0.3.13'} for p in IDS]
            rows[0].update(version=version, page=version, binaries={
                platform: {'name': f'lune-hls-ad-filter-{version}-{platform}.so', 'sha256': digit * 64}
                for platform, digit in [('linux-x86_64', 'a'), ('linux-aarch64', 'b')]})
            (folder / 'plugins.json').write_text(json.dumps({'plugins': rows}))
            return rows

        prior, output = self.path / 'prior', self.path / 'dist'
        catalog(prior, 'v0.3.13')
        rows = catalog(output, 'v0.3.16')
        self.cli('check', 'v0.3.15', 'v0.3.16', ' '.join(IDS), 'hls-ad-filter')
        with self.assertRaisesRegex(ValueError, 'must be reused'):
            check(IDS[1:], 'v0.3.16', prior, output, IDS[:1])
        for platform in rows[0]['binaries']:
            asset = rows[0]['binaries'][platform]
            old = asset['sha256']
            asset['sha256'] = 'c' * 64
            (output / 'plugins.json').write_text(json.dumps({'plugins': rows}))
            with self.subTest(platform=platform), self.assertRaisesRegex(ValueError, 'sha256'):
                check(IDS, 'v0.3.16', prior, output, IDS[:1])
            asset['sha256'] = old
        missing = rows[0]['binaries'].pop('linux-aarch64')
        (output / 'plugins.json').write_text(json.dumps({'plugins': rows}))
        with self.assertRaisesRegex(ValueError, 'both binary platforms'):
            check(IDS, 'v0.3.16', prior, output, IDS[:1])
        rows[0]['binaries']['linux-aarch64'] = missing
        rows[0]['version'] = 'v0.3.13'
        (output / 'plugins.json').write_text(json.dumps({'plugins': rows}))
        with self.assertRaisesRegex(ValueError, 'bump'):
            check(IDS, 'v0.3.16', prior, output, IDS[:1])
