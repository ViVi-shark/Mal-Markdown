"""Public specification names and independent syntax feature profiles."""
from dataclasses import dataclass
from enum import StrEnum


class MarkdownSpec(StrEnum):
    COMMONMARK = 'commonmark'
    GFM = 'gfm'
    GFM_ON_GITHUB = 'gfm-on-github'
    VFM = 'vfm'


@dataclass(frozen=True, slots=True)
class SyntaxFeatures:
    """Internal grammar policy, not user-configurable extension switches."""

    tables: bool = False
    tasks: bool = False
    extended_autolinks: bool = False
    strikethrough: bool = False
    legacy_gfm: bool = False
    tagfilter: bool = False
    github_front_matter: bool = False
    github_footnotes: bool = False
    github_alerts: bool = False
    github_math: bool = False
    github_emoji: bool = False
    vfm_math: bool = False
    vfm_shortcodes: bool = False
    vfm_footnotes: bool = False
    vfm_rules: bool = False
    vfm_yaml_front_matter: bool = False


_GFM = SyntaxFeatures(tables=True, tasks=True, extended_autolinks=True,
                      strikethrough=True, legacy_gfm=True, tagfilter=True)
_FEATURES: dict[str, SyntaxFeatures] = {
    MarkdownSpec.COMMONMARK: SyntaxFeatures(),
    MarkdownSpec.GFM: _GFM,
    MarkdownSpec.GFM_ON_GITHUB: SyntaxFeatures(
        tables=True, tasks=True, extended_autolinks=True, strikethrough=True,
        legacy_gfm=True, tagfilter=True, github_front_matter=True,
        github_footnotes=True, github_alerts=True, github_math=True, github_emoji=True),
    MarkdownSpec.VFM: SyntaxFeatures(
        tables=True, tasks=True, extended_autolinks=True, strikethrough=True,
        tagfilter=True, vfm_rules=True, vfm_yaml_front_matter=True, vfm_footnotes=True,
        vfm_math=True, vfm_shortcodes=True),
}


def features_for(spec: str) -> SyntaxFeatures:
    return _FEATURES[spec]


def normalize_spec(spec: str) -> MarkdownSpec:
    if not isinstance(spec, str):
        raise TypeError('spec must be a string or MarkdownSpec')
    try:
        name = spec.lower()
        if name in ('gfm on github', 'gfm_on_github'):
            return MarkdownSpec.GFM_ON_GITHUB
        return MarkdownSpec(name)
    except ValueError:
        raise ValueError("spec must be 'commonmark', 'gfm', 'gfm-on-github' or 'vfm'") from None
