"""Public, implemented VFM output options and their document-level overrides."""
from dataclasses import dataclass

from ...nodes.base import require_optional_string, require_string
from ...nodes.front_matter import YamlValue


def _string_tuple(value: object, name: str) -> tuple[str, ...]:
    if not isinstance(value, (tuple, list)):
        raise TypeError(f'{name} must be a sequence of strings')
    for item in value:
        require_string(item, name)
    return tuple(value)


@dataclass(frozen=True, slots=True, kw_only=True)
class VfmOptions:
    """Options for VFM HTML output; YAML-valid settings take precedence."""

    language: str | None = None
    style: str | tuple[str, ...] = ()
    hard_line_breaks: bool = False
    rewrite_relative_href_extensions: bool | tuple[str, ...] = False

    def __post_init__(self) -> None:
        require_optional_string(self.language, 'language')
        styles = self.style
        if isinstance(styles, str):
            require_string(styles, 'style')
            styles = (styles,)
        else:
            styles = _string_tuple(styles, 'style')
        object.__setattr__(self, 'style', styles)
        if type(self.hard_line_breaks) is not bool:
            raise TypeError('hard_line_breaks must be a boolean')
        extensions = self.rewrite_relative_href_extensions
        if not isinstance(extensions, bool):
            object.__setattr__(self, 'rewrite_relative_href_extensions',
                               _string_tuple(extensions, 'rewrite_relative_href_extensions'))

    def extensions(self, override: YamlValue) -> tuple[str, ...]:
        value = self.rewrite_relative_href_extensions
        if isinstance(override, bool):
            value = override
        elif isinstance(override, tuple) and all(isinstance(item, str) for item in override):
            value = _string_tuple(override, 'rewriteRelativeHrefExtensions')
        if isinstance(value, bool):
            return ('md',) if value else ()
        return tuple(ext.removeprefix('.') for ext in value)


@dataclass(frozen=True, slots=True, kw_only=True)
class VfmSafetyOptions:
    """Mal-specific trusted-input opt-ins; never settable by front matter."""

    allow_unfiltered_raw_html: bool = False
    allow_scripts: bool = False
    allow_unsafe_attributes: bool = False
    allow_unsafe_urls: bool = False

    def __post_init__(self) -> None:
        for key in ('allow_unfiltered_raw_html', 'allow_scripts',
                    'allow_unsafe_attributes', 'allow_unsafe_urls'):
            if type(getattr(self, key)) is not bool:
                raise TypeError(f'{key} must be a boolean')
