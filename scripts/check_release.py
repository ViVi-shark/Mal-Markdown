"""Reject mismatched release tags and inspect the exact distribution payload."""
import argparse
import email
import hashlib
import re
import tarfile
import tomllib
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
PROJECT = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']


def check_metadata(data: bytes) -> None:
    metadata = email.message_from_bytes(data)
    expected = {'Name': PROJECT['name'], 'Version': PROJECT['version'],
                'Requires-Python': PROJECT['requires-python'], 'License-Expression': 'ISC',
                'Description-Content-Type': 'text/markdown'}
    for key, value in expected.items():
        if metadata[key] != value:
            raise ValueError(f'{key}: expected {value!r}, got {metadata[key]!r}')
    actual = sorted(value.replace(' ', '') for value in metadata.get_all('Requires-Dist', []))
    if actual != sorted(PROJECT['dependencies']):
        raise ValueError(f'unexpected runtime dependencies: {actual!r}')
    if 'LICENSE' not in metadata.get_all('License-File', []):
        raise ValueError('license file missing from metadata')
    readme = (ROOT / 'README.md').read_text(encoding='utf-8').rstrip()
    description = metadata.get_payload(decode=True).decode('utf-8').rstrip()
    prefix = PROJECT['urls']['Repository'].rstrip('/') + '/blob/main/'
    if description.replace('](' + prefix, '](') != readme:
        raise ValueError('package description differs from README beyond link rewriting')
    prose = re.sub(r'```.*?```|`[^`]*`', '', description, flags=re.S)
    for target in re.findall(r'\]\(([^\s)]+)\)', prose):
        if not target.startswith('#') and not urlsplit(target).scheme:
            raise ValueError(f'relative link in package description: {target}')
        if target.startswith(prefix):
            path = ROOT / urlsplit(target.removeprefix(prefix)).path
            if not path.is_file():
                raise ValueError(f'missing README link target: {target}')


def check_dist(directory: Path) -> None:
    files = sorted(p for p in directory.iterdir() if p.name != '.gitignore')
    wheels = [p for p in files if p.name.endswith('.whl')]
    sdists = [p for p in files if p.name.endswith('.tar.gz')]
    if len(files) != 2 or len(wheels) != 1 or len(sdists) != 1:
        raise ValueError('expected exactly one wheel and one sdist')
    license_bytes = (ROOT / 'LICENSE').read_bytes()
    with zipfile.ZipFile(wheels[0]) as archive:
        names = set(archive.namelist())
        prefix = next(name.rsplit('/', 1)[0] for name in names
                      if name.endswith('.dist-info/METADATA'))
        check_metadata(archive.read(prefix + '/METADATA'))
        if archive.read(prefix + '/licenses/LICENSE') != license_bytes:
            raise ValueError('wheel license mismatch')
        if 'mal_markdown/py.typed' not in names:
            raise ValueError('wheel py.typed missing')
        if not all(n.startswith(('mal_markdown/', prefix + '/')) for n in names):
            raise ValueError('unexpected wheel content')
        entry = archive.read(prefix + '/entry_points.txt').decode()
        if 'mal-markdown = mal_markdown.cli:entrypoint' not in entry:
            raise ValueError('console script missing')
    with tarfile.open(sdists[0], 'r:gz') as archive:
        members = archive.getmembers()
        paths = {m.name.split('/', 1)[1]: m for m in members if '/' in m.name and m.isfile()}
        check_metadata(archive.extractfile(paths['PKG-INFO']).read())
        if archive.extractfile(paths['README.md']).read() != (ROOT / 'README.md').read_bytes():
            raise ValueError('sdist must preserve the original README')
        if archive.extractfile(paths['LICENSE']).read() != license_bytes:
            raise ValueError('sdist license mismatch')
        if 'src/mal_markdown/py.typed' not in paths:
            raise ValueError('sdist py.typed missing')
        if any(n.startswith(('tests/', 'audits/', '.github/')) for n in paths):
            raise ValueError('repository-only material included in sdist')
    for path in files:
        print(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag', help='Expected tag: v followed by project version')
    parser.add_argument('--dist', type=Path, help='Directory with built distributions')
    args = parser.parse_args()
    if args.tag is not None and args.tag != 'v' + PROJECT['version']:
        parser.error('tag must match project version: v' + PROJECT['version'])
    if args.dist is not None:
        check_dist(args.dist)
    if args.tag is None and args.dist is None:
        parser.error('specify --tag or --dist')


if __name__ == '__main__':
    main()
