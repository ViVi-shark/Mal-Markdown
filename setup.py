"""Build the PyPI description without editing the repository README."""
import re
import tomllib
from pathlib import Path
from urllib.parse import urljoin

from setuptools import setup


def package_description() -> str:
    root = Path(__file__).resolve().parent
    project = tomllib.loads((root / 'pyproject.toml').read_text(encoding='utf-8'))['project']
    base = project['urls']['Repository'].rstrip('/') + '/blob/main/'
    readme = (root / 'README.md').read_text(encoding='utf-8')

    # Skip code examples and same-page anchors. urljoin preserves absolute URLs.
    def resolve(match: re.Match[str]) -> str:
        target = match['target']
        if not target or target.startswith('#'):
            return match[0]
        return '](' + urljoin(base, target) + ')'

    return re.sub(r'```.*?```|`[^`]*`|\]\((?P<target>[^\s)]+)\)', resolve, readme, flags=re.S)


setup(long_description=package_description(), long_description_content_type='text/markdown')
