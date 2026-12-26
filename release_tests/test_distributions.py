import importlib.util
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
import zipfile

spec = importlib.util.spec_from_file_location('distribution_checks', Path(__file__).resolve().parents[1] / 'scripts/check_dist.py')
checks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checks)


class DistributionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.wheel = {
            'forgemesh/__init__.py': b'', 'forgemesh/cli.py': b'# fixture',
            'forgemesh-0.1.2.dist-info/METADATA': b'Name: forgemesh\nVersion: 0.1.2\nLicense-Expression: Apache-2.0\n',
            'forgemesh-0.1.2.dist-info/licenses/LICENSE': b'fixture',
            'forgemesh-0.1.2.dist-info/entry_points.txt': b'[console_scripts]\nforgemesh = forgemesh.cli:main\n',
        }
        self.source = {p: b'fixture' for p in ('pyproject.toml', 'README.md', 'LICENSE', 'src/forgemesh/cli.py', 'tests/test_cli.py', 'scripts/check_dist.py', 'docs/RELEASING.md')}

    def build(self):
        with zipfile.ZipFile(self.root / 'forgemesh.whl', 'w') as archive:
            for path, data in self.wheel.items():
                archive.writestr(path, data)
        with tarfile.open(self.root / 'forgemesh.tar.gz', 'w:gz') as archive:
            for path, data in self.source.items():
                member = tarfile.TarInfo('forgemesh-0.1.2/' + path)
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
        return checks.inspect_archives(self.root, 'forgemesh', '0.1.2')

    def test_valid_fixture(self):
        self.assertEqual(self.build(), [])

    def test_missing_archives(self):
        self.assertTrue(checks.inspect_archives(self.root, 'forgemesh', '0.1.2'))

    def test_credentials_and_database_fail(self):
        self.wheel['forgemesh/.env'] = b'secret fixture'
        self.source['private.db-wal'] = b'private fixture'
        self.assertTrue(any('private' in x or 'database' in x for x in self.build()))

    def test_path_traversal_fails_without_extraction(self):
        self.source['../../outside'] = b'fixture'
        self.assertTrue(any('unsafe' in x for x in self.build()))
        self.assertFalse((self.root.parent / 'outside').exists())

    def test_version_mismatch_fails(self):
        self.wheel['forgemesh-0.1.2.dist-info/METADATA'] = b'Name: forgemesh\nVersion: 9.9.9\nLicense-Expression: Apache-2.0\n'
        self.assertTrue(any('name/version' in x for x in self.build()))

    def test_license_required(self):
        del self.wheel['forgemesh-0.1.2.dist-info/licenses/LICENSE']
        self.assertTrue(any('license file' in x for x in self.build()))

    def test_test_suite_and_release_docs_required(self):
        del self.source['tests/test_cli.py']
        self.assertTrue(any('tests/test_cli.py' in x for x in self.build()))

    def test_cli_entrypoint_required(self):
        del self.wheel['forgemesh-0.1.2.dist-info/entry_points.txt']
        self.assertTrue(any('entry point' in x for x in self.build()))

    def test_duplicate_and_unsafe_names(self):
        self.assertTrue(checks.check_names(['a', 'a']))
        self.assertTrue(checks.check_names(['/absolute', 'a\\b', '.git/config', 'module.pyc']))
        self.assertEqual(checks.check_names(['.env.example', 'README.md']), [])


if __name__ == '__main__':
    unittest.main()
