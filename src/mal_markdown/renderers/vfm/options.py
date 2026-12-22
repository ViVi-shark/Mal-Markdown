"""Public, implemented VFM output options and their document-level overrides."""
from collections.abc import Mapping
from dataclasses import dataclass, field

from .footnote_options import parse_footnote_option

from ...nodes.base import require_optional_string, require_string
from ...nodes.front_matter import YamlValue

IMG_FIGCAPTION_ORDERS = ("img-figcaption", "figcaption-img")
CAPTIONLESS_IMAGE_POLICIES = ("paragraph", "figure", "figure-with-figcaption")
TABLE_CELL_POLICIES = ("align-attribute", "align-class", "align-style")


def choice(value: YamlValue, choices: tuple[str, ...], default: str) -> str:
    return value if isinstance(value, str) and value in choices else default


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
    math: bool = True
    rewrite_relative_href_extensions: bool | tuple[str, ...] = False
    img_figcaption_order: str = 'img-figcaption'
    assign_id_to_figcaption: bool = False
    captionless_image_policy: str = 'paragraph'
    parse_figcaption_as_inline: bool = False
    table_cell: str = 'align-attribute'
    footnote: str | Mapping[str, object] = field(default='pandoc', hash=False)

    def __post_init__(self) -> None:
        require_optional_string(self.language, 'language')
        styles = self.style
        if isinstance(styles, str):
            require_string(styles, 'style')
            styles = (styles,)
        else:
            styles = _string_tuple(styles, 'style')
        object.__setattr__(self, 'style', styles)
        for name in ('hard_line_breaks', 'math', 'assign_id_to_figcaption',
                     'parse_figcaption_as_inline'):
            if type(getattr(self, name)) is not bool:
                raise TypeError(f'{name} must be a boolean')
        for name, allowed in (
            ('img_figcaption_order', IMG_FIGCAPTION_ORDERS),
            ('captionless_image_policy', CAPTIONLESS_IMAGE_POLICIES),
            ('table_cell', TABLE_CELL_POLICIES),
        ):
            value = getattr(self, name)
            if not isinstance(value, str):
                raise TypeError(f'{name} must be a string')
            if value not in allowed:
                raise ValueError(f'{name} must be one of {", ".join(allowed)}')
        object.__setattr__(self, 'footnote', parse_footnote_option(self.footnote).public())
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
