"""Public Markdown specifications. Names are case insensitive."""
from enum import StrEnum


class MarkdownSpec(StrEnum):
    COMMONMARK = 'commonmark'
    GFM = 'gfm'
    GFM_ON_GITHUB = 'gfm-on-github'


def uses_gfm(spec: str) -> bool:
    return spec in (MarkdownSpec.GFM, MarkdownSpec.GFM_ON_GITHUB)


def normalize_spec(spec: str) -> MarkdownSpec:
    if not isinstance(spec, str):
        raise TypeError('spec must be a string or MarkdownSpec')
    try:
        name = spec.lower()
        if name in ('gfm on github', 'gfm_on_github'):
            return MarkdownSpec.GFM_ON_GITHUB
        return MarkdownSpec(name)
    except ValueError:
        raise ValueError("spec must be 'commonmark', 'gfm' or 'gfm-on-github'") from None
