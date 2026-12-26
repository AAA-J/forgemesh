#!/usr/bin/env python3
"""Inspect release archives without extracting or executing their contents.

This is a packaging/privacy tripwire, not a comprehensive secrets scanner.
"""
from __future__ import annotations

import argparse
from email.parser import BytesParser
import hashlib
from pathlib import Path, PurePosixPath
import stat
import tarfile
import tomllib
import zipfile


def check_names(names: list[str]) -> list[str]:
    errors = []
    if len(names) != len(set(names)):
        errors.append('duplicate archive member name')
    for name in names:
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or '\\' in name:
            errors.append('unsafe archive path: ' + name)
        for part in path.parts:
            if part in {'.git', '.venv', '__pycache__'} or part == '.env' or (part.startswith('.env.') and part != '.env.example'):
                errors.append('private/generated member: ' + name)
        if path.suffix.lower() in {'.db', '.sqlite', '.sqlite3', '.pyc'} or name.endswith(('-wal', '-shm', '-journal')):
            errors.append('database/generated member: ' + name)
    return errors


def inspect_archives(folder: Path, name: str, version: str) -> list[str]:
    errors = []
    wheels = sorted(folder.glob('*.whl'))
    sdists = sorted(folder.glob('*.tar.gz'))
    if len(wheels) != 1 or len(sdists) != 1:
        return ['expected exactly one wheel and one source distribution; use a clean dist directory']
    try:
        with zipfile.ZipFile(wheels[0]) as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            errors.extend(check_names(names))
            if any(stat.S_ISLNK(info.external_attr >> 16) for info in infos):
                errors.append('wheel contains a symbolic link')
            if 'forgemesh/cli.py' not in names or 'forgemesh/__init__.py' not in names:
                errors.append('wheel missing importable CLI/package')
            metadata_paths = [p for p in names if p.endswith('.dist-info/METADATA')]
            if len(metadata_paths) != 1:
                errors.append('wheel must contain exactly one METADATA file')
            else:
                metadata = BytesParser().parsebytes(archive.read(metadata_paths[0]))
                if metadata.get('Name') != name or metadata.get('Version') != version:
                    errors.append('wheel name/version differ from pyproject.toml')
                if metadata.get('License-Expression') != 'Apache-2.0':
                    errors.append('wheel must retain Apache-2.0 license expression')
            if not any(p.endswith('.dist-info/licenses/LICENSE') for p in names):
                errors.append('wheel missing license file')
            entrypoints = [p for p in names if p.endswith('.dist-info/entry_points.txt')]
            if len(entrypoints) != 1 or b'forgemesh = forgemesh.cli:main' not in archive.read(entrypoints[0]):
                errors.append('wheel missing expected CLI entry point')
        with tarfile.open(sdists[0], 'r:gz') as archive:
            members = archive.getmembers()
            names = [member.name for member in members]
            errors.extend(check_names(names))
            if any(not (member.isfile() or member.isdir()) for member in members):
                errors.append('source distribution contains a link or special file')
            roots = {PurePosixPath(p).parts[0] for p in names if PurePosixPath(p).parts}
            if len(roots) != 1:
                errors.append('source distribution must have one top-level directory')
            relative = {'/'.join(PurePosixPath(p).parts[1:]) for p in names}
            for required in ('pyproject.toml', 'README.md', 'LICENSE', 'src/forgemesh/cli.py',
                             'tests/test_cli.py', 'scripts/check_dist.py', 'docs/RELEASING.md'):
                if required not in relative:
                    errors.append('source distribution missing: ' + required)
    except (OSError, ValueError, KeyError, tarfile.TarError, zipfile.BadZipFile) as exc:
        errors.append('unreadable distribution: ' + str(exc))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', type=Path, default=Path('dist'))
    parser.add_argument('--project', type=Path, default=Path('pyproject.toml'))
    args = parser.parse_args()
    try:
        project = tomllib.loads(args.project.read_text(encoding='utf-8'))['project']
        errors = inspect_archives(args.dist, project['name'], project['version'])
        for error in errors:
            print('ERROR:', error)
        if errors:
            return 1
        for path in sorted(args.dist.iterdir()):
            if path.is_file():
                print(hashlib.sha256(path.read_bytes()).hexdigest(), path.name)
        print('PASS: distribution structure, expected metadata and selected private-file patterns.')
        print('Not a complete secrets scan or proof of bit-for-bit reproducible builds.')
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print('ERROR:', exc)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
