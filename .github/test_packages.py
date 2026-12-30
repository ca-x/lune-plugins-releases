import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from packages import IDS, carry, check, plan


class PackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.old, self.new = self.path / 'previous', self.path / 'source'

    def source(self, root, tag, versions=None, dependency='1', profile='HLS'):
        (root / '.github').mkdir(parents=True, exist_ok=True)
        (root / 'Cargo.toml').write_text(f'[workspace.metadata.release]\nversion="{tag}"')
        entries = [{'id': name} for name in IDS]
        entries[0]['profile'] = {'name': profile}
        (root / '.github/plugin-catalog.json').write_text(json.dumps(entries))
        lock = ['[[package]]\nname="dep"\nversion="1"\ndependencies=["leaf"]',
                f'[[package]]\nname="leaf"\nversion="{dependency}"']
        for name in IDS:
            folder = root / 'plugins' / name
            folder.mkdir(parents=True, exist_ok=True)
            version = (versions or {}).get(name, '0.3.13')
            package = f'name="lune-{name}"\nversion="{version}"'
            (folder / 'Cargo.toml').write_text(f'[package]\n{package}')
            deps = '["dep 1"]' if name == 'xiaoya' else '[]'
            lock.append(f'[[package]]\n{package}\ndependencies={deps}')
        (root / 'Cargo.lock').write_text('\n'.join(lock))

    def change(self, **kwargs):
        self.source(self.old, '0.3.15')
        self.source(self.new, '0.3.16', **kwargs)
        return plan(self.old, self.new, 'v0.3.15', 'v0.3.16')

    def test_single_page_change_and_versions_are_independent(self):
        self.source(self.new, '0.3.16')
        (self.new / 'plugins/content-source/index.html').write_text('new page')
        build, reuse = self.change(versions={'content-source': '0.3.16'})
        self.assertEqual(build, ['content-source'])
        self.assertEqual(reuse, [k for k in IDS if k != 'content-source'])

    def test_dependency_closure_only_affects_users(self):
        build, _ = self.change(dependency='2', versions={'xiaoya': '0.3.16'})
        self.assertEqual(build, ['xiaoya'])

    def test_metadata_is_package_input(self):
        with self.assertRaisesRegex(ValueError, 'hls-ad-filter: bump'):
            self.change(profile='New title')
        build, _ = self.change(profile='New title', versions={'hls-ad-filter': '0.3.16'})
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
                         ([], list(IDS)))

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
        with patch.dict(self.source.__globals__, IDS=IDS + ('tinyasr',)):
            self.source(self.new, '0.3.19', {'tinyasr': '0.3.19'})
        self.assertEqual(plan(self.old, self.new, 'v0.3.18', 'v0.3.19'), (['tinyasr'], list(IDS)))
